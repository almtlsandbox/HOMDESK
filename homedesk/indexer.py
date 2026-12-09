"""Indexation des manuels et des rapports (texte des PDF page par page)."""
from __future__ import annotations

import logging
import re
import unicodedata
from pathlib import Path

log = logging.getLogger("homedesk.indexer")

PDF_EXT = {".pdf"}
IMG_EXT = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".heic", ".heif", ".bmp", ".tif", ".tiff"}
TEXT_EXT = {".txt", ".md", ".csv"}
LINK_EXT = {".url", ".webloc"}
CHUNK = 1500

STOPWORDS = set("""
le la les un une des du de d l et ou a au aux en dans sur pour par avec sans que qui quoi quel quelle quels quelles
est sont ce cet cette ces mon ma mes ton ta tes son sa ses notre nos votre vos leur leurs il elle ils elles on nous vous
je tu me te se y ne pas plus moins comment combien quand faut doit dois peux peut faire fait the a an of to in on for
and or is are what how when which with my your do does should can i it this that be at by from as
""".split())


def kind_of(path: Path) -> str:
    ext = path.suffix.lower()
    if ext in PDF_EXT:
        return "pdf"
    if ext in IMG_EXT:
        return "image"
    if ext in TEXT_EXT:
        return "text"
    if ext in LINK_EXT:
        return "link"
    return "other"


def read_text_file(path: Path) -> str:
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def read_link(path: Path) -> str:
    txt = read_text_file(path)
    m = re.search(r"^URL=(.+)$", txt, re.M)
    return m.group(1).strip() if m else ""


def pdf_pages(path: Path) -> list[str]:
    """Texte de chaque page. pdfminer.six (meilleurs espaces) puis pypdf en secours."""
    try:
        return _pdfminer_pages(path)
    except Exception as exc:
        log.info("pdfminer a échoué pour %s (%s) ; essai avec pypdf", path.name, exc)
        return _pypdf_pages(path)


def _pdfminer_pages(path: Path) -> list[str]:
    from pdfminer.high_level import extract_pages
    from pdfminer.layout import LAParams, LTTextContainer

    out = []
    for layout in extract_pages(str(path), laparams=LAParams()):
        out.append("".join(el.get_text() for el in layout if isinstance(el, LTTextContainer)))
    return out


def _pypdf_pages(path: Path) -> list[str]:
    from pypdf import PdfReader

    reader = PdfReader(str(path), strict=False)
    out = []
    for page in reader.pages:
        try:
            out.append(page.extract_text() or "")
        except Exception as exc:  # page illisible : on continue
            log.warning("page illisible dans %s : %s", path.name, exc)
            out.append("")
    return out


