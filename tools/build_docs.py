"""Génère les guides PDF (FR et EN) à partir des captures d'écran.

Usage : python tools/build_docs.py   (après tools/screenshots.py)
Nécessite : pip install reportlab
"""
from __future__ import annotations

from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table,
                                TableStyle)

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / "docs" / "screenshots"
INK, MUTED, ACCENT, LINE = colors.HexColor("#1C1C1A"), colors.HexColor("#5E5C55"), colors.HexColor("#0F6E66"), colors.HexColor("#E4E0D5")

FONT, BOLD = "Helvetica", "Helvetica-Bold"
for cand in ("/usr/share/fonts/truetype/dejavu", "C:/Windows/Fonts"):
    reg, bold = Path(cand) / "DejaVuSans.ttf", Path(cand) / "DejaVuSans-Bold.ttf"
    if reg.exists() and bold.exists():
        pdfmetrics.registerFont(TTFont("DV", str(reg)))
        pdfmetrics.registerFont(TTFont("DVB", str(bold)))
        FONT, BOLD = "DV", "DVB"
        break

H1 = ParagraphStyle("h1", fontName=BOLD, fontSize=24, leading=29, textColor=INK, spaceAfter=10)
H2 = ParagraphStyle("h2", fontName=BOLD, fontSize=15, leading=19, textColor=INK, spaceBefore=14, spaceAfter=6)
P = ParagraphStyle("p", fontName=FONT, fontSize=10.5, leading=15, textColor=INK, alignment=TA_LEFT, spaceAfter=6)
SMALL = ParagraphStyle("s", parent=P, fontSize=9, leading=12, textColor=MUTED)
LI = ParagraphStyle("li", parent=P, leftIndent=14, bulletIndent=2, spaceAfter=3)

