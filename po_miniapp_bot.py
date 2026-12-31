"""Serveur web aiohttp + Bot Telegram iMi BMAX.

Connexion par SSID Pocket Option. Administration : valider, bloquer, supprimer.
"""
import asyncio
import hashlib
import hmac
import json
import logging
import math
import os
import re
import secrets
import time
from datetime import datetime
from urllib.parse import parse_qsl, urlparse

from aiohttp import web
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update, WebAppInfo
from telegram.ext import Application, CommandHandler, ContextTypes

import community
import secretbox
import trend
from po_live import AssetError, POError, POLive, parse_ssid

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.FileHandler("bot.log"), logging.StreamHandler()],
)
logger = logging.getLogger(__name__)
for _name in ("httpx", "httpcore"):
    logging.getLogger(_name).setLevel(logging.WARNING)

TG_TOKEN = os.getenv("TG_TOKEN", "")
WEBAPP_URL = os.getenv("WEBAPP_URL", "https://xxx.up.railway.app")
DB_PATH = os.getenv("DB_PATH", "imi.db")
ADMIN_IDS = [int(x.strip()) for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip().isdigit()]
PORT = int(os.getenv("PORT", "8080"))
GAIN_NOTIFY = os.getenv("GAIN_NOTIFY", "1") != "0"
GAIN_DELAY_HOURS = float(os.getenv("GAIN_DELAY_HOURS", "24"))
DAILY_RECAP_HOUR = int(os.getenv("DAILY_RECAP_HOUR", "21"))
MENTOR_CONTACT = os.environ.get("MENTOR_CONTACT", "nikofblade").lstrip("@")
WEB_UID_BASE = 900_000_000_000
REF_LINK = "https://u3.shortink.io/register?utm_campaign=873648&utm_source=affiliate&utm_medium=sr&a=SvDENKgyK8gU3U&al=1811306&ac=myzimindoza&cid=991602&code=MYZIMIND"

EXCLUDED_CODES = {"audcadotc", "audcad", "appleotc", "aaplotc", "aapl"}
EXCLUDED_NAMES = {"AUD/CAD OTC", "Apple OTC"}

# Liste complète des paires (AUD/CAD OTC et Apple OTC définitivement retirées)
PAIR_CANDIDATES = {
    "dev": [
        ("EUR/USD OTC", ["EURUSD_otc"], 92, True),
        ("GBP/USD OTC", ["GBPUSD_otc"], 84, True),
        ("USD/JPY OTC", ["USDJPY_otc"], 85, True),
        ("GBP/JPY OTC", ["GBPJPY_otc"], 92, False),
        ("AUD/CHF OTC", ["AUDCHF_otc"], 86, False),
        ("GBP/AUD OTC", ["GBPAUD_otc"], 84, False),
        ("CAD/JPY OTC", ["CADJPY_otc"], 81, False),
        ("EUR/TRY OTC", ["EURTRY_otc"], 92, False),
        ("USD/RUB OTC", ["USDRUB_otc"], 84, False),
        ("USD/BRL OTC", ["USDBRL_otc"], 92, False),
        ("AED/CNY OTC", ["AEDCNY_otc"], 92, False),
        ("EUR/GBP OTC", ["EURGBP_otc"], 82, False),
        ("EUR/JPY OTC", ["EURJPY_otc"], 84, False),
        ("EUR/CHF OTC", ["EURCHF_otc"], 80, False),
        ("EUR/AUD OTC", ["EURAUD_otc"], 81, False),
        ("AUD/USD OTC", ["AUDUSD_otc"], 83, False),
        ("USD/CAD OTC", ["USDCAD_otc"], 82, False),
        ("USD/CHF OTC", ["USDCHF_otc"], 79, False),
        ("NZD/USD OTC", ["NZDUSD_otc"], 78, False),
        ("CHF/JPY OTC", ["CHFJPY_otc"], 79, False),
        ("AUD/JPY OTC", ["AUDJPY_otc"], 81, False),
        ("NZD/JPY OTC", ["NZDJPY_otc"], 77, False),
        ("CAD/CHF OTC", ["CADCHF_otc"], 76, False),
        ("USD/INR OTC", ["USDINR_otc"], 80, False),
        ("USD/MXN OTC", ["USDMXN_otc"], 78, False),
        ("EUR/NZD OTC", ["EURNZD_otc"], 76, False),
        ("JOD/CNY OTC", ["JODCNY_otc"], 75, False),
        ("NGN/USD OTC", ["NGNUSD_otc"], 74, False),
        ("OMR/CNY OTC", ["OMRCNY_otc"], 75, False),
        ("SAR/CNY OTC", ["SARCNY_otc"], 76, False),
        ("USD/COP OTC", ["USDCOP_otc"], 74, False),
        ("MAD/USD OTC", ["MADUSD_otc"], 73, False),
    ],
    "cry": [
        ("Bitcoin OTC", ["BTCUSD_otc"], 80, True),
        ("BNB OTC", ["BNBUSD_otc", "BNB_otc"], 92, False),
        ("Polkadot OTC", ["DOTUSD_otc", "Polkadot_otc"], 92, False),
        ("Litecoin OTC", ["LTCUSD_otc", "Litecoin_otc"], 92, False),
        ("Solana OTC", ["SOLUSD_otc", "Solana_otc"], 92, False),
        ("Chainlink OTC", ["LINKUSD_otc", "Chainlink_otc"], 92, False),
        ("Brent Oil OTC", ["UKBrent_otc", "Brent_otc"], 80, False),
        ("Gold OTC", ["XAUUSD_otc", "Gold_otc"], 80, False),
        ("WTI Crude Oil OTC", ["USCrude_otc", "WTI_otc"], 80, False),
        ("Ethereum OTC", ["ETHUSD_otc"], 78, False),
        ("Ripple OTC", ["XRPUSD_otc", "Ripple_otc"], 79, False),
        ("Cardano OTC", ["ADAUSD_otc", "Cardano_otc"], 78, False),
        ("Dogecoin OTC", ["DOGEUSD_otc", "Dogecoin_otc"], 77, False),
        ("Avalanche OTC", ["AVAXUSD_otc", "Avalanche_otc"], 76, False),
        ("TRON OTC", ["TRXUSD_otc", "TRON_otc"], 75, False),
        ("Toncoin OTC", ["TONUSD_otc", "Toncoin_otc"], 78, False),
        ("Silver OTC", ["XAGUSD_otc", "Silver_otc"], 77, False),
        ("Natural Gas OTC", ["NGAS_otc", "Natural_Gas_otc"], 74, False),
    ],
    "act": [
        ("Facebook OTC", ["FB_otc", "META_otc", "Facebook_otc"], 92, False),
        ("Microsoft OTC", ["MSFT_otc", "Microsoft_otc"], 92, False),
        ("Tesla OTC", ["TSLA_otc", "Tesla_otc"], 92, False),
        ("AMD OTC", ["AMD_otc"], 92, False),
        ("Coinbase OTC", ["COIN_otc", "Coinbase_otc"], 92, False),
        ("VISA OTC", ["V_otc", "VISA_otc"], 92, False),
        ("Johnson & Johnson OTC", ["JNJ_otc", "Johnson_Johnson_otc"], 89, False),
        ("Cisco OTC", ["CSCO_otc", "Cisco_otc"], 88, False),
        ("Alibaba OTC", ["BABA_otc", "Alibaba_otc"], 88, False),
        ("Intel OTC", ["INTC_otc", "Intel_otc"], 86, False),
        ("Amazon OTC", ["AMZN_otc", "Amazon_otc"], 79, False),
        ("Google OTC", ["GOOGL_otc", "Google_otc"], 79, False),
        ("Netflix OTC", ["NFLX_otc", "Netflix_otc"], 78, False),
        ("Boeing OTC", ["BA_otc", "Boeing_otc"], 76, False),
        ("McDonald's OTC", ["MCD_otc", "McDonalds_otc"], 75, False),
        ("Pfizer OTC", ["PFE_otc", "Pfizer_otc"], 74, False),
        ("American Express OTC", ["AXP_otc", "American_Express_otc"], 77, False),
        ("Citigroup OTC", ["C_otc", "Citigroup_otc"], 75, False),
    ],
}

