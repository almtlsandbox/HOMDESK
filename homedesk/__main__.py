"""Lancement : python -m homedesk [--index] [--no-browser] [--port N]"""
from __future__ import annotations

import argparse
import logging
import socket
import threading
import webbrowser

from .app import create_app
from .config import load_config
from . import indexer


def port_in_use(host: str, port: int) -> bool:
    """Vrai si un autre programme répond déjà sur ce port (fiable aussi sous Windows)."""
    try:
        with socket.create_connection((host, port), timeout=0.4):
            return True
    except OSError:
        return False


def free_port(host: str, port: int, tries: int = 30) -> int:
    for p in range(port, port + tries):
        if not port_in_use(host, p):
            return p
    raise SystemExit(f"Aucun port libre entre {port} et {port + tries - 1}.")


def main() -> None:
    p = argparse.ArgumentParser(prog="homedesk", description="HomeDesk — entretien de la maison")
    p.add_argument("--port", type=int)
    p.add_argument("--host")
    p.add_argument("--no-browser", action="store_true", help="ne pas ouvrir le navigateur")
    p.add_argument("--index-only", action="store_true", help="indexer les dossiers puis quitter")
    p.add_argument("--no-index", action="store_true", help="ne pas réindexer au démarrage")
    a = p.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    for noisy in ("pdfminer", "pypdf"):
        logging.getLogger(noisy).setLevel(logging.ERROR)
    over = {k: v for k, v in (("port", a.port), ("host", a.host)) if v}
    cfg = load_config(**over)
    app = create_app(cfg)
    con = app.homedesk_con
    if a.index_only:
        for r in indexer.index_all(con, cfg):
            print(f"{r['source']}: {r['found']} fichiers, {r['indexed']} indexés, {r['skipped']} inchangés, "
                  f"{r['removed']} retirés, {len(r['errors'])} erreurs, {len(r['no_text'])} PDF sans texte")
            for e in r["errors"]:
                print("  !", e)
        return
    if not a.no_index:
        def bg():
            st = app.homedesk_state
            st["indexing"] = True
            try:
                st["last_index"] = {"results": indexer.index_all(con, cfg)}
            finally:
                st["indexing"] = False
        threading.Thread(target=bg, daemon=True).start()
    port = free_port(cfg.host, cfg.port)
    if port != cfg.port:
        print(f"\n  Le port {cfg.port} est déjà utilisé par un autre programme : HomeDesk utilise le port {port}.")
        print(f"  Pour le fixer, mettez \"port\": {port} dans config.json.")
        cfg.port = port
    url = f"http://{cfg.host}:{cfg.port}/"
    print(f"\n  HomeDesk est prêt : {url}\n  (Ctrl+C pour arrêter)\n")
    if not a.no_browser:
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    try:
        from waitress import serve
        serve(app, host=cfg.host, port=cfg.port, threads=8)
    except ImportError:
        app.run(host=cfg.host, port=cfg.port, debug=False, threaded=True)


if __name__ == "__main__":
    main()