T = {
    "fr": {
        "title": "HomeDesk — Guide d'utilisation",
        "sub": "La maison, bien tenue. Version 1.1",
        "demo": "Les captures montrent une maison fictive de démonstration.",
        "intro": "HomeDesk est une application web qui tourne sur votre ordinateur. Elle réunit un plan d'actions proposé par l'IA à partir de vos rapports, les rappels d'entretien, les équipements avec leurs manuels et garanties, les entrepreneurs, les soumissions et les coûts, ainsi qu'un assistant qui répond en citant le document et la page.",
        "install_h": "1. Installer et lancer",
        "install": [
            "Installez Python 3.10 ou plus récent (python.org) en cochant « Add python.exe to PATH ».",
            "Copiez le dossier HomeDesk où vous voulez, par exemple C:\\HomeDesk.",
            "Double-cliquez sur start_homedesk.bat. La première fois, il installe ce qu'il faut (connexion Internet requise).",
            "Le navigateur s'ouvre sur http://127.0.0.1:8765. Laissez la fenêtre noire ouverte pendant l'utilisation ; fermez-la pour arrêter.",
            "Suivez l'écran d'accueil : dossiers, indexation, analyse IA, validation.",
        ],
        "sections": [
            ("onboarding", "2. Premier lancement", "HomeDesk démarre vide. L'écran d'accueil guide les quatre étapes : indiquer le dossier des manuels (un sous-dossier par appareil) et celui des rapports, indexer les documents, lancer l'analyse IA, puis valider les propositions."),
            ("review", "3. Analyse IA", "Le modèle choisi lit vos rapports et vos manuels par lots de pages. Il propose des actions (avec une priorité de 1 à 4), des tâches d'entretien périodiques et des conditions de garantie. Chaque proposition cite une page et une phrase : HomeDesk vérifie que la phrase s'y trouve et signale les doublons. Rien n'entre dans le plan sans votre accord : Accepter, Modifier puis accepter, ou Rejeter. Les documents déjà analysés sont ignorés, sauf s'ils ont changé."),
            ("dashboard", "4. Tableau de bord", "Les actions urgentes (P1) avec leurs sources, les tâches des 45 prochains jours, l'état des garanties, vos entrepreneurs et un conseil de saison. La barre de recherche cherche dans les documents, les actions et les équipements."),
            ("actions", "5. Plan d'actions", "Les actions classées en quatre priorités : P1 sécurité, P2 arrêter l'eau, P3 santé (air et eau), P4 planifié. Filtrez par priorité ou par statut ; « + Action » en ajoute une à la main."),
            ("action-detail", "6. Fiche d'une action", "Chaque carte « Sources et photos » ouvre le document à la bonne page. Changez le statut, ajoutez des soumissions (et cochez celle retenue), des dépenses et des notes au journal."),
            ("calendar", "7. Calendrier et rappels", "Le mois en cours avec les tâches récurrentes et les échéances. « C'est fait » enregistre la date et calcule la prochaine ; « Reporter 7 j » décale la tâche. « Exporter vers mon agenda (.ics) » crée un fichier pour Outlook, Google Agenda ou l'iPhone, avec une alarme la veille."),
            ("equipment", "8. Équipements et manuels", "Chaque sous-dossier du dossier des manuels devient un équipement. Les pastilles indiquent les manuels, les photos et l'état de la garantie."),
            ("equipment-detail", "9. Fiche d'un équipement", "Marque, modèle, date d'achat, garantie (calculée à partir de la date d'achat quand l'analyse a trouvé la durée), documents, tâches d'entretien et actions liées. L'assistant cherche d'abord dans les manuels de cet appareil."),
            ("assistant", "10. Assistant", "Posez une question en français ou en anglais. HomeDesk cherche les passages pertinents dans tous vos documents, puis le modèle choisi rédige la réponse avec des renvois [1], [2]… Chaque source ouvre le PDF à la page citée."),
            ("contractors", "11. Entrepreneurs", "Notez le métier, les coordonnées, la licence RBQ et, selon le cas, CMEQ (électricité) ou CMMTQ (plomberie, gaz). Le bouton « Vérifier au registre RBQ » ouvre le registre officiel."),
            ("costs", "12. Coûts et budget", "Budget et dépenses par priorité, soumissions retenues et total par année."),
            ("settings", "13. Réglages", "Dossiers, nom de la maison, modèle d'IA par défaut, serveurs locaux, clés API (jamais renvoyées à l'interface), et sauvegarde : Exporter crée un fichier JSON de toutes vos données ; Importer l'ajoute à une autre installation sans rien écraser."),
        ],
        "ai_h": "14. Choisir un modèle",
        "ai_rows": [("Mode", "Confidentialité", "Installation"),
                    ("Recherche seule", "Tout reste sur l'ordinateur", "Rien"),
                    ("Ollama", "Tout reste sur l'ordinateur", "ollama.com puis : ollama pull llama3.1"),
                    ("LM Studio", "Tout reste sur l'ordinateur", "lmstudio.ai, démarrer le serveur local"),
                    ("Claude", "Extraits envoyés à Anthropic", "Clé API dans Réglages"),
                    ("GPT", "Extraits envoyés à OpenAI", "Clé API dans Réglages")],
        "data_h": "15. Vos données",
        "data": ["Toutes les données sont dans data\\homedesk.db ; Réglages › Exporter en fait une copie JSON.",
                 "Les manuels et rapports ne sont jamais modifiés ; HomeDesk ne fait que les lire. Avec Claude ou GPT, le texte envoyé à l'analyse ou à l'assistant passe par le fournisseur.",
                 "Le serveur n'écoute que sur votre ordinateur (127.0.0.1).",
                 "Pour passer en anglais : menu de langue en bas à gauche."],
        "mobile_h": "16. Sur téléphone",
        "mobile": "L'interface s'adapte aux petits écrans. Pour recevoir les rappels sur le téléphone, importez le fichier .ics dans l'agenda du téléphone.",
    },
    "en": {
        "title": "HomeDesk — User Guide",
        "sub": "Your home, well kept. Version 1.1",
        "demo": "Screenshots show a fictional demo house.",
        "intro": "HomeDesk is a web app that runs on your own computer. It brings together an action plan suggested by AI from your reports, maintenance reminders, equipment with manuals and warranties, contractors, quotes and costs, plus an assistant that answers by citing the document and page.",
        "install_h": "1. Install and start",
        "install": [
            "Install Python 3.10 or newer (python.org) and tick “Add python.exe to PATH”.",
            "Copy the HomeDesk folder anywhere, e.g. C:\\HomeDesk.",
            "Double-click start_homedesk.bat. The first run installs what it needs (Internet required).",
            "Your browser opens http://127.0.0.1:8765. Keep the black window open while you use it; close it to stop.",
            "Follow the welcome screen: folders, indexing, AI review, approval.",
        ],
        "sections": [
            ("onboarding", "2. First run", "HomeDesk starts empty. The welcome screen walks you through four steps: point to the manuals folder (one sub-folder per appliance) and the reports folder, index the documents, run the AI review, then approve the suggestions."),
            ("review", "3. AI review", "The chosen model reads your reports and manuals in batches of pages. It suggests actions (priority 1 to 4), periodic maintenance tasks and warranty terms. Each suggestion cites a page and a sentence: HomeDesk checks the sentence is really there and flags duplicates. Nothing enters the plan without your approval: Accept, Edit then accept, or Reject. Documents already analysed are skipped unless they changed."),
            ("dashboard", "4. Dashboard", "Urgent actions (P1) with their sources, tasks for the next 45 days, warranty status, your contractors and a seasonal tip. The search box looks through documents, actions and equipment."),
            ("actions", "5. Action plan", "Actions in four priorities: P1 safety, P2 stop the water, P3 health (air and water), P4 planned. Filter by priority or status; “+ Action” adds one by hand."),
            ("action-detail", "6. Action detail", "Each “Sources & photos” card opens the document at the right page. Change the status, add quotes (and tick the chosen one), expenses and log notes."),
            ("calendar", "7. Calendar & reminders", "The month with recurring tasks and due dates. “Done” records the date and schedules the next one; “Snooze 7 d” postpones it. “Export to my calendar (.ics)” creates a file for Outlook, Google Calendar or iPhone, with a reminder the day before."),
            ("equipment", "8. Equipment & manuals", "Each sub-folder of the manuals folder becomes an equipment record. Badges show manuals, photos and warranty status."),
            ("equipment-detail", "9. Equipment detail", "Brand, model, purchase date, warranty (computed from the purchase date when the review found its length), documents, maintenance tasks and linked actions. The assistant searches this appliance's manuals first."),
            ("assistant", "10. Assistant", "Ask in English or French. HomeDesk finds the relevant passages in all your documents, then the chosen model writes the answer with references [1], [2]… Each source opens the PDF at the cited page."),
            ("contractors", "11. Contractors", "Record trade, contact details, RBQ licence and, where relevant, CMEQ (electrical) or CMMTQ (plumbing, gas). “Check the RBQ registry” opens the official registry."),
            ("costs", "12. Costs & budget", "Budget and spending by priority, chosen quotes and yearly totals."),
            ("settings", "13. Settings", "Folders, house name, default AI model, local servers, API keys (never sent back to the interface), and backup: Export creates a JSON file of all your data; Import adds it to another installation without overwriting anything."),
        ],
        "ai_h": "14. Choosing a model",
        "ai_rows": [("Mode", "Privacy", "Setup"),
                    ("Search only", "Everything stays on the computer", "Nothing"),
                    ("Ollama", "Everything stays on the computer", "ollama.com then: ollama pull llama3.1"),
                    ("LM Studio", "Everything stays on the computer", "lmstudio.ai, start the local server"),
                    ("Claude", "Excerpts sent to Anthropic", "API key in Settings"),
                    ("GPT", "Excerpts sent to OpenAI", "API key in Settings")],
        "data_h": "15. Your data",
        "data": ["All data lives in data\\homedesk.db; Settings › Export makes a JSON copy.",
                 "Manuals and reports are never modified; HomeDesk only reads them. With Claude or GPT, text sent for review or questions goes to that provider.",
                 "The server only listens on your computer (127.0.0.1).",
                 "To switch to French: language menu at the bottom left."],
        "mobile_h": "16. On a phone",
        "mobile": "The interface adapts to small screens. To get reminders on your phone, import the .ics file into the phone's calendar.",
    },
}


