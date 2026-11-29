"""Captures d'écran de HomeDesk pour la documentation.

Usage : python tools/screenshots.py [URL] [DOSSIER] [URL_VIDE]
URL pointe vers la maison de démonstration (tools/make_demo.py) ;
URL_VIDE (facultatif) vers une instance vide, pour l'écran d'accueil.
Nécessite : pip install playwright && playwright install chromium
"""
from __future__ import annotations

import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8765/"
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else "docs/screenshots")
OUT.mkdir(parents=True, exist_ok=True)
EMPTY = sys.argv[3] if len(sys.argv) > 3 else None

PAGES = [
    ("dashboard", "#/", None),
    ("actions", "#/actions", None),
    ("action-detail", "#/actions/{act}", None),
    ("calendar", "#/calendar", None),
    ("equipment", "#/equipment", None),
    ("equipment-detail", "#/equipment/{vrc}", None),
    ("review", "#/review", None),
    ("assistant", "#/assistant", "ask"),
    ("contractors", "#/contractors", None),
    ("costs", "#/costs", None),
    ("settings", "#/settings", None),
]


def main() -> None:
    errors = []
    with sync_playwright() as p:
        kw = {}
        exe = Path("/usr/bin/google-chrome")
        if exe.exists():
            kw["executable_path"] = str(exe)
        browser = p.chromium.launch(**kw)
        for lang in ("fr", "en"):
            ctx = browser.new_context(viewport={"width": 1440, "height": 1000}, device_scale_factor=1)
            pg = ctx.new_page()
            pg.on("pageerror", lambda e: errors.append(str(e)))
            pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            pg.goto(URL)
            pg.evaluate(f"localStorage.setItem('hd.lang','{lang}')")
            pg.reload()
            vrc = pg.evaluate("fetch('/api/equipment').then(r=>r.json()).then(l=>(l.find(e=>e.warranty_end)||l.find(e=>e.manuals)||l[0]).id)")
            act = pg.evaluate("fetch('/api/actions').then(r=>r.json()).then(l=>(l.find(a=>a.quotes)||l[0]).id)")
            for name, hash_, special in PAGES:
                pg.goto(URL + hash_.format(vrc=vrc, act=act))
                pg.reload()
                pg.wait_for_timeout(900)
                if special == "ask":
                    pg.select_option("#prov", "search")
                    q = "À quelle fréquence nettoyer les filtres de l'échangeur d'air ?" if lang == "fr" else "How often should I clean the air exchanger filters?"
                    pg.fill("#askq", q)
                    pg.press("#askq", "Enter")
                    pg.wait_for_timeout(1500)
                pg.screenshot(path=str(OUT / f"{name}-{lang}.png"), full_page=False)
            if EMPTY:
                pg.goto(EMPTY)
                pg.evaluate(f"localStorage.setItem('hd.lang','{lang}')")
                pg.reload()
                pg.wait_for_timeout(900)
                pg.screenshot(path=str(OUT / f"onboarding-{lang}.png"))
            # mobile
            m = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2)
            mp = m.new_page()
            mp.goto(URL)
            mp.evaluate(f"localStorage.setItem('hd.lang','{lang}')")
            mp.goto(URL + "#/calendar")
            mp.reload()
            mp.wait_for_timeout(900)
            mp.screenshot(path=str(OUT / f"mobile-{lang}.png"))
            ctx.close()
            m.close()
        browser.close()
    if errors:
        print("Erreurs JavaScript :", *sorted(set(errors)), sep="\n  ")
        sys.exit(1)
    print("Captures :", OUT)


if __name__ == "__main__":
    main()
