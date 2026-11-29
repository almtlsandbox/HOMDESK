"""Export et import d'un « profil de maison » (JSON).

Sert à sauvegarder ses données, à les transférer vers un autre ordinateur et à
charger des données de départ (fichier seed.json, exclu de Git).
"""
from __future__ import annotations

import json
from datetime import datetime

FORMAT = "homedesk-profile"
VERSION = 1

EQ_FIELDS = ["folder", "name", "category", "brand_model", "location", "install_date", "purchase_date",
             "warranty_end", "warranty_terms", "supplier", "notes"]
ACTION_FIELDS = ["num", "priority", "category", "title", "details", "why", "who", "status", "due_date",
                 "budget", "questions", "created_at", "done_at"]
MAINT_FIELDS = ["title", "details", "every_n", "unit", "next_due", "last_done", "active"]
CT_FIELDS = ["name", "trade", "phone", "email", "website", "rbq_license", "other_license", "license_checked",
             "rating", "notes"]


def _rows(con, sql, args=()):
    return [dict(r) for r in con.execute(sql, args).fetchall()]


def export_profile(con, house: dict | None = None) -> dict:
    eq = _rows(con, "SELECT * FROM equipment ORDER BY id")
    eq_by_id = {e["id"]: e for e in eq}
    ct_by_id = {c["id"]: c for c in _rows(con, "SELECT * FROM contractors")}
    act_by_id = {a["id"]: a for a in _rows(con, "SELECT * FROM actions")}

    def eqref(eid):
        e = eq_by_id.get(eid)
        return {"equipment_folder": e["folder"], "equipment_name": e["name"]} if e else {}

    actions = []
    for a in _rows(con, "SELECT * FROM actions ORDER BY priority, num"):
        item = {k: a[k] for k in ACTION_FIELDS}
        item["refs"] = json.loads(a["refs"] or "[]")
        item["depends_on"] = json.loads(a["depends_on"] or "[]")
        item.update(eqref(a["equipment_id"]))
        item["log"] = _rows(con, "SELECT date, text FROM action_log WHERE action_id=? ORDER BY date, id", (a["id"],))
        actions.append(item)

    maintenance = []
    for m in _rows(con, "SELECT * FROM maintenance ORDER BY id"):
        item = {k: m[k] for k in MAINT_FIELDS}
        item["refs"] = json.loads(m["refs"] or "[]")
        item.update(eqref(m["equipment_id"]))
        maintenance.append(item)

    def link(x):
        out = {}
        if x.get("action_id") in act_by_id:
            out["action_num"] = act_by_id[x["action_id"]]["num"]
        if x.get("contractor_id") in ct_by_id:
            out["contractor_name"] = ct_by_id[x["contractor_id"]]["name"]
        if x.get("equipment_id") in eq_by_id:
            out["equipment_name"] = eq_by_id[x["equipment_id"]]["name"]
        return out

    quotes = [{**{k: q[k] for k in ("company", "amount", "received_date", "delay", "chosen", "notes")}, **link(q)}
              for q in _rows(con, "SELECT * FROM quotes ORDER BY id")]
    expenses = [{**{k: x[k] for k in ("date", "amount", "category", "description")}, **link(x)}
                for x in _rows(con, "SELECT * FROM expenses ORDER BY date, id")]
    return {
        "format": FORMAT, "version": VERSION, "exported_at": datetime.now().isoformat(timespec="seconds"),
        "house": house or {},
        "equipment": [{k: e.get(k, "") for k in EQ_FIELDS} for e in eq],
        "actions": actions,
        "maintenance": maintenance,
        "contractors": [{k: c[k] for k in CT_FIELDS} for c in ct_by_id.values()],
        "quotes": quotes,
        "expenses": expenses,
    }


def _norm(s):
    return " ".join(str(s or "").lower().split())