def shot(name: str, lang: str, width: float = 6.9 * inch):
    p = SHOTS / f"{name}-{lang}.png"
    if not p.exists():
        return Spacer(1, 4)
    from reportlab.lib.utils import ImageReader
    w, h = ImageReader(str(p)).getSize()
    img = Image(str(p), width=width, height=width * h / w)
    img.hAlign = "LEFT"
    return img


def footer(canvas, doc):
    canvas.saveState()
    canvas.setFont(FONT, 8)
    canvas.setFillColor(MUTED)
    canvas.drawString(0.8 * inch, 0.5 * inch, "HomeDesk")
    canvas.drawRightString(letter[0] - 0.8 * inch, 0.5 * inch, str(doc.page))
    canvas.restoreState()


def build(lang: str) -> Path:
    t = T[lang]
    out = ROOT / "docs" / f"HomeDesk-Guide-{lang.upper()}.pdf"
    doc = SimpleDocTemplate(str(out), pagesize=letter, leftMargin=0.8 * inch, rightMargin=0.8 * inch,
                            topMargin=0.8 * inch, bottomMargin=0.8 * inch, title=t["title"], author="HomeDesk")
    s = [Paragraph(t["title"], H1), Paragraph(t["sub"], SMALL), Spacer(1, 8), Paragraph(t["intro"], P),
         Paragraph(t["demo"], SMALL),
         shot("dashboard", lang, width=5.6 * inch), Spacer(1, 6), Paragraph(t["install_h"], H2)]
    s += [Paragraph(x, LI, bulletText=f"{i}.") for i, x in enumerate(t["install"], 1)]
    s.append(PageBreak())
    for i, (name, h, txt) in enumerate(t["sections"]):
        s.append(KeepTogether([Paragraph(h, H2), Paragraph(txt, P), shot(name, lang, width=4.9 * inch)]))
    tbl = Table([[Paragraph(c, SMALL if r else ParagraphStyle("th", parent=SMALL, fontName=BOLD, textColor=INK)) for c in row]
                 for r, row in enumerate(t["ai_rows"])], colWidths=[1.3 * inch, 2.4 * inch, 3.2 * inch])
    tbl.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 0.5, LINE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                             ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
    s += [KeepTogether([Paragraph(t["ai_h"], H2), tbl]), Paragraph(t["data_h"], H2)]
    s += [Paragraph(x, LI, bulletText="•") for x in t["data"]]
    s.append(KeepTogether([Paragraph(t["mobile_h"], H2), Paragraph(t["mobile"], P), shot("mobile", lang, width=2.4 * inch)]))
    doc.build(s, onFirstPage=footer, onLaterPages=footer)
    return out


if __name__ == "__main__":
    for lang in ("fr", "en"):
        print(build(lang))
