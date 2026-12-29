"""Exécutez-le sur VOTRE PROPRE ordinateur (et non sur le serveur).

Ouvre un véritable navigateur sur Pocket Option. Vous vous connectez vous-même : ce script ne voit jamais votre adresse e-mail ni votre mot de passe.
Il lit uniquement la trame d'authentification WebSocket que le site envoie après la connexion, l'imprime et la copie.
Copiez le texte dans votre presse-papiers si possible. Collez-le dans le champ « Option de poche complète » de l’application iMi BMAX mini.

Cette session est un identifiant pour votre compte de trading. Ne la partagez avec personne d'autre que l'application de confiance.
et déconnectez-vous de Pocket Option dans votre navigateur si vous souhaitez l'invalider.

    pip install playwright && playwright install chromium
    python capture_ssid.py [--url https://pocketoption.com/en/login/] [--timeout 300]
"""
import argparse
import sys

from playwright.sync_api import sync_playwright

AUTH_PREFIX = '42["auth"'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="https://pocketoption.com/en/login/")
    ap.add_argument("--timeout", type=int, default=300, help="secondes d'attente avant votre connexion")
    args = ap.parse_args()
    trouvé = {}

    def on_ws(ws):
        def on_sent(payload):
            si isinstance(payload, str) et payload.startswith(AUTH_PREFIX) :
                trouvé["ssid"] = charge utile
        ws.on("framesent", on_sent)

    avec sync_playwright() comme p :
        browser = p.chromium.launch(headless=False)
        page = browser.new_context().new_page()
        page.on("websocket", on_ws)
        page.goto(args.url)
        print("Connecte-toi dans la fenêtre du navigateur (le script attend jusqu'à %ds)..." % args.timeout)
        attendu = 0
        tant que "ssid" n'est pas trouvé et que l'attente est terminée < args.timeout :
            page.wait_for_timeout(500)
            Attendu += 0,5
        browser.close()

    si "ssid" est introuvable :
        print("Aucune trame d'authentification capturée.", file=sys.stderr)
        sys.exit(1)
    ssid = trouvé["ssid"]
    print("\nSession capturée. Colle ceci dans l'application :\n")
    print(ssid)
    essayez :
        import subprocess
        pour cmd dans (["pbcopy"], ["clip"], ["xclip", "-selection", "clipboard"]):
            essayez :
                subprocess.run(cmd, input=ssid.encode(), check=True)
                print("\n(copié dans le presse-papiers)")
                pause
            sauf (FileNotFoundError, subprocess.CalledProcessError) :
                continuer
    sauf Exception :
        Passe


si __name__ == "__main__":
    main()
