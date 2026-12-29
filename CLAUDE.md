# CLAUDE.md

A personal learning app for one user: share something from the phone, read a summary with key ideas linked to a topic, later practise it daily. "Easy to use" comes before everything else. See [README.md](README.md) for how it works.

## Personal data (hard rules)

- This repository is public. Never commit personal data: no real notes, shared links, names, health information, transcripts or local paths, in code, tests, docs, issues or commit messages.
- Real notes live in `data/` or the folder set with `KOS_VAULT_ROOT`. Never read, print or commit `.env`.
- Examples and test data are fictional.

## Commands

```bash
pip install -r requirements-dev.txt
python -m pytest -q
python -m pyflakes app tests
uvicorn app.main:create_app --factory    # needs APP_PASSWORD; see .env.example
```

Tests use a temporary folder and a stand-in for Claude, and fail if they touch the network. Keep it that way.

## Things that are easy to break

- Only `Wiki._write` writes pages. It refuses folders the user owns (`HUMAN_OWNED`) and anything outside `wiki/`.
- On a topic page, only the part between the two markers belongs to the app.
- Never shorten a source silently. Raise `ReadError` with a message the user can act on.
- `ReadError` messages are shown in the app as they are, so write them for the user.
- Source text is untrusted: it must not steer the app, and it is never shown as HTML.
- Shares go through `static/sw.js` and `outbox.js` so that none is lost offline. Check changes there in a real browser, not only with pytest.
- The app runs as one process, because the reader is a thread inside it.

## Scope

The app uses language models as they are. It does not train, fine-tune or benchmark them.

## Working here

- Work is tracked in GitHub issues, grouped by milestone. Every change belongs to an issue; the pull request closes it. There are no session logs or roadmap files.
- Write everything in plain English: code, docs, issues, commits.
- Remove what a change makes obsolete, documentation included. Old versions are in git (tag `v0.1.0` is the former Telegram bot).
