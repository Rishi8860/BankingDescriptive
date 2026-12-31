# RBI & Banking Descriptive Coach

A cross-platform desktop application for practicing descriptive answers for **RBI Grade B** and **IBPS/SBI PO** exams. It generates exam-style questions with Google Gemini, lets you write timed or untimed answers, evaluates them through a LangChain/LangGraph agentic workflow, highlights the exact weak lines in your answer, and tracks your progress locally.

Everything runs on your machine — no backend server, no accounts, no cloud database.

## Features

### Practice

- **Current Affairs MCQ tests** — upload a monthly current-affairs PDF once; the app extracts text page-by-page, uses a LangGraph coverage-auditing workflow to generate exam-oriented MCQs, stores question/options/correct answer/explanation/source excerpt/page in SQLite, and provides randomized scored quizzes with monthly and topic-wise progress tracking
- **AI-generated questions** for all descriptive papers:
  - RBI Grade B — Economic & Social Issues (15-marker analytical / 10-marker conceptual)
  - RBI Grade B — Finance & Management (15-marker analytical / 10-marker conceptual)
  - RBI Grade B — English Writing Skills (essay, précis, comprehension)
  - IBPS/SBI PO — Descriptive English (formal letters, informal letters, essays)
- **Detailed predefined topic lists** per paper, aligned to the exam syllabus (32 ESI topics, 34 Finance & Management topics, and more), with the option to type any custom topic
- **Daily practice** — one fresh question generated per paper per day, cached so the same question stays available all day
- **Timed exam mode** with countdown and auto-submit, or untimed practice
- Draft **autosave** — answers are never lost if evaluation fails or the app closes
- Reusable local **question bank** with exam/paper/topic/type filtering

### Evaluation

- Examiner-style scoring scaled to the question's actual marks
- **Exam-aware rubrics** — RBI answers are judged on relevance, conceptual accuracy, analytical depth, current examples, structure and language; IBPS letters on format/salutation/closing, content, tone, grammar and word count
- **Inline highlighting** of the exact weak lines in your answer, color-coded by severity, each with:
  - what is wrong and why it matters
  - how to improve it
  - a suggested rewrite
- Section-wise score breakdown, examiner overview, **model answer**, and a full **improved answer**

### Progress

- Local progress log of every attempt: score, time taken, word count, strongest/weakest areas
- Score trends, topic-wise averages, recurring weakness tracking
- Streaks and per-paper statistics on the dashboard

## Tech stack

| Layer | Technology |
|---|---|
| Desktop UI | PySide6 (Qt) |
| LLM orchestration | LangChain + LangGraph agentic workflows |
| Structured output | Pydantic v2 with `PydanticOutputParser` |
| Model | Google Gemini (`gemini-3.5-flash` by default, configurable) |
| Local storage | SQLite |
| API-key storage | OS credential manager via `keyring` (Windows Credential Manager / macOS Keychain / Linux Secret Service) |
| Tests | pytest + offscreen Qt smoke tests |

## Architecture

```
PySide6 Desktop UI
        |
        v
Application Services  (background worker threads — UI never blocks)
  |-----------|------------|
  |           |            |
Question   Evaluation   Progress
Service    Service      Service
  |           |
  +-----+-----+
        |
  LangGraph workflows  (generate -> validate -> retry, evaluate -> parse -> normalize)
        |
  Gemini API (structured JSON via PydanticOutputParser)

Local storage:
- SQLite database for questions / attempts / evaluations / progress
- OS keyring for the Gemini API key (never written to files or logs)
```

Both agentic workflows live in `rbi_descriptive_coach/agents/workflows.py`:

1. **Question generation graph** — builds an exam-aware prompt, invokes Gemini, parses and validates the structured output, retries with a correction prompt on malformed responses.
2. **Evaluation graph** — selects the correct rubric for the exam/paper/question type, evaluates with exact-span extraction requirements, normalizes and scales scores to the question's marks, then aligns improvement spans back to character offsets in the original answer (exact, case-insensitive, and whitespace-flexible matching with graceful fallback).

3. **Current-affairs MCQ graph** — extracts page-aware chunks from an uploaded PDF, generates grounded MCQs, runs a supplemental coverage-audit pass for missed facts, validates four-option structure, deduplicates questions, and persists source excerpts/page references for verification.

## Download

