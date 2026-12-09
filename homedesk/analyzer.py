"""Analyse IA des documents : propose des actions, des tâches d'entretien et des garanties.

Principe :
1. Le texte de chaque document est envoyé au modèle par lots de pages, avec des
   marqueurs « === PAGE n === ».
2. Le modèle renvoie du JSON : chaque élément cite des pages et une courte citation exacte.
3. HomeDesk vérifie que la citation se trouve bien sur la page citée (verified=1)
   et signale les doublons avec le plan existant.
4. Rien n'entre dans le plan sans validation : les propositions attendent dans « À examiner ».
"""
from __future__ import annotations

import json
import logging
import re
import threading
import unicodedata
from datetime import date, timedelta

from . import llm
from .seed import add_interval

log = logging.getLogger("homedesk.analyzer")

BATCH_CHARS = 9000
PAGE_MAX = 6000
MANUAL_KEYWORDS = re.compile(
    r"entretien|nettoy|maintenance|clean|filtre|filter|pile|batter|garantie|warrant|"
    r"mois|month|annuel|annual|yearly|semaine|weekly|tester|test|remplac|replace|inspect|vidang|lubrif",
    re.I)

PROMPTS = {
    "fr": {
        "reports": """Tu analyses un extrait d'un rapport sur une maison (inspection, expertise, analyse de laboratoire, thermographie…).
Repère chaque déficience, risque ou recommandation qui demande une action du propriétaire.
Pour chaque élément, renvoie :
- "title" : action à faire, à l'infinitif, 90 caractères au plus ;
- "details" : ce qu'il faut faire concrètement ;
- "why" : le constat qui justifie l'action ;
- "priority" : 1 = sécurité ou santé, à corriger immédiatement ; 2 = infiltration d'eau ou dommage qui s'aggrave ; 3 = santé, qualité de l'air ou de l'eau, analyse à faire ; 4 = entretien, réparation ou remplacement à planifier ;
- "category" : un ou deux mots (Électricité, Toiture, Plomberie, Structure, Sécurité, Enveloppe, Eau, Air…) ;
- "who" : le type de professionnel, ou « Propriétaire » ;
- "pages" : liste des numéros de page, pris dans les marqueurs === PAGE n === ;
- "quote" : une citation EXACTE de 6 à 20 mots copiée du texte de cette page.
N'invente rien. Ignore les généralités, les avertissements légaux, les descriptions sans déficience et les éléments jugés en bon état.
Rédige en français. Réponds uniquement avec un objet JSON : {"items": [ ... ]}. Si rien ne demande d'action : {"items": []}.""",
        "manuals": """Tu analyses un extrait du manuel d'un appareil de la maison : « {equipment} ».
Repère :
1. les tâches d'entretien PÉRIODIQUES que le propriétaire doit faire (avec une fréquence) ;
2. les conditions de GARANTIE (durée, couverture).
Renvoie un objet JSON :
{"maintenance": [{"title": "tâche à l'infinitif, 80 caractères au plus", "details": "comment faire", "every_n": 3, "unit": "day|week|month|year", "pages": [n], "quote": "citation EXACTE de 6 à 20 mots"}],
 "warranty": [{"coverage": "ce qui est couvert et pour combien de temps", "years": 1, "pages": [n], "quote": "citation EXACTE"}]}
Les numéros de page viennent des marqueurs === PAGE n ===. N'invente pas de fréquence : si le manuel n'en donne pas, ignore la tâche.
Ignore les consignes d'installation, de sécurité générale et de dépannage ponctuel. Rédige en français.
Si rien : {"maintenance": [], "warranty": []}.""",
    },
    "en": {
        "reports": """You are analysing an excerpt from a report about a house (inspection, expert report, lab test, thermography…). The text may be in French.
Find every deficiency, risk or recommendation that requires action from the owner.
For each item return:
- "title": the action, imperative, at most 90 characters;
- "details": what to do concretely;
- "why": the finding that justifies it;
- "priority": 1 = safety or health, fix now; 2 = water intrusion or worsening damage; 3 = health, air or water quality, test to do; 4 = maintenance, repair or replacement to plan;
- "category": one or two words (Electrical, Roofing, Plumbing, Structure, Safety, Envelope, Water, Air…);
- "who": the type of professional, or "Owner";
- "pages": list of page numbers, taken from the === PAGE n === markers;
- "quote": an EXACT quote of 6 to 20 words copied from that page's text (in its original language).
Invent nothing. Ignore generalities, legal disclaimers, descriptions without a deficiency and items in good condition.
Write in English. Reply only with a JSON object: {"items": [ ... ]}. If nothing needs action: {"items": []}.""",
        "manuals": """You are analysing an excerpt from the manual of a household appliance: "{equipment}". The text may be in French.
Find:
1. PERIODIC maintenance tasks the owner must do (with a frequency);
2. WARRANTY terms (length, coverage).
Return a JSON object:
{"maintenance": [{"title": "task, imperative, at most 80 characters", "details": "how", "every_n": 3, "unit": "day|week|month|year", "pages": [n], "quote": "EXACT quote of 6 to 20 words"}],
 "warranty": [{"coverage": "what is covered and for how long", "years": 1, "pages": [n], "quote": "EXACT quote"}]}
Page numbers come from the === PAGE n === markers. Do not invent a frequency: if the manual gives none, skip the task.
Ignore installation steps, general safety notes and one-off troubleshooting. Write in English.
If nothing: {"maintenance": [], "warranty": []}.""",
    },
}