PAIR_LIVE_PAY = {}
MAX_STAKE = 20000.0
MIN_STAKE = 1.0
BASE_LOCK_STAKE = 10.0
BASE_LOCK_BALANCE = 1000.0
SIG_KINDS = ("trend", "zz", "sr", "rb", "imp", "wm", "pb", "sq", "pa")
VALID_DURS = (5, 30, 60, 120, 180)
CANDLE_TFS = (5, 10, 15, 20, 30, 60, 120, 180)
VALID_MGS = ("x2", "classic", "exact", "flat")


def is_admin(uid: int) -> bool:
    return uid in ADMIN_IDS


def _norm_code(x) -> str:
    return re.sub(r"[^a-z0-9]", "", str(x).lower())


def _sdk_codes():
    try:
        from pocket_option.models import Asset
        table = {}
        for a in Asset:
            val = str(getattr(a, "value", a))
            table[_norm_code(val)] = val
            table.setdefault(_norm_code(getattr(a, "name", val)), val)
        return table
    except Exception as exc:
        logger.warning("Liste des paires du SDK indisponible : %s", exc)
        return None


def build_pairs() -> list:
    codes = _sdk_codes()
    pairs = []
    for group, cands in PAIR_CANDIDATES.items():
        for name, aliases, pay, verified in cands:
            if name in EXCLUDED_NAMES or any(_norm_code(a) in EXCLUDED_CODES for a in aliases):
                continue
            code = aliases[0] if codes is None else next((codes[_norm_code(a)] for a in aliases if _norm_code(a) in codes), aliases[0])
            if _norm_code(code) in EXCLUDED_CODES:
                continue
            pairs.append({"n": name, "sdk": code, "g": group, "pay": float(pay), "verified": bool(verified)})
    return pairs


DEFAULT_PAIRS = build_pairs()
trend.TRACKER.register([p["sdk"] for p in DEFAULT_PAIRS])


def current_pay(p: dict) -> float:
    live = trend.TRACKER.get_payout(p["sdk"])
    if live:
        return round(float(live), 1)
    measured = PAIR_LIVE_PAY.get(p["sdk"])
    if measured:
        return round(float(measured), 1)
    return round(float(p["pay"]), 1)


PAY_MIN, PAY_MAX = 85, 92
SIG_TFS = (15, 20, 30, 60, 120, 180)
_PAIRS_CACHE = [0.0, []]


def eligible_pairs() -> list:
    return [
        (p["sdk"], p["n"]) for p in DEFAULT_PAIRS
        if PAY_MIN <= (current_pay(p) or 0) <= PAY_MAX
        and p["n"] not in EXCLUDED_NAMES
        and _norm_code(p["sdk"]) not in EXCLUDED_CODES
    ]


def tf_signals(tf: int) -> dict:
    """Tendance calculée sur des bougies de `tf` secondes (paires 85-92 % uniquement)."""
    now, live, ready, pairs = time.time(), [], 0, eligible_pairs()
    for sdk, name in pairs:
        dq = trend.TRACKER.ticks.get(trend._norm(sdk))
        if not dq or now - dq[-1][0] > trend.STALE_AFTER:
            continue
        closes = trend.TRACKER._closes(dq, tf, 30, now)
        if len(closes) < 8:
            continue
        ready += 1
        score, _ = trend.TRACKER._tf_score(closes)
        if abs(score) >= 0.6:
            live.append({
                "i": _pair_index(sdk),
                "name": name,
                "d": "up" if score > 0 else "down",
                "s": int(round(abs(score) * 100)),
                "since": now,
            })
    live.sort(key=lambda x: -x["s"])
    return {"tf": tf, "live": live[:8], "ready": ready, "eligible": len(pairs)}


def pairs_payload() -> list:
    if time.time() - _PAIRS_CACHE[0] > 5:
        _PAIRS_CACHE[:] = [time.time(), _pairs_payload()]
    return _PAIRS_CACHE[1]


def _pairs_payload() -> list:
    """Retourne TOUTES les paires autorisées, classées en `high` (>= 80 %) et `low` (< 80 %)."""
    out = []
    for p in DEFAULT_PAIRS:
        if p["n"] in EXCLUDED_NAMES or _norm_code(p["sdk"]) in EXCLUDED_CODES:
            continue
        pay = current_pay(p)

        def safe_an(fn):
            try:
                return fn(p["sdk"])
            except Exception:
                return {"d": "none", "s": 0}

        tr = safe_an(trend.TRACKER.analyze)
        zz = safe_an(trend.ZIGZAG.analyze)
        sr = safe_an(trend.SR.analyze)
        wm = safe_an(trend.WM.analyze)
        pb = safe_an(trend.PB.analyze)
        sq = safe_an(trend.SQ.analyze)
        pa = safe_an(trend.PA.analyze)
        out.append({
            "n": p["n"],
            "sdk": p["sdk"],
            "g": p["g"],
            "pay": pay,
            "tier": "high" if pay >= 80 else "low",
            "verified": p["verified"],
            "trend": {"d": tr["d"], "s": tr["s"], "tf": tr.get("tf"), "rsi": tr.get("rsi"), "ext": bool(tr.get("ext"))},
            "zz": {"d": zz["d"], "s": zz["s"], "legs": zz.get("legs"), "pos": zz.get("pos")},
            "sr": {"d": sr["d"], "s": sr["s"], "info": sr.get("info", ""), "floor": sr.get("floor"), "ceil": sr.get("ceil")},
            "wm": {"d": wm["d"], "s": wm["s"], "info": wm.get("info", "")},
            "pb": {"d": pb["d"], "s": pb["s"], "info": pb.get("info", "")},
            "sq": {"d": sq["d"], "s": sq["s"], "info": sq.get("info", "")},
            "pa": {"d": pa["d"], "s": pa["s"], "info": pa.get("info", "")},
        })
    return out


def martingale_stake(base: float, series_loss: float, payout: float, balance=None, need=None, mode="x2", last=None) -> float:
    """Calcul martingale sécurisé : applique MIN_STAKE, MAX_STAKE et solde sur TOUS les modes."""
    p = max(float(payout), 0.5)
    base = max(MIN_STAKE, float(base))
    if series_loss <= 0 or mode == "flat":
        stake = base
    elif mode == "x2":
        stake = round(max(float(last or base), base) * 2.0, 2)
    elif mode == "classic":
        stake = math.ceil((base + series_loss / p) * 100) / 100
    elif need is not None and need > 0:
        stake = math.ceil((need / p) * 100) / 100
    elif base >= 5:
        stake = math.ceil((base + series_loss / p) * 100) / 100
    else:
        stake = round((series_loss + base * (p + 0.007)) / p, 2)

    stake = min(max(MIN_STAKE, round(stake, 2)), MAX_STAKE)
    if balance is not None and balance >= 0 and stake > balance:
        stake = math.floor(balance * 100) / 100
    return stake


