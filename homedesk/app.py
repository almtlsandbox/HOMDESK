"""Serveur web de HomeDesk (Flask)."""
from __future__ import annotations

import json
import logging
import mimetypes
import threading
from datetime import date, timedelta
from pathlib import Path

from flask import Flask, Response, abort, jsonify, request, send_file, send_from_directory

from . import __version__, analyzer, assistant, ics, indexer, llm, profile
from .config import Config, load_config, save_config
from .db import connect, init_db, row, rows
from .seed import add_interval, seed
from .tips import TIPS

STATIC = Path(__file__).resolve().parent.parent / "static"
log = logging.getLogger("homedesk")

EDITABLE = {
    "equipment": ["name", "category", "brand_model", "location", "install_date", "purchase_date",
                  "warranty_end", "warranty_terms", "supplier", "notes", "folder"],
    "actions": ["num", "priority", "category", "title", "details", "why", "who", "status", "due_date",
                "budget", "refs", "depends_on", "equipment_id", "questions", "done_at"],
    "contractors": ["name", "trade", "phone", "email", "website", "rbq_license", "other_license",
                    "license_checked", "rating", "notes"],
    "quotes": ["action_id", "contractor_id", "company", "amount", "received_date", "delay", "chosen", "notes"],
    "expenses": ["date", "amount", "category", "description", "action_id", "contractor_id", "equipment_id"],
    "maintenance": ["title", "details", "equipment_id", "every_n", "unit", "next_due", "last_done", "refs", "active"],
}
JSON_FIELDS = {"refs", "depends_on"}
SETTINGS = ["manuals_dir", "reports_dir", "house_name", "house_details", "default_provider",
            "ollama_url", "ollama_model", "lmstudio_url", "lmstudio_model", "anthropic_api_key",
            "anthropic_model", "openai_api_key", "openai_model", "llm_timeout"]


