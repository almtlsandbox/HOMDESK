"""Premier lancement : base vide, ou chargement d'un profil de départ (seed.json).

Le fichier seed.json (exclu de Git) permet de démarrer avec ses propres données :
il a le format d'un export de profil HomeDesk (Réglages › Exporter).
"""
from __future__ import annotations

import calendar
import json
import logging
from datetime import date, timedelta
from pathlib import Path

from .db import get_meta, set_meta
from .profile import import_profile

log = logging.getLogger("homedesk.seed")


def add_interval(d: date, n: int, unit: str) -> date:
    if unit == "day":
        return d + timedelta(days=n)
    if unit == "week":
        return d + timedelta(weeks=n)
    if unit == "year":
        n, unit = n * 12, "month"
    if unit == "month":
        m = d.month - 1 + n
        y = d.year + m // 12
        m = m % 12 + 1
        day = min(d.day, calendar.monthrange(y, m)[1])
        return date(y, m, day)
    raise ValueError(f"unité inconnue : {unit}")


def seed_candidates(cfg) -> list[Path]:
    from .config import ROOT
    out = []
    if getattr(cfg, "seed_file", ""):
        out.append(Path(cfg.seed_file))
    out += [Path(cfg.data_dir) / "seed.json", ROOT / "seed.json"]
    return out


def seed(con, cfg=None) -> dict | None:
    """Au premier lancement seulement : importe seed.json s'il existe. Sinon la base reste vide."""
    if get_meta(con, "seeded"):
        return None
    stats = None
    if cfg is not None:
        for p in seed_candidates(cfg):
            if p.exists():
                data = json.loads(p.read_text(encoding="utf-8"))
                stats = import_profile(con, data)
                house = data.get("house") or {}
                if house.get("name") and not cfg.house_name:
                    cfg.house_name = house["name"]
                    cfg.house_details = house.get("details", "")
                log.info("profil de départ chargé depuis %s : %s", p, stats)
                break
    set_meta(con, "seeded", {"date": date.today().isoformat(), "stats": stats})
    return stats