def init_db():
    db_dir = os.path.dirname(DB_PATH)
    if db_dir:
        os.makedirs(db_dir, exist_ok=True)
    conn = community.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""CREATE TABLE IF NOT EXISTS users (
        uid INTEGER PRIMARY KEY,
        name TEXT,
        username TEXT,
        group_name TEXT DEFAULT 'Standard',
        blocked INTEGER DEFAULT 0,
        affiliate_verified INTEGER DEFAULT 0,
        po_aff_id TEXT DEFAULT '',
        show_photo INTEGER DEFAULT 0,
        photo_url TEXT DEFAULT '',
        po_ssid TEXT DEFAULT '',
        po_uid TEXT DEFAULT '',
        ssid_updated_at REAL DEFAULT 0,
        ssid_warned INTEGER DEFAULT 0,
        bal_demo REAL,
        bal_real REAL,
        hist_demo TEXT DEFAULT '[]',
        hist_real TEXT DEFAULT '[]'
    )""")
    c.execute("""CREATE TABLE IF NOT EXISTS trades (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        uid INTEGER,
        mode TEXT,
        pair TEXT,
        dir TEXT,
        stake REAL,
        pnl REAL,
        st TEXT,
        ts REAL
    )""")
    c.execute("""CREATE TABLE IF NOT EXISTS auth_sessions (
        token_hash TEXT PRIMARY KEY,
        uid INTEGER NOT NULL,
        expires_at REAL NOT NULL,
        created_at REAL NOT NULL
    )""")
    conn.commit()
    conn.close()
    community.init(DB_PATH)
    secretbox.init(DB_PATH)
    n = secretbox.migrate(DB_PATH)
    if n:
        logger.info("%d session(s) Pocket Option chiffrée(s) au repos", n)


USER_SESSIONS = {}
USER_LOCKS = {}
PENDING_NOTIFY = []
TG_APP = None


def get_user_lock(uid: int) -> asyncio.Lock:
    lock = USER_LOCKS.get(uid)
    if lock is None:
        lock = asyncio.Lock()
        USER_LOCKS[uid] = lock
    return lock


async def notify_user(uid: int, text: str):
    if TG_APP is None:
        return
    try:
        await TG_APP.bot.send_message(chat_id=uid, text=text)
    except Exception as exc:
        logger.info("Message Telegram non envoyé à %s : %s", uid, exc)


async def pending_notify_loop():
    while True:
        try:
            while PENDING_NOTIFY:
                uid, name, username = PENDING_NOTIFY.pop(0)
                txt = "Nouvelle inscription à valider : %s%s\n\nOuvre l'app → Admin." % (
                    name or uid,
                    (" (@%s)" % username) if username else "",
                )
                for a in ADMIN_IDS:
                    await notify_user(a, txt)
        except Exception:
            logger.exception("Notification d'inscription")
        await asyncio.sleep(5)


def conn_from_ssid(ssid: str) -> dict:
    try:
        is_demo = int(json.loads(ssid).get("isDemo", 1))
        return {"demo": is_demo == 1, "real": is_demo == 0}
    except Exception:
        return {"demo": False, "real": False}


def get_sig_off(uid: int) -> list:
    try:
        conn = community.connect(DB_PATH)
        row = conn.execute("SELECT sig_off FROM users WHERE uid=?", (uid,)).fetchone()
        conn.close()
        return [k for k in (row[0] or "").split(",") if k in SIG_KINDS] if row else []
    except Exception:
        return []


def set_sig_off(uid: int, kinds) -> list:
    clean = [k for k in SIG_KINDS if k in set(kinds or [])]
    conn = community.connect(DB_PATH)
    conn.execute("UPDATE users SET sig_off=? WHERE uid=?", (",".join(clean), uid))
    conn.commit()
    conn.close()
    return clean


def engine_enabled_anywhere(kind: str) -> bool:
    """Retourne True uniquement si au moins un utilisateur actif laisse ce moteur allumé."""
    try:
        conn = community.connect(DB_PATH)
        rows = conn.execute("SELECT COALESCE(sig_off,'') FROM users WHERE COALESCE(approved,1)=1 AND COALESCE(blocked,0)=0").fetchall()
        conn.close()
        if not rows:
            return True
        for (raw_off,) in rows:
            off_set = {x for x in str(raw_off or "").split(",") if x in SIG_KINDS}
            if kind not in off_set:
                return True
        return False
    except Exception:
        return True


def get_session(uid: int, name: str = "Trader", username: str = ""):
    if uid not in USER_SESSIONS:
        conn = community.connect(DB_PATH)
        c = conn.cursor()
        c.execute(
            "INSERT OR IGNORE INTO users (uid, name, username, approved) VALUES (?, ?, ?, ?)",
            (uid, name, username, 1 if is_admin(uid) else 0),
        )
        if c.rowcount == 1 and not is_admin(uid):
            PENDING_NOTIFY.append((uid, name, username))
        conn.commit()
        c.execute(
            "SELECT name, username, group_name, blocked, affiliate_verified, po_aff_id, show_photo, photo_url, "
            "po_ssid, po_uid, ssid_updated_at, ssid_warned, bal_demo, bal_real, hist_demo, hist_real, "
            "notice_ack, approved, COALESCE(mg, 'x2'), COALESCE(dur, 5) FROM users WHERE uid=?",
            (uid,),
        )
        row = c.fetchone()
        conn.close()

        decrypted_ssid = secretbox.decrypt(row[8] or "")
        mg_val = row[18] if row[18] in VALID_MGS else "x2"
        raw_dur = int(row[19] or 5)
        dur_val = raw_dur if raw_dur in VALID_DURS else 5

        USER_SESSIONS[uid] = {
            "uid": uid,
            "name": row[0] or name,
            "username": row[1] or username,
            "group": row[2] or "Standard",
            "blocked": bool(row[3]),
            "affiliate_verified": bool(row[4]),
            "po_aff_id": row[5] or "",
            "show_photo": bool(row[6]),
            "photo": row[7] or "",
            "po_ssid": decrypted_ssid,
            "po_uid": row[9] or "",
            "ssid_updated_at": row[10] or 0.0,
            "ssid_warned": bool(row[11]),
            "bal": {"demo": row[12], "real": row[13]},
            "hist": {"demo": json.loads(row[14] or "[]"), "real": json.loads(row[15] or "[]")},
            "conn": conn_from_ssid(decrypted_ssid),
            "notice_ack": bool(row[16]),
            "alerts": community.get_alerts(DB_PATH, uid),
            "sig_off": get_sig_off(uid),
            "approved": bool(row[17]) or is_admin(uid),
            "po": None,
            "mode": "demo",
            "world": "imi",
            "p": 0,
            "dir": "call",
            "base": 1.0,
            "dur": dur_val,
            "mg": mg_val,
            "goal": 5.0,
            "k": 3,
            "running": False,
            "paused": False,
            "pause_req": False,
            "stopped": False,
            "placed": 0,
            "loss_streak": 0,
            "next": 1.0,
            "net": 0.0,
            "trades": [],
            "err": "",
            "end_reason": "",
            "task": None,
        }
    return USER_SESSIONS[uid]


def verify_init_data(init_data: str) -> dict:
    if not init_data or not TG_TOKEN:
        return {}
    parsed = dict(parse_qsl(init_data, keep_blank_values=True))
    hash_val = parsed.pop("hash", None)
    if not hash_val:
        return {}
    data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(parsed.items()))
    secret_key = hmac.new(b"WebAppData", TG_TOKEN.encode(), hashlib.sha256).digest()
    calc_hash = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()
    if hmac.compare_digest(calc_hash, hash_val):
        try:
            if time.time() - int(parsed.get("auth_date", "0")) > 48 * 3600:
                return {}
        except ValueError:
            return {}
        return json.loads(parsed.get("user", "{}"))
    return {}


def is_validated(s: dict) -> bool:
    return bool(s["approved"]) or is_admin(s["uid"])


def build_state_payload(s: dict) -> dict:
    uid = s["uid"]
    modes = ("demo", "real")
    pair_obj = DEFAULT_PAIRS[s["p"]] if 0 <= s["p"] < len(DEFAULT_PAIRS) else DEFAULT_PAIRS[0]
    keys = (
        "mode", "world", "conn", "bal", "hist", "p", "dir", "base", "dur", "goal",
        "running", "paused", "pause_req", "stopped", "placed", "loss_streak",
        "next", "mg", "net", "trades", "err", "notice_ack", "alerts", "sig_off",
    )
    out = {k: s.get(k) for k in keys}
    out.update({
        "uid": uid,
        "name": s["name"],
        "is_admin": is_admin(uid),
        "po_aff_id": s["po_aff_id"],
        "po_ref_link": REF_LINK,
        "connected": bool(s["po_ssid"]),
        "pairs": pairs_payload(),
        "pstats": {m: community.pair_stats(DB_PATH, uid, m) for m in modes},
        "recent_trades": {m: community.recent_trades(DB_PATH, uid, m, 20) for m in modes},
        "active_pair": pair_obj["n"],
        "active_dir": s["dir"],
        "end_reason": s.get("end_reason", ""),
        "month": {m: community.month_summary(DB_PATH, uid, m, 0) for m in modes},
        "today": {m: community.day_summary(DB_PATH, uid, m, 0) for m in modes},
    })
    return out


def _pair_index(sdk: str) -> int:
    for i, p in enumerate(DEFAULT_PAIRS):
        if p["sdk"] == sdk:
            return i
    return -1


def _sig_view(g: dict) -> dict:
    return {
        "i": _pair_index(g["sdk"]),
        "name": g["name"],
        "since": g.get("since") or g.get("ts"),
        "d": g["d"],
        "s": g["s"],
        "tf": g.get("tf"),
        "legs": g.get("legs"),
        "ext": bool(g.get("ext")),
        "age": int(time.time() - g.get("since", time.time())),
        "info": g.get("info", ""),
        "ttl": max(0, int(g["exp"] - time.time())) if g.get("exp") else None,
    }


# --- Notifications & boucles de fond ---
def first_name(name: str) -> str:
    return (name or "").strip().split(" ")[0] or "Trader"


def _acct_label(mode: str) -> str:
    return "compte réel" if mode == "real" else "compte démo"


def _money(v: float) -> str:
    return "%s$%.2f" % ("+" if v >= 0 else "-", abs(v))


def _gq_conn():
    conn = community.connect(DB_PATH)
    conn.execute("CREATE TABLE IF NOT EXISTS gain_queue (id INTEGER PRIMARY KEY AUTOINCREMENT, uid INTEGER, due REAL, text TEXT)")
    return conn


async def notify_session_gain(s: dict):
    if not GAIN_NOTIFY or TG_APP is None or s.get("net", 0.0) <= 0:
        return
    mode = s["mode"]
    day = community.day_summary(DB_PATH, s["uid"], mode)
    text = (
        "Félicitations %s !\n\nIl y a 24 h, tu as encaissé %s sur une séance (%s).\n"
        "Total de cette journée : %s · %d victoire(s), %d perte(s).\n\nContinue avec discipline."
    ) % (first_name(s["name"]), _money(s["net"]), _acct_label(mode), _money(day["net"]), day["wins"], day["losses"])
    try:
        conn = _gq_conn()
        conn.execute("INSERT INTO gain_queue (uid, due, text) VALUES (?,?,?)", (s["uid"], time.time() + GAIN_DELAY_HOURS * 3600, text))
        conn.commit()
        conn.close()
    except Exception:
        logger.exception("Mise en file de la notification de gain")


async def gain_queue_loop(tg_app):
    while True:
        try:
            await asyncio.sleep(60)
            if not tg_app or not GAIN_NOTIFY:
                continue
            conn = _gq_conn()
            rows = conn.execute("SELECT id, uid, text FROM gain_queue WHERE due<=? ORDER BY due LIMIT 50", (time.time(),)).fetchall()
            for qid, uid, text in rows:
                conn.execute("DELETE FROM gain_queue WHERE id=?", (qid,))
                conn.commit()
                try:
                    kb = InlineKeyboardMarkup([[InlineKeyboardButton("Ouvrir iMi BMAX", web_app=WebAppInfo(url=WEBAPP_URL))]])
                    await tg_app.bot.send_message(chat_id=uid, text=text, reply_markup=kb)
                except Exception as exc:
                    logger.info("Félicitations non envoyées à %s : %s", uid, exc)
                await asyncio.sleep(0.1)
            conn.close()
        except Exception:
            logger.exception("Erreur gain_queue_loop")


async def monthly_summary_loop(tg_app):
    while True:
        try:
            await asyncio.sleep(3600)
            if not tg_app:
                continue
            t0, t1, label = community.month_bounds(-1)
            this_key = community.month_bounds(0)[2]
            conn = community.connect(DB_PATH)
            row = conn.execute("SELECT value FROM settings WHERE key='monthly_sent'").fetchone()
            if row is None:
                conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('monthly_sent', ?)", (this_key,))
                conn.commit()
                conn.close()
                continue
            if row[0] == this_key:
                conn.close()
                continue
            uids = [r[0] for r in conn.execute("SELECT DISTINCT uid FROM trades WHERE ts>=? AND ts<?", (t0, t1)).fetchall()]
            conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('monthly_sent', ?)", (this_key,))
            conn.commit()
            conn.close()
            for uid in uids:
                lines = []
                for mode, nm in (("real", "Compte réel"), ("demo", "Compte démo")):
                    m = community.month_summary(DB_PATH, uid, mode, -1)
                    if m["trades"]:
                        lines.append("%s : %d trades, %d V / %d D, résultat %s\n%s" % (nm, m["trades"], m["wins"], m["losses"], _money(m["net"]), m["verdict"]))
                if lines:
                    try:
                        kb = InlineKeyboardMarkup([[InlineKeyboardButton("Ouvrir iMi BMAX", web_app=WebAppInfo(url=WEBAPP_URL))]])
                        await tg_app.bot.send_message(chat_id=uid, text="Bilan iMi BMAX de %s\n\n%s" % (label, "\n\n".join(lines)), reply_markup=kb)
                    except Exception as exc:
                        logger.warning("Bilan mensuel non envoyé à %s : %s", uid, exc)
                await asyncio.sleep(0.1)
        except Exception:
            logger.exception("Erreur monthly_summary_loop")


async def daily_recap_loop(tg_app):
    while True:
        try:
            await asyncio.sleep(120)
            if not tg_app or not GAIN_NOTIFY:
                continue
            now = datetime.now(community.TZ)
            if now.hour < DAILY_RECAP_HOUR:
                continue
            today = now.strftime("%Y-%m-%d")
            conn = community.connect(DB_PATH)
            row = conn.execute("SELECT value FROM settings WHERE key='recap_sent'").fetchone()
            if row and row[0] == today:
                conn.close()
                continue
            conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('recap_sent', ?)", (today,))
            conn.commit()
            conn.close()
            for uid, name in community.day_recap_users(DB_PATH, -1):
                lines = []
                for mode in ("real", "demo"):
                    d = community.day_summary(DB_PATH, uid, mode, -1)
                    if d["trades"] and d["net"] > 0:
                        lines.append("%s : %s · %d V / %d D" % (_acct_label(mode).capitalize(), _money(d["net"]), d["wins"], d["losses"]))
                if lines:
                    try:
                        kb = InlineKeyboardMarkup([[InlineKeyboardButton("Ouvrir iMi BMAX", web_app=WebAppInfo(url=WEBAPP_URL))]])
                        await tg_app.bot.send_message(chat_id=uid, text="Bravo %s !\n\nGains encaissés hier :\n%s" % (first_name(name), "\n".join(lines)), reply_markup=kb)
                    except Exception as exc:
                        logger.info("Bilan quotidien non envoyé à %s : %s", uid, exc)
                await asyncio.sleep(0.1)
        except Exception:
            logger.exception("Erreur daily_recap_loop")


ALERT_LAST = {}
ALERT_GAP = 90


async def send_signal_alerts(sig: dict, kind: str = "trend"):
    if TG_APP is None:
        return
    if sig.get("name") in EXCLUDED_NAMES:
        return
    elig_names = {n for _, n in eligible_pairs()}
    if sig.get("name") not in elig_names:
        return
    uids = [u for u in community.alert_users(DB_PATH) if kind not in get_sig_off(u)]
    if not uids:
        return
    sens = "BUY / CALL" if sig["d"] == "up" else "SELL / PUT"
    labels = {
        "trend": "Tendance",
        "zz": "Zigzag",
        "sr": "Plancher / Plafond",
        "rb": "Rebond BB",
        "imp": "Impulsion",
        "wm": "Double W/M",
        "pb": "Pullback EMA",
        "sq": "Squeeze Cassure",
        "pa": "Pin Bar / Avalement",
    }
    text = "Signal %s · %s\nDirection : %s (%d %%)\n%sIndicatif uniquement." % (
        labels.get(kind, kind),
        sig["name"],
        sens,
        sig["s"],
        (sig.get("info", "") + "\n") if sig.get("info") else "",
    )
    kb = InlineKeyboardMarkup([[InlineKeyboardButton("Ouvrir iMi BMAX", web_app=WebAppInfo(url=WEBAPP_URL))]])
    now = time.time()
    for uid in uids:
        if now - ALERT_LAST.get(uid, 0) < ALERT_GAP:
            continue
        ALERT_LAST[uid] = now
        try:
            await TG_APP.bot.send_message(chat_id=uid, text=text, reply_markup=kb)
        except Exception as exc:
            logger.info("Alerte non envoyée à %s : %s", uid, exc)
        await asyncio.sleep(0.05)


def evaluate_signals():
    groups = (
        (("trend", "zz", "sr", "wm", "pb", "sq"), 60, 8.0),
        (("rb", "imp", "pa"), 5, 3.0),
    )
    for kinds, horizon, tol in groups:
        for sid, ts, sdk, direction, price in community.signals_to_check(DB_PATH, horizon, 900, kinds):
            after = trend.TRACKER.price_at(sdk, ts + horizon, tol)
            if after is None or not price:
                continue
            hit = -1 if after == price else (1 if ((after > price) == (direction == "up")) else 0)
            community.set_signal_result(DB_PATH, sid, after, hit)


async def price_feed_watchdog():
    fails = 0
    await asyncio.sleep(60)
    while True:
        try:
            t = trend.TRACKER
            last = max((dq[-1][0] for dq in list(t.ticks.values()) if dq), default=0)
            if time.time() - last < 45:
                fails = 0
            else:
                fails += 1
                s = next((x for x in list(USER_SESSIONS.values()) if x.get("po") and x["po"].connected), None)
                if s is None:
                    for uid in ADMIN_IDS:
                        owner = get_session(uid)
                        if owner.get("po_ssid") and not owner.get("running"):
                            await po_restore(owner)
                            break
                else:
                    t.owner = None
                    if fails > 1 and not s.get("running"):
                        await s["po"].connect()
                    else:
                        await s["po"]._start_trend()
        except Exception as exc:
            logger.warning("Relance flux de prix impossible : %s", exc)
        await asyncio.sleep(30)


async def signal_loop():
    await asyncio.sleep(25)
    while True:
        try:
            pairs = eligible_pairs()
            for kind, engine in (("trend", trend.SIGNALS), ("zz", trend.SIGNALS_ZZ)):
                if not engine_enabled_anywhere(kind):
                    continue
                for sig in engine.step(pairs):
                    if sig.get("name") in EXCLUDED_NAMES:
                        continue
                    community.add_signal(DB_PATH, sig["ts"], sig["sdk"], sig["name"], sig["d"], sig["s"], sig.get("price"), kind)
                    await send_signal_alerts(sig, kind)
            evaluate_signals()
        except Exception:
            logger.exception("Erreur signal_loop")
        await asyncio.sleep(5)


async def event_signal_loop():
    await asyncio.sleep(30)
    engines = (
        ("sr", trend.SIGNALS_SR),
        ("rb", trend.SIGNALS_RB),
        ("imp", trend.SIGNALS_IMP),
        ("wm", trend.SIGNALS_WM),
        ("pb", trend.SIGNALS_PB),
        ("sq", trend.SIGNALS_SQ),
        ("pa", trend.SIGNALS_PA),
    )
    while True:
        try:
            pairs = eligible_pairs()
            for kind, engine in engines:
                if not engine_enabled_anywhere(kind):
                    continue
                for sig in engine.step(pairs):
                    if sig.get("name") in EXCLUDED_NAMES:
                        continue
                    community.add_signal(DB_PATH, sig["ts"], sig["sdk"], sig["name"], sig["d"], sig["s"], sig.get("price"), kind)
                    await send_signal_alerts(sig, kind)
        except Exception:
            logger.exception("Erreur event_signal_loop")
        await asyncio.sleep(2)


async def ssid_watchdog_loop(tg_app):
    while True:
        try:
            now = time.time()
            conn = community.connect(DB_PATH)
            rows = conn.execute("SELECT uid, name, ssid_updated_at FROM users WHERE po_ssid != '' AND ssid_warned = 0").fetchall()
            for uid, name, updated_at in rows:
                if updated_at > 0 and (now - updated_at) >= 20 * 3600:
                    if tg_app:
                        try:
                            kb = InlineKeyboardMarkup([[InlineKeyboardButton("Actualiser ma session iMi BMAX", web_app=WebAppInfo(url=WEBAPP_URL))]])
                            await tg_app.bot.send_message(
                                chat_id=uid,
                                text=f"Alerte iMi BMAX : Bonjour {name}, ta session Pocket Option approche de son renouvellement automatique.",
                                reply_markup=kb,
                            )
                        except Exception as exc:
                            logger.warning("Alerte SSID non envoyée à %s : %s", uid, exc)
                    conn.execute("UPDATE users SET ssid_warned = 1 WHERE uid = ?", (uid,))
                    if uid in USER_SESSIONS:
                        USER_SESSIONS[uid]["ssid_warned"] = True
            conn.commit()
            conn.close()
        except Exception:
            logger.exception("Erreur ssid_watchdog_loop")
        await asyncio.sleep(300)


async def trading_loop(s: dict):
    uid = s["uid"]
    series_loss = 0.0
    errors = 0
    s["end_reason"] = ""
    s["loss_streak"] = 0
    s["next"] = s["base"]
    s["net"] = 0.0
    s["placed"] = 0
    s["trades"] = []
    s["err"] = ""

    try:
        while not s["stopped"]:
            if s["paused"]:
                await asyncio.sleep(0.5)
                continue
            if s["pause_req"]:
                s["paused"] = True
                s["pause_req"] = False
                continue

            idx = s["placed"] + 1
            stake = round(s["next"], 2)
            pair_obj = DEFAULT_PAIRS[s["p"]] if 0 <= s["p"] < len(DEFAULT_PAIRS) else DEFAULT_PAIRS[0]
            raw_dur = int(s.get("dur", 5) or 5)
            dur = raw_dur if raw_dur in VALID_DURS else 5
            direction = s["dir"]
            ts_open = time.time()

            trade_rec = {
                "i": idx,
                "pair": pair_obj["n"],
                "dir": direction,
                "mode": s["mode"],
                "dur": dur,
                "st": "open",
                "stake": stake,
                "pnl": 0.0,
                "end": ts_open + dur,
                "ts": ts_open,
            }
            s["trades"].append(trade_rec)
            s["placed"] = idx

            try:
                status, pnl, new_bal = await s["po"].trade(pair_obj["sdk"], direction, stake, dur)
            except AssetError:
                s["trades"].remove(trade_rec)
                s["placed"] = idx - 1
                s["err"] = "%s est momentanément indisponible sur Pocket Option. Choisis une autre paire." % pair_obj["n"]
                break
            except Exception as exc:
                s["trades"].remove(trade_rec)
                s["placed"] = idx - 1
                errors += 1
                logger.warning("Trade non passé (%d/6) : %s", errors, exc)
                if errors >= 6:
                    raise
                try:
                    if not s["po"].connected:
                        await s["po"].connect()
                except Exception:
                    logger.warning("Reconnexion Pocket Option impossible")
                await asyncio.sleep(1.5)
                continue

            errors = 0
            trade_rec["st"] = status
            trade_rec["pnl"] = pnl
            if status == "win":
                if stake > 0 and pnl > 0 and 0.4 <= pnl / stake <= 0.99:
                    PAIR_LIVE_PAY[pair_obj["sdk"]] = round(100 * pnl / stake, 1)
                series_loss = 0.0
                s["loss_streak"] = 0
            elif status == "loss":
                series_loss += (-pnl) if pnl < 0 else stake
                s["loss_streak"] = int(s.get("loss_streak", 0)) + 1

            s["net"] = round(s["net"] + pnl, 2)
            if new_bal is not None:
                s["bal"][s["mode"]] = round(new_bal, 2)
            elif s["bal"][s["mode"]] is not None:
                s["bal"][s["mode"]] = round(s["bal"][s["mode"]] + pnl, 2)
            if idx % 10 == 0:
                try:
                    real_bal = await s["po"].sync_balance()
                    if real_bal is not None:
                        s["bal"][s["mode"]] = round(real_bal, 2)
                except Exception:
                    pass
            if s["bal"][s["mode"]] is not None:
                s["hist"][s["mode"]].append(s["bal"][s["mode"]])

            pay_now = current_pay(pair_obj) / 100.0
            mg_mode = s.get("mg", "x2")
            s["next"] = martingale_stake(
                s["base"], series_loss, pay_now, s["bal"][s["mode"]],
                need=s["goal"] - s["net"], mode=mg_mode, last=stake,
            )

            conn = community.connect(DB_PATH)
            conn.execute(
                "INSERT INTO trades (uid, mode, pair, dir, stake, pnl, st, ts) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (uid, s["mode"], pair_obj["n"], direction, stake, pnl, trade_rec["st"], time.time()),
            )
            conn.execute(
                "UPDATE users SET bal_demo=?, bal_real=?, hist_demo=?, hist_real=? WHERE uid=?",
                (s["bal"]["demo"], s["bal"]["real"], json.dumps(s["hist"]["demo"][-50:]), json.dumps(s["hist"]["real"][-50:]), uid),
            )
            conn.commit()
            conn.close()

            # En mode Planning (hors Trade libre), HIRO BMX s'arrête automatiquement après 2 pertes consécutives
            if s.get("world") == "hiro" and mg_mode != "flat" and s["loss_streak"] >= 2:
                s["end_reason"] = "2 pertes consécutives : pause automatique de sécurité. Relance l'analyse pour préparer une nouvelle entrée."
                break

            # En Trade libre (flat), pas d'arrêt automatique sur gain ni sur perte
            if mg_mode != "flat" and s["net"] >= s["goal"] - 1e-9:
                s["end_reason"] = "Objectif TP de $%.2f atteint : séance terminée." % s["goal"]
                break

            if s["next"] < MIN_STAKE:
                s["err"] = "Solde insuffisant pour la prochaine mise : séance arrêtée."
                break

    except asyncio.CancelledError:
        s["err"] = ""
    except Exception:
        logger.exception("Erreur trading_loop")
        s["err"] = "Séance interrompue suite à une erreur de connexion Pocket Option."
    finally:
        s["running"] = False
        try:
            asyncio.create_task(notify_session_gain(s))
        except Exception:
            logger.exception("Notification de gain")


# --- Connexion par SSID Pocket Option & Telegram ---
AUTH_SESSION_TTL = 7 * 24 * 3600
AUTH_RATE_WINDOW = 300
AUTH_RATE_MAX = 8
AUTH_COOKIE_NAME = "imi_sid"
AUTH_FAILED = {}


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _extract_token(request: web.Request) -> str:
    hdr = request.headers.get("Authorization", "")
    if hdr.startswith("Bearer "):
        tok = hdr[7:].strip()
        if tok:
            return tok
    return (request.cookies.get(AUTH_COOKIE_NAME) or "").strip()


def _request_is_https(request: web.Request) -> bool:
    proto = request.headers.get("X-Forwarded-Proto", "").split(",")[0].strip().lower()
    return request.secure or proto == "https"


def _set_auth_cookie(resp: web.StreamResponse, request: web.Request, token: str):
    is_https = _request_is_https(request)
    resp.set_cookie(
        AUTH_COOKIE_NAME,
        token,
        max_age=AUTH_SESSION_TTL,
        httponly=True,
        secure=is_https,
        samesite="None" if is_https else "Lax",
        path="/",
    )


def _clear_auth_cookie(resp: web.StreamResponse, request: web.Request):
    is_https = _request_is_https(request)
    resp.del_cookie(
        AUTH_COOKIE_NAME,
        path="/",
        secure=is_https,
        samesite="None" if is_https else "Lax",
    )


def _create_auth_session(uid: int) -> str:
    now = time.time()
    tok = secrets.token_urlsafe(32)
    conn = community.connect(DB_PATH)
    conn.execute("DELETE FROM auth_sessions WHERE expires_at <= ?", (now,))
    conn.execute(
        "INSERT INTO auth_sessions (token_hash, uid, expires_at, created_at) VALUES (?, ?, ?, ?)",
        (_token_hash(tok), uid, now + AUTH_SESSION_TTL, now),
    )
    conn.commit()
    conn.close()
    return tok


def _lookup_auth_session(token: str):
    if not token:
        return None
    conn = community.connect(DB_PATH)
    row = conn.execute(
        "SELECT u.uid, u.name FROM auth_sessions s JOIN users u ON u.uid = s.uid "
        "WHERE s.token_hash = ? AND s.expires_at > ?",
        (_token_hash(token), time.time()),
    ).fetchone()
    conn.close()
    return {"uid": int(row[0]), "name": row[1]} if row else None


def _auth_rate_key(request: web.Request) -> str:
    return request.headers.get("X-Forwarded-For", "").split(",")[0].strip() or request.remote or "unknown"


def _prune_auth_failed(now: float):
    if len(AUTH_FAILED) > 512:
        expired = [k for k, v in AUTH_FAILED.items() if v[1] <= now]
        for k in expired:
            AUTH_FAILED.pop(k, None)


def _auth_rate_limited(key: str) -> bool:
    now = time.time()
    _prune_auth_failed(now)
    entry = AUTH_FAILED.get(key)
    if not entry:
        return False
    cnt, reset_at = entry
    if reset_at <= now:
        AUTH_FAILED.pop(key, None)
        return False
    return cnt >= AUTH_RATE_MAX


def _auth_record_fail(key: str):
    now = time.time()
    _prune_auth_failed(now)
    entry = AUTH_FAILED.get(key)
    if not entry or entry[1] <= now:
        AUTH_FAILED[key] = (1, now + AUTH_RATE_WINDOW)
    else:
        AUTH_FAILED[key] = (entry[0] + 1, entry[1])


def _auth_clear_fail(key: str):
    AUTH_FAILED.pop(key, None)


def _verify_same_origin(request: web.Request):
    """Vérifie l'origine sur les mutations authentifiées par cookie."""
    if request.method not in ("POST", "PUT", "PATCH", "DELETE"):
        return
    if request.headers.get("X-Init-Data") or request.headers.get("Authorization", "").startswith("Bearer "):
        return
    origin = request.headers.get("Origin", "")
    host = (request.headers.get("X-Forwarded-Host") or request.headers.get("Host") or "").split(",")[0].strip().lower()
    if origin and host:
        parsed = urlparse(origin)
        if parsed.netloc.lower() != host:
            raise web.HTTPForbidden(text=json.dumps({"error": "Origine non autorisée."}), content_type="application/json")


