"""Base SQLite iMi BMAX."""
import sqlite3
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Africa/Kinshasa")  # heure de Kinshasa (UTC+1)


def connect(db: str) -> sqlite3.Connection:
    """Connexion SQLite sécurisée pour accès concurrents (mode WAL + timeout)."""
    conn = sqlite3.connect(db, timeout=15.0)
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=15000")
    except sqlite3.Error:
        pass
    return conn


def init(db: str):
    conn = connect(db)
    c = conn.cursor()
    c.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS signals (id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, sdk TEXT, name TEXT, dir TEXT, score INTEGER, price REAL, price_after REAL, hit INTEGER, kind TEXT DEFAULT 'trend')")
    if "kind" not in {r[1] for r in c.execute("PRAGMA table_info(signals)")}:
        c.execute("ALTER TABLE signals ADD COLUMN kind TEXT DEFAULT 'trend'")
    cols = {r[1] for r in c.execute("PRAGMA table_info(users)")}
    for name, ddl in (
        ("notice_ack", "INTEGER DEFAULT 0"),
        ("alerts", "INTEGER DEFAULT 0"),
        ("approved", "INTEGER DEFAULT 1"),
        ("mg", "TEXT DEFAULT 'x2'"),
        ("dur", "INTEGER DEFAULT 5"),
        ("sig_off", "TEXT DEFAULT ''"),
    ):
        if name not in cols:
            c.execute("ALTER TABLE users ADD COLUMN %s %s" % (name, ddl))
    conn.commit()
    conn.close()


def day_start_ts(offset: int = 0) -> float:
    return datetime.now(TZ).replace(hour=0, minute=0, second=0, microsecond=0).timestamp() + offset * 86400


def set_notice_ack(db: str, uid: int):
    conn = connect(db)
    conn.execute("UPDATE users SET notice_ack=1 WHERE uid=?", (uid,))
    conn.commit()
    conn.close()


MONTHS_ABBR = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]


DAYS_FR = ["Lun", "Mar", "Mer", "Jeu", "Ven", "Sam", "Dim"]


MONTHS_FR = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]


def _sum_range(conn, uid: int, mode: str, t0: float, t1: float) -> dict:
    r = conn.execute(
        "SELECT COUNT(*), COALESCE(SUM(st='win'),0), COALESCE(SUM(st='loss'),0), COALESCE(SUM(pnl),0) "
        "FROM trades WHERE uid=? AND mode=? AND ts>=? AND ts<?",
        (uid, mode, t0, t1),
    ).fetchone()
    return {"trades": r[0], "wins": int(r[1]), "losses": int(r[2]), "net": round(r[3], 2)}


def recent_trades(db: str, uid: int, mode: str, limit: int = 120) -> list:
    """Retourne les derniers trades détaillés (utilisé dans l'onglet Transactions)."""
    conn = connect(db)
    total = conn.execute("SELECT COUNT(*) FROM trades WHERE uid=? AND mode=?", (uid, mode)).fetchone()[0]
    rows = conn.execute(
        "SELECT id, pair, dir, stake, pnl, st, ts FROM trades WHERE uid=? AND mode=? ORDER BY id DESC LIMIT ?",
        (uid, mode, limit),
    ).fetchall()
    conn.close()
    out = []
    for idx, (tid, pair, direction, stake, pnl, st, ts) in enumerate(rows):
        if pair == "AUD/CAD OTC":
            continue
        out.append({
            "id": tid,
            "i": max(1, total - idx),
            "pair": pair or "—",
            "dir": direction or "call",
            "stake": round(float(stake or 0), 2),
            "pnl": round(float(pnl or 0), 2),
            "st": st or "draw",
            "ts": ts or 0,
            "mode": mode,
        })
    return out


def pair_stats(db: str, uid: int, mode: str) -> dict:
    """Statistiques agrégées par paire pour un compte donné (démo ou réel)."""
    conn = connect(db)
    rows = conn.execute(
        "SELECT pair, st, COALESCE(SUM(pnl),0), COUNT(*) FROM trades WHERE uid=? AND mode=? GROUP BY pair, st",
        (uid, mode),
    ).fetchall()
    conn.close()
    out = {}
    for pair, st, sum_pnl, cnt in rows:
        if not pair or pair == "AUD/CAD OTC":
            continue
        p = out.setdefault(pair, {"w": 0, "l": 0, "d": 0, "n": 0.0})
        if st == "win":
            p["w"] += cnt
        elif st == "loss":
            p["l"] += cnt
        else:
            p["d"] += cnt
        p["n"] = round(p["n"] + (sum_pnl or 0.0), 2)
    return out


def month_bounds(offset: int = 0):
    now = datetime.now(TZ)
    y, m = now.year, now.month + offset
    while m < 1:
        m += 12
        y -= 1
    start = datetime(y, m, 1, tzinfo=TZ)
    ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
    return start.timestamp(), datetime(ny, nm, 1, tzinfo=TZ).timestamp(), "%s %d" % (MONTHS_FR[m - 1], y)


def month_verdict(w: int, l: int) -> str:
    if w + l == 0:
        return ""
    if l > w:
        return "Les pertes ont dominé ce mois-ci : pense à baisser ta mise de départ ou à faire une pause."
    if w > l:
        return "Plus de victoires que de pertes ce mois-ci, bravo !"
    return "Victoires et pertes à égalité ce mois-ci."


