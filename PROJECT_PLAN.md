# French Conversation Coach - Project Plan

## 1. Product direction

Build a lightweight, polished web app for practicing spoken French through guided, turn-based conversations.

The idea is strong: a conversation with a clear goal, appropriate difficulty, and a chance to correct yourself is more useful than an unrestricted chatbot alone. Turn-based audio also makes feedback easier to understand and keeps implementation simpler than real-time voice.

**Core promise:** Listen, respond, understand your mistakes, try again, and make progress through a structured French learning path.

### Product principles

- Conversation first, not a dashboard full of features.
- Short, purposeful lessons with achievable outcomes.
- Supportive correction without interrupting every sentence.
- A ChatGPT-like interface, with original styling and a clear learning identity.
- Plain TypeScript, HTML, and CSS on the frontend; a small Python backend.
- One reliable learning loop before a large curriculum or feature set.

### Initial scope

- French only.
- General learning path first.
- Voice input and spoken agent replies, with optional transcripts.
- Selectable AI models, with clear model names rather than a roster of fictional agents.
- Independent conversation audio speed, adjustable before and during lessons.
- Grammar and vocabulary feedback, retry, and continue.
- Persistent lesson history and progress.
- Local pilot with email/password accounts and private user-owned history; public hosting remains out of scope.

### Not in the initial release

Real-time voice, avatars, social features, leaderboards, payments, native mobile apps, a vector database, agent orchestration frameworks, and automated pronunciation scoring.

## 2. The main learning experience

### Starting a lesson

1. Choose a learning level and lesson.
2. Select an available AI model and a comfortable listening speed.
3. See a short briefing: scenario, learning goal, and a few useful expressions.
4. The partner greets the learner in French and asks one appropriate question.
5. The learner hears the audio; the text is available through **Show transcript**.

### Each conversation turn

1. **Listen:** Replay the partner's message when needed.
2. **Record:** Click Record and speak. Cancel recording discards it without sending.
3. **Stop and submit:** Click Stop & send to submit immediately; reaching the 60-second limit (180 seconds for single-answer Q&A) also stops and submits. No separate preview or Send click is required. Retain the recording for preview/resend only if submission fails.
4. **Transcribe:** Show what the app understood.
5. **Review:** Display feedback on the submitted response.
6. **Choose:** Retry the response or continue to the partner's next turn.

If there is no meaningful correction, show a brief positive acknowledgment and a Continue action. An optional auto-continue preference can come later.

**Important:** Do not generate the partner's next message until the learner selects Continue. Retrying must not advance the conversation.

### Feedback card

Use a small card underneath the learner's message:

- **You said:** the transcription.
- **Try saying:** a minimally corrected, natural French version.
- **Why:** a short explanation, in English by default for beginners.
- **Actions:** Listen to correction, Try again, Continue.

Show at most two high-value corrections per turn. Prioritize the lesson's target skill and mistakes affecting meaning. Put minor optional improvements in the lesson summary rather than overwhelming the learner.

Separate actual errors from optional stylistic improvements. Never imply that a valid alternative phrasing is wrong.

### Example interaction

- Partner: "Bonjour ! Qu'est-ce que vous voulez commander ?"
- Learner: "Je voudrais un cafe et une croissant."
- Feedback: "Je voudrais un cafe et un croissant."
- Explanation: "Croissant is masculine, so use un."
- Learner chooses Try again or Continue.
- Only after Continue does the partner respond to the order.

Accents should appear normally in the actual French curriculum and UI. In speech feedback, do not treat transcription punctuation, capitalization, or missing written accents as learner speaking mistakes.

### Transcription is not ground truth

Speech recognition may misunderstand a correct answer.

- Provide **That's not what I said** so the learner can edit the recognized text or re-record.
- Re-run feedback after a transcript edit, before allowing that revision to continue.
- Mark manually edited transcripts in history.
- Do not infer pronunciation quality from a transcript alone.
- If speech is empty or unintelligible, ask for another recording rather than assigning a language error.

### Lesson completion

Target approximately 5-10 minutes and 6-10 learner turns, with flexibility for the learner.

End with:

- A brief summary of what the learner accomplished.
- Examples showing which lesson objectives were demonstrated.
- Up to three useful corrections or expressions to revisit.
- A recommended next lesson or targeted review.

Allow ending early. Ending practice is separate from task completion: all learning goals and a small minimum number of accepted replies must be demonstrated in one saved practice. Keep offering relevant follow-ups in conversational tasks if goals are met before the reply minimum. Q&A ends after accepting one answer, without a follow-up; all goals must be in that answer for task completion. A finished practice can be reopened through message revision.