async def _read_json(request: web.Request) -> dict:
    try:
        data = await request.json()
    except Exception:
        raise web.HTTPBadRequest(text=json.dumps({"error": "Requête JSON invalide."}), content_type="application/json")
    if not isinstance(data, dict):
        raise web.HTTPBadRequest(text=json.dumps({"error": "Format JSON attendu."}), content_type="application/json")
    return data


async def attach_ssid(s: dict, auth: dict, live: POLive):
    """Enregistre une session Pocket Option déjà vérifiée sur le compte de l'utilisateur."""
    if s.get("po"):
        await s["po"].close()
    s["po"] = live
    acct = "demo" if live.is_demo else "real"
    now = time.time()
    s["po_ssid"] = json.dumps(auth)
    s["po_uid"] = s["po_aff_id"] = str(auth["uid"])
    s["ssid_updated_at"] = now
    s["ssid_warned"] = False
    s["conn"] = {"demo": bool(live.is_demo), "real": not live.is_demo}
    s["mode"] = acct
    if live.balance is not None:
        s["bal"][acct] = live.balance
    conn = community.connect(DB_PATH)
    conn.execute(
        "UPDATE users SET po_aff_id=?, po_ssid=?, po_uid=?, ssid_updated_at=?, ssid_warned=0, bal_demo=?, bal_real=? WHERE uid=?",
        (s["po_aff_id"], secretbox.encrypt(s["po_ssid"]), s["po_uid"], now, s["bal"]["demo"], s["bal"]["real"], s["uid"]),
    )
    conn.commit()
    conn.close()


