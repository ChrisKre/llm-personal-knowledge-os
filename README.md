# llm-personal-knowledge-os

**A personal learning app. Share anything that interests you, read what matters in it, and later practise it.**

You tap *Share* on your phone and pick the app. It reads the whole article, video, PDF or photo and gives you a short summary with the key ideas. Every idea can carry an exact quote from the source, and everything is filed under a topic.

> **Status:** the first of three steps is built. Work is tracked in [GitHub issues](https://github.com/ChrisKre/llm-personal-knowledge-os/issues).

| Step | What it brings | Status |
|---|---|---|
| 1. Share and read | Save from the share menu, get a summary linked to a topic | Built, not yet running on a server |
| 2. Connect | Merge new material into topics, link topics to each other, ask your notes questions | Planned |
| 3. Learn daily | A five-minute session that adapts to you, with a phone reminder | Planned |

## How it works

```mermaid
flowchart LR
    P[Phone share menu<br/>or the app itself] --> I[(items/<br/>the original)]
    I --> T[Full text<br/>web page · PDF · photo · YouTube]
    T --> C[Claude<br/>summary, key ideas, topic]
    C --> W[(wiki/<br/>sources and topics)]
    W --> A[App]
    W --> O[Obsidian, if you like]
```

- **Saving is instant.** Without a connection, shares wait on the phone and are sent later.
- **Nothing is cut off.** The app reads the whole text. If something is too long or can't be read, it says so.
- **Quotes are checked.** A quote that isn't word for word in the source is dropped.
- **Your notes are plain files.** Markdown in a folder you own, no database. Anything you write on a topic page outside the marked section is kept.

## Try it on your computer

Needs Python 3.11 or newer.

```bash
python -m venv .venv && source .venv/bin/activate    # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env      # set APP_PASSWORD, ANTHROPIC_API_KEY and APP_INSECURE_COOKIES=1
cp -r sample_vault data   # optional: start with two fictional notes
uvicorn app.main:create_app --factory
```

Open http://localhost:8000. To use it from your phone it needs a server: see [Put the app on a server](doc/DEPLOY.md).

## Code

| Path | Contents |
|---|---|
| `app/main.py` | Web pages, saving, sign-in |
| `app/worker.py` | Reads saved items one by one in the background |
| `app/sources/` | Full text from web pages, PDFs and YouTube |
| `app/digest.py` | The Claude calls: summary, and text from photos and scans |
| `app/wiki.py` | Writes the Markdown pages |
| `app/static/sw.js`, `outbox.js` | Receive shares on the phone and keep them until they are sent |
| `sample_vault/` | Fictional example notes |

## Privacy

- This repository contains no personal data. Your notes live in `data/`, which git ignores, or in the folder set with `KOS_VAULT_ROOT`.
- What you save is sent to the Claude API to be summarised. Links to YouTube videos are sent to the Gemini API.

## History

Until December 2026 this was a Telegram bot for diary entries and Spanish vocabulary. That version, with its documents and session logs, is kept under the tag [v0.1.0](https://github.com/ChrisKre/llm-personal-knowledge-os/tree/v0.1.0).

## License

[MIT](LICENSE) © 2026 Christopher Kremkow