def month_summary(db: str, uid: int, mode: str, offset: int = 0) -> dict:
    t0, t1, label = month_bounds(offset)
    conn = connect(db)
    r = _sum_range(conn, uid, mode, t0, t1)
    conn.close()
    r["label"] = label
    r["verdict"] = month_verdict(r["wins"], r["losses"])
    return r


def history(db: str, uid: int, mode: str, days: int = 7) -> dict:
    d0 = datetime.now(TZ).replace(hour=0, minute=0, second=0, microsecond=0)
    conn = connect(db)
    out = []
    for i in range(days):
        d = d0 - timedelta(days=i)
        r = _sum_range(conn, uid, mode, d.timestamp(), (d + timedelta(days=1)).timestamp())
        r["label"] = "Aujourd'hui" if i == 0 else "%s %d %s" % (DAYS_FR[d.weekday()], d.day, MONTHS_ABBR[d.month - 1])
        out.append(r)
    conn.close()
    return {
        "days": out,
        "month": month_summary(db, uid, mode, 0),
        "trades": recent_trades(db, uid, mode, 120),
        "pstats": pair_stats(db, uid, mode),
    }


def pending_users(db: str) -> list:
    conn = connect(db)
    rows = conn.execute(
        "SELECT uid, name, username FROM users WHERE COALESCE(approved,1)=0 AND COALESCE(blocked,0)=0 ORDER BY rowid DESC"
    ).fetchall()
    conn.close()
    return [{"uid": r[0], "name": r[1] or "", "username": r[2] or ""} for r in rows]


def delete_user(db: str, uid: int):
    conn = connect(db)
    for table in ("trades", "auth_sessions", "users"):
        conn.execute("DELETE FROM %s WHERE uid=?" % table, (uid,))
    conn.commit()
    conn.close()


def set_alerts(db: str, uid: int, on: bool):
    conn = connect(db)
    conn.execute("UPDATE users SET alerts=? WHERE uid=?", (1 if on else 0, uid))
    conn.commit()
    conn.close()


def get_alerts(db: str, uid: int) -> bool:
    conn = connect(db)
    row = conn.execute("SELECT alerts FROM users WHERE uid=?", (uid,)).fetchone()
    conn.close()
    return bool(row and row[0])


def alert_users(db: str) -> list:
    conn = connect(db)
    rows = conn.execute("SELECT uid FROM users WHERE alerts=1 AND approved=1 AND blocked=0").fetchall()
    conn.close()
    return [r[0] for r in rows]


def add_signal(db: str, ts, sdk, name, direction, score, price, kind="trend"):
    conn = connect(db)
    conn.execute(
        "INSERT INTO signals (ts, sdk, name, dir, score, price, kind) VALUES (?,?,?,?,?,?,?)",
        (ts, sdk, name, direction, int(score), price, kind),
    )
    conn.commit()
    conn.close()


def signals_to_check(db: str, horizon=60, max_age=900, kinds=None):
    now = time.time()
    conn = connect(db)
    q = "SELECT id, ts, sdk, dir, price FROM signals WHERE hit IS NULL AND ts<=? AND ts>=?"
    args = [now - horizon, now - max_age]
    if kinds:
        q += " AND COALESCE(kind,'trend') IN (%s)" % ",".join("?" * len(kinds))
        args += list(kinds)
    rows = conn.execute(q, args).fetchall()
    conn.execute("UPDATE signals SET hit=-2 WHERE hit IS NULL AND ts<?", (now - max_age,))
    conn.commit()
    conn.close()
    return rows


def set_signal_result(db: str, sid, price_after, hit):
    conn = connect(db)
    conn.execute("UPDATE signals SET price_after=?, hit=? WHERE id=?", (price_after, hit, sid))
    conn.commit()
    conn.close()


def recent_signals(db: str, n=15, kind="trend"):
    conn = connect(db)
    rows = conn.execute(
        "SELECT ts, name, dir, score, hit FROM signals WHERE COALESCE(kind,'trend')=? ORDER BY id DESC LIMIT ?",
        (kind, n),
    ).fetchall()
    conn.close()
    return [{"ts": r[0], "name": r[1], "d": r[2], "s": r[3], "hit": r[4]} for r in rows]


def signal_stats(db: str, days=30, kind="trend"):
    t0 = time.time() - days * 86400
    conn = connect(db)
    q = "SELECT COUNT(*) FROM signals WHERE ts>=? AND COALESCE(kind,'trend')=?"
    tot = conn.execute(q, (t0, kind)).fetchone()[0]
    good = conn.execute(q + " AND hit=1", (t0, kind)).fetchone()[0]
    bad = conn.execute(q + " AND hit=0", (t0, kind)).fetchone()[0]
    conn.close()
    judged = good + bad
    return {
        "total": tot,
        "judged": judged,
        "good": good,
        "bad": bad,
        "rate": round(100.0 * good / judged, 1) if judged else None,
        "days": days,
    }


def day_summary(db: str, uid: int, mode: str, offset: int = 0) -> dict:
    t0 = day_start_ts(offset)
    conn = connect(db)
    r = _sum_range(conn, uid, mode, t0, t0 + 86400)
    conn.close()
    return r


def day_recap_users(db: str, offset: int = 0) -> list:
    t0 = day_start_ts(offset)
    conn = connect(db)
    rows = conn.execute(
        "SELECT DISTINCT t.uid, COALESCE(u.name, '') FROM trades t LEFT JOIN users u ON u.uid = t.uid WHERE t.ts>=? AND t.ts<?",
        (t0, t0 + 86400),
    ).fetchall()
    conn.close()
    return [(r[0], r[1]) for r in rows]