async def handle_auth_ssid(request: web.Request):
    """Connexion hors Telegram : le SSID est l'identifiant, vérifié auprès de Pocket Option."""
    data = await _read_json(request)
    if not data.get("consent"):
        return web.json_response({"error": "Coche la case pour autoriser l'enregistrement de ta session."}, status=400)
    rk = _auth_rate_key(request)
    if _auth_rate_limited(rk):
        return web.json_response({"error": "Trop de tentatives. Réessaie dans quelques minutes."}, status=429)
    try:
        auth = parse_ssid(data.get("ssid", ""))
        live = POLive(auth)
        await live.connect()
    except POError as e:
        _auth_record_fail(rk)
        return web.json_response({"error": str(e)}, status=400)
    _auth_clear_fail(rk)
    uid = WEB_UID_BASE + auth["uid"]
    s = get_session(uid, "Trader %s" % str(auth["uid"])[-4:], "")
    if s["blocked"] or s["running"]:
        await live.close()
        msg = "Accès bloqué." if s["blocked"] else "Une séance est en cours sur ce compte."
        return web.json_response({"error": msg}, status=403)
    await attach_ssid(s, auth, live)
    conn = community.connect(DB_PATH)
    conn.execute("DELETE FROM auth_sessions WHERE uid=?", (uid,))
    conn.commit()
    conn.close()
    tok = _create_auth_session(uid)
    resp = web.json_response({"ok": True, "token": tok})
    _set_auth_cookie(resp, request, tok)
    return resp