def import_profile(con, data: dict) -> dict:
    """Fusionne un profil dans la base. N'écrase rien : ajoute ce qui manque."""
    if data.get("format") != FORMAT:
        raise ValueError("Fichier non reconnu : ce n'est pas un profil HomeDesk.")
    stats = {"equipment": 0, "actions": 0, "maintenance": 0, "contractors": 0, "quotes": 0, "expenses": 0}

    # Équipements : par dossier, sinon par nom
    def find_eq(folder=None, name=None):
        if folder:
            r = con.execute("SELECT id FROM equipment WHERE folder=?", (folder,)).fetchone()
            if r:
                return r["id"]
        if name:
            r = con.execute("SELECT id FROM equipment WHERE lower(name)=lower(?)", (name,)).fetchone()
            if r:
                return r["id"]
        return None

    for e in data.get("equipment", []):
        eid = find_eq(e.get("folder"), e.get("name"))
        vals = {k: e.get(k) or "" for k in EQ_FIELDS if k != "folder"}
        if eid:  # compléter les champs vides seulement
            cur = dict(con.execute("SELECT * FROM equipment WHERE id=?", (eid,)).fetchone())
            upd = {k: v for k, v in vals.items() if v and (not cur.get(k) or (k == "name" and cur["name"] == cur["folder"]) or (k == "category" and cur["category"] == "Autre"))}
            if upd:
                con.execute(f"UPDATE equipment SET {','.join(k + '=?' for k in upd)} WHERE id=?", [*upd.values(), eid])
        else:
            con.execute(f"INSERT INTO equipment(folder,{','.join(vals)}) VALUES(?{',?' * len(vals)})",
                        [e.get("folder") or None, *vals.values()])
            stats["equipment"] += 1

    existing_titles = {_norm(r["title"]) for r in con.execute("SELECT title FROM actions")}
    used_nums = {r["num"] for r in con.execute("SELECT num FROM actions")}
    num_map = {}
    for a in data.get("actions", []):
        if _norm(a.get("title")) in existing_titles:
            r = con.execute("SELECT num FROM actions WHERE lower(title)=lower(?)", (a["title"],)).fetchone()
            if r:
                num_map[a.get("num")] = r["num"]
            continue
        num = a.get("num")
        if not num or num in used_nums:
            num = max(used_nums or {0}) + 1
        used_nums.add(num)
        num_map[a.get("num")] = num
        vals = {k: a.get(k) for k in ACTION_FIELDS if a.get(k) is not None}
        vals["num"] = num
        vals["refs"] = json.dumps(a.get("refs", []), ensure_ascii=False)
        vals["equipment_id"] = find_eq(a.get("equipment_folder"), a.get("equipment_name"))
        cur = con.execute(f"INSERT INTO actions({','.join(vals)}) VALUES({','.join('?' * len(vals))})", list(vals.values()))
        for log in a.get("log", []):
            con.execute("INSERT INTO action_log(action_id, date, text) VALUES(?,?,?)", (cur.lastrowid, log.get("date"), log.get("text", "")))
        existing_titles.add(_norm(a["title"]))
        stats["actions"] += 1
    # dépendances, une fois les numéros connus
    for a in data.get("actions", []):
        deps = [num_map.get(d, d) for d in a.get("depends_on", [])]
        if deps and a.get("num") in num_map:
            con.execute("UPDATE actions SET depends_on=? WHERE num=?", (json.dumps(deps), num_map[a["num"]]))

    existing_m = {(_norm(r["title"])) for r in con.execute("SELECT title FROM maintenance")}
    for m in data.get("maintenance", []):
        if _norm(m.get("title")) in existing_m:
            continue
        vals = {k: m.get(k) for k in MAINT_FIELDS if m.get(k) is not None}
        vals["refs"] = json.dumps(m.get("refs", []), ensure_ascii=False)
        vals["equipment_id"] = find_eq(m.get("equipment_folder"), m.get("equipment_name"))
        con.execute(f"INSERT INTO maintenance({','.join(vals)}) VALUES({','.join('?' * len(vals))})", list(vals.values()))
        existing_m.add(_norm(m["title"]))
        stats["maintenance"] += 1

    for c in data.get("contractors", []):
        if con.execute("SELECT 1 FROM contractors WHERE lower(name)=lower(?)", (c["name"],)).fetchone():
            continue
        vals = {k: c.get(k) for k in CT_FIELDS if c.get(k) is not None}
        con.execute(f"INSERT INTO contractors({','.join(vals)}) VALUES({','.join('?' * len(vals))})", list(vals.values()))
        stats["contractors"] += 1

    def ids(x):
        out = {}
        if x.get("action_num") in num_map:
            r = con.execute("SELECT id FROM actions WHERE num=?", (num_map[x["action_num"]],)).fetchone()
            out["action_id"] = r["id"] if r else None
        if x.get("contractor_name"):
            r = con.execute("SELECT id FROM contractors WHERE lower(name)=lower(?)", (x["contractor_name"],)).fetchone()
            out["contractor_id"] = r["id"] if r else None
        if x.get("equipment_name"):
            out["equipment_id"] = find_eq(None, x["equipment_name"])
        return out

    for q in data.get("quotes", []):
        link = ids(q)
        if not link.get("action_id"):
            continue
        vals = {**{k: q.get(k) for k in ("company", "amount", "received_date", "delay", "chosen", "notes")}, **link}
        con.execute(f"INSERT INTO quotes({','.join(vals)}) VALUES({','.join('?' * len(vals))})", list(vals.values()))
        stats["quotes"] += 1
    for x in data.get("expenses", []):
        vals = {**{k: x.get(k) for k in ("date", "amount", "category", "description")}, **ids(x)}
        vals.pop("contractor_name", None)
        con.execute(f"INSERT INTO expenses({','.join(vals)}) VALUES({','.join('?' * len(vals))})", list(vals.values()))
        stats["expenses"] += 1
    con.commit()
    return stats
