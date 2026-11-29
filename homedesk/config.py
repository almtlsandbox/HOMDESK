"""Configuration de HomeDesk.

Ordre de priorité : variables d'environnement > config.json > valeurs par défaut.
Le fichier config.json est cherché à la racine du projet (à côté de README.md).
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field, asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_FILE = ROOT / "config.json"


@dataclass
class Config:
    # Dossiers de la maison
    manuals_dir: str = ""        # un sous-dossier par appareil
    reports_dir: str = ""        # rapports d'inspection, expertises, analyses
    seed_file: str = ""          # profil JSON à charger au premier lancement (facultatif)
    # Où HomeDesk garde sa base de données
    data_dir: str = str(ROOT / "data")
    # Serveur
    host: str = "127.0.0.1"
    port: int = 8765
    # Maison
    house_name: str = ""
    house_details: str = ""
    # Assistant : fournisseur par défaut et modèles
    default_provider: str = "search"  # search | ollama | lmstudio | anthropic | openai
    ollama_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.1"
    lmstudio_url: str = "http://localhost:1234"
    lmstudio_model: str = ""
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-sonnet-5-5"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    llm_timeout: int = 120
    extra: dict = field(default_factory=dict)

    @property
    def db_path(self) -> Path:
        return Path(self.data_dir) / "homedesk.db"

    def public(self) -> dict:
        """Configuration sans les clés API (pour l'interface)."""
        d = asdict(self)
        for k in ("anthropic_api_key", "openai_api_key"):
            d[k] = bool(d[k])  # indique seulement si la clé est définie
        return d


ENV_MAP = {
    "HOMEDESK_MANUALS_DIR": "manuals_dir",
    "HOMEDESK_REPORTS_DIR": "reports_dir",
    "HOMEDESK_DATA_DIR": "data_dir",
    "HOMEDESK_SEED_FILE": "seed_file",
    "HOMEDESK_HOST": "host",
    "HOMEDESK_PORT": "port",
    "HOMEDESK_PROVIDER": "default_provider",
    "OLLAMA_URL": "ollama_url",
    "OLLAMA_MODEL": "ollama_model",
    "LMSTUDIO_URL": "lmstudio_url",
    "LMSTUDIO_MODEL": "lmstudio_model",
    "ANTHROPIC_API_KEY": "anthropic_api_key",
    "ANTHROPIC_MODEL": "anthropic_model",
    "OPENAI_API_KEY": "openai_api_key",
    "OPENAI_MODEL": "openai_model",
}


def load_config(path: Path | None = None, **overrides) -> Config:
    cfg = Config()
    path = path or (Path(os.environ["HOMEDESK_CONFIG"]) if os.environ.get("HOMEDESK_CONFIG") else CONFIG_FILE)
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
        for k, v in data.items():
            if hasattr(cfg, k):
                setattr(cfg, k, v)
    for env, attr in ENV_MAP.items():
        if os.environ.get(env):
            val = os.environ[env]
            setattr(cfg, attr, int(val) if attr == "port" else val)
    for k, v in overrides.items():
        setattr(cfg, k, v)
    Path(cfg.data_dir).mkdir(parents=True, exist_ok=True)
    return cfg


def save_config(cfg: Config, path: Path | None = None) -> None:
    path = path or (Path(os.environ["HOMEDESK_CONFIG"]) if os.environ.get("HOMEDESK_CONFIG") else CONFIG_FILE)
    data = asdict(cfg)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