async def handle_auth_logout(request: web.Request):
    _verify_same_origin(request)
    tok = _extract_token(request)
    if tok:
        conn = community.connect(DB_PATH)
        conn.execute("DELETE FROM auth_sessions WHERE token_hash=?", (_token_hash(tok),))
        conn.commit()
        conn.close()
    resp = web.json_response({"ok": True})
    _clear_auth_cookie(resp, request)
    return resp


async def get_user_from_request(request: web.Request) -> dict:
    _verify_same_origin(request)
    tg_user = verify_init_data(request.headers.get("X-Init-Data", ""))
    uid = tg_user.get("id")
    if uid:
        name = f"{tg_user.get('first_name', 'Trader')} {tg_user.get('last_name', '')}".strip()
        username = tg_user.get("username", "")
    else:
        acc = _lookup_auth_session(_extract_token(request))
        if not acc:
            raise web.HTTPUnauthorized(text=json.dumps({"error": "Connecte-toi avec ton SSID."}), content_type="application/json")
        uid, name, username = acc["uid"], acc["name"], ""
    s = get_session(uid, name, username)
    if s["blocked"] and not is_admin(uid):
        raise web.HTTPForbidden(text=json.dumps({"error": "Accès bloqué par le mentor.", "blocked": True, "contact": MENTOR_CONTACT}), content_type="application/json")
    if not is_validated(s) and request.path not in ("/api/state", "/api/connect", "/api/disconnect"):
        raise web.HTTPForbidden(text=json.dumps({"error": "Inscription en attente de validation par le mentor."}), content_type="application/json")
    return s


