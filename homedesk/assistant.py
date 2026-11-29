"""Assistant : recherche dans les manuels et rapports, puis réponse d'un modèle avec citations."""
from __future__ import annotations

from datetime import date

from . import indexer, llm

SYSTEM = {
    "fr": """Tu es HomeDesk, l'assistant d'entretien de la maison « {house} ».
Réponds en français, de façon brève et pratique.
Appuie-toi d'abord sur les EXTRAITS numérotés des manuels et rapports de la maison, puis sur la FICHE DE LA MAISON.
Après chaque fait tiré d'un extrait, cite sa source entre crochets, ex. [2]. N'invente ni page ni document.
Si les extraits ne contiennent pas la réponse, dis-le clairement, puis donne un conseil général prudent en le signalant comme tel.
Pour toute question de sécurité (gaz, électricité, structure, amiante), recommande un professionnel qualifié.""",
    "en": """You are HomeDesk, the maintenance assistant for the house "{house}".
Answer in English, briefly and practically. The source documents may be in French or English.
Rely first on the numbered EXCERPTS from the house's manuals and reports, then on the HOUSE SHEET.
After each fact taken from an excerpt, cite its source in brackets, e.g. [2]. Never invent a page or document.
If the excerpts don't contain the answer, say so clearly, then give cautious general advice flagged as such.
For any safety question (gas, electricity, structure, asbestos), recommend a qualified professional.""",
}


def house_sheet(con) -> str:
    lines = ["ÉQUIPEMENTS :"]
    for e in con.execute("SELECT name, brand_model, install_date, purchase_date, warranty_end, notes FROM equipment ORDER BY name"):
        bits = [e["name"]]
        if e["brand_model"]:
            bits.append(e["brand_model"])
        if e["install_date"]:
            bits.append(f"installé {e['install_date']}")
        if e["purchase_date"]:
            bits.append(f"acheté {e['purchase_date']}")
        bits.append(f"garantie jusqu'au {e['warranty_end']}" if e["warranty_end"] else "garantie : non renseignée")
        if e["notes"]:
            bits.append(e["notes"])
        lines.append("- " + " · ".join(bits))
    lines.append("ACTIONS OUVERTES (num, priorité, statut, titre) :")
    for a in con.execute("SELECT num, priority, status, title FROM actions WHERE status!='done' ORDER BY priority, num"):
        lines.append(f"- #{a['num']} P{a['priority']} {a['status']} : {a['title']}")
    lines.append("ENTRETIEN À VENIR :")
    for m in con.execute("SELECT title, next_due FROM maintenance WHERE active=1 ORDER BY next_due LIMIT 15"):
        lines.append(f"- {m['next_due']} : {m['title']}")
    lines.append(f"Date du jour : {date.today().isoformat()}")
    return "\n".join(lines)


def answer(con, cfg, question: str, provider: str | None = None, model: str | None = None,
           lang: str = "fr", equipment_id: int | None = None, history: list[dict] | None = None,
           k: int = 6) -> dict:
    provider = provider or cfg.default_provider
    lang = lang if lang in SYSTEM else "fr"
    hits = indexer.search(con, question, limit=k, equipment_id=equipment_id)
    if equipment_id and len(hits) < 3:  # élargir à toute la maison
        more = indexer.search(con, question, limit=k)
        seen = {(h["doc_id"], h["page"]) for h in hits}
        hits += [h for h in more if (h["doc_id"], h["page"]) not in seen][: k - len(hits)]

    sources = []
    for i, h in enumerate(hits, start=1):
        sources.append({
            "n": i, "doc_id": h["doc_id"], "filename": h["filename"], "folder": h["folder"],
            "source": h["source"], "page": h["page"], "snippet": h["snippet"],
            "equipment_id": h["equipment_id"],
        })

    result = {"provider": provider, "model": llm.model_for(provider, cfg, model), "sources": sources,
              "answer": "", "error": None}

    if provider == "search":
        if not hits:
            result["answer"] = ("Aucun passage trouvé dans vos documents." if lang == "fr"
                                else "No matching passage found in your documents.")
        else:
            intro = ("Passages les plus pertinents de vos documents :" if lang == "fr"
                     else "Most relevant passages from your documents:")
            result["answer"] = intro
        return result

    excerpts = []
    for s, h in zip(sources, hits):
        where = f"{h['folder']}/{h['filename']}" if h["folder"] else h["filename"]
        page = f", p. {h['page']}" if h["page"] else ""
        excerpts.append(f"[{s['n']}] {where}{page}\n{h['text'][:1400]}")
    context = ("EXTRAITS :\n" + ("\n\n".join(excerpts) if excerpts else "(aucun)") +
               "\n\nFICHE DE LA MAISON :\n" + house_sheet(con))
    system = SYSTEM[lang].format(house=cfg.house_name)
    msgs = [m for m in (history or [])[-6:] if m.get("role") in ("user", "assistant") and m.get("content")]
    msgs.append({"role": "user", "content": f"{context}\n\nQUESTION : {question}"})
    try:
        result["answer"] = llm.chat(provider, cfg, system, msgs, model).strip()
    except llm.LLMError as exc:
        result["error"] = str(exc)
    return result
