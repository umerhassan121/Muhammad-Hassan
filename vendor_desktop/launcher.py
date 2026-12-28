"""Shopkeeper desktop app: server ka shopkeeper portal apni window mein kholta hai."""
import json
import os
import subprocess
import sys
import webbrowser
from pathlib import Path

HERE = Path(__file__).resolve().parent
LOGIN_PATH = "/shop/vendor/login/"
PLACEHOLDER = "apni-website.com"


def load_config():
    try:
        return json.loads((HERE / "config.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}


def portal_url(server):
    server = str(server or "").strip().rstrip("/")
    if not server or PLACEHOLDER in server:
        return ""
    if "://" not in server:
        server = "https://" + server
    return server + LOGIN_PATH


def message(text, title):
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, text, title, 0x10)
    except Exception:
        print(text)


def find_browser():
    """Chrome, warna Edge."""
    tails = (r"Google\Chrome\Application\chrome.exe", r"Microsoft\Edge\Application\msedge.exe")
    for tail in tails:
        for env in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
            base = os.environ.get(env)
            if base and os.path.isfile(os.path.join(base, tail)):
                return os.path.join(base, tail)
    return None


def main():
    cfg = load_config()
    title = cfg.get("app_name") or "Shopkeeper Portal"
    url = portal_url(cfg.get("server_url"))
    if not url:
        message("Server address set nahi hai (vendor_desktop/config.json).", title)
        raise SystemExit(1)
    browser = find_browser()
    if browser:
        try:
            subprocess.Popen([browser, f"--app={url}"])
            return
        except OSError:
            pass
    webbrowser.open(url)


if __name__ == "__main__":
    main()