async def check_admin(request: web.Request):
    s = await get_user_from_request(request)
    if not is_admin(s["uid"]):
        raise web.HTTPForbidden(text=json.dumps({"error": "Accès réservé aux administrateurs."}), content_type="application/json")
    return s


async def handle_index(request: web.Request):
    return web.FileResponse("index.html", headers={"Cache-Control": "no-store"})


async def handle_splash(request: web.Request):
    if not os.path.exists("splash.jpg"):
        raise web.HTTPNotFound()
    return web.FileResponse("splash.jpg", headers={"Cache-Control": "public, max-age=86400"})


async def handle_state(request: web.Request):
    s = await get_user_from_request(request)
    if not is_validated(s):
        return web.json_response({"pending": True, "connected": bool(s["po_ssid"]), "po_ref_link": REF_LINK})
    return web.json_response(build_state_payload(s))


async def handle_signals(request: web.Request):
    s = await get_user_from_request(request)
    off = set(s.get("sig_off") or [])

    tf = request.query.get("tf", "")
    if tf.isdigit() and int(tf) in SIG_TFS:
        return web.json_response(tf_signals(int(tf)))
    ok = {sdk for sdk, _ in eligible_pairs()}

    def block(engine, kind):
        if kind in off:
            return {"live": [], "recent": [], "stats": None, "disabled": True}
        return {
            "live": [_sig_view(g) for g in engine.live_list(30) if g["sdk"] in ok and g.get("name") not in EXCLUDED_NAMES][:8],
            "recent": community.recent_signals(DB_PATH, 15, kind),
            "stats": community.signal_stats(DB_PATH, 30, kind),
            "disabled": False,
        }

    out = block(trend.SIGNALS, "trend")
    out["zz"] = block(trend.SIGNALS_ZZ, "zz")
    out["sr"] = block(trend.SIGNALS_SR, "sr")
    out["rb"] = block(trend.SIGNALS_RB, "rb")
    out["imp"] = block(trend.SIGNALS_IMP, "imp")
    out["wm"] = block(trend.SIGNALS_WM, "wm")
    out["pb"] = block(trend.SIGNALS_PB, "pb")
    out["sq"] = block(trend.SIGNALS_SQ, "sq")
    out["pa"] = block(trend.SIGNALS_PA, "pa")
    out["alerts"] = s.get("alerts", False)
    return web.json_response(out)


async def handle_candles(request: web.Request):
    """Bougies réelles de la paire sélectionnée, construites à partir des prix reçus."""
    s = await get_user_from_request(request)
    tf_raw = request.query.get("tf", "")
    tf = int(tf_raw) if tf_raw.isdigit() and int(tf_raw) in CANDLE_TFS else 5
    pair = DEFAULT_PAIRS[s["p"]] if 0 <= s["p"] < len(DEFAULT_PAIRS) else DEFAULT_PAIRS[0]
    dq = trend.TRACKER.ticks.get(trend._norm(pair["sdk"]))
    candles = trend.TRACKER._candles(dq, tf, 40, time.time()) if dq else []
    return web.json_response({"name": pair["n"], "tf": tf, "c": candles})


async def handle_config(request: web.Request):
    s = await get_user_from_request(request)
    data = await _read_json(request)

    conn = community.connect(DB_PATH)
    c = conn.cursor()
    if data.get("mode") in ("demo", "real"):
        s["mode"] = data["mode"]
    if data.get("world") in ("imi", "hiro"):
        s["world"] = data["world"]
    if data.get("mg") in VALID_MGS:
        s["mg"] = data["mg"]
        c.execute("UPDATE users SET mg=? WHERE uid=?", (s["mg"], s["uid"]))
    if "pair" in data:
        try:
            idx = int(data["pair"])
        except (TypeError, ValueError):
            conn.close()
            return web.json_response({"error": "Paire invalide."}, status=400)
        if 0 <= idx < len(DEFAULT_PAIRS):
            s["p"] = idx
    if "dir" in data and data["dir"] in ("call", "put"):
        s["dir"] = data["dir"]
    if "sig_off" in data and isinstance(data["sig_off"], list):
        clean_off = [k for k in SIG_KINDS if k in set(data["sig_off"] or [])]
        c.execute("UPDATE users SET sig_off=? WHERE uid=?", (",".join(clean_off), s["uid"]))
        s["sig_off"] = clean_off
    if "alerts" in data:
        s["alerts"] = bool(data["alerts"])
        c.execute("UPDATE users SET alerts=? WHERE uid=?", (1 if s["alerts"] else 0, s["uid"]))
    if "base" in data:
        try:
            raw_base = float(data["base"])
        except (TypeError, ValueError):
            conn.close()
            return web.json_response({"error": "Mise invalide."}, status=400)
        if not math.isfinite(raw_base):
            conn.close()
            return web.json_response({"error": "Mise invalide."}, status=400)
        new_base = min(raw_base, BASE_LOCK_STAKE)
        if new_base >= BASE_LOCK_STAKE and (s["bal"]["real"] or 0) < BASE_LOCK_BALANCE:
            conn.close()
            return web.json_response({"error": "La mise de $10 se débloque quand ton solde réel atteint $1000."}, status=400)
        s["base"] = max(MIN_STAKE, round(new_base, 2))
    if "dur" in data:
        try:
            raw_dur = int(data["dur"])
        except (TypeError, ValueError):
            raw_dur = 5
        s["dur"] = raw_dur if raw_dur in VALID_DURS else 5
        c.execute("UPDATE users SET dur=? WHERE uid=?", (s["dur"], s["uid"]))
    if "goal" in data:
        try:
            raw_goal = float(data["goal"])
            if math.isfinite(raw_goal):
                s["goal"] = max(1.0, min(round(raw_goal, 2), 1000.0))
        except (TypeError, ValueError):
            pass
    conn.commit()
    conn.close()

    return web.json_response(build_state_payload(s))


async def po_restore(s: dict) -> POLive:
    if not s["po_ssid"]:
        raise POError("Compte Pocket Option non connecté.")
    auth = parse_ssid(s["po_ssid"])
    live = POLive(auth)
    await live.connect()
    s["po"] = live
    return live


async def handle_connect(request: web.Request):
    s = await get_user_from_request(request)
    data = await _read_json(request)
    if not data.get("consent"):
        return web.json_response({"error": "Coche la case pour autoriser l'enregistrement de ta session."}, status=400)
    if s["running"]:
        return web.json_response({"error": "Arrête la séance avant de changer de session."}, status=400)
    try:
        auth = parse_ssid(data.get("ssid", ""))
        live = POLive(auth)
        await live.connect()
    except POError as e:
        return web.json_response({"error": str(e)}, status=400)
    await attach_ssid(s, auth, live)
    return web.json_response(build_state_payload(s) if is_validated(s) else {"pending": True, "connected": True})


async def handle_disconnect(request: web.Request):
    s = await get_user_from_request(request)
    async with get_user_lock(s["uid"]):
        s["stopped"] = True
        task = s.get("task")
        if task and not task.done():
            task.cancel()
        if s.get("po"):
            await s["po"].close()
            s["po"] = None
        s["po_ssid"] = ""
        s["conn"] = {"demo": False, "real": False}
        conn = community.connect(DB_PATH)
        conn.execute("UPDATE users SET po_ssid='' WHERE uid=?", (s["uid"],))
        conn.commit()
        conn.close()
    return web.json_response(build_state_payload(s))


