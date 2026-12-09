# HomeDesk

**La maison, bien tenue.** HomeDesk est une application web qui tourne sur votre ordinateur pour gérer l'entretien d'une maison. Donnez-lui vos manuels d'appareils et vos rapports (inspection, expertises, analyses) : l'IA propose un **plan d'actions priorisé**, un **calendrier d'entretien** et les **garanties**, que vous validez une à une. Ensuite, un assistant répond à vos questions **en citant le document et la page**.

*[English below](#english)*

📘 **Guide d'utilisation (PDF)** : [Français](docs/HomeDesk-Guide-FR.pdf) · [English](docs/HomeDesk-Guide-EN.pdf)

![Tableau de bord](docs/screenshots/dashboard-fr.png)
<sub>Captures : maison fictive de démonstration.</sub>

## Ce que fait HomeDesk

| | |
|---|---|
| **Analyse IA** | Le modèle lit vos rapports et manuels par lots de pages et propose actions, entretien périodique et garanties. Chaque proposition cite une page et une phrase ; HomeDesk **vérifie que la phrase est bien sur la page** et signale les doublons. Rien n'entre dans le plan sans votre accord. |
| **Plan d'actions** | 4 priorités (sécurité, eau, santé, planifié), statut, échéance, budget, dépendances, journal, questions à poser à l'entrepreneur. Chaque action renvoie à la page d'origine. |
| **Calendrier et rappels** | Tâches récurrentes ; « C'est fait » calcule la prochaine date. Export `.ics` vers Outlook, Google Agenda ou l'iPhone. |
| **Équipements et manuels** | Chaque sous-dossier de votre dossier de manuels devient un équipement, avec PDF, photos, date d'achat et garantie (calculée quand l'analyse trouve sa durée). |
| **Assistant** | Recherche plein texte dans tous vos documents, puis réponse du modèle de votre choix, avec citations. |
| **Modèles locaux ou infonuagiques** | Ollama et LM Studio (rien ne quitte l'ordinateur), Claude ou GPT (clé API), ou recherche seule sans IA. |
| **Entrepreneurs et coûts** | Licences RBQ, CMEQ ou CMMTQ, soumissions par action, dépenses, budget par priorité. |
| **Bilingue** | Interface en français et en anglais ; l'IA répond dans la langue choisie. |
| **Sauvegarde** | Export et import de toutes vos données en JSON. |

## Captures d'écran

| Premier lancement | Analyse IA : propositions à valider |
|---|---|
| ![Accueil](docs/screenshots/onboarding-fr.png) | ![Analyse](docs/screenshots/review-fr.png) |
| **Fiche d'une action** | **Équipement et assistant** |
| ![Action](docs/screenshots/action-detail-fr.png) | ![Équipement](docs/screenshots/equipment-detail-fr.png) |
| **Calendrier** | **Assistant** |
| ![Calendrier](docs/screenshots/calendar-fr.png) | ![Assistant](docs/screenshots/assistant-fr.png) |

## Installation (Windows)

1. Installez **Python 3.10 ou plus récent** depuis [python.org](https://www.python.org/downloads/) en cochant *Add python.exe to PATH*.
2. Téléchargez ce dépôt (*Code › Download ZIP*) ou clonez-le.
3. Double-cliquez sur **`start_homedesk.bat`**.

Le script crée un environnement Python dans `.venv`, installe les dépendances, crée `config.json`, puis ouvre <http://127.0.0.1:8765>. L'écran d'accueil vous guide ensuite :

1. **Dossiers** : un dossier de manuels (un sous-dossier par appareil : `Manuels\Échangeur d'air\`, `Manuels\Chauffe-eau\`…) et un dossier de rapports.
2. **Indexation** : HomeDesk lit le texte de chaque page des PDF (quelques minutes la première fois, quelques secondes ensuite).
3. **Analyse IA** : choisissez un modèle et lancez l'analyse des rapports, puis des manuels.
4. **Validation** : acceptez, modifiez ou rejetez chaque proposition.

macOS ou Linux : `./start_homedesk.sh`.

**Démarrage automatique (Windows)** : double-cliquez sur **`install_autostart.bat`**. HomeDesk démarrera, fenêtre réduite, à chaque ouverture de session ; ouvrez ensuite l'adresse affichée (par défaut <http://127.0.0.1:8765>). Pour annuler : **`uninstall_autostart.bat`**.

### Choisir un modèle

| Mode | Confidentialité | Installation | Pour l'analyse |
|---|---|---|---|
| Recherche seule | Tout reste sur l'ordinateur | Rien | Non disponible |
| Ollama | Tout reste sur l'ordinateur | [ollama.com](https://ollama.com), puis `ollama pull llama3.1` | Correct ; un modèle plus gros donne de meilleurs résultats |
| LM Studio | Tout reste sur l'ordinateur | [lmstudio.ai](https://lmstudio.ai), démarrer le serveur local | Idem |
| Claude | Le texte analysé est envoyé à Anthropic | Clé API dans Réglages | Recommandé pour les longs rapports |
| GPT | Le texte analysé est envoyé à OpenAI | Clé API dans Réglages | Bon |

Le menu « Modèle » permet de changer de modèle à chaque analyse ou question. **Lister les modèles** (Réglages) interroge chaque fournisseur.

### Réglages

Dans l'application (**Réglages**) ou dans `config.json` :

| Clé | Rôle |
|---|---|
| `manuals_dir`, `reports_dir` | Dossiers des manuels et des rapports |
| `default_provider` | `search`, `ollama`, `lmstudio`, `anthropic` ou `openai` |
| `ollama_model`, `lmstudio_model`, `anthropic_model`, `openai_model` | Modèle utilisé par chaque fournisseur |
| `anthropic_api_key`, `openai_api_key` | Clés API (jamais renvoyées à l'interface) |
| `seed_file` | Profil JSON à charger au premier lancement (facultatif) |

Les variables d'environnement `HOMEDESK_CONFIG`, `HOMEDESK_MANUALS_DIR`, `HOMEDESK_REPORTS_DIR`, `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`… ont priorité sur `config.json`.

### Démarrer avec ses propres données

Un fichier **`seed.json`** placé à côté de `README.md` (ou dans `data/`) est importé au premier lancement. Il a le même format qu'un export (**Réglages › Exporter**). Il est exclu de Git : vos données restent chez vous.

## Vos données

- Tout est dans `data/homedesk.db` (SQLite) ; **Réglages › Exporter** en fait une copie JSON.
- Vos manuels et rapports ne sont **jamais modifiés** : HomeDesk ne fait que les lire.
- Le serveur n'écoute que sur `127.0.0.1` (votre ordinateur).
- Avec Claude ou GPT, le texte des documents analysés et des extraits utiles aux questions est envoyé au fournisseur. Avec Ollama ou LM Studio, rien ne sort.
- `config.json`, `seed.json` et `data/` sont exclus de Git.

## Pour les développeurs

```
homedesk/        serveur Flask, base SQLite
  app.py         API REST
  indexer.py     texte des PDF page par page (pdfminer.six), recherche FTS5
  analyzer.py    analyse IA par lots de pages, vérification des citations, propositions
  assistant.py   recherche + invite + citations
  llm.py         Ollama, LM Studio, Anthropic, OpenAI (urllib, sans SDK)
  profile.py     export / import JSON
static/          interface (HTML, CSS, JavaScript sans dépendance), i18n.js
tests/           pytest (l'IA y est simulée)
tools/           maison de démonstration, captures d'écran, guide PDF
```

```bash
pip install -r requirements-dev.txt
pytest
python -m homedesk --no-browser                  # serveur
python -m homedesk --index-only                  # indexer puis quitter
python tools/make_demo.py /tmp/demo              # maison fictive, analyse simulée
HOMEDESK_CONFIG=/tmp/demo/config.json python -m homedesk --no-browser
python tools/screenshots.py                      # captures (serveur lancé)
python tools/build_docs.py                       # guides PDF
```

Ajouter une langue : copiez le bloc `en` de `static/i18n.js`, traduisez-le, ajoutez l'option dans `static/index.html` et les invites dans `homedesk/analyzer.py` et `homedesk/assistant.py`.

---

<a id="english"></a>
## English

**Your home, well kept.** HomeDesk is a web app that runs on your own computer to manage a house's upkeep. Point it at your appliance manuals and house reports (inspection, expert reports, lab tests): AI suggests a **prioritized action plan**, a **maintenance calendar** and **warranties**, which you approve one by one. Then an assistant answers your questions **citing the document and page**.

![AI review](docs/screenshots/review-en.png)

**Features**
- **AI review:** the model reads reports and manuals in batches of pages and suggests actions, periodic maintenance and warranty terms. Each suggestion cites a page and a sentence; HomeDesk **checks the sentence is really on that page** and flags duplicates. Nothing enters the plan without your approval.
- **Action plan, calendar & reminders** (with `.ics` export), **equipment & manuals** with warranties, **assistant** with citations.
- **Local or cloud models:** Ollama, LM Studio (nothing leaves your computer), Claude or GPT (API key), or search only.
- **Contractors & costs**, **JSON export/import**, **French and English** UI.

**Install (Windows):** install Python 3.10+, download this repo, double-click `start_homedesk.bat`, then follow the welcome screen at <http://127.0.0.1:8765>: folders → indexing → AI review → approval. To start HomeDesk automatically at Windows sign-in, run `install_autostart.bat` (undo with `uninstall_autostart.bat`).

| Welcome | Equipment & assistant |
|---|---|
| ![Welcome](docs/screenshots/onboarding-en.png) | ![Equipment](docs/screenshots/equipment-detail-en.png) |

**Privacy:** data lives in `data/homedesk.db`; your documents are read-only; the server listens on `127.0.0.1` only. With Claude or GPT, the analysed text is sent to that provider. `config.json`, `seed.json` and `data/` are git-ignored.

<sub>Screenshots show a fictional demo house.</sub>