def clean(text: str) -> str:
    text = text.replace("\x00", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def split_chunks(text: str, size: int = CHUNK) -> list[str]:
    text = clean(text)
    if len(text) <= size:
        return [text] if text else []
    parts, start = [], 0
    while start < len(text):
        end = min(len(text), start + size)
        if end < len(text):
            cut = text.rfind("\n", start + size // 2, end)
            if cut == -1:
                cut = text.rfind(" ", start + size // 2, end)
            end = cut if cut > start else end
        parts.append(text[start:end].strip())
        start = end
    return [p for p in parts if p]


def _equipment_for_folder(con, folder: str) -> int | None:
    if not folder:
        return None
    r = con.execute("SELECT id FROM equipment WHERE folder=?", (folder,)).fetchone()
    if r:
        return r["id"]
    cur = con.execute("INSERT INTO equipment(folder, name, category) VALUES(?,?,?)", (folder, folder, "Autre"))
    return cur.lastrowid


def index_source(con, source: str, base: str | Path, force: bool = False, progress=None) -> dict:
    """Indexe un dossier. source = 'manuals' ou 'reports'.
    progress(source, fait, total, fichier) est appelé avant chaque fichier."""
    stats = {"source": source, "base": str(base or ""), "found": 0, "indexed": 0, "skipped": 0,
             "removed": 0, "errors": [], "no_text": []}
    if not base:
        stats["errors"].append("Dossier non configuré (Réglages).")
        return stats
    base = Path(base)
    if not base.is_dir():
        stats["errors"].append(f"Dossier introuvable : {base}")
        return stats

    seen = set()
    files = [p for p in sorted(base.rglob("*"))
             if p.is_file() and not p.name.startswith(("~$", ".")) and p.name.lower() != "desktop.ini"]
    for n, path in enumerate(files):
        rel = path.relative_to(base).as_posix()
        if progress:
            progress(source, n, len(files), rel)
        seen.add(rel)
        stats["found"] += 1
        st = path.stat()
        existing = con.execute("SELECT id, mtime, size FROM documents WHERE source=? AND rel_path=?",
                               (source, rel)).fetchone()
        if existing and not force and existing["mtime"] == st.st_mtime and existing["size"] == st.st_size:
            stats["skipped"] += 1
            continue

        parts = rel.split("/")
        folder = parts[0] if len(parts) > 1 else ""
        eq_id = _equipment_for_folder(con, folder) if source == "manuals" else None
        kind = kind_of(path)
        title = path.stem
        pages_text: list[str] = []
        try:
            if kind == "pdf":
                pages_text = pdf_pages(path)
            elif kind == "text":
                pages_text = [read_text_file(path)]
            elif kind == "link":
                url = read_link(path)
                title = path.stem
                pages_text = [f"{path.stem}\n{url}"]
        except Exception as exc:
            stats["errors"].append(f"{rel} : {exc}")
            log.exception("erreur d'indexation %s", rel)

        if existing:
            doc_id = existing["id"]
            con.execute("DELETE FROM chunks WHERE doc_id=?", (doc_id,))
            con.execute(
                """UPDATE documents SET filename=?, folder=?, kind=?, pages=?, size=?, mtime=?, title=?,
                   equipment_id=COALESCE(equipment_id, ?) WHERE id=?""",
                (path.name, folder, kind, len(pages_text) if kind == "pdf" else 0, st.st_size, st.st_mtime,
                 title, eq_id, doc_id),
            )
        else:
            cur = con.execute(
                """INSERT INTO documents(source, rel_path, filename, folder, kind, pages, size, mtime, title, equipment_id)
                   VALUES(?,?,?,?,?,?,?,?,?,?)""",
                (source, rel, path.name, folder, kind, len(pages_text) if kind == "pdf" else 0,
                 st.st_size, st.st_mtime, title, eq_id),
            )
            doc_id = cur.lastrowid

        total = 0
        title_txt = f"{folder} {path.stem}" if folder else path.stem
        for i, txt in enumerate(pages_text, start=1):
            for chunk in split_chunks(txt):
                con.execute("INSERT INTO chunks(text, title, doc_id, page) VALUES(?,?,?,?)",
                            (chunk, title_txt, doc_id, i if kind == "pdf" else 0))
                total += len(chunk)
        con.execute("UPDATE documents SET indexed_chars=? WHERE id=?", (total, doc_id))
        if kind == "pdf" and total < 50:
            stats["no_text"].append(rel)
        stats["indexed"] += 1
        con.commit()  # enregistrer fichier par fichier : ne jamais bloquer l'application longtemps

    for r in con.execute("SELECT id, rel_path FROM documents WHERE source=?", (source,)).fetchall():
        if r["rel_path"] not in seen:
            con.execute("DELETE FROM chunks WHERE doc_id=?", (r["id"],))
            con.execute("DELETE FROM documents WHERE id=?", (r["id"],))
            stats["removed"] += 1
    con.commit()
    return stats


def index_all(con, cfg, force: bool = False, progress=None) -> list[dict]:
    # les rapports d'abord : peu nombreux et les plus utiles
    return [
        index_source(con, "reports", cfg.reports_dir, force, progress),
        index_source(con, "manuals", cfg.manuals_dir, force, progress),
    ]


def _strip_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def build_query(text: str) -> str:
    words = re.findall(r"[\w'-]+", text.lower())
    terms = []
    for w in words:
        w = w.strip("'-")
        for part in re.split(r"['-]", w):
            if len(part) < 2 or part in STOPWORDS or _strip_accents(part) in STOPWORDS:
                continue
            if part.isdigit() and len(part) < 2:
                continue
            terms.append(part)
    terms = list(dict.fromkeys(terms))[:12]
    if not terms:
        return ""
    # préfixe pour les mots longs (filtre -> filtres)
    return " OR ".join(f'"{t}"*' if len(t) >= 4 else f'"{t}"' for t in terms)


def search(con, text: str, limit: int = 8, equipment_id: int | None = None, source: str | None = None) -> list[dict]:
    q = build_query(text)
    if not q:
        return []
    sql = """SELECT c.doc_id, c.page, c.text,
                    snippet(chunks, 0, '[', ']', ' … ', 24) AS snippet,
                    bm25(chunks) AS score,
                    d.filename, d.rel_path, d.source, d.folder, d.kind, d.equipment_id, d.title
             FROM chunks c JOIN documents d ON d.id = c.doc_id
             WHERE chunks MATCH ?"""
    args: list = [q]
    if equipment_id:
        sql += " AND d.equipment_id = ?"
        args.append(equipment_id)
    if source:
        sql += " AND d.source = ?"
        args.append(source)
    sql += " ORDER BY score LIMIT ?"
    args.append(limit)
    try:
        return [dict(r) for r in con.execute(sql, args).fetchall()]
    except Exception as exc:
        log.warning("recherche impossible (%s) : %s", q, exc)
        return []