async def handle_start(request: web.Request):
    s = await get_user_from_request(request)
    async with get_user_lock(s["uid"]):
        if not is_validated(s):
            return web.json_response({"error": "Ton accès au trading n'est pas encore validé par le mentor."}, status=403)
        if s["running"]:
            return web.json_response({"error": "Une séance est déjà en cours."}, status=400)
        if s["base"] >= BASE_LOCK_STAKE and (s["bal"]["real"] or 0) < BASE_LOCK_BALANCE:
            return web.json_response({"error": "La mise de $10 se débloque quand ton solde réel atteint $1000."}, status=400)
        if not (s["conn"]["demo"] or s["conn"]["real"]):
            return web.json_response({"error": "Compte Pocket Option non connecté."}, status=400)

        live = s.get("po")
        if live is None or not live.connected:
            try:
                live = await po_restore(s)
            except POError as e:
                return web.json_response({"error": str(e)}, status=400)
        if bool(live.is_demo) != (s["mode"] == "demo"):
            kind = "démo" if live.is_demo else "réel"
            return web.json_response({"error": "Ton SSID est celui du compte %s. Choisis ce mode ou reconnecte l'autre compte." % kind}, status=400)

        # Nouvelle séance : réinitialise la précédente avant de répondre
        s["trades"], s["placed"], s["net"], s["end_reason"] = [], 0, 0.0, ""
        s["loss_streak"] = 0
        s["next"] = s["base"]
        s["running"] = True
        s["paused"] = False
        s["pause_req"] = False
        s["stopped"] = False
        s["err"] = ""
        s["task"] = asyncio.create_task(trading_loop(s))
        return web.json_response(build_state_payload(s))


async def handle_pause(request: web.Request):
    s = await get_user_from_request(request)
    if s["paused"]:
        s["paused"] = False
        s["pause_req"] = False
    else:
        s["pause_req"] = not s["pause_req"]
    return web.json_response(build_state_payload(s))


async def handle_stop(request: web.Request):
    s = await get_user_from_request(request)
    async with get_user_lock(s["uid"]):
        s["stopped"] = True
        s["paused"] = False
    return web.json_response(build_state_payload(s))


async def handle_notice_ack(request: web.Request):
    s = await get_user_from_request(request)
    community.set_notice_ack(DB_PATH, s["uid"])
    s["notice_ack"] = True
    return web.json_response(build_state_payload(s))


async def handle_history(request: web.Request):
    s = await get_user_from_request(request)
    payload = {m: community.history(DB_PATH, s["uid"], m) for m in ("demo", "real")}
    payload["signal_monthly"] = community.signal_monthly_breakdown(DB_PATH, 2)
    return web.json_response(payload)


async def handle_pairs_refresh(request: web.Request):
    await get_user_from_request(request)
    info = trend.TRACKER.payouts_info()
    return web.json_response({"pairs": pairs_payload(), "known": info["known"], "updated": info["updated"]})


async def handle_admin_users(request: web.Request):
    await check_admin(request)
    conn = community.connect(DB_PATH)
    rows = conn.execute("SELECT uid, name, username, blocked, po_uid, po_ssid, COALESCE(approved,1) FROM users ORDER BY rowid DESC").fetchall()
    conn.close()
    users = []
    for uid, name, username, blocked, po_uid, ssid, appr in rows:
        sess = USER_SESSIONS.get(uid)
        users.append({
            "uid": uid,
            "name": name,
            "username": username,
            "po_uid": po_uid or "",
            "blocked": bool(blocked),
            "approved": bool(appr) or is_admin(uid),
            "admin": is_admin(uid),
            "online": bool(ssid),
            "running": sess["running"] if sess else False,
        })
    return web.json_response({"users": users})


async def handle_admin_user_action(request: web.Request):
    await check_admin(request)
    data = await _read_json(request)
    try:
        uid = int(data.get("uid"))
    except (TypeError, ValueError):
        return web.json_response({"error": "uid invalide."}, status=400)
    action = data.get("action", "")
    if action not in ("approve", "block", "delete"):
        return web.json_response({"error": "Action inconnue."}, status=400)
    if is_admin(uid):
        return web.json_response({"error": "Le compte administrateur ne peut pas être modifié."}, status=400)
    sess = USER_SESSIONS.get(uid)
    if action == "delete":
        if sess:
            sess["stopped"] = True
            task = sess.get("task")
            if task and not task.done():
                task.cancel()
            if sess.get("po") is not None:
                await sess["po"].close()
            USER_SESSIONS.pop(uid, None)
        community.delete_user(DB_PATH, uid)
        return web.json_response({"ok": True})
    conn = community.connect(DB_PATH)
    if action == "approve":
        conn.execute("UPDATE users SET approved=1, blocked=0 WHERE uid=?", (uid,))
        if sess:
            sess["approved"], sess["blocked"] = True, False
    else:
        blocked = bool(data.get("value"))
        conn.execute("UPDATE users SET blocked=? WHERE uid=?", (int(blocked), uid))
        if sess:
            sess["blocked"] = blocked
            if blocked:
                sess["stopped"] = True
    conn.commit()
    conn.close()
    if action == "approve" and uid < WEB_UID_BASE:
        asyncio.create_task(notify_user(uid, "Ton inscription est validée ! Ouvre l'application iMi BMAX pour commencer."))
    return web.json_response({"ok": True})


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    get_session(user.id, user.first_name or "Trader", user.username or "")
    kb = InlineKeyboardMarkup([[InlineKeyboardButton("Ouvrir iMi BMAX", web_app=WebAppInfo(url=WEBAPP_URL))]])
    await update.message.reply_text(
        f"Bienvenue {user.first_name or ''} sur iMi BMAX. Appuie sur le bouton pour ouvrir l'application.",
        reply_markup=kb,
    )


@web.middleware
async def security_headers_middleware(request: web.Request, handler):
    resp = await handler(request)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("Referrer-Policy", "no-referrer")
    if request.path.startswith("/api/"):
        resp.headers["Cache-Control"] = "no-store"
    return resp


def make_web_app() -> web.Application:
    app = web.Application(client_max_size=2 * 1024 * 1024, middlewares=[security_headers_middleware])
    app.router.add_get("/", handle_index)
    app.router.add_get("/splash.jpg", handle_splash)
    app.router.add_post("/api/auth/ssid", handle_auth_ssid)
    app.router.add_post("/api/auth/logout", handle_auth_logout)
    app.router.add_get("/api/state", handle_state)
    app.router.add_get("/api/signals", handle_signals)
    app.router.add_get("/api/candles", handle_candles)
    app.router.add_get("/api/history", handle_history)
    app.router.add_post("/api/pairs/refresh", handle_pairs_refresh)
    app.router.add_post("/api/config", handle_config)
    app.router.add_post("/api/connect", handle_connect)
    app.router.add_post("/api/disconnect", handle_disconnect)
    app.router.add_post("/api/start", handle_start)
    app.router.add_post("/api/pause", handle_pause)
    app.router.add_post("/api/stop", handle_stop)
    app.router.add_post("/api/notice/ack", handle_notice_ack)
    app.router.add_get("/api/admin/users", handle_admin_users)
    app.router.add_post("/api/admin/user", handle_admin_user_action)
    return app


async def main():
    global TG_APP
    init_db()

    runner = web.AppRunner(make_web_app())
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", PORT).start()
    logger.info("Serveur web démarré sur le port %d (base: %s)", PORT, DB_PATH)

    tg_app = None
    if TG_TOKEN:
        tg_app = Application.builder().token(TG_TOKEN).build()
        tg_app.add_handler(CommandHandler("start", cmd_start))
        await tg_app.initialize()
        await tg_app.start()
        await tg_app.updater.start_polling()
        logger.info("Bot Telegram démarré")
    else:
        logger.error("TG_TOKEN manquant: le bot Telegram n'est pas démarré")

    TG_APP = tg_app
    tasks = [
        asyncio.create_task(pending_notify_loop()),
        asyncio.create_task(ssid_watchdog_loop(tg_app)),
        asyncio.create_task(monthly_summary_loop(tg_app)),
        asyncio.create_task(daily_recap_loop(tg_app)),
        asyncio.create_task(gain_queue_loop(tg_app)),
        asyncio.create_task(signal_loop()),
        asyncio.create_task(event_signal_loop()),
        asyncio.create_task(price_feed_watchdog()),
    ]
    try:
        await asyncio.Event().wait()
    finally:
        for t in tasks:
            t.cancel()
        if tg_app:
            await tg_app.updater.stop()
            await tg_app.stop()
            await tg_app.shutdown()
        await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
