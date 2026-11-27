# Parlons

A lightweight French conversation coach. Vanilla TypeScript and CSS on the frontend, Python/FastAPI and SQLite on the backend. No frontend runtime libraries.

Listen, record a reply, review helpful corrections, then retry or continue. Choose the underlying conversation model, and independently adjust listening speed to **0.65x, 0.8x, 1x, or 1.15x**.

## What is implemented

- Responsive chat interface, learning-path view, preferences, and practice history.
- Server-configured model selection, saved per conversation.
- Pitch-preserving playback speed, remembered on your device.
- Three original A1 introduction lessons: guided, scenario, and transfer practice.
- A full A2 practice band: 25 app levels (26-50), 75 original conversations, vocabulary/grammar focus, and five review challenges.
- Four selectable task categories: conversation, single-answer Q&A, explanation, and photo description. The three new categories have one task each at A1 level 1 and A2 levels 26-28 (12 new tasks).
- Per-task and per-level completion, based on all saved practice rather than only recent history.
- Microphone recording with automatic submission on Stop, cancellation before submission, and a 60-second browser limit (180 seconds for new Q&A).
- French transcription, structured feedback, transcript editing, correction audio, retry, and deliberate Continue.
- Text-input fallback, hidden/revealable coach transcripts, and replay controls.
- Homepage topic composer with an A1-C2 practice-level choice; topic sessions stay separate from the authored curriculum.
- Per-message response editing, redo, and coach regeneration with easier/harder difficulty and custom guidance.
- SQLite persistence, session restoration, objective-based summaries, and conversation deletion.
- Local email/password accounts with private, user-owned conversations in a shared SQLite database.
- Explicit provider errors and recovery of saved transcripts after failed feedback.

This is a local practice pilot, not the complete A1-C2 curriculum. The A2 band is available as original draft content; all lessons await educator review. Completing lessons is not CEFR certification. Further band expansion, placement, spaced review, content-based lessons, and hosted multi-user access remain in the [project plan](PROJECT_PLAN.md).

## Requirements

- Python 3.11+ (validated here with 3.13).
- Node.js 22.12+ and npm.
- An OpenAI API key with access to the configured chat, transcription, and speech models.
- A modern browser with microphone support; use localhost or HTTPS for recording.

## Setup on Windows

Run from the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r .\backend\requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

If you already have `.env`, keep it; do not overwrite it. Set `OPENAI_API_KEY` there. Optional model and voice settings are documented in `.env.example`. The backend reads the root `.env` without sending the key to the browser. Actual model access depends on your OpenAI account.

```powershell
Set-Location .\frontend
npm ci
npm run build
Set-Location ..
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000** and create an account. Start a lesson, review the data-use notice, then choose Let's talk. Coach audio streams and plays automatically. Tap Record, speak, then **Stop & send**; there is no separate preview/Send step. Use Cancel recording to discard before submission. After feedback, choose Try again or Continue. If the browser blocks playback, use Listen once to enable it. You can always reveal the transcript.

Use **one backend worker**: the local pilot serializes conversation updates in one process. Restart after changing server configuration, curriculum, photo assets, or rebuilding the frontend.

### Frontend development

Run the backend as above. In a separate terminal:

```powershell
Set-Location .\frontend
npm run dev
```

Open the localhost URL printed by Vite. Its API proxy forwards to port 8000; no permissive cross-origin API configuration is needed.

## Checks

From the repository root:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s backend\tests -t . -v
Set-Location .\frontend
npm run build
```

Backend tests replace provider calls with explicit test doubles; they do not consume API credits. Real speech quality, microphone permissions, latency, and model feedback quality also need hands-on testing with a configured provider.

For offline browser testing, run `.\.venv\Scripts\python.exe -m backend.tests.browser_server` and open **http://127.0.0.1:8766**. This explicit test server uses a temporary database, fake model replies, and silent audio. It is not the real practice server and never calls OpenAI.

## Model and speed behavior

`CONVERSATION_MODELS` is a comma-separated allowlist. The model picker applies to **new** lessons; restored conversations retain their original model. Speech recognition and synthesis use the separate `TRANSCRIPTION_MODEL`, `SPEECH_MODEL`, and `SPEECH_VOICE` settings.

Listening speed defaults to **1x** on a new device and changes browser playback immediately, with pitch preservation where supported. An explicitly saved speed preference is preserved. Listening speed does not change model selection, difficulty, transcript evaluation, or recording speed. If sending fails, the retained recording can be previewed at its original speed and resent.

