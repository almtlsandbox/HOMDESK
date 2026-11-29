from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

import json
import time

from homedesk import analyzer, assistant, indexer, llm, profile
from homedesk.app import create_app
from homedesk.config import load_config
from homedesk.seed import add_interval


def make_pdf(path: Path, pages: list[str]) -> None:
    """Petit PDF texte valide, sans dépendance."""
    objs = []
    kids = []
    n = len(pages)
    # 1 catalog, 2 pages, 3 font, puis page/contents par page
    for i, text in enumerate(pages):
        page_id, cont_id = 4 + 2 * i, 5 + 2 * i
        kids.append(f"{page_id} 0 R")
        stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode("latin-1")
        objs.append((page_id, f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {cont_id} 0 R /Resources << /Font << /F1 3 0 R >> >> >>".encode()))
        objs.append((cont_id, b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream"))
    head = [
        (1, b"<< /Type /Catalog /Pages 2 0 R >>"),
        (2, f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {n} >>".encode()),
        (3, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"),
    ]
    allobjs = sorted(head + objs)
    out = bytearray(b"%PDF-1.4\n")
    offsets = {}
    for oid, body in allobjs:
        offsets[oid] = len(out)
        out += f"{oid} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    size = max(offsets) + 1
    out += f"xref\n0 {size}\n0000000000 65535 f \n".encode()
    for i in range(1, size):
        out += f"{offsets[i]:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {size} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    path.write_bytes(bytes(out))


SAMPLE_PROFILE = {
    "format": "homedesk-profile", "version": 1, "house": {"name": "Maison test", "details": "1990"},
    "equipment": [{"folder": "Echangeur Air", "name": "Échangeur d'air", "category": "Air"}],
    "actions": [
        {"num": 2, "priority": 1, "title": "Analyser la vermiculite", "status": "todo", "refs": []},
        {"num": 3, "priority": 1, "title": "Maître électricien : panneau", "status": "todo", "depends_on": [2],
         "refs": [{"src": "reports", "file": "Rapport inspection.pdf", "pages": "34", "label": "Panneau"}],
         "log": [{"date": "2026-03-02", "text": "Constat"}]},
    ],
    "maintenance": [{"title": "Aspirer les filtres", "every_n": 3, "unit": "month", "next_due": "2026-12-15",
                     "equipment_folder": "Echangeur Air", "refs": []}],
    "contractors": [{"name": "Fosses Exemple", "trade": "Fosse"}],
}


def _make_house(tmp_path):
    manuals = tmp_path / "Manuels"
    reports = tmp_path / "Rapports"
    (manuals / "Echangeur Air").mkdir(parents=True)
    (manuals / "Clim").mkdir()
    reports.mkdir()
    make_pdf(manuals / "Echangeur Air" / "guide.pdf",
             ["Introduction au ventilateur", "Nettoyer les filtres quatre fois par annee avec un aspirateur"])
    make_pdf(manuals / "Clim" / "ELD_Manuel_Utilisateur_FR.pdf", ["Le filtre devrait etre nettoye aux trois mois. Garantie de cinq ans sur le compresseur."])
    (manuals / "Echangeur Air" / "Utile.txt").write_text("Prise d'air extérieure côté nord", encoding="utf-8")
    (manuals / "Echangeur Air" / "photo.jpg").write_bytes(b"\xff\xd8\xff")
    make_pdf(reports / "Rapport inspection.pdf", [f"page {i}" for i in range(1, 34)] + ["Panneau electrique rouille"])
    return manuals, reports


def _app(tmp_path, seed_file=""):
    manuals, reports = _make_house(tmp_path)
    cfg = load_config(Path(tmp_path / "none.json"), data_dir=str(tmp_path / "data"),
                      manuals_dir=str(manuals), reports_dir=str(reports), seed_file=seed_file)
    app = create_app(cfg, config_path=tmp_path / "config.json")
    indexer.index_all(app.homedesk_con, cfg)
    return app, cfg, app.test_client()


@pytest.fixture()
def empty(tmp_path):
    return _app(tmp_path)


@pytest.fixture()
def env(tmp_path):
    seed = tmp_path / "seed.json"
    seed.write_text(json.dumps(SAMPLE_PROFILE), encoding="utf-8")
    return _app(tmp_path, str(seed))


def test_add_interval_month_end():
    assert add_interval(date(2026, 1, 31), 1, "month") == date(2026, 2, 28)
    assert add_interval(date(2026, 11, 29), 1, "year") == date(2027, 11, 29)
    assert add_interval(date(2026, 1, 1), 2, "week") == date(2026, 1, 15)


def test_starts_empty(empty):
    _, _, c = empty
    assert c.get("/api/actions").get_json() == []
    assert c.get("/api/maintenance").get_json() == []
    d = c.get("/api/dashboard").get_json()
    assert d["setup"]["actions"] == 0 and d["setup"]["documents"] > 0
    # les dossiers deviennent des équipements
    names = {e["folder"] for e in c.get("/api/equipment").get_json()}
    assert {"Echangeur Air", "Clim"} <= names


def test_seed_profile_loaded(env):
    app, cfg, c = env
    acts = c.get("/api/actions").get_json()
    assert [a["num"] for a in acts] == [2, 3]
    assert cfg.house_name == "Maison test"
    eq = c.get("/api/equipment").get_json()
    vrc = next(e for e in eq if e["folder"] == "Echangeur Air")
    assert vrc["name"] == "Échangeur d'air" and vrc["manuals"] == 1 and vrc["photos"] == 1
    m = c.get("/api/maintenance").get_json()[0]
    assert m["equipment_id"] == vrc["id"]


def test_export_import_roundtrip(env, tmp_path):
    app, _, c = env
    data = json.loads(c.get("/api/export").data)
    assert data["format"] == "homedesk-profile" and len(data["actions"]) == 2
    assert data["actions"][1]["depends_on"] == [2]
    # réimporter ne crée pas de doublons
    assert c.post("/api/import", json=data).get_json()["actions"] == 0
    assert c.post("/api/import", json={"format": "autre"}).status_code == 400


def test_index_and_search(env):
    app, cfg, c = env
    hits = indexer.search(app.homedesk_con, "nettoyer filtres échangeur")
    assert hits and hits[0]["filename"] == "guide.pdf" and hits[0]["page"] == 2
    # réindexation incrémentale : rien de nouveau
    stats = indexer.index_source(app.homedesk_con, "manuals", cfg.manuals_dir)
    assert stats["indexed"] == 0 and stats["skipped"] == stats["found"]


def test_refs_resolve_to_pages(env):
    _, _, c = env
    a3 = next(a for a in c.get("/api/actions").get_json() if a["num"] == 3)
    d = c.get(f"/api/actions/{a3['id']}").get_json()
    r33 = d["refs"][0]
    assert r33["found"] and r33["first_page"] == 34
    f = c.get(f"/api/documents/{r33['doc_id']}/file")
    assert f.status_code == 200 and f.data.startswith(b"%PDF")


def test_document_path_traversal_blocked(env):
    app, _, c = env
    app.homedesk_con.execute("INSERT INTO documents(source, rel_path, filename, kind) VALUES('manuals','../../etc/passwd','passwd','other')")
    app.homedesk_con.commit()
    did = app.homedesk_con.execute("SELECT id FROM documents WHERE filename='passwd'").fetchone()[0]
    assert c.get(f"/api/documents/{did}/file").status_code == 404


def test_maintenance_done_advances(env):
    _, _, c = env
    m = next(x for x in c.get("/api/maintenance").get_json() if x["unit"] == "month" and x["every_n"] == 3)  # profil
    r = c.post(f"/api/maintenance/{m['id']}/done", json={"date": "2026-12-01"}).get_json()
    assert r["next_due"] == "2027-03-01"


def test_action_status_and_quotes(env):
    _, _, c = env
    a = next(x for x in c.get("/api/actions").get_json() if x["num"] == 3)
    d = c.put(f"/api/actions/{a['id']}", json={"status": "done"}).get_json()
    assert d["status"] == "done" and d["done_at"]
    assert any("done" in l["text"] for l in d["log"])
    q = c.post("/api/quotes", json={"action_id": a["id"], "company": "Électricien A", "amount": "1200"}).get_json()
    c.put(f"/api/quotes/{q['id']}", json={"chosen": 1})
    s = c.get("/api/costs/summary").get_json()
    assert s["chosen_quotes"][0]["amount"] == 1200


def test_ics_and_dashboard(env):
    _, _, c = env
    r = c.get("/calendar.ics")
    assert r.status_code == 200 and b"BEGIN:VCALENDAR" in r.data and b"BEGIN:VEVENT" in r.data
    d = c.get("/api/dashboard?lang=en").get_json()
    assert d["counts"]["1"]["open"] == 2 and d["tips"]


def test_config_hides_keys(env, tmp_path):
    _, _, c = env
    c.put("/api/config", json={"anthropic_api_key": "sk-secret", "house_name": "Test"})
    pub = c.get("/api/config").get_json()
    assert pub["anthropic_api_key"] is True and "sk-secret" not in str(pub)
    # renvoyer « True » ne doit pas écraser la clé
    c.put("/api/config", json={"anthropic_api_key": True})
    assert c.application.config["HD"].anthropic_api_key == "sk-secret"


def test_assistant_search_and_llm(env, monkeypatch):
    app, cfg, _ = env
    r = assistant.answer(app.homedesk_con, cfg, "filtres échangeur", provider="search")
    assert r["sources"] and r["sources"][0]["page"] == 2

    seen = {}

    def fake_chat(provider, cfg_, system, messages, model=None):
        seen["system"], seen["msg"] = system, messages[-1]["content"]
        return "Quatre fois par année [1]."

    monkeypatch.setattr(llm, "chat", fake_chat)
    r = assistant.answer(app.homedesk_con, cfg, "How often clean the filters?", provider="ollama", lang="en")
    assert r["answer"].startswith("Quatre") and "English" in seen["system"]
    assert "EXTRAITS" in seen["msg"] and "FICHE DE LA MAISON" in seen["msg"]


def test_llm_error_reported(env, monkeypatch):
    app, cfg, _ = env
    cfg.ollama_url = "http://127.0.0.1:9"  # port fermé
    r = assistant.answer(app.homedesk_con, cfg, "filtres", provider="ollama")
    assert r["error"] and r["sources"]


def test_quote_verification():
    page = "Le filtre devrait être nettoyé aux trois (3) mois. Si l'appareil est dans un endroit poussiéreux"
    assert analyzer.quote_found("Le filtre devrait etre nettoye aux trois (3) mois", page)
    assert not analyzer.quote_found("Remplacer le compresseur chaque année sans faute", page)
    assert analyzer.parse_json('```json\n{"items": [{"title": "x"}]}\n```')["items"][0]["title"] == "x"


def _wait(c, timeout=10):
    for _ in range(int(timeout * 20)):
        r = c.get("/api/analyze").get_json()["run"]
        if r and r["status"] != "running":
            return r
        time.sleep(0.05)
    raise AssertionError("analyse trop longue")


def test_analysis_proposes_and_accepts(empty, monkeypatch):
    app, cfg, c = empty

    def fake_chat(provider, cfg_, system, messages, model=None, json_mode=False, max_tokens=1500):
        msg = messages[-1]["content"]
        if "Rapport inspection" in msg:
            return json.dumps({"items": [
                {"title": "Faire corriger le panneau électrique", "details": "Maître électricien", "why": "Rouille",
                 "priority": 1, "category": "Électricité", "who": "Électricien", "pages": [34],
                 "quote": "Panneau electrique rouille"},
                {"title": "Inventé", "priority": 2, "pages": [3], "quote": "phrase qui n'existe nulle part dans le texte"},
            ]})
        if "guide.pdf" in msg:
            return json.dumps({"maintenance": [{"title": "Nettoyer les filtres", "every_n": 3, "unit": "month",
                                                "pages": [2], "quote": "Nettoyer les filtres quatre fois par annee"}],
                               "warranty": []})
        return json.dumps({"maintenance": [], "warranty": [{"coverage": "Garantie de 5 ans sur le compresseur", "years": 5, "pages": [1], "quote": ""}]})

    monkeypatch.setattr(llm, "chat", fake_chat)
    assert c.post("/api/analyze", json={"scope": "reports", "provider": "search"}).status_code == 400
    assert c.post("/api/analyze", json={"scope": "all", "provider": "ollama"}).status_code == 202
    run = _wait(c)
    assert run["status"] == "done" and run["proposals"] == 4
    props = c.get("/api/proposals").get_json()
    act = next(p for p in props if p["data"]["title"].startswith("Faire corriger"))
    fake = next(p for p in props if p["data"]["title"] == "Inventé")
    assert act["verified"] == 1 and act["pages"] == "34"
    assert fake["verified"] == 0
    # accepter crée l'action avec la référence à la page
    r = c.post(f"/api/proposals/{act['id']}/accept", json={}).get_json()
    a = c.get(f"/api/actions/{r['id']}").get_json()
    assert a["priority"] == 1 and a["refs"][0]["first_page"] == 34 and a["refs"][0]["found"]
    # entretien : lié à l'équipement du dossier
    m = next(p for p in props if p["kind"] == "maintenance")
    c.post(f"/api/proposals/{m['id']}/accept", json={"data": {"every_n": 4}})
    task = c.get("/api/maintenance").get_json()[0]
    assert task["every_n"] == 4 and task["equipment"] == "Echangeur Air"
    # garantie : la date de fin se calcule à partir de la date d'achat
    w = next(p for p in props if p["kind"] == "warranty")
    eq_id = w["equipment_id"]
    c.put(f"/api/equipment/{eq_id}", json={"purchase_date": "2024-06-01"})
    c.post(f"/api/proposals/{w['id']}/accept", json={})
    e = c.get(f"/api/equipment/{eq_id}").get_json()
    assert e["warranty_end"] == "2029-06-01" and "5 ans" in e["warranty_terms"]
    c.post(f"/api/proposals/{fake['id']}/reject")
    assert c.get("/api/proposals").get_json() == []
    # deuxième analyse : documents inchangés, rien à refaire
    assert c.get("/api/analyze").get_json()["todo_steps"] == {"reports": 0, "manuals": 0}


def test_duplicate_flagged(env, monkeypatch):
    app, cfg, c = env
    monkeypatch.setattr(llm, "chat", lambda *a, **k: json.dumps({"items": [
        {"title": "Maître électricien : vérifier le panneau", "priority": 1, "pages": [34], "quote": "Panneau electrique rouille"}]}))
    c.post("/api/analyze", json={"scope": "reports", "provider": "anthropic"})
    _wait(c)
    p = c.get("/api/proposals").get_json()[0]
    assert p["duplicate_of"] == "#3"


def test_free_port_skips_busy_port():
    import socket
    from homedesk.__main__ import free_port, port_in_use
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    busy = srv.getsockname()[1]
    try:
        assert port_in_use("127.0.0.1", busy)
        assert free_port("127.0.0.1", busy) != busy
    finally:
        srv.close()