Prebuilt Windows installers are published as [GitHub Releases](https://github.com/Rishi8860/BankingDescriptive/releases). Download the latest `BankingDescriptiveCoach-Setup-x.y.z.exe`, run the wizard, and start practicing — no Python required.

## CI/CD

Every push to `main` triggers the GitHub Actions pipeline (`.github/workflows/release.yml`):

1. **Test** — installs dependencies and runs the pytest suite; the release is skipped if tests fail.
2. **Build** — PyInstaller bundles the app, Inno Setup compiles the installer.
3. **Release** — the patch version is auto-incremented from the latest `v*` git tag, a new tag is created, and the installer is attached to a new GitHub Release marked as latest.

To set a new minor/major release baseline, push its tag manually first (e.g. `git tag v1.0.0 && git push --tags`) — the next push to `main` increments from the highest existing tag.

## Setup

Requires **Python 3.11+**.

```bash
git clone https://github.com/<your-username>/<your-repo>.git
cd <your-repo>
python -m venv .venv
```

Install dependencies:

```bash
# Windows
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt

# macOS / Linux
.venv/bin/python -m pip install -r requirements-dev.txt
```

## Run

Windows:

```bat
run_app.bat
```

Any platform:

```bash
python -m rbi_descriptive_coach.main
```

### First launch

1. Get a Gemini API key from [Google AI Studio](https://aistudio.google.com/apikey).
2. Open **Settings** in the app, paste your key, pick a model, and click **Test Gemini connection**.
3. The key is stored in your operating system's credential manager — never in plain-text files, never in the database, and never in this repository.

If a `GEMINI_API_KEY` environment variable is set, the app can use it as a fallback when no key is saved in the credential manager.

## Test

```bash
python -m pytest -q
```

The test suite covers highlight-span alignment, repository persistence/migrations, and the LangGraph evaluation workflow with mocked models. UI smoke tests run offscreen (`QT_QPA_PLATFORM=offscreen`).

## Project structure

```
rbi_descriptive_coach/
  main.py                  entry point
  config.py                exam/paper/topic configuration, models, paths
  models.py                Pydantic request/question/evaluation models
  agents/
    workflows.py           LangGraph generation + evaluation graphs
  services/
    gemini.py              Gemini client factory
    highlighting.py        exact-span alignment for inline feedback
    keyring_service.py     secure API-key storage
  storage/
    repository.py          SQLite schema, migrations, persistence, stats
  ui/
    main_window.py         navigation shell, worker wiring
    dashboard_page.py      daily per-paper practice rows, stats
    practice_page.py       exam/paper/topic cascading setup form
    writing_page.py        timed answer editor with autosave
    results_page.py        scores, inline highlights, model/improved answers
    current_affairs_page.py PDF import, MCQ quiz interface, preparation tracking
    question_bank_page.py  generated question library
    progress_page.py       attempt history and trends
    settings_page.py       API key, model, strictness
    widgets.py             LoadingButton (idempotent async actions), card shadows
    workers.py             background thread execution
tests/                     pytest suite
```

## Building the Windows installer

End users do not need Python. To produce the installer yourself:

```bat
build_installer.bat
```

This runs two steps:

1. **PyInstaller** (`banking_descriptive_coach.spec`) bundles the app into `dist/BankingDescriptiveCoach/` — a self-contained folder with the Python runtime, Qt, and all dependencies.
2. **Inno Setup** (`installer.iss`, install with `winget install JRSoftware.InnoSetup`) compiles that folder into `installer_output/BankingDescriptiveCoach-Setup-<version>.exe` — a wizard-style installer with Start Menu entry, optional desktop shortcut, and an uninstaller. It supports per-user installs without admin rights.

Distribute the single `BankingDescriptiveCoach-Setup-x.y.z.exe` (for example as a GitHub Release asset). Users download it, run the wizard, and start practicing — first launch asks only for their Gemini API key.

### SmartScreen / unsigned-binary warning

The installer is **not code-signed**, so Windows SmartScreen (and Smart App Control on some Windows 11 machines) may warn or block it. Users can click **More info → Run anyway**. To remove the warning entirely, sign both `BankingDescriptiveCoach.exe` and the installer with a code-signing certificate — free for open-source projects via [SignPath](https://signpath.org/), or a standard OV/EV certificate. Then add the `SignTool` directive to `installer.iss`.

## Privacy and security

- **Answers stay local.** Progress history lives in a SQLite database in your user data directory. There is no telemetry.
- When you submit an answer, the question and answer text are sent to Google's Gemini API for evaluation — that is the only network call the app makes.
- Your API key is stored only in the OS credential manager. It is never written to the project directory, the database, exports, or logs.
- Never commit your API key. The `.gitignore` already excludes `.env` files, databases, and virtual environments.

## Notes and limitations

- Gemini scores are **practice estimates**, not official RBI/IBPS evaluation. Use the feedback directionally.
- AI-generated questions are exam-*style* questions, not official previous-year questions.
- Linux requires a running Secret Service implementation (e.g. GNOME Keyring) for secure key storage.

## Roadmap

- [x] PyInstaller + Inno Setup packaging for Windows
- [ ] PyInstaller packaging for macOS / Linux
- [ ] Current-affairs grounded question generation
- [ ] Export progress reports (CSV / PDF)
- [ ] Official previous-year question bank
- [ ] Richer analytics (per-criterion trends, writing speed)

## License

Free for personal, educational, and other **non-commercial** use. **Commercial use requires prior written permission** — see [LICENSE](LICENSE) for details and contact information.