Coach speech and correction audio share the same generation settings: base speed **1.0** and normal everyday adult French conversational speed, with connected speech and expressive intonation. Instructions explicitly discourage slowing down for learners, stretching syllables, or adding teaching pauses; use the playback slider for slower listening. Rhythm, emphasis, and pauses follow sentence meaning rather than rigid timing. These instructions apply to instruction-capable speech models such as the default `gpt-4o-mini-tts`; legacy `tts-1` and `tts-1-hd` remain compatible but do not support those instructions. A2 and topic practice do not switch speech speed. The browser slider remains independent, and **1x means unchanged generated audio, not a guaranteed words-per-minute rate**; natural variation is intentional.

Voice choice also affects perceived naturalness. OpenAI [recommends `marin` and `cedar` for best quality](https://developers.openai.com/api/docs/guides/text-to-speech#voice-options), but its built-in voices are optimized for English; compare the same French passage before changing `SPEECH_VOICE`. Voice changes require a backend restart. Generated audio is AI speech, not a human recording.

OpenAI currently [schedules the existing Speech API models for retirement on January 6, 2027](https://developers.openai.com/api/reference/resources/audio/subresources/speech/methods/create). Migrating speech generation is a separate follow-up; this change preserves the current turn-based streaming API.

Feedback is based on recognized text, not a pronunciation assessment. If recognition is wrong, choose **That's not what I said**, edit the transcript, and check it again. A retry stays on the same turn; only the chosen accepted attempt becomes part of the coach's conversation context.

New turns automatically scroll to the latest response and feedback, including during automatic audio playback. While reviewing earlier messages, transcript toggles and playback updates preserve your scroll position.

## Starting and reshaping conversations

### A2 guided learning

Choose **A2** on the homepage or in **Learning path**. Expand any level to choose **Guided practice**, **Scenario practice**, or **Transfer challenge**. Levels 26-50 follow the original 25-level-per-band roadmap; A1 remains a three-lesson starter, and there is no artificial completion lock preventing access to A2.

The A2 progression covers:

- **26-30:** Invitations, arrangements, preferences, celebrations, and organizing an outing.
- **31-35:** Recent events, weekends, holidays, past routines, and short stories.
- **36-40:** Trip planning, accommodation, transport problems, weather, and adapting a trip.
- **41-45:** Housing, work/study routines, appointments, services, and routine problems.
- **46-50:** Purchase returns, simple advice, future plans, explanations, and an everyday-conversation checkpoint.

Every fifth level includes review in its transfer challenge. Open **Words & patterns** in a lesson briefing or conversation to see target vocabulary, grammar guidance, and original phrase examples. The coach receives this same authored focus for replies and feedback; examples are optional support, not mandatory scripts. Coach turns require one question until task completion and no new question in the closing; invalid output is rejected and retried once to preserve the turn-by-turn experience.

Lessons live in `curriculum\fr\a2\lessons.json`, with source references and review status. The lesson snapshot saved with a conversation includes its language focus; existing conversations without these fields still restore. Band selection is remembered on the device independently of model and listening speed.

### Task categories and completion

Each available level has category controls. **Conversation** preserves the existing guided, scenario and transfer variants. **Q&A** asks one broad question for one extended answer, with a 2-3 minute target, redo support, and no follow-up interview. Shorter answers and text input are welcome; this duration is not a CEFR requirement. **Explain something** invites a connected answer followed by clarification. **Describe a photo** uses a locally stored photograph that is also supplied to the model for grounded replies and feedback.

The new categories currently cover only A1 level 1 and A2 levels 26-28; other levels show **Coming later**. No additional runtime libraries were added.

A task is complete when **all its goals are demonstrated and the minimum accepted replies are reached in one saved practice**: conversation 3, Q&A 1, explanation 2, photo description 3. Continue accepts a response in conversational tasks; Q&A uses **Accept & finish**, which ends the answer even if goals are missing, without falsely completing the task. Pending feedback, transcript edits and unused retries do not count. Q&A retries must demonstrate all goals in the chosen answer; they cannot pool evidence from different attempts. Redo from the accepted response reopens the same question and recalculates progress. Other categories continue with relevant follow-ups. Free-topic sessions stay outside curriculum completion.

Q&A feedback first offers transcript-grounded speaking improvements: organization, reasons/examples, useful connectors and gap-repair phrases, optional better forms, and a comparison to the selected CEFR level. Suggestions remain at that level; A1/A2 are not asked to use advanced exam language. These are original practice guidelines, informed by [CEFR descriptions](https://www.coe.int/en/web/common-european-framework-reference-languages/level-descriptions) and the [DELF A2 presentation](https://www.france-education-international.fr/diplome/delf-tout-public/niveau-a2), not an official rubric or exam score. NCLC and CEFR are separate scales: NCLC-7-style preparation does not certify NCLC 7 or establish an equivalence. Text alone cannot establish pronunciation, spoken fluency, pacing or actual speaking duration.

New Q&A curriculum tasks use version 2. Previously saved version-1 Q&A conversations retain their original multi-turn lesson snapshot; start a new task to use the single-answer format. New Q&A text/transcripts and edits allow up to 6,000 characters; other tasks retain 1,500.

Progress displays the best single saved practice for each stable task ID, across **all** conversations belonging to the signed-in user. Goal coverage and capped reply progress each contribute half of the percentage. Separate practices never combine disjoint goals into artificial completion. A level is complete when every **available** task is complete; coming-later categories do not count.

**Finish practice** remains an early exit and is not a completion shortcut. Rewriting or deleting a saved practice can reduce its task progress; other saved practices still count. Task evidence is derived from SQLite history, not device preferences or a separate completion cache.

Photos and their per-file source/author/license metadata, download URLs, modifications and SHA-256 hashes live in `resources\images\sources.json`. Each source declares its own work under **CC0 1.0**, permitting commercial reuse without attribution or ShareAlike. Credits and license links remain visible voluntarily. The café image is cropped to exclude framed pictures, menus and branded display items; selected scenes avoid identifiable people and prominent protected artworks. No external image host is fetched by the browser or model: authenticated local delivery and base64 vision input use the saved bytes. The source declarations were checked, but CC0 is not a warranty or an endorsement and does not waive unrelated rights. These photo terms are separate from the CC BY-SA lexical references below.

### Topic practice and revisions

On the homepage, type a topic in the chat composer, choose a practice level (A1 by default), and select **Start conversation**. The coach opens a French exchange about that topic using the selected model. This does not complete or unlock curriculum lessons.

Under an accepted learner message:

- **Edit response** replaces that message with a new response awaiting feedback and Continue.
- **Redo from here** returns to the preceding coach prompt so you can record or type again.

Under any coach message, **Adjust coach response** offers easier/original/harder difficulty and optional guidance such as "use shorter questions" or "ask about restaurants." Applying it regenerates that response; preferences persist in subsequent turns. Difficulty adjusts linguistic support independently of playback speed.

These are destructive revisions, not branches. The confirmation dialog explains that the selected response and later messages, attempts, and feedback will be replaced or removed. Earlier history is preserved, and objective progress is recalculated from retained accepted responses. A finished conversation reopens when revised. If replacement generation or feedback fails, the original conversation remains intact. Stale history versions are rejected.

## Accounts and existing history

Create an account with an email and a unique password of 12-128 characters. No Google OAuth setup is needed. Email addresses are login identifiers, **not verified identities**; email verification, password-reset emails, and Google sign-in are not implemented yet.

Passwords are hashed with Argon2id. Seven-day server-side sessions use revocable, opaque tokens in HttpOnly/SameSite cookies; only token hashes are stored. Mutations require CSRF protection, and signup/login attempts are throttled. Account tokens are not stored in browser localStorage. Conversation, feedback, progress, and audio endpoints enforce server-side ownership.

All accounts share `data\parlons.sqlite3`, with each conversation assigned to one user. Existing conversations are migrated in place but remain **unassigned and hidden**, never automatically claimed by the first signup.

To import that old local history into a designated administrator account:

1. Before creating that account, set `AUTH_ADMIN_EMAIL` and a unique `AUTH_ADMIN_SETUP_TOKEN` of at least 32 characters in the root `.env`; keep the secret private and out of Git.
2. Restart the backend. Sign up with that email, expanding **Setting up the designated administrator?** to supply the setup secret.
3. Use **Import local history** in the signed-in sidebar and confirm. This one-time import assigns all unassigned conversations to that administrator only; normal accounts cannot import them.

The setup secret is required only at administrator signup, not ordinary login. Accounts created before configuring the designated email are not automatically promoted. Leave both settings blank if you do not need the old history.

Keep `AUTH_COOKIE_SECURE=false` on HTTP localhost; HTTPS deployment must use `true`. Signing out revokes the current login and clears private UI state. Other tabs reload on account changes.

## Offline French content sources

Downloaded reference material lives in `resources\french`, separately from published lessons and private user data. It is available offline and is not loaded into the frontend or sent to a model automatically.

| Local snapshot | Contents |
| --- | --- |
| `lexique-4.15.tsv.gz` | Complete [Lexique 4.15](https://www.lexique.org/) table: 189,863 word-form rows, including lemmas, grammatical categories, gender, number, verb-form information, phonology, and frequency. |
| `wiktionary-common-fr.jsonl.gz` | [Wiktionary via Kaikki](https://kaikki.org/dictionary/French/): 4,900 records for 3,932 words, including 1,026 verb entries, conjugated forms, English definitions, IPA, and 4,347 usage examples. |
| `wikibooks\*.wiki` | 33 [Wikibooks French](https://en.wikibooks.org/wiki/French) grammar and thematic-vocabulary chapters: articles, pronouns, negation, verb tenses, moods, food, family, travel, and more. Stored as plain UTF-8 wikitext, without media or expanded templates. |
| `a2-seed-words.txt` | Our original editorial selection of everyday words and verbs to prioritize for A2; all seeds have local dictionary records. |
| `sources.json` | Source URLs, attribution, Wikibooks revision IDs, import time, modifications, sizes, and SHA-256 checksums. |

The dictionary selection uses the 4,000 most frequent Lexique lemmas plus the A2 seeds, rather than keeping a 565 MB dictionary in the repo. Explicit plural seeds such as `vacances` retain links to their base-word records. Other dictionary cross-references can point outside the selected subset; use their Wiktionary source pages when needed. Published quotations and audio files are excluded. The complete Lexique table also supports looking up less common words when authoring later levels.

**These are reference sources, not an official A1-C2 vocabulary list or an educator-reviewed curriculum.** Frequency does not establish a CEFR level. Community grammar pages and dictionary senses can contain errors, advanced meanings, or unsuitable language; review and select them before publishing lessons. Some Wikibooks chapters include unresolved template references. The three existing A1 lessons are unchanged. The A2 lesson band is separately authored and available in this local pilot, with educator review pending.

The imported material is distributed under **CC BY-SA 4.0**. Keep attribution and the included `LICENSE-CC-BY-SA-4.0.txt` when redistributing it; adaptations of the licensed material must retain compatible share-alike terms. Upstream Lexique documentation and its README are included. This notice concerns the imported resources, not a new license grant for application code.

To refresh the snapshots, first download the two archives from the URLs in `sources.json` to a temporary location, then run:

```powershell
.\.venv\Scripts\python.exe .\scripts\import_french_resources.py `
  --lexique-archive "C:\path\to\Lexique415.zip" `
  --dictionary-archive "C:\path\to\kaikki-french.jsonl.gz"
```

The importer uses only Python's standard library. It also fetches the selected Wikibooks chapters in one bulk request. Inspect changes and rerun `backend.tests.test_resources` before adopting refreshed reference data.

## Data and deployment boundaries

- This version supports **local accounts**, not public hosting. Keep it bound to `127.0.0.1`; authentication alone does not make it ready for a public tunnel. Public deployment also needs HTTPS, secure cookies, operational safeguards, and account recovery.
- Audio and conversation text, plus the local task photo during photo-description practice, go to OpenAI for the relevant features. OpenAI account policies determine provider-side retention.
- The backend does not intentionally retain audio files. Multipart parsing may temporarily spool uploads; uploaded files are closed after reading. Coach audio streams directly to browser playback instead of waiting for a complete download.
- Conversation text, feedback, and progress are stored in `data\parlons.sqlite3`, excluded from Git. Set `DATABASE_PATH` to change this location.
- The database is not encrypted at rest. Protect it and its backups with OS permissions; API ownership checks do not prevent someone with filesystem access from reading it.
- Delete a conversation from **My progress** to remove its saved history and feedback; derived task progress may decrease. Browser model/speed preferences are separate device-local settings.
- The server enforces a 10 MB audio limit and supported MIME types. The browser stops recording at 60 seconds, or 180 seconds for version-2 Q&A; actual audio duration is not independently decoded/enforced by the server.
- AI output can be inaccurate. Lesson objectives are practice signals, not CEFR certification.

Curriculum references and content-rights guidelines are in the [project plan](PROJECT_PLAN.md). All included lesson text is original, not copied from third-party exercises.