def create_app(cfg: Config | None = None, config_path: Path | None = None) -> Flask:
    cfg = cfg or load_config()
    app = Flask(__name__, static_folder=None)
    app.config["HD"] = cfg
    con = connect(cfg.db_path)
    init_db(con)
    seed(con, cfg)
    lock = threading.RLock()
    state = {"indexing": False, "last_index": None, "progress": None}

    def progress(source, done, total, current):
        state["progress"] = {"source": source, "done": done, "total": total, "current": current}
    local = threading.local()

    def db():
        """Connexion propre au fil d'exécution de la requête (jamais partagée entre fils)."""
        c = getattr(local, "con", None)
        if c is None:
            c = local.con = connect(cfg.db_path)
        return c

    # ---------- utilitaires ----------
    def body() -> dict:
        return request.get_json(silent=True) or {}

    def clean_fields(table: str, data: dict) -> dict:
        out = {}
        for k in EDITABLE[table]:
            if k in data:
                v = data[k]
                if k in JSON_FIELDS and not isinstance(v, str):
                    v = json.dumps(v, ensure_ascii=False)
                if v == "" and k in ("budget", "amount", "rating", "equipment_id", "contractor_id", "action_id"):
                    v = None
                out[k] = v
        return out

    def insert(table: str, data: dict) -> int:
        f = clean_fields(table, data)
        if not f:
            abort(400, "aucun champ")
        with lock:
            cur = db().execute(f"INSERT INTO {table}({','.join(f)}) VALUES({','.join('?' * len(f))})", list(f.values()))
            db().commit()
            return cur.lastrowid

    def update(table: str, id_: int, data: dict) -> None:
        f = clean_fields(table, data)
        if not f:
            return
        with lock:
            cur = db().execute(f"UPDATE {table} SET {','.join(k + '=?' for k in f)} WHERE id=?", [*f.values(), id_])
            db().commit()
            if cur.rowcount == 0:
                abort(404)

    def delete(table: str, id_: int) -> None:
        with lock:
            db().execute(f"DELETE FROM {table} WHERE id=?", (id_,))
            db().commit()

    def decode(r: dict | None) -> dict | None:
        if r is None:
            return None
        for k in JSON_FIELDS:
            if k in r and isinstance(r[k], str):
                try:
                    r[k] = json.loads(r[k] or "[]")
                except json.JSONDecodeError:
                    r[k] = []
        return r

    def resolve_refs(refs: list[dict]) -> list[dict]:
        out = []
        for ref in refs:
            src, f = ref.get("src", "reports"), ref.get("file", "")
            d = row(db().execute(
                "SELECT id, filename, rel_path, kind, pages FROM documents WHERE source=? AND (rel_path=? OR filename=?) LIMIT 1",
                (src, f, f.split("/")[-1])))
            first = None
            for tok in str(ref.get("pages", "")).replace("-", ",").split(","):
                if tok.strip().isdigit():
                    first = int(tok.strip())
                    break
            out.append({**ref, "doc_id": d["id"] if d else None, "kind": d["kind"] if d else None,
                        "first_page": first, "found": bool(d)})
        return out

    # ---------- pages ----------
    @app.get("/")
    def index():
        return send_from_directory(STATIC, "index.html")

    @app.get("/static/<path:p>")
    def static_files(p):
        return send_from_directory(STATIC, p)

    # ---------- réglages ----------
    @app.get("/api/config")
    def get_config():
        return jsonify({**cfg.public(), "version": __version__, "providers": llm.PROVIDERS,
                        "indexing": state["indexing"], "last_index": state["last_index"]})

    @app.put("/api/config")
    def put_config():
        data = body()
        for k in SETTINGS:
            if k in data:
                if k.endswith("api_key") and data[k] in (True, None):
                    continue  # « clé déjà définie » : ne pas écraser
                setattr(cfg, k, int(data[k]) if k == "llm_timeout" else data[k])
        save_config(cfg, config_path)
        return jsonify(cfg.public())

    # ---------- tableau de bord ----------
    @app.get("/api/dashboard")
    def dashboard():
        lang = request.args.get("lang", "fr")
        today = date.today()
        c = db()
        counts = {r["priority"]: {"open": r["open"], "total": r["total"]} for r in c.execute(
            "SELECT priority, SUM(status!='done') AS open, COUNT(*) AS total FROM actions GROUP BY priority")}
        done = c.execute("SELECT COUNT(*) FROM actions WHERE status='done'").fetchone()[0]
        total = c.execute("SELECT COUNT(*) FROM actions").fetchone()[0]
        urgent = [decode(r) for r in rows(c.execute(
            "SELECT * FROM actions WHERE status!='done' ORDER BY priority, CASE status WHEN 'blocked' THEN 1 ELSE 0 END, num LIMIT 6"))]
        for a in urgent:
            a["refs"] = resolve_refs(a["refs"])
        upcoming = ics.events(c, today - timedelta(days=0), today + timedelta(days=45))[:10]
        overdue = rows(c.execute("SELECT id, title, next_due FROM maintenance WHERE active=1 AND next_due < ? ORDER BY next_due",
                                 (today.isoformat(),)))
        spent = c.execute("SELECT COALESCE(SUM(amount),0) FROM expenses WHERE substr(date,1,4)=?", (str(today.year),)).fetchone()[0]
        budget = c.execute("SELECT COALESCE(SUM(budget),0) FROM actions WHERE status!='done'").fetchone()[0]
        no_budget = c.execute("SELECT COUNT(*) FROM actions WHERE status!='done' AND budget IS NULL AND priority<=2").fetchone()[0]
        no_warranty = c.execute("SELECT COUNT(*) FROM equipment WHERE warranty_end=''").fetchone()[0]
        expiring = rows(c.execute("SELECT id, name, warranty_end FROM equipment WHERE warranty_end!='' AND warranty_end BETWEEN ? AND ? ORDER BY warranty_end",
                                  (today.isoformat(), (today + timedelta(days=120)).isoformat())))
        docs = c.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
        return jsonify({
            "today": today.isoformat(), "counts": counts, "done": done, "total": total, "urgent": urgent,
            "upcoming": upcoming, "overdue": overdue, "spent_year": spent, "budget_open": budget,
            "no_budget": no_budget, "no_warranty": no_warranty, "warranty_expiring": expiring,
            "tips": TIPS.get(lang, TIPS["fr"]).get(today.month, []),
            "setup": {"manuals_dir": bool(cfg.manuals_dir), "reports_dir": bool(cfg.reports_dir),
                      "documents": docs, "actions": total,
                      "pending": c.execute("SELECT COUNT(*) FROM proposals WHERE status='pending'").fetchone()[0],
                      "analyzed": c.execute("SELECT COUNT(*) FROM analysis_runs WHERE status='done'").fetchone()[0]},
            "contractors": rows(c.execute("SELECT id, name, trade, notes FROM contractors ORDER BY id LIMIT 4")),
            "documents": docs, "house": {"name": cfg.house_name, "details": cfg.house_details},
        })

    # ---------- actions ----------
    @app.get("/api/actions")
    def list_actions():
        sql, args = "SELECT a.*, e.name AS equipment, (SELECT COUNT(*) FROM quotes q WHERE q.action_id=a.id) AS quotes FROM actions a LEFT JOIN equipment e ON e.id=a.equipment_id WHERE 1=1", []
        if request.args.get("priority"):
            sql += " AND a.priority=?"
            args.append(int(request.args["priority"]))
        if request.args.get("status"):
            sql += " AND a.status=?"
            args.append(request.args["status"])
        if request.args.get("open"):
            sql += " AND a.status!='done'"
        sql += " ORDER BY a.priority, a.num"
        return jsonify([decode(r) for r in rows(db().execute(sql, args))])

    @app.get("/api/actions/<int:id_>")
    def get_action(id_):
        a = decode(row(db().execute("SELECT a.*, e.name AS equipment FROM actions a LEFT JOIN equipment e ON e.id=a.equipment_id WHERE a.id=?", (id_,))))
        if not a:
            abort(404)
        a["refs"] = resolve_refs(a["refs"])
        a["log"] = rows(db().execute("SELECT * FROM action_log WHERE action_id=? ORDER BY date, id", (id_,)))
        a["quotes"] = rows(db().execute("SELECT q.*, c.name AS contractor, c.rbq_license, c.other_license, c.license_checked FROM quotes q LEFT JOIN contractors c ON c.id=q.contractor_id WHERE action_id=? ORDER BY q.id", (id_,)))
        a["expenses"] = rows(db().execute("SELECT * FROM expenses WHERE action_id=? ORDER BY date", (id_,)))
        a["paid"] = sum(x["amount"] or 0 for x in a["expenses"])
        deps = a["depends_on"] or []
        a["dependencies"] = rows(db().execute(
            f"SELECT id, num, title, status FROM actions WHERE num IN ({','.join('?' * len(deps))})", deps)) if deps else []
        a["blocks"] = [r for r in rows(db().execute("SELECT id, num, title, status, depends_on FROM actions"))
                       if a["num"] in json.loads(r.pop("depends_on") or "[]")]
        return jsonify(a)

    @app.post("/api/actions")
    def create_action():
        data = body()
        if not data.get("num"):
            data["num"] = (db().execute("SELECT COALESCE(MAX(num),0)+1 FROM actions").fetchone()[0])
        new = insert("actions", data)
        db().execute("INSERT INTO action_log(action_id, text) VALUES(?,?)", (new, data.get("log_text", "Créée")))
        db().commit()
        return jsonify({"id": new}), 201

    @app.put("/api/actions/<int:id_>")
    def put_action(id_):
        data = body()
        old = row(db().execute("SELECT status FROM actions WHERE id=?", (id_,)))
        if not old:
            abort(404)
        if data.get("status") == "done" and old["status"] != "done":
            data["done_at"] = date.today().isoformat()
        update("actions", id_, data)
        if "status" in data and data["status"] != old["status"]:
            db().execute("INSERT INTO action_log(action_id, text) VALUES(?,?)",
                         (id_, f"Statut : {old['status']} → {data['status']}"))
            db().commit()
        return get_action(id_)

    @app.delete("/api/actions/<int:id_>")
    def del_action(id_):
        delete("actions", id_)
        return "", 204

    @app.post("/api/actions/<int:id_>/log")
    def add_log(id_):
        text = (body().get("text") or "").strip()
        if not text:
            abort(400)
        db().execute("INSERT INTO action_log(action_id, date, text) VALUES(?,?,?)",
                     (id_, body().get("date") or date.today().isoformat(), text))
        db().commit()
        return jsonify({"ok": True}), 201

    # ---------- CRUD générique ----------
    def crud(table: str, order: str):
        def lst():
            return jsonify([decode(r) for r in rows(db().execute(f"SELECT * FROM {table} ORDER BY {order}"))])

        def one(id_):
            r = decode(row(db().execute(f"SELECT * FROM {table} WHERE id=?", (id_,))))
            return jsonify(r) if r else abort(404)

        def create():
            return jsonify({"id": insert(table, body())}), 201

        def put(id_):
            update(table, id_, body())
            return one(id_)

        def rm(id_):
            delete(table, id_)
            return "", 204

        app.add_url_rule(f"/api/{table}", f"{table}_list", lst, methods=["GET"])
        app.add_url_rule(f"/api/{table}/<int:id_>", f"{table}_one", one, methods=["GET"])
        app.add_url_rule(f"/api/{table}", f"{table}_create", create, methods=["POST"])
        app.add_url_rule(f"/api/{table}/<int:id_>", f"{table}_put", put, methods=["PUT"])
        app.add_url_rule(f"/api/{table}/<int:id_>", f"{table}_rm", rm, methods=["DELETE"])

    crud("contractors", "name")
    crud("quotes", "id")
    crud("expenses", "date DESC, id DESC")

    # ---------- équipements ----------
    @app.get("/api/equipment")
    def list_equipment():
        r = rows(db().execute("""
            SELECT e.*,
              (SELECT COUNT(*) FROM documents d WHERE d.equipment_id=e.id AND d.kind='pdf') AS manuals,
              (SELECT COUNT(*) FROM documents d WHERE d.equipment_id=e.id AND d.kind='image') AS photos,
              (SELECT COUNT(*) FROM documents d WHERE d.equipment_id=e.id) AS files,
              (SELECT MIN(next_due) FROM maintenance m WHERE m.equipment_id=e.id AND m.active=1) AS next_due,
              (SELECT title FROM maintenance m WHERE m.equipment_id=e.id AND m.active=1 ORDER BY next_due LIMIT 1) AS next_task
            FROM equipment e ORDER BY e.category, e.name"""))
        return jsonify(r)

    @app.get("/api/equipment/<int:id_>")
    def get_equipment(id_):
        e = row(db().execute("SELECT * FROM equipment WHERE id=?", (id_,)))
        if not e:
            abort(404)
        e["documents"] = rows(db().execute("SELECT id, filename, rel_path, kind, pages, size, indexed_chars FROM documents WHERE equipment_id=? ORDER BY kind, filename", (id_,)))
        e["maintenance"] = [decode(r) for r in rows(db().execute("SELECT * FROM maintenance WHERE equipment_id=? ORDER BY next_due", (id_,)))]
        e["actions"] = rows(db().execute("SELECT id, num, priority, title, status FROM actions WHERE equipment_id=? ORDER BY priority, num", (id_,)))
        e["expenses"] = rows(db().execute("SELECT * FROM expenses WHERE equipment_id=? ORDER BY date DESC", (id_,)))
        e["folder_path"] = str(Path(cfg.manuals_dir) / e["folder"]) if e["folder"] else ""
        return jsonify(e)

    @app.post("/api/equipment")
    def create_equipment():
        return jsonify({"id": insert("equipment", body())}), 201

    @app.put("/api/equipment/<int:id_>")
    def put_equipment(id_):
        update("equipment", id_, body())
        return get_equipment(id_)

    @app.delete("/api/equipment/<int:id_>")
    def del_equipment(id_):
        delete("equipment", id_)
        return "", 204

    # ---------- entretien ----------
    @app.get("/api/maintenance")
    def list_maintenance():
        r = [decode(x) for x in rows(db().execute(
            "SELECT m.*, e.name AS equipment FROM maintenance m LEFT JOIN equipment e ON e.id=m.equipment_id ORDER BY m.active DESC, m.next_due"))]
        for m in r:
            m["refs"] = resolve_refs(m["refs"])
        return jsonify(r)

    @app.post("/api/maintenance")
    def create_maintenance():
        data = body()
        data.setdefault("next_due", date.today().isoformat())
        return jsonify({"id": insert("maintenance", data)}), 201

    @app.put("/api/maintenance/<int:id_>")
    def put_maintenance(id_):
        update("maintenance", id_, body())
        return jsonify(decode(row(db().execute("SELECT * FROM maintenance WHERE id=?", (id_,)))))

    @app.delete("/api/maintenance/<int:id_>")
    def del_maintenance(id_):
        delete("maintenance", id_)
        return "", 204

    @app.post("/api/maintenance/<int:id_>/done")
    def maintenance_done(id_):
        m = row(db().execute("SELECT * FROM maintenance WHERE id=?", (id_,)))
        if not m:
            abort(404)
        when = date.fromisoformat(body().get("date") or date.today().isoformat())
        nxt = add_interval(when, m["every_n"], m["unit"])
        with lock:
            db().execute("UPDATE maintenance SET last_done=?, next_due=? WHERE id=?", (when.isoformat(), nxt.isoformat(), id_))
            db().execute("INSERT INTO maintenance_log(maintenance_id, date, note) VALUES(?,?,?)", (id_, when.isoformat(), body().get("note", "")))
            db().commit()
        return jsonify({"last_done": when.isoformat(), "next_due": nxt.isoformat()})

    @app.post("/api/maintenance/<int:id_>/snooze")
    def maintenance_snooze(id_):
        days = int(body().get("days", 7))
        m = row(db().execute("SELECT next_due FROM maintenance WHERE id=?", (id_,)))
        if not m:
            abort(404)
        base = max(date.fromisoformat(m["next_due"]), date.today())
        nxt = (base + timedelta(days=days)).isoformat()
        db().execute("UPDATE maintenance SET next_due=? WHERE id=?", (nxt, id_))
        db().commit()
        return jsonify({"next_due": nxt})

    @app.get("/api/maintenance/<int:id_>/log")
    def maintenance_log(id_):
        return jsonify(rows(db().execute("SELECT * FROM maintenance_log WHERE maintenance_id=? ORDER BY date DESC", (id_,))))

    # ---------- calendrier ----------
    @app.get("/api/calendar")
    def calendar():
        start = date.fromisoformat(request.args.get("from") or date.today().replace(day=1).isoformat())
        end = date.fromisoformat(request.args.get("to") or add_interval(start, 1, "month").isoformat())
        return jsonify(ics.events(db(), start, end))

    @app.get("/calendar.ics")
    def calendar_ics():
        return Response(ics.to_ics(db(), cfg.house_name), mimetype="text/calendar",
                        headers={"Content-Disposition": "attachment; filename=homedesk.ics"})

    # ---------- coûts ----------
    @app.get("/api/costs/summary")
    def costs_summary():
        c = db()
        by_prio = rows(c.execute("""SELECT priority, COUNT(*) AS actions, COALESCE(SUM(budget),0) AS budget,
                                   SUM(budget IS NULL) AS unbudgeted,
                                   COALESCE((SELECT SUM(x.amount) FROM expenses x JOIN actions a2 ON a2.id=x.action_id WHERE a2.priority=a.priority),0) AS spent
                                   FROM actions a GROUP BY priority ORDER BY priority"""))
        by_year = rows(c.execute("SELECT substr(date,1,4) AS year, SUM(amount) AS total FROM expenses GROUP BY year ORDER BY year"))
        by_cat = rows(c.execute("SELECT COALESCE(NULLIF(category,''),'—') AS category, SUM(amount) AS total FROM expenses GROUP BY 1 ORDER BY total DESC"))
        chosen = rows(c.execute("""SELECT a.num, a.title, q.amount, COALESCE(ct.name, q.company) AS company
                                  FROM quotes q JOIN actions a ON a.id=q.action_id LEFT JOIN contractors ct ON ct.id=q.contractor_id
                                  WHERE q.chosen=1 ORDER BY a.priority, a.num"""))
        return jsonify({"by_priority": by_prio, "by_year": by_year, "by_category": by_cat, "chosen_quotes": chosen})

    # ---------- documents ----------
    @app.get("/api/documents")
    def list_documents():
        sql = "SELECT d.id, d.source, d.rel_path, d.filename, d.folder, d.kind, d.pages, d.size, d.indexed_chars, d.equipment_id, e.name AS equipment FROM documents d LEFT JOIN equipment e ON e.id=d.equipment_id WHERE 1=1"
        args = []
        if request.args.get("source"):
            sql += " AND d.source=?"
            args.append(request.args["source"])
        if request.args.get("kind"):
            sql += " AND d.kind=?"
            args.append(request.args["kind"])
        sql += " ORDER BY d.source DESC, d.folder, d.filename"
        return jsonify(rows(db().execute(sql, args)))

    def doc_path(id_) -> tuple[Path, dict]:
        d = row(db().execute("SELECT * FROM documents WHERE id=?", (id_,)))
        if not d:
            abort(404)
        base = Path(cfg.manuals_dir if d["source"] == "manuals" else cfg.reports_dir).resolve()
        p = (base / d["rel_path"]).resolve()
        if base not in p.parents or not p.exists():  # pas de sortie du dossier
            abort(404)
        return p, d

    @app.get("/api/documents/<int:id_>/file")
    def doc_file(id_):
        p, d = doc_path(id_)
        mime = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
        return send_file(p, mimetype=mime, as_attachment=request.args.get("download") == "1", download_name=p.name)

    @app.get("/api/documents/<int:id_>/text")
    def doc_text(id_):
        page = request.args.get("page", type=int)
        sql, args = "SELECT page, text FROM chunks WHERE doc_id=?", [id_]
        if page:
            sql += " AND page=?"
            args.append(page)
        return jsonify(rows(db().execute(sql + " ORDER BY page", args)))

    @app.post("/api/index")
    def reindex():
        force = bool(body().get("force"))
        if state["indexing"]:
            return jsonify({"status": "busy", "error": "busy", "progress": state["progress"]}), 409

        def run():
            state["indexing"] = True
            c = connect(cfg.db_path)
            try:
                state["last_index"] = {"date": date.today().isoformat(), "results": indexer.index_all(c, cfg, force, progress)}
            finally:
                state["indexing"] = False
                state["progress"] = None
                c.close()

        if body().get("wait"):
            run()
            return jsonify(state["last_index"])
        threading.Thread(target=run, daemon=True).start()
        return jsonify({"status": "started"}), 202

    @app.get("/api/index")
    def index_status():
        return jsonify({"indexing": state["indexing"], "last_index": state["last_index"], "progress": state["progress"]})

    # ---------- recherche et assistant ----------
    @app.get("/api/search")
    def search():
        q = request.args.get("q", "")
        hits = indexer.search(db(), q, limit=int(request.args.get("limit", 20)))
        for h in hits:
            h.pop("text", None)
        eq = rows(db().execute("SELECT id, name, category FROM equipment WHERE name LIKE ? OR brand_model LIKE ? LIMIT 5", (f"%{q}%", f"%{q}%")))
        ac = rows(db().execute("SELECT id, num, title, priority FROM actions WHERE title LIKE ? OR details LIKE ? LIMIT 5", (f"%{q}%", f"%{q}%")))
        return jsonify({"documents": hits, "equipment": eq, "actions": ac})

    @app.post("/api/ask")
    def ask():
        data = body()
        q = (data.get("question") or "").strip()
        if not q:
            abort(400)
        res = assistant.answer(db(), cfg, q, provider=data.get("provider"), model=data.get("model"),
                               lang=data.get("lang", "fr"), equipment_id=data.get("equipment_id"),
                               history=data.get("history"))
        return jsonify(res)

    # ---------- analyse IA ----------
    def run_row(run_id=None):
        sql = "SELECT * FROM analysis_runs " + ("WHERE id=?" if run_id else "ORDER BY id DESC LIMIT 1")
        return row(db().execute(sql, (run_id,) if run_id else ()))

    @app.post("/api/analyze")
    def analyze_start():
        data = body()
        try:
            rid = analyzer.start(db(), cfg, lock, scope=data.get("scope", "reports"), provider=data.get("provider"),
                                 model=data.get("model"), lang=data.get("lang", "fr"), force=bool(data.get("force")))
        except (ValueError, RuntimeError) as exc:
            return jsonify({"error": str(exc)}), 400
        return jsonify(run_row(rid)), 202

    @app.get("/api/analyze")
    def analyze_status():
        r = run_row(request.args.get("id", type=int))
        pending = {k: n for k, n in db().execute("SELECT kind, COUNT(*) FROM proposals WHERE status='pending' GROUP BY kind")}
        todo = {s: len([x for x in analyzer.plan(db(), s) if x["pages"]]) for s in ("reports", "manuals")}
        return jsonify({"run": r, "pending": pending, "todo_steps": todo})

    @app.post("/api/analyze/<int:rid>/cancel")
    def analyze_cancel(rid):
        analyzer.cancel(rid)
        return jsonify({"ok": True})

    @app.get("/api/proposals")
    def list_proposals():
        st = request.args.get("status", "pending")
        r = rows(db().execute(
            """SELECT p.*, d.filename, d.folder, d.source, e.name AS equipment, e.id AS equipment_id
               FROM proposals p LEFT JOIN documents d ON d.id=p.doc_id LEFT JOIN equipment e ON e.id=d.equipment_id
               WHERE p.status=? ORDER BY p.kind, p.verified DESC, p.id""", (st,)))
        for x in r:
            x["data"] = json.loads(x["data"])
            x["first_page"] = int(x["pages"].split(",")[0]) if x["pages"] and x["pages"].split(",")[0].strip().isdigit() else None
        return jsonify(r)

    @app.post("/api/proposals/<int:pid>/accept")
    def accept_proposal(pid):
        try:
            return jsonify(analyzer.accept(db(), lock, pid, body().get("data")))
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400

    @app.post("/api/proposals/<int:pid>/reject")
    def reject_proposal(pid):
        analyzer.reject(db(), lock, pid)
        return jsonify({"ok": True})

    @app.post("/api/proposals/bulk")
    def bulk_proposals():
        data = body()
        ids = [r["id"] for r in db().execute(
            "SELECT id FROM proposals WHERE status='pending' AND verified=1 AND duplicate_of='' AND kind IN ('action','maintenance')")] \
            if data.get("verified") else data.get("ids", [])
        done = 0
        for pid in ids:
            try:
                if data.get("reject"):
                    analyzer.reject(db(), lock, pid)
                else:
                    analyzer.accept(db(), lock, pid)
                done += 1
            except ValueError:
                pass
        return jsonify({"done": done})

    # ---------- profil : export / import ----------
    @app.get("/api/export")
    def export():
        data = profile.export_profile(db(), {"name": cfg.house_name, "details": cfg.house_details})
        return Response(json.dumps(data, ensure_ascii=False, indent=1), mimetype="application/json",
                        headers={"Content-Disposition": f"attachment; filename=homedesk-{date.today().isoformat()}.json"})

    @app.post("/api/import")
    def import_():
        data = body()
        try:
            with lock:
                stats = profile.import_profile(db(), data)
        except (ValueError, KeyError) as exc:
            return jsonify({"error": str(exc)}), 400
        h = data.get("house") or {}
        if h.get("name") and not cfg.house_name:
            cfg.house_name, cfg.house_details = h["name"], h.get("details", "")
            save_config(cfg, config_path)
        return jsonify(stats)

    @app.get("/api/models")
    def models():
        p = request.args.get("provider", "")
        try:
            return jsonify({"models": llm.list_models(p, cfg)})
        except llm.LLMError as exc:
            return jsonify({"models": [], "error": str(exc)})

    @app.errorhandler(404)
    def nf(e):
        if request.path.startswith("/api/"):
            return jsonify({"error": "introuvable"}), 404
        return send_from_directory(STATIC, "index.html")

    app.homedesk_con = con
    app.homedesk_state = state
    app.homedesk_lock = lock
    app.homedesk_progress = progress
    return app