STOP = set("""le la les un une des du de et ou a au aux en dans sur pour par avec sans que qui est sont ce cette ces
the a an of to in on for and or is are with by from as at be it this that faire make""".split())

_cancel: dict[int, bool] = {}


# ---------- utilitaires ----------
def norm(s: str) -> str:
    s = unicodedata.normalize("NFD", str(s or "").lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def tokens(s: str) -> set[str]:
    return {w for w in norm(s).split() if len(w) >= 4 and w not in STOP}


def similar(a: str, b: str) -> float:
    ta, tb = tokens(a), tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def quote_found(quote: str, text: str) -> bool:
    q, t = norm(quote), norm(text)
    if len(q) < 12:
        return False
    if q in t:
        return True
    words = [w for w in q.split() if len(w) >= 3]
    if len(words) < 3:
        return False
    tw = set(t.split())
    return sum(w in tw for w in words) / len(words) >= 0.8


def parse_json(text: str) -> dict:
    text = (text or "").strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    for opener, closer in (("{", "}"), ("[", "]")):
        i, j = text.find(opener), text.rfind(closer)
        if i != -1 and j > i:
            try:
                data = json.loads(text[i:j + 1])
                return data if isinstance(data, dict) else {"items": data}
            except json.JSONDecodeError:
                continue
    raise ValueError("réponse non JSON")


def page_texts(con, doc_id: int) -> dict[int, str]:
    pages: dict[int, list[str]] = {}
    for r in con.execute("SELECT page, text FROM chunks WHERE doc_id=? ORDER BY rowid", (doc_id,)):
        pages.setdefault(r["page"] or 1, []).append(r["text"])
    return {p: "\n".join(v) for p, v in sorted(pages.items())}


def batches(pages: dict[int, str]) -> list[list[int]]:
    out, cur, size = [], [], 0
    for p, txt in pages.items():
        n = min(len(txt), PAGE_MAX)
        if cur and size + n > BATCH_CHARS:
            out.append(cur)
            cur, size = [], 0
        cur.append(p)
        size += n
    if cur:
        out.append(cur)
    return out


def _pages_list(v, allowed: list[int]) -> list[int]:
    if isinstance(v, (int, str)):
        v = [v]
    out = []
    for x in v or []:
        try:
            n = int(str(x).strip().split("-")[0])
        except ValueError:
            continue
        if n in allowed and n not in out:
            out.append(n)
    return out


# ---------- planification ----------
def plan(con, scope: str, force: bool = False) -> list[dict]:
    """Liste des étapes : un lot de pages d'un document."""
    sources = {"reports": ["reports"], "manuals": ["manuals"]}.get(scope, ["reports", "manuals"])
    steps = []
    for d in con.execute(
            f"SELECT d.*, e.name AS equipment FROM documents d LEFT JOIN equipment e ON e.id=d.equipment_id "
            f"WHERE d.kind IN ('pdf','text') AND d.indexed_chars > 50 AND d.source IN ({','.join('?' * len(sources))}) "
            f"ORDER BY d.source DESC, d.folder, d.filename", sources):
        d = dict(d)
        if not force and d["analyzed_mtime"] and d["analyzed_mtime"] == d["mtime"]:
            continue
        pages = page_texts(con, d["id"])
        if d["source"] == "manuals":
            pages = {p: t for p, t in pages.items() if MANUAL_KEYWORDS.search(t)}
        for b in batches(pages):
            steps.append({"doc": d, "pages": b})
        if not pages:
            steps.append({"doc": d, "pages": []})  # marquer comme analysé
    return steps


# ---------- exécution ----------
def start(con, cfg, lock, scope: str = "reports", provider: str | None = None, model: str | None = None,
          lang: str = "fr", force: bool = False) -> int:
    provider = provider or cfg.default_provider
    if provider == "search":
        raise ValueError("L'analyse demande un modèle d'IA (Ollama, LM Studio, Claude ou GPT).")
    running = con.execute("SELECT id FROM analysis_runs WHERE status='running'").fetchone()
    if running:
        raise RuntimeError("Une analyse est déjà en cours.")
    steps = plan(con, scope, force)
    with lock:
        cur = con.execute("INSERT INTO analysis_runs(scope, provider, model, total_steps) VALUES(?,?,?,?)",
                          (scope, provider, llm.model_for(provider, cfg, model), len(steps)))
        con.commit()
    run_id = cur.lastrowid

    def worker():
        from .db import connect
        c = connect(cfg.db_path)  # connexion propre au fil d'analyse
        try:
            _run(c, cfg, lock, run_id, steps, provider, model, lang)
        finally:
            c.close()

    threading.Thread(target=worker, daemon=True).start()
    return run_id


def cancel(run_id: int) -> None:
    _cancel[run_id] = True


def _run(con, cfg, lock, run_id, steps, provider, model, lang):
    lang = lang if lang in PROMPTS else "fr"
    made, finished_docs = 0, {}
    try:
        for i, step in enumerate(steps, 1):
            if _cancel.pop(run_id, False):
                with lock:
                    con.execute("UPDATE analysis_runs SET status='cancelled', finished_at=datetime('now') WHERE id=?", (run_id,))
                    con.commit()
                return
            d = step["doc"]
            label = f"{d['folder'] + ' · ' if d['folder'] else ''}{d['filename']}"
            with lock:
                con.execute("UPDATE analysis_runs SET current=?, done_steps=? WHERE id=?", (label, i - 1, run_id))
                con.commit()
            if step["pages"]:
                made += analyze_step(con, cfg, lock, run_id, d, step["pages"], provider, model, lang)
            finished_docs[d["id"]] = d["mtime"]
            # document entièrement traité ?
            if all(s["doc"]["id"] != d["id"] for s in steps[i:]):
                with lock:
                    con.execute("UPDATE documents SET analyzed_mtime=? WHERE id=?", (d["mtime"], d["id"]))
                    con.commit()
        with lock:
            con.execute("UPDATE analysis_runs SET status='done', done_steps=total_steps, current='', proposals=?, "
                        "finished_at=datetime('now') WHERE id=?", (made, run_id))
            con.commit()
    except Exception as exc:  # erreur de connexion, de modèle, etc.
        log.exception("analyse %s interrompue", run_id)
        with lock:
            con.execute("UPDATE analysis_runs SET status='error', error=?, proposals=?, finished_at=datetime('now') WHERE id=?",
                        (str(exc), made, run_id))
            con.commit()


def analyze_step(con, cfg, lock, run_id, d, page_nums, provider, model, lang) -> int:
    texts = page_texts(con, d["id"])
    body = "\n\n".join(f"=== PAGE {p} ===\n{texts[p][:PAGE_MAX]}" for p in page_nums if p in texts)
    kind = "manuals" if d["source"] == "manuals" else "reports"
    system = PROMPTS[lang][kind].replace("{equipment}", d.get("equipment") or d["folder"] or d["filename"])
    user = f"DOCUMENT : {d['filename']}\n\n{body}"
    reply = llm.chat(provider, cfg, system, [{"role": "user", "content": user}], model, json_mode=True, max_tokens=4000)
    try:
        data = parse_json(reply)
    except ValueError:
        log.warning("réponse illisible pour %s p. %s", d["filename"], page_nums)
        return 0
    made = 0
    if kind == "reports":
        for it in data.get("items", []) or []:
            if isinstance(it, dict) and it.get("title"):
                made += _add(con, lock, run_id, "action", it, d, page_nums, texts)
    else:
        for it in data.get("maintenance", []) or []:
            if isinstance(it, dict) and it.get("title"):
                made += _add(con, lock, run_id, "maintenance", it, d, page_nums, texts)
        for it in data.get("warranty", []) or []:
            if isinstance(it, dict) and (it.get("coverage") or it.get("years")):
                made += _add(con, lock, run_id, "warranty", it, d, page_nums, texts)
    return made


def _clean(kind: str, it: dict) -> dict:
    if kind == "action":
        try:
            prio = min(4, max(1, int(it.get("priority", 4))))
        except (TypeError, ValueError):
            prio = 4
        return {k: str(it.get(k) or "").strip() for k in ("title", "details", "why", "category", "who")} | {"priority": prio}
    if kind == "maintenance":
        unit = str(it.get("unit") or "month").lower().rstrip("s")
        unit = unit if unit in ("day", "week", "month", "year") else "month"
        try:
            n = max(1, int(it.get("every_n") or 1))
        except (TypeError, ValueError):
            n = 1
        return {"title": str(it.get("title")).strip(), "details": str(it.get("details") or "").strip(), "every_n": n, "unit": unit}
    years = it.get("years")
    try:
        years = float(years) if years not in (None, "") else None
    except (TypeError, ValueError):
        years = None
    return {"coverage": str(it.get("coverage") or "").strip(), "years": years}


def _add(con, lock, run_id, kind, it, d, allowed, texts) -> int:
    data = _clean(kind, it)
    pages = _pages_list(it.get("pages"), allowed) or allowed[:1]
    quote = str(it.get("quote") or "").strip()[:300]
    verified = int(bool(quote) and any(quote_found(quote, texts.get(p, "")) for p in pages))
    if not verified and quote:  # la citation est peut-être sur une autre page du lot
        for p in allowed:
            if quote_found(quote, texts.get(p, "")):
                pages, verified = [p], 1
                break
    title = data.get("title") or data.get("coverage", "")
    dup = ""
    if kind == "action":
        for a in con.execute("SELECT num, title, details FROM actions"):
            if similar(title, a["title"]) >= 0.45 or similar(title + " " + data.get("details", ""), a["title"] + " " + a["details"]) >= 0.5:
                dup = f"#{a['num']}"
                break
    elif kind == "maintenance":
        for m in con.execute("SELECT title FROM maintenance WHERE equipment_id IS ? OR equipment_id IS NULL", (d.get("equipment_id"),)):
            if similar(title, m["title"]) >= 0.45:
                dup = m["title"]
                break
    if not dup:
        for p in con.execute("SELECT id, data FROM proposals WHERE kind=? AND status!='rejected'", (kind,)):
            other = json.loads(p["data"])
            if similar(title, other.get("title") or other.get("coverage", "")) >= 0.6:
                dup = f"proposition {p['id']}"
                break
    with lock:
        con.execute("""INSERT INTO proposals(run_id, kind, data, doc_id, pages, quote, verified, duplicate_of)
                       VALUES(?,?,?,?,?,?,?,?)""",
                    (run_id, kind, json.dumps(data, ensure_ascii=False), d["id"], ", ".join(map(str, pages)),
                     quote, verified, dup))
        con.commit()
    return 1


# ---------- décisions ----------
def accept(con, lock, prop_id: int, edits: dict | None = None) -> dict:
    p = con.execute("SELECT * FROM proposals WHERE id=?", (prop_id,)).fetchone()
    if not p or p["status"] != "pending":
        raise ValueError("proposition introuvable ou déjà traitée")
    p = dict(p)
    data = json.loads(p["data"]) | {k: v for k, v in (edits or {}).items() if v not in (None, "")}
    doc = con.execute("SELECT * FROM documents WHERE id=?", (p["doc_id"],)).fetchone() if p["doc_id"] else None
    refs = []
    if doc:
        refs = [{"src": doc["source"], "file": doc["rel_path"], "pages": p["pages"], "label": (p["quote"] or "")[:90]}]
    eq_id = doc["equipment_id"] if doc else None
    result = {}
    with lock:
        if p["kind"] == "action":
            num = con.execute("SELECT COALESCE(MAX(num),0)+1 FROM actions").fetchone()[0]
            cur = con.execute(
                """INSERT INTO actions(num, priority, category, title, details, why, who, status, refs, equipment_id)
                   VALUES(?,?,?,?,?,?,?,?,?,?)""",
                (num, int(data.get("priority") or 4), data.get("category", ""), data["title"], data.get("details", ""),
                 data.get("why", ""), data.get("who", ""), "todo", json.dumps(refs, ensure_ascii=False), eq_id))
            src = doc["filename"] if doc else "?"
            con.execute("INSERT INTO action_log(action_id, text) VALUES(?,?)",
                        (cur.lastrowid, f"Proposée par l'analyse IA — {src} p. {p['pages']}"))
            result = {"type": "action", "id": cur.lastrowid, "num": num}
        elif p["kind"] == "maintenance":
            n, unit = int(data.get("every_n") or 1), data.get("unit", "month")
            first = min(add_interval(date.today(), n, unit), date.today() + timedelta(days=30))
            cur = con.execute(
                "INSERT INTO maintenance(title, details, equipment_id, every_n, unit, next_due, refs) VALUES(?,?,?,?,?,?,?)",
                (data["title"], data.get("details", ""), eq_id, n, unit, first.isoformat(), json.dumps(refs, ensure_ascii=False)))
            result = {"type": "maintenance", "id": cur.lastrowid}
        elif p["kind"] == "warranty":
            if not eq_id:
                raise ValueError("aucun équipement lié à ce document")
            e = dict(con.execute("SELECT * FROM equipment WHERE id=?", (eq_id,)).fetchone())
            terms = (e["warranty_terms"] + "\n" if e["warranty_terms"] else "") + data.get("coverage", "")
            upd = {"warranty_terms": terms.strip()}
            start = e["purchase_date"] or e["install_date"]
            if start and data.get("years") and not e["warranty_end"]:
                months = int(round(float(data["years"]) * 12))
                upd["warranty_end"] = add_interval(date.fromisoformat(start), months, "month").isoformat()
            con.execute(f"UPDATE equipment SET {','.join(k + '=?' for k in upd)} WHERE id=?", [*upd.values(), eq_id])
            result = {"type": "warranty", "id": eq_id}
        con.execute("UPDATE proposals SET status='accepted', data=?, decided_at=datetime('now') WHERE id=?",
                    (json.dumps(data, ensure_ascii=False), prop_id))
        con.commit()
    return result


def reject(con, lock, prop_id: int) -> None:
    with lock:
        con.execute("UPDATE proposals SET status='rejected', decided_at=datetime('now') WHERE id=? AND status='pending'", (prop_id,))
        con.commit()
