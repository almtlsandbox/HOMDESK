"""Lancement : python -m homedesk [--index] [--no-browser] [--port N]"""
from __future__ import annotations

import argparse
import json
import logging
import os
import urllib.request
from pathlib import Path
import socket
import threading
import webbrowser

from .app import create_app
from .config import load_config
from .db import connect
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


def homedesk_at(host: str, port: int) -> bool:
    """Vrai si un HomeDesk répond déjà à cette adresse."""
    try:
        with urllib.request.urlopen(f"http://{host}:{port}/api/config", timeout=2) as r:
            return "providers" in json.loads(r.read().decode("utf-8"))
    except Exception:
        return False


def running_instance(cfg) -> str | None:
    """Adresse d'un HomeDesk déjà lancé sur la même base (fichier homedesk.lock), sinon None."""
    candidates = []
    lock = Path(cfg.data_dir) / "homedesk.lock"
    if lock.exists():
        try:
            info = json.loads(lock.read_text(encoding="utf-8"))
            candidates.append((info.get("host", cfg.host), int(info["port"])))
        except (ValueError, KeyError):
            pass
    candidates.append((cfg.host, cfg.port))
    for host, port in candidates:
        if port_in_use(host, port) and homedesk_at(host, port):
            return f"http://{host}:{port}/"
    return None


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
    if not a.index_only:
        url = running_instance(cfg)
        if url:  # un seul HomeDesk par base : on ouvre celui qui tourne déjà
            print(f"\n  HomeDesk tourne déjà : {url}\n  HomeDesk is already running.\n")
            if not a.no_browser:
                webbrowser.open(url)
            return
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
            c = connect(cfg.db_path)  # connexion propre à l'indexation
            try:
                st["last_index"] = {"results": indexer.index_all(c, cfg, progress=app.homedesk_progress)}
                n = sum(r["indexed"] for r in st["last_index"]["results"])
                logging.info("indexation terminée : %s fichier(s) lu(s)", n)
            except Exception:
                logging.exception("indexation interrompue")
            finally:
                st["indexing"] = False
                st["progress"] = None
                c.close()
        threading.Thread(target=bg, daemon=True).start()
    port = free_port(cfg.host, cfg.port)
    if port != cfg.port:
        print(f"\n  Le port {cfg.port} est déjà utilisé par un autre programme : HomeDesk utilise le port {port}.")
        print(f"  Pour le fixer, mettez \"port\": {port} dans config.json.")
        cfg.port = port
    url = f"http://{cfg.host}:{cfg.port}/"
    lock_file = Path(cfg.data_dir) / "homedesk.lock"
    lock_file.write_text(json.dumps({"pid": os.getpid(), "host": cfg.host, "port": cfg.port}), encoding="utf-8")
    print(f"\n  HomeDesk est prêt : {url}\n  (Ctrl+C pour arrêter)\n")
    if not a.no_browser:
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    try:
        try:
            from waitress import serve
            serve(app, host=cfg.host, port=cfg.port, threads=8)
        except ImportError:
            app.run(host=cfg.host, port=cfg.port, debug=False, threaded=True)
    finally:
        try:
            lock_file.unlink()
        except OSError:
            pass


if __name__ == "__main__":
    main()
