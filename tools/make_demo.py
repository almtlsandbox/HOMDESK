"""Crée une maison de démonstration FICTIVE (documents, analyse simulée) pour les captures d'écran.

Usage : python tools/make_demo.py DOSSIER
Puis : HOMEDESK_CONFIG=DOSSIER/config.json python -m homedesk
L'analyse IA est simulée par un modèle factice : aucune clé ni connexion n'est nécessaire.
"""
from __future__ import annotations

import json
import sys
import threading
import time
from datetime import date, timedelta
from pathlib import Path


def _esc(s: str) -> str:
    return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def make_pdf(path: Path, pages: list[str]) -> None:
    """PDF texte minimal (Helvetica, WinAnsi), une ou plusieurs lignes par page."""
    objs, kids = [], []
    for i, text in enumerate(pages):
        page_id, cont_id = 4 + 2 * i, 5 + 2 * i
        kids.append(f"{page_id} 0 R")
        lines = []
        for para in text.split("\n"):
            words, line = para.split(), ""
            for w in words:
                if len(line) + len(w) > 85:
                    lines.append(line)
                    line = w
                else:
                    line = f"{line} {w}".strip()
            lines.append(line)
        ops = ["BT /F1 11 Tf 14 TL 60 740 Td"] + [f"({_esc(l)}) Tj T*" for l in lines] + ["ET"]
        stream = "\n".join(ops).encode("cp1252", errors="replace")
        objs.append((page_id, f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {cont_id} 0 R /Resources << /Font << /F1 3 0 R >> >> >>".encode()))
        objs.append((cont_id, b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream"))
    head = [(1, b"<< /Type /Catalog /Pages 2 0 R >>"),
            (2, f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(pages)} >>".encode()),
            (3, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")]
    out, offsets = bytearray(b"%PDF-1.4\n"), {}
    for oid, body in sorted(head + objs):
        offsets[oid] = len(out)
        out += f"{oid} 0 obj\n".encode() + body + b"\nendobj\n"
    xref, size = len(out), max(offsets) + 1
    out += f"xref\n0 {size}\n0000000000 65535 f \n".encode()
    for i in range(1, size):
        out += f"{offsets[i]:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {size} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(bytes(out))


REPORT = [
    "RAPPORT D'INSPECTION PRÉACHAT — DOCUMENT FICTIF DE DÉMONSTRATION\n12, rue des Érables, Villeneuve (adresse fictive)\nMaison unifamiliale construite en 1994.",
    "ÉLECTRICITÉ\nLe panneau de distribution présente de la rouille à l'intérieur et un fil non raccordé. Faire évaluer et corriger par un maître électricien.\nLa prise DDFT de la salle de bain ne se déclenche pas à l'essai.",
    "SÉCURITÉ\nAucun avertisseur de monoxyde de carbone n'a été observé alors que le garage est attenant et que la maison est chauffée au gaz naturel.\nLe garde-corps de l'escalier du sous-sol est absent du côté ouvert.",
    "TOITURE\nLes bardeaux d'asphalte sont en fin de vie utile et plusieurs sont soulevés sur le versant sud. Prévoir le remplacement de la couverture d'ici deux ans.\nLe solin de la cheminée est décollé : risque d'infiltration d'eau.",
    "SOUS-SOL\nTraces d'humidité et d'efflorescence au bas du mur de fondation côté nord. Vérifier le drain de fondation et le nivellement du terrain.\nLe déshumidificateur n'est pas raccordé au drain de plancher.",
    "EXTÉRIEUR\nLe calfeutrage des fenêtres de la façade est fissuré et doit être refait.\nLa terrasse en bois traité n'a pas été teinte depuis plusieurs années.",
]
VRC = [
    "ÉCHANGEUR D'AIR — MANUEL DU PROPRIÉTAIRE (DÉMO)\nModèle fictif VR-200.",
    "ENTRETIEN\nNettoyer les filtres tous les deux mois avec un aspirateur. Remplacer les filtres une fois par année.\nUne fois par année, nettoyer le noyau à l'eau tiède.",
    "GARANTIE\nLe noyau est garanti 5 ans contre les défauts de fabrication. Les autres pièces sont garanties 2 ans.",
]
HEATER = [
    "CHAUFFE-EAU ÉLECTRIQUE 60 GALLONS — GUIDE (DÉMO)",
    "ENTRETIEN\nVidanger partiellement le réservoir une fois par année pour éliminer les dépôts.\nVérifier la soupape de sûreté une fois par année.",
    "GARANTIE LIMITÉE\nLa cuve est garantie 6 ans. Les éléments et thermostats sont garantis 1 an.",
]

# Réponses du « modèle » de démonstration, par document
FAKE = {
    "Rapport d'inspection": {"items": [
        {"title": "Faire corriger le panneau électrique rouillé", "details": "Évaluation par un maître électricien, retrait du fil non raccordé.", "why": "Rouille à l'intérieur du panneau et fil non raccordé.", "priority": 1, "category": "Électricité", "who": "Maître électricien", "pages": [2], "quote": "Le panneau de distribution présente de la rouille à l'intérieur et un fil non raccordé"},
        {"title": "Remplacer la prise DDFT de la salle de bain", "details": "", "why": "Ne se déclenche pas à l'essai.", "priority": 1, "category": "Électricité", "who": "Électricien", "pages": [2], "quote": "La prise DDFT de la salle de bain ne se déclenche pas à l'essai"},
        {"title": "Installer des avertisseurs de monoxyde de carbone", "details": "Un par étage et près de la porte du garage.", "why": "Garage attenant et chauffage au gaz.", "priority": 1, "category": "Sécurité", "who": "Propriétaire", "pages": [3], "quote": "Aucun avertisseur de monoxyde de carbone n'a été observé"},
        {"title": "Installer un garde-corps à l'escalier du sous-sol", "details": "", "why": "Côté ouvert sans protection.", "priority": 1, "category": "Sécurité", "who": "Menuisier", "pages": [3], "quote": "Le garde-corps de l'escalier du sous-sol est absent du côté ouvert"},
        {"title": "Recoller le solin de la cheminée", "details": "", "why": "Solin décollé, risque d'infiltration.", "priority": 2, "category": "Toiture", "who": "Couvreur", "pages": [4], "quote": "Le solin de la cheminée est décollé : risque d'infiltration d'eau"},
        {"title": "Planifier le remplacement de la toiture", "details": "D'ici deux ans ; demander trois soumissions.", "why": "Bardeaux en fin de vie, plusieurs soulevés.", "priority": 2, "category": "Toiture", "who": "Couvreur", "pages": [4], "quote": "Les bardeaux d'asphalte sont en fin de vie utile"},
        {"title": "Vérifier le drain de fondation côté nord", "details": "Inspection par caméra et correction du nivellement.", "why": "Humidité et efflorescence au bas du mur.", "priority": 2, "category": "Fondation", "who": "Entrepreneur en drainage", "pages": [5], "quote": "Traces d'humidité et d'efflorescence au bas du mur de fondation côté nord"},
        {"title": "Refaire le calfeutrage des fenêtres de la façade", "details": "", "why": "Calfeutrage fissuré.", "priority": 4, "category": "Enveloppe", "who": "Entrepreneur", "pages": [6], "quote": "Le calfeutrage des fenêtres de la façade est fissuré"},
        {"title": "Teindre la terrasse en bois traité", "details": "", "why": "Pas de teinture depuis plusieurs années.", "priority": 4, "category": "Extérieur", "who": "Propriétaire", "pages": [6], "quote": "La terrasse en bois traité n'a pas été teinte depuis plusieurs années"},
    ]},
    "Manuel VRC": {"maintenance": [
        {"title": "Nettoyer les filtres de l'échangeur d'air", "details": "À l'aspirateur.", "every_n": 2, "unit": "month", "pages": [2], "quote": "Nettoyer les filtres tous les deux mois avec un aspirateur"},
        {"title": "Remplacer les filtres de l'échangeur d'air", "details": "", "every_n": 1, "unit": "year", "pages": [2], "quote": "Remplacer les filtres une fois par année"},
        {"title": "Nettoyer le noyau de l'échangeur d'air", "details": "À l'eau tiède.", "every_n": 1, "unit": "year", "pages": [2], "quote": "Une fois par année, nettoyer le noyau à l'eau tiède"},
    ], "warranty": [{"coverage": "Noyau : 5 ans ; autres pièces : 2 ans.", "years": 5, "pages": [3], "quote": "Le noyau est garanti 5 ans contre les défauts de fabrication"}]},
    "Guide chauffe-eau": {"maintenance": [
        {"title": "Vidanger partiellement le chauffe-eau", "details": "Pour éliminer les dépôts.", "every_n": 1, "unit": "year", "pages": [2], "quote": "Vidanger partiellement le réservoir une fois par année"},
        {"title": "Vérifier la soupape de sûreté du chauffe-eau", "details": "", "every_n": 1, "unit": "year", "pages": [2], "quote": "Vérifier la soupape de sûreté une fois par année"},
    ], "warranty": [{"coverage": "Cuve : 6 ans ; éléments et thermostats : 1 an.", "years": 6, "pages": [3], "quote": "La cuve est garantie 6 ans"}]},
}


def build(root: Path) -> None:
    root = root.resolve()
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from homedesk import analyzer, indexer, llm
    from homedesk.app import create_app
    from homedesk.config import load_config, save_config

    make_pdf(root / "Rapports" / "Rapport d'inspection (démo).pdf", REPORT)
    make_pdf(root / "Manuels" / "Echangeur d'air" / "Manuel VRC (démo).pdf", VRC)
    make_pdf(root / "Manuels" / "Chauffe-eau" / "Guide chauffe-eau (démo).pdf", HEATER)
    (root / "Manuels" / "Chauffe-eau" / "Notes.txt").write_text("Installé dans la salle mécanique, sous-sol.", encoding="utf-8")

    cfg = load_config(root / "none.json", data_dir=str(root / "data"), manuals_dir=str(root / "Manuels"),
                      reports_dir=str(root / "Rapports"), house_name="12, rue des Érables (démo)",
                      house_details="Maison fictive · 1994 · gaz naturel", default_provider="ollama")
    save_config(cfg, root / "config.json")
    app = create_app(cfg, config_path=root / "config.json")
    con = app.homedesk_con
    indexer.index_all(con, cfg)

    def fake_chat(provider, cfg_, system, messages, model=None, json_mode=False, max_tokens=1500):
        msg = messages[-1]["content"]
        for key, val in FAKE.items():
            if key in msg:
                return json.dumps(val, ensure_ascii=False)
        return '{"items": []}'

    llm.chat = fake_chat
    lock = threading.RLock()
    analyzer.start(con, cfg, lock, scope="all", provider="ollama", model="llama3.1", lang="fr")
    while con.execute("SELECT status FROM analysis_runs ORDER BY id DESC").fetchone()["status"] == "running":
        time.sleep(0.05)

    # Accepter une partie des propositions ; en laisser à examiner
    props = [dict(r) for r in con.execute("SELECT id, kind, data FROM proposals ORDER BY id")]
    keep_pending = {"Planifier le remplacement de la toiture", "Teindre la terrasse en bois traité", "Nettoyer le noyau de l'échangeur d'air"}
    for p in props:
        title = json.loads(p["data"]).get("title", "")
        if p["kind"] == "warranty" or title in keep_pending:
            continue
        analyzer.accept(con, lock, p["id"])
    con.execute("UPDATE equipment SET purchase_date='2022-05-14', brand_model='Modèle fictif VR-200', category='Chauffage et air' WHERE folder=\"Echangeur d'air\"")
    con.execute("UPDATE equipment SET install_date='2021-09-02', brand_model='60 gallons', category='Eau' WHERE folder='Chauffe-eau'")
    w = next(p for p in props if p["kind"] == "warranty" and "Noyau" in p["data"])
    analyzer.accept(con, lock, w["id"])

    # Avancement, entrepreneurs, soumissions et dépenses fictifs
    a1 = con.execute("SELECT id FROM actions WHERE title LIKE 'Installer des avertisseurs%'").fetchone()["id"]
    con.execute("UPDATE actions SET status='done', done_at=? WHERE id=?", (date.today().isoformat(), a1))
    a2 = con.execute("SELECT id FROM actions WHERE title LIKE 'Faire corriger le panneau%'").fetchone()["id"]
    con.execute("UPDATE actions SET status='quoting', budget=2500, due_date=? WHERE id=?", ((date.today() + timedelta(days=20)).isoformat(), a2))
    con.execute("UPDATE actions SET questions=? WHERE id=?", ("Réparer ou remplacer le panneau ?\nLa rouille vient-elle d'une infiltration par le mât ?", a2))
    for name, trade, rbq, other, checked in [
        ("Électricité Exemple inc. (fictif)", "Maître électricien", "0000-0000-01", "CMEQ", date.today().isoformat()),
        ("Toitures Démo (fictif)", "Couvreur", "0000-0000-02", "", ""),
        ("Drainage Modèle (fictif)", "Drain de fondation", "", "", ""),
    ]:
        con.execute("INSERT INTO contractors(name, trade, rbq_license, other_license, license_checked) VALUES(?,?,?,?,?)",
                    (name, trade, rbq, other, checked))
    con.execute("INSERT INTO quotes(action_id, contractor_id, amount, received_date, delay, chosen) VALUES(?,1,2180,?, '2 semaines', 1)", (a2, date.today().isoformat()))
    con.execute("INSERT INTO quotes(action_id, company, amount, received_date, delay) VALUES(?, 'Électricien B (fictif)', 2640, ?, 'Janvier')", (a2, date.today().isoformat()))
    con.execute("INSERT INTO expenses(date, amount, category, description, action_id) VALUES(?, 89.97, 'Sécurité', 'Avertisseurs de CO (3)', ?)", (date.today().isoformat(), a1))
    con.execute("INSERT INTO action_log(action_id, text) VALUES(?, '2 soumissions reçues')", (a2,))
    con.commit()
    print("Démo prête :", root)


if __name__ == "__main__":
    build(Path(sys.argv[1] if len(sys.argv) > 1 else "demo"))