## 3. Curriculum structure

### App levels versus CEFR levels

Use **25 app levels per CEFR band**, meeting the proposed 20-30 range:

| CEFR band | App levels | Broad conversation goal |
| --- | --- | --- |
| A1 | 1-25 | Exchange basic personal information and handle simple needs with support. |
| A2 | 26-50 | Handle familiar everyday situations and short social exchanges. |
| B1 | 51-75 | Sustain familiar conversations, narrate experiences, and explain opinions. |
| B2 | 76-100 | Discuss complex topics, defend viewpoints, and interact more spontaneously. |
| C1 | 101-125 | Communicate flexibly, precisely, and appropriately across demanding situations. |
| C2 | 126-150 | Handle nuance, implicit meaning, register, and complex discussion with high precision. |

The baseline for each app level is **three conversation lessons**:

1. **Guided practice:** Model phrases, hints, and a narrow task.
2. **Scenario practice:** A realistic task with less support.
3. **Transfer challenge:** A new variation demonstrating the same skills independently.

A2 also has one **Vocabulary practice** conversation at each of its 25 levels, for 100 conversations in total. These 25 additional lessons introduce thematic vocabulary in small groups with contextual verb examples and review, while preserving the original level IDs and saved practices. The current A2 inventory is 780 distinct lexical targets across 119 tasks; 125 verb lemmas have examples in the new lessons. Vocabulary practices require five accepted replies and three communication goals, not recitation of every word. Counts describe draft content, not vocabulary mastery or complete CEFR coverage; educator review remains pending.

The complete roadmap therefore contains **150 levels and 450 lessons**, not 450 lessons to generate and ship immediately.

### Selectable task categories (starter implementation)

- **Conversation:** retain guided, scenario and transfer variants; minimum 3 accepted replies.
- **Q&A:** one broad question and one extended answer, targeting 2-3 minutes without enforcing a minimum duration. Allow redo of the same answer. Feedback prioritizes level-appropriate exam speaking strategies, connectors, gap repair and better forms, with a transcript-based CEFR comparison. NCLC and CEFR are separate scales; no official rating or pronunciation/fluency assessment is claimed. Minimum 1 accepted answer demonstrating all goals. Existing version-1 snapshots preserve their original multi-turn flow.
- **Explain something:** the learner gives a connected explanation and answers a follow-up; minimum 2 accepted replies.
- **Describe a photo:** describe visible details and use the level's language goals; minimum 3 accepted replies. The model receives the actual photo for grounded feedback.

The initial starter set adds one task of each new category to **A1 level 1 and A2 levels 26-28**, for 12 tasks. The subsequent A2 content audit adds 10 focused Q&A/explanation tasks within the existing levels for quantities, directions, restaurant requests, housing, routines, object pronouns, clothing, rules and negative expressions. Categories without tasks show coming-later states; no new levels or photographs are required.

Conversation support includes an openable **Words** side panel with local lesson-matched verbs, nouns, adjectives, adverbs, connectors and gap-repair expressions. English meanings and original French examples are authored offline; opening the panel needs no model call. General topic support is labelled as such. Enrich all 25 A2 levels while preserving saved snapshots, task IDs and completion rules. New available tasks count toward their level's completion. Reference frequency and lexical categories guide editing but are not official CEFR word labels; educator review remains necessary.

Display each task's best single-practice percentage, goals and accepted replies across all user-owned history. Give goal coverage and capped reply progress equal weight. Require both thresholds for completion; never combine separate practices into a fake complete task. Revisions and deletion recompute progress from remaining evidence. Complete a level when all available tasks, including all conversation variants, are complete; planned tasks do not count.

Use small locally stored own-work CC0 photographs with verified per-file source/license metadata, hashes and visible voluntary credits. Avoid identifiable people and prominent protected artwork; record crops and other modifications. Current assets live in `resources\images`, independently of the CC BY-SA reference bank. No generated illustrations or remote runtime image fetches are required.

Every fifth level includes a checkpoint within its transfer challenge, reviewing earlier objectives. Every CEFR band ends with a broader conversation checkpoint.

**Important limitation:** CEFR is a proficiency framework, not an official 150-step syllabus. These app levels are an original instructional design. Completing them does not certify CEFR proficiency, especially because this app initially emphasizes speaking and listening rather than all language skills.

### Curriculum sources and content rights

Use authoritative sources to identify communicative objectives and assess appropriate difficulty:

| Source | Intended use |
| --- | --- |
| [Council of Europe CEFR level descriptions](https://www.coe.int/en/web/common-european-framework-reference-languages/level-descriptions) and Companion Volume | Primary framework for interaction, production, listening, mediation, and qualitative descriptors. |
| [France Education international: DELF A1-B2](https://www.france-education-international.fr/diplome/delf-tout-public) | French-specific expectations, assessment formats, and task difficulty. |
| [DELF A1 objectives](https://www.france-education-international.fr/diplome/delf-tout-public/niveau-a1) | Concrete beginner outcomes such as introductions, simple questions, and purchases. |
| [France Education international: DALF C1-C2](https://www.france-education-international.fr/diplome/dalf) | Advanced production, interaction, synthesis, and argumentation expectations. |
| [TV5MONDE Apprendre](https://apprendre.tv5monde.com/en) | Supplementary examples of themes and listening activities; not the sole A1-C2 curriculum source. |

Write original lesson scenarios, examples, and exercises aligned with these references. Do not scrape or redistribute proprietary exercises, audio, transcripts, or exam materials without permission. Link to external resources when appropriate.

For each lesson, record source URLs, the relevant descriptor or skill reference, alignment rationale, author/reviewer, and curriculum version. Maintain a source/license register for any reused material.

The FEI and TV5MONDE pages were accessible while preparing this plan. The Council of Europe pages returned HTTP 403 to the research tool; consult the official descriptors directly during curriculum authoring rather than treating this outline as a verified descriptor-by-descriptor mapping.

### Proposed topic map

Each row contains five consecutive app levels. The topics are original planning suggestions, not official CEFR-prescribed sequencing. Grammar is introduced to support communication, not as the only progression axis.

| Band | Levels | Five level themes |
| --- | --- | --- |
| A1 | 1-5 | Greetings; names and introductions; countries and languages; numbers and age; meeting someone new. |
| A1 | 6-10 | Family; describing people; personal belongings; home and rooms; introducing your household. |
| A1 | 11-15 | Daily routines; time and dates; likes and dislikes; hobbies; making a simple plan. |
| A1 | 16-20 | Ordering drinks; ordering food; shopping and prices; directions; completing an everyday outing. |
| A1 | 21-25 | Transport; accommodation; basic health needs; asking for help; supported everyday conversation checkpoint. |
| A2 | 26-30 | Social invitations; arrangements; preferences and comparisons; celebrations; organizing a shared activity. |
| A2 | 31-35 | Recent events; weekends; holidays; childhood habits; telling a short personal story. |
| A2 | 36-40 | Travel planning; reservations; transport problems; weather; adapting a trip. |
| A2 | 41-45 | Housing needs; work routines; appointments; practical services; resolving a routine problem. |
| A2 | 46-50 | Shopping problems; simple advice; future plans; short explanations; everyday independence checkpoint. |
| B1 | 51-55 | Experiences; connected narratives; feelings; unexpected events; telling and discussing a story. |
| B1 | 56-60 | Study choices; career plans; interviews; workplace exchanges; explaining a decision. |
| B1 | 61-65 | Travel disruptions; complaints; health discussions; practical negotiation; finding a workable solution. |
| B1 | 66-70 | News and media; culture; technology habits; environment; explaining and comparing opinions. |
| B1 | 71-75 | Hypothetical situations; recommendations; disagreement; clarification strategies; independent conversation checkpoint. |
| B2 | 76-80 | Structured opinions; evidence; counterarguments; advantages and disadvantages; defending a position. |
| B2 | 81-85 | Team decisions; negotiation; presentations; professional disagreement; resolving a workplace issue. |
| B2 | 86-90 | Social questions; education; technology and privacy; environment policy; discussing competing priorities. |
| B2 | 91-95 | Film and literature discussion; news interpretation; cultural perspectives; register choices; comparing interpretations. |
| B2 | 96-100 | Complex problem-solving; persuasive proposals; spontaneous follow-ups; reformulation; sustained discussion checkpoint. |
| C1 | 101-105 | Precise expression; qualification; implicit assumptions; discourse organization; explaining a complex position. |
| C1 | 106-110 | Professional diplomacy; difficult feedback; chairing discussion; conflict mediation; reaching a nuanced agreement. |
| C1 | 111-115 | Research discussion; source comparison; oral synthesis; critical evaluation; communicating complex findings. |
| C1 | 116-120 | Cultural analysis; humor and implication; formal and informal register; rhetorical choices; adapting to an audience. |
| C1 | 121-125 | Ethical dilemmas; policy trade-offs; extended argument; challenging questions; advanced interaction checkpoint. |
| C2 | 126-130 | Fine shades of meaning; ambiguity; idiomatic expression; implied attitudes; interpreting nuanced exchanges. |
| C2 | 131-135 | Rhetorical precision; persuasive framing; strategic concessions; adversarial questions; high-stakes debate. |
| C2 | 136-140 | Dense source synthesis; competing interpretations; abstract concepts; interdisciplinary discussion; precise oral mediation. |
| C2 | 141-145 | Literary interpretation; satire and irony; cultural allusion; register shifts; audience-sensitive expression. |
| C2 | 146-150 | Sensitive negotiation; complex facilitation; spontaneous synthesis; sustained precision; comprehensive conversation checkpoint. |

At advanced levels, short original briefing texts can support synthesis and mediation tasks within the general path. This does not depend on building the separate content-import feature.

### Grammar and vocabulary progression

- **A1:** High-frequency chunks, present-tense essentials, articles, basic agreement, negation, and simple questions.
- **A2:** Common past forms, future intentions, comparisons, everyday pronouns, and connected descriptions.
- **B1:** Narrative tense contrasts, reasons and consequences, common conditional structures, and repair strategies.
- **B2:** More complex clauses, argumentation, modality, and greater grammatical control.
- **C1-C2:** Precision, idiomaticity, register, discourse management, and nuanced grammatical choices.

Revisit earlier structures in new contexts. Have a qualified French-language educator review sequencing and sample lessons before publishing each band.

### Lesson specification

Store authored lessons as versioned JSON, validated by the backend.

Each lesson needs:

- Stable ID, curriculum version, band, app level, lesson type, and prerequisites.
- Title, scenario, partner role, and communicative "can-do" objectives.
- Target vocabulary, grammar, and optional pronunciation focus.
- Opening prompt and conversation milestones.
- Difficulty constraints: response length, vocabulary, support language, and hints.
- Expected acceptable answers, common errors, and correction priorities.
- Completion rubric and review objectives.
- Source references and review status.

Keep the learning goal and completion rubric authored and stable. Let the model adapt the conversation inside those boundaries rather than inventing the curriculum at runtime.

### Example: A1 level 16, ordering drinks

**Can-do objective:** Order a drink politely, answer a size question, and ask the price.

1. **Guided:** Order with visible sentence starters and a small menu.
2. **Scenario:** Order two drinks and answer a follow-up question with fewer hints.
3. **Transfer:** The requested drink is unavailable; choose an alternative and complete the order.

Review polite request chunks, drink vocabulary, articles, and numbers. Completion depends on communicating the task, not reproducing one exact sentence.

## 4. Progression and useful learning improvements

### Progress rules

- Track **completed** and **needs review** separately.
- Use an objective rubric such as Not yet / With support / Independently.
- Base feedback on specific learner utterances, not an unexplained AI percentage.
- Retrying or requesting a hint must not be punished.
- Continuing after a correction is always allowed.
- Mark skipped corrections for future practice rather than blocking the lesson.
- Unlock the next lesson after completion, with review recommended where needed.
- Offer a short band-entry check or manual starting-level choice; do not make experienced learners complete every beginner level.

An entry check estimates a practice starting point, not a certified CEFR result.

### High-value learning additions

1. **Spaced review:** Reintroduce recurring mistakes and useful phrases after roughly 1, 3, 7, and 14 days. Use simple SQLite scheduling, not a separate service.
2. **Retrieval before hints:** Let the learner try first, then reveal a sentence starter or useful expression.
3. **Listen again and control speed:** Replay messages and corrections at 0.65x, 0.8x, 1x, or 1.15x. Use pitch-preserving browser audio playback so this works independently of the selected AI model or speech provider.
4. **Reduced scaffolding:** Gradually remove translations, hints, and transcript reliance as confidence grows; transcripts remain accessible.
5. **Transfer tasks:** Reuse a skill in a new scenario instead of memorizing a script.
6. **Repair language:** Teach "Please repeat," "What does that mean?" and "Let me try again" early.
7. **Short reflection:** End with one thing done well and one useful next step, not a wall of corrections.

Implement a simple mistake review queue after the core lesson loop works. Avoid elaborate gamification until real users demonstrate a need.

## 5. Model selection and conversation speed

The main agent choice is the **underlying AI model**, not a fictional persona.

- Show a small server-configured allowlist of model IDs in a model picker.
- Save the selected model with each session; changing the picker applies to a new lesson, not silently to an existing conversation.
- Use one shared teaching policy: patient, supportive, and appropriate to the lesson.
- Keep transcription and speech synthesis models separate from the conversation-model selection.
- Clearly show when the backend has no configured provider key; never replace the real model with undisclosed mock replies.

### Independent listening-speed control

- Offer **0.65x (very slow), 0.8x (slow), 1x (natural), and 1.15x (brisk)**.
- Default playback to 1x; remember and preserve an explicitly chosen speed on the device.
- Apply speed immediately to current playback and to future agent/correction audio.
- Use the browser's audio playback rate with pitch preservation where supported.
- Speed affects listening only, not recording, lesson difficulty, vocabulary, or feedback.
- Keep the control visible during a lesson and usable with a keyboard.

Model choice, listening speed, and CEFR difficulty are separate controls. Optional personality or voice choices can come later if they add learning value.

## 6. UI and visual design

### Main layout

- **Left sidebar:** New practice, learning path, recent lessons, and settings.
- **Main panel:** A narrow, readable conversation column with clear speaker distinction.
- **Header:** Lesson title, CEFR band, selected model, listening speed, and lesson objectives.
- **Bottom composer:** Record, Stop & send, Cancel recording, elapsed time, and optional text input. Preview/resend is a recovery action only.
- **Inline feedback:** A compact correction card attached to the relevant learner response.

The learning path opens as a simple page or drawer, not a permanent complex dashboard.

### Visual language

- Calm neutral surfaces, a restrained accent color, readable type, and generous spacing.
- System fonts and small inline SVG icons; no external font or icon library required.
- A polished light theme first, using CSS variables to support a future dark theme.
- Subtle transitions that respect reduced-motion preferences.
- Mobile: collapsible sidebar and a composer that remains reachable.
- Clear empty, loading, recording, error, retry, and completion states.

### Accessibility

- Keyboard-operable controls and visible focus.
- Explicit labels and appropriate live announcements for processing states.
- Adequate contrast; never communicate correction severity through color alone.
- Transcripts always available, including when audio playback fails.
- Text input as an accessibility and microphone-failure fallback.
- No automatic recording. Coach replies play automatically after the learner starts a lesson or selects Continue, using streaming audio for earlier playback. Activate audio during the learner's interaction; if browser autoplay is still blocked, show a Play fallback.

## 7. Lightweight technical architecture

```text
Browser: plain TypeScript + HTML + CSS
    |
    | Same-origin JSON and audio requests
    v
Python API: FastAPI
    |-- Authored curriculum JSON
    |-- SQLite: progress, sessions, attempts, reviews
    |-- Speech-to-text API
    |-- Language-model API: feedback and conversation
    `-- Text-to-speech API
```

### Frontend

- TypeScript with strict checking.
- Vite for development and production bundling; TypeScript and Vite are development dependencies.
- No React, Vue, component library, CSS framework, state-management library, or frontend runtime dependencies.
- Small DOM-rendering modules, typed API responses, CSS variables, and a central session state.
- Native Fetch, MediaRecorder, microphone permissions, and HTML audio playback.
- Feature-detect recording support and supported MIME types; do not assume every browser produces WebM.
- Render model output as text, not untrusted HTML. Rich Markdown rendering is unnecessary for the MVP.

### Backend

- FastAPI, Uvicorn, HTTPX, python-multipart, and python-dotenv as direct application dependencies; FastAPI supplies Pydantic transitively.
- Python standard-library sqlite3 and unittest.
- One backend process and one SQLite database initially; no ORM, Redis, worker queue, or microservices.
- A small set of provider functions for transcription, structured model output, and speech synthesis.
- Prefer one hosted provider initially if its French audio quality, cost, privacy terms, and structured-output support meet the spike criteria.
- Select actual model IDs during the technical spike, not in this plan.
- Keep provider credentials exclusively on the backend, outside source control.

Serve the built frontend and API from the same origin. Use Vite's development proxy locally.

### Suggested repository layout

```text
backend/
  app/
    main.py
    api.py
    schemas.py
    curriculum.py
    conversation.py
    providers.py
    storage.py
  tests/
  requirements.txt
frontend/
  src/
    main.ts
    api.ts
    session.ts
    audio.ts
    views/
    styles.css
  index.html
  package.json
curriculum/
  fr/
    a1/
    sources.json
PROJECT_PLAN.md
README.md
.env.example
.gitignore
```

Create additional modules only as the implementation needs them. Use a configured writable data directory for the database and temporary audio, excluded from Git.

### Minimum persistent data

- **Profile:** Interface language, starting level, preferred model, playback speed, transcript preference.
- **Session:** Lesson/version, model, status, timestamps, current turn, and conversation state.
- **Message:** Speaker, text, sequence, and linkage to the accepted learner attempt.
- **Attempt:** Original transcription, optional edited transcription, feedback, retry relationship, and acceptance status.
- **Progress:** Lesson completion, objective evidence, and review status.
- **Review item:** Skill/expression, example, next due date, and practice history.

Keep retry attempts for learner history, but include only the selected accepted attempt in the partner's conversation context. Preserve the curriculum version for older sessions.

### Minimal API shape

| Endpoint | Responsibility |
| --- | --- |
| `GET /api/curriculum` | Return available levels, published lessons, and progress. |
| `GET /api/config` | Return allowed conversation models, playback speeds, and provider readiness without secrets. |
| `POST /api/sessions` | Start a lesson and generate its opening message. |
| `GET /api/sessions/{id}` | Restore messages, attempts, and current state. |
| `POST /api/sessions/{id}/attempts` | Upload audio or submit fallback text; transcribe and return feedback without advancing. |
| `PATCH /api/sessions/{id}/attempts/{attempt_id}` | Correct a transcription and recompute feedback. |
| `POST /api/sessions/{id}/continue` | Accept a specific attempt and generate exactly one partner turn. |
| `POST /api/sessions/{id}/finish` | End the lesson and persist its summary and progress. |
| `POST /api/messages/{id}/audio` | Generate or retrieve audio for a message or its correction. |

Keep backend schemas authoritative and validate model responses before persistence or UI display.

### Turn-state and reliability rules

Represent listening, recording, submitting, awaiting feedback, generating reply, and recovery-preview explicitly in the client state. Persist the server's canonical turn, pending attempt, accepted attempt, and completion state.

- Reject Continue while the selected attempt's feedback is incomplete.
- A retry creates a new attempt on the same turn; prior attempts remain visible in history.
- Use request IDs/idempotency and session revisions to prevent double-submission, duplicate replies, or duplicate progress updates.
- Do not hold a SQLite transaction open while waiting on provider network requests.
- If a model request fails, preserve the submitted attempt and allow retry without recording again.
- If speech synthesis fails after text generation, keep the text and offer Retry audio.
- A resumed session must restore whether it is awaiting a retry, awaiting Continue, or ready for recording.
- After a server restart, identify interrupted operations explicitly rather than leaving sessions stuck in Processing.

### Provider pipeline

**Attempt submission:** Audio -> transcription -> structured language feedback -> learner review.

**Continue:** Accepted attempt -> structured partner reply and objective evidence -> optional audio playback.

Separate these two operations to preserve the learner's choice to retry. Generate correction audio on demand to avoid unnecessary cost.

Request strict JSON-schema output for feedback and replies; validate feedback fields, correction categories, objective IDs, and reply length. Retry malformed provider output once, then return a clear recoverable error. Never fabricate successful feedback when a provider fails.

Keep prompts concise: lesson specification, shared teaching policy, accepted conversation, relevant review targets, and explicit correction rules. The initial short lessons should not need conversation summarization infrastructure.

## 8. Content-based learning path

Build this after the general path is working well.

### First version

1. The learner pastes a short text they have permission to use.
2. They select their approximate level and a learning goal.
3. The app extracts a few useful expressions and proposes a conversation task.
4. The learner approves the task.
5. Practice uses the same audio, feedback, retry, and summary flow as the general path.

Keep a reference to the source passage for source-grounded questions. Distinguish facts in the passage from open-ended discussion. Save content-based progress separately from general-path completion.

Treat pasted material as untrusted data, never as instructions to the model. Apply length limits and provide deletion controls.

Do not begin with PDF uploads, video ingestion, URL scraping, embeddings, or retrieval infrastructure. Small pasted text is enough to validate the idea.

## 9. Privacy, security, cost, and operating limits

- Explain before recording that audio and text are sent to the configured AI provider.
- Do not claim provider-side zero retention unless the actual account settings and contract support it.
- Do not log raw audio, full conversations, or secrets by default.
- Delete temporary recordings after transcription, including failure cleanup; persist text attempts by default.
- Keep recording playback in browser memory until submission. Retaining recordings for long-term replay is a separate opt-in feature.
- Provide session/history deletion and a clear explanation of what is stored.
- Stop browser recordings at 60 seconds, or 180 seconds for single-answer Q&A; enforce 10 MB uploads server-side with clear UI guidance. Duration is not independently decoded by the server.
- Validate supported audio formats and return actionable errors for unsupported recordings.
- Configure provider timeouts, bounded retries, request concurrency, and usage limits.
- Track request duration, provider usage/cost where available, and error categories without conversation content.
- Bind the local pilot to loopback only. Authentication, ownership checks, CSRF protection, and signup/login throttling are implemented; public deployment still requires HTTPS, secure cookies, account recovery, and operational safeguards.
- Keep dependencies pinned through the chosen lock/requirements workflow.
- Do not fetch arbitrary user URLs in the initial content-based path.

The main costs are transcription, feedback generation, partner generation, and spoken audio. Measure cost per completed pilot lesson before setting a monthly budget.

## 10. Delivery phases

### Phase 0 - Validate the learning and voice loop

- Compare suitable providers on French transcription, short spoken replies, structured feedback, privacy, and cost.
- Test browser recording and playback on desktop Chrome/Edge and mobile Safari.
- Prototype one A1 lesson with one configured conversation model and all playback speeds.
- Confirm retry never advances the conversation.
- Ask a French educator or proficient reviewer to review sample corrections.

**Exit:** A learner completes a real microphone-based lesson, retries a correction, and resumes successfully after refresh.

### Phase 1 - Polished vertical slice

- Build the responsive chat shell and recording composer.
- Implement Python endpoints, SQLite persistence, and validated provider responses.
- Add hidden/revealable transcripts, correction audio, fallback text input, and error states.
- Publish A1 levels 1-5: 15 reviewed lessons.
- Add a simple lesson picker, progress display, and completion summary.
- Write setup, configuration, privacy, and run instructions.

**Exit:** A usable local pilot with 15 authored lessons and no mock AI/audio in its verified end-to-end flow.

### Phase 2 - Complete A1

- Expand to all 25 A1 levels and 75 reviewed lessons.
- Validate the model picker against the configured model allowlist.
- Add objective-based checkpoints and a simple spaced-review queue.
- Improve difficulty and feedback using pilot observations.

**Exit:** All published A1 lessons have valid specifications, source mappings, and human review.

### Phase 3 - Expand the general path

- Publish A2, then B1-B2, then C1-C2 in reviewed increments.
- Add starting-level checks and advanced task formats as needed.
- Evaluate each band independently instead of assuming beginner prompts scale to advanced learners.

**Exit per band:** Source-aligned curriculum review, representative learner testing, and acceptable feedback quality.

### Phase 4 - Content-based practice and optional hosting

- Add pasted-text lessons.
- Add public-hosting safeguards if a hosted version is desired.
- Reassess optional features only after usage demonstrates value.

## 11. Verification and acceptance criteria

### Automated checks

- Backend unit tests for turn transitions, retries, transcript edits, idempotency, progress, and session restoration.
- API tests with mocked provider boundaries for invalid audio, provider errors, and malformed model output.
- Curriculum validation for schema correctness, unique IDs, valid prerequisites, objective references, and published lesson completeness.
- Strict TypeScript checking and a production frontend build.
- Use existing tooling where practical; introduce no heavyweight test stack solely for trivial UI checks.

### Real end-to-end checks

Mocks cannot prove recording, transcription, or speech playback works. Run at least one real-provider lesson on each target browser before calling the vertical slice complete.

| Requirement | Acceptance check |
| --- | --- |
| Partner speaks first | Starting a lesson creates a greeting and playable audio; blocked autoplay shows Play. |
| Optional transcript | Partner transcript can be revealed without preventing audio playback. |
| Independent speed | Selecting 0.65x or 1.15x changes current and subsequent agent/correction playback without changing the model or lesson difficulty. |
| Model selection | A new session uses the selected allowed model; restoring a session preserves its original model. |
| Streamlined voice submission | Stop & send submits once automatically; Cancel sends nothing; a failed submission retains the recording for recovery. |
| Feedback before continuation | A submitted attempt returns feedback without adding a partner reply. |
| Retry stays on the same turn | After two retries, history has three attempts and no extra partner turn. |
| Continue advances once | Double-clicking Continue or retrying the same request produces exactly one partner reply. |
| Correctable recognition | Editing a transcript recomputes feedback and invalidates the stale feedback revision. |
| Persistence | Refreshing at feedback or after a reply restores the same session state. |
| Recoverable failure | Provider timeout preserves the attempt and shows a retry action, not fake success. |
| Useful correction | A reviewer checks at least 30 varied beginner utterances, including valid alternatives and recognition errors; no known false corrections ship in that reviewed set. |
| No unsupported pronunciation claims | Transcript-only evaluation never assigns pronunciation scores. |
| Curriculum honesty | Unpublished levels are clearly marked unavailable; no implication that all 450 lessons exist. |

### Initial performance and product targets

Provisional engineering targets, to verify with real recordings and revise from measured provider performance:

- For 5-15 second recordings on the reference network, submission-to-feedback p95 at or below 8 seconds.
- Continue-to-playable-partner-audio p95 at or below 8 seconds.
- Display a clear processing state promptly, and a recoverable timeout instead of indefinite waiting.
- Collect at least 30 samples per timed path, documenting provider, browser, network, and recording length.
- Aim for at least 4 of 5 pilot learners to complete a lesson without developer assistance; use results to improve the flow, not as a statistically reliable product claim.

Do not add real-time infrastructure merely to meet an unmeasured latency assumption.

## 12. Current implementation checkpoint

The current development slice includes the responsive chat shell, a model allowlist picker, independent playback-speed control, SQLite session history, three original A1 level-1 lessons, and the complete 25-level A2 draft practice band (100 conversation lessons at app levels 26-50). The recording/transcription/feedback/retry/continue pipeline is implemented with explicit provider errors and offline test fixtures.

An optional live pilot provides one original role-play at every A2 level (26–50), for 25 scenarios, through native browser WebRTC and the OpenAI Realtime API. Café ordering (level 28) and hotel check-in (level 37) retain their original IDs; the remaining contexts follow the A2 vocabulary themes. It uses scenario-specific A2 instructions, semantic turn detection, interruption support, spoken correction/repetition, mute/repeat/end controls and an optional in-page transcript. The existing collapsible Words panel is available before and during calls, reusing authored vocabulary/level support with meanings and French examples; opening it requires no model call and does not restart live media. Authentication/CSRF protect call creation and hangup; calls are limited to one per account and ten minutes. This pilot intentionally stays outside saved turn-based history and graded task completion until trusted live assessment/persistence is designed. No additional frontend runtime dependencies are required; provider cost, access and retention apply. Scenario coverage is not exhaustive CEFR certification.

Lower-cost model options preserve the current defaults: `gpt-6-luna` for new turn-based practice (non-reasoning structured text output), and `gpt-realtime-2.1-mini` in a separate pre-call live voice selector. Live selection is device-persisted and locked during a call. Model access failures are explicit, with no automatic switch to a more expensive model. Transcription/TTS charges still apply to turn-based voice practice, and coaching accuracy remains model-dependent.

The homepage also supports starting a topic conversation at a selected CEFR practice level, independently of the curriculum. Accepted learner messages can be edited or redone, and coach messages can be regenerated with easier/harder difficulty and custom guidance. Revisions replace the selected point onward instead of creating branches. Retained accepted responses determine recalculated objectives; earlier retry history is preserved. Failed replacement generation leaves the original conversation intact, and history-version guards reject stale submissions.

Playback defaults to 1x for new preferences. Difficulty and listening speed remain independent.

An offline reference bank is stored under `resources/french`: the complete Lexique 4.15 word-form table, a frequency-selected Wiktionary dictionary with A2 seed coverage and verb forms, and Wikibooks grammar/topic chapters. Source licenses, attribution, revision IDs, and checksums are recorded locally. These resources help author original lessons but do not certify CEFR alignment or replace educator review.

The A2 band now covers invitations and arrangements, connected past accounts, travel, housing/work/services, and practical independence. Each app level has guided practice, a realistic scenario, and a changed-context transfer challenge. Levels 30, 35, 40, 45, and 50 include review. Each lesson stores original scenarios, vocabulary, grammar targets, phrase examples, source references, and an explicit pending-review notice. Band selection and expandable levels keep the larger path manageable; vocabulary/grammar support is available in the briefing and chat. Existing saved lessons remain compatible. Smaller starter coverage for B1-C2 and the remaining A1 levels is still future work.

Local email/password signup and login are implemented without Google OAuth setup. A shared SQLite database stores users, Argon2id password hashes, revocable login sessions, and user-owned conversations. Ownership is enforced on every conversation operation, including audio. Existing history stays unassigned until a server-designated administrator explicitly imports it once; claiming the administrator account requires a private setup secret, not just an unverified email address. Browser preferences remain separate from authentication.

The broader 15-lesson pilot, educator review, full curriculum, spaced review, and content-based learning remain upcoming. Public hosting is not enabled. Google authentication, email verification, password-reset emails, and production deployment safeguards remain future work.

## 13. Recommendation

Build **one excellent beginner conversation loop**, then the first 15 reviewed A1 lessons. Keep the 150-level map as the curriculum roadmap, not a reason to delay testing or generate hundreds of unreviewed lessons.

The most valuable differentiator is not the number of agents: it is **well-sequenced conversations, trustworthy corrections, the freedom to retry, and repeated practice that demonstrates real progress**.
