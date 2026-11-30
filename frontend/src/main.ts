import "./styles.css";
import { ApiError, post, request, setCsrfToken } from "./api";
import { accountScreen } from "./account";
import type { Account } from "./account";
import { VoiceRecorder } from "./audio";
import { LiveConversation } from "./live";
import type { LivePilot } from "./live";
import { adjustmentDialog, messageTools } from "./conversation-controls";
import type { Adjustment } from "./conversation-controls";
import { escape } from "./ui";
import type { Attempt, Config, Curriculum, Lesson, Message, Recommendations, Session, TaskProgress } from "./types";

const mount = document.querySelector<HTMLDivElement>("#app");
if (!mount) throw new Error("Application root is missing.");
const root = mount;

const icons: Record<string, string> = {
  plus: '<path d="M12 5v14M5 12h14"/>',
  chat: '<path d="M21 11.5a8.4 8.4 0 0 1-.9 3.8 8.5 8.5 0 0 1-7.6 4.7 8.4 8.4 0 0 1-3.8-.9L3 21l1.9-5.7a8.4 8.4 0 0 1-.9-3.8 8.5 8.5 0 0 1 4.7-7.6 8.4 8.4 0 0 1 3.8-.9h.5a8.5 8.5 0 0 1 8 8z"/>',
  path: '<circle cx="6" cy="5" r="2"/><circle cx="18" cy="19" r="2"/><path d="M8 5h7a4 4 0 0 1 0 8H9a4 4 0 0 0 0 8h7"/>',
  chart: '<path d="M4 19h16M7 15v-4m5 4V5m5 10V8"/>',
  settings: '<path d="M4 7h16M4 17h16"/><circle cx="9" cy="7" r="3"/><circle cx="15" cy="17" r="3"/>',
  arrow: '<path d="M5 12h14m-5-5 5 5-5 5"/>',
  mic: '<rect x="9" y="2" width="6" height="12" rx="3"/><path d="M5 10v2a7 7 0 0 0 14 0v-2m-7 9v3m-4 0h8"/>',
  play: '<path d="m9 5 11 7-11 7z"/>',
  stop: '<rect x="6" y="6" width="12" height="12" rx="2"/>',
  volume: '<path d="m11 5-6 4H2v6h3l6 4zM15 8a6 6 0 0 1 0 8m3-11a10 10 0 0 1 0 14"/>',
  check: '<path d="m5 12 4 4L19 6"/>',
  book: '<path d="M12 5v15M3 4c4-1 6 0 9 2 3-2 5-3 9-2v15c-4-1-6 0-9 2-3-2-5-3-9-2z"/>',
  spark: '<path d="m12 3 2.4 6.6L21 12l-6.6 2.4L12 21l-2.4-6.6L3 12l6.6-2.4z"/>',
  close: '<path d="m6 6 12 12M6 18 18 6"/>',
  menu: '<path d="M4 6h16M4 12h16M4 18h16"/>',
  refresh: '<path d="M20 7v5h-5M4 17v-5h5"/><path d="M6 7a7 7 0 0 1 12-1l2 3M4 15l2 3a7 7 0 0 0 12-1"/>',
  keyboard: '<rect x="2" y="5" width="20" height="14" rx="3"/><path d="M6 9h.01M10 9h.01M14 9h.01M18 9h.01M6 13h.01M10 13h.01M14 13h.01M18 13h.01M8 16h8"/>',
  trash: '<path d="M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7m4-7v7"/>',
};

function icon(name: string, extra = ""): string {
  return `<svg class="icon ${extra}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${icons[name] ?? icons.chat}</svg>`;
}

function preference(key: string, fallback: string): string {
  try {
    return localStorage.getItem(`parlons-${key}`) ?? fallback;
  } catch {
    storageWarning = true;
    return fallback;
  }
}

let storageWarning = false;
function remember(key: string, value: string): void {
  try {
    localStorage.setItem(`parlons-${key}`, value);
  } catch {
    storageWarning = true;
  }
}

let config: Config | null = null;
let account: Account = { user: null, csrf_token: null, legacy_count: 0 };
let accountMode: "login" | "signup" = "login";
let accountReady = false;
const accountChannel = new BroadcastChannel("parlons-account");
accountChannel.onmessage = () => location.reload();
let curriculum: Curriculum | null = null;
let session: Session | null = null;
let view: "home" | "path" | "progress" = "home";
let selectedBand = preference("band", "A1");
const selectedCategories = new Map<number, Lesson["category"] | "live">();
const categories: { id: Lesson["category"] | "live"; label: string }[] = [
  { id: "conversation", label: "Conversation" },
  { id: "qa", label: "Q&A" },
  { id: "explanation", label: "Explain something" },
  { id: "image-description", label: "Describe a photo" },
  { id: "live", label: "Live conversation" },
];
const live = new LiveConversation(
  message => { errorMessage = message; render(); },
  model => { selectedLiveModel = model; remember("live-model", model); },
);
window.addEventListener("pagehide", () => live.leave());
let livePilot: LivePilot | null = null;
let selectedModel = preference("model", "");
let selectedLiveModel = preference("live-model", "");
let speed = Number(preference("speed", "1"));
let busy = "";
let errorMessage = "";
let mobileOpen = false;
let briefing: Lesson | null = null;
let settingsOpen = false;
let editing: string | null = null;
let textMode = false;
let retrying = false;
let responseDraft = "";
let transcriptDraft = "";
let topicDraft = "";
let topicLevel = "A1";
let topicRequest = crypto.randomUUID();
let adjustment: Adjustment | null = null;
let recording = false;
let recordingStarted = 0;
let clock: ReturnType<typeof setInterval> | null = null;
let recorded: Blob | null = null;
let previewUrl = "";
let pendingRequest = crypto.randomUUID();
let startRequest = crypto.randomUUID();
const continueRequests = new Map<string, string>();
let playing = "";
let audioLoading = "";
let supportOpen = false;
const supportCache = new Map<string, Recommendations>();
const supportLoading = new Set<string>();
const supportErrors = new Map<string, string>();
const revealed = new Set<string>();
const player = new Audio();
const recordingPlayer = new Audio();
const recordingUrls = new Map<string, string>();
let playbackContext: AudioContext | null = null;
const recorder = new VoiceRecorder();
let unlockingAudio = false;

async function preparePlayback(): Promise<void> {
  if (!playbackContext) {
    const context = new AudioContext();
    const source = context.createMediaElementSource(player);
    const gain = context.createGain();
    const limiter = context.createDynamicsCompressor();
    gain.gain.value = 1.25;
    limiter.threshold.value = -2;
    limiter.knee.value = 0;
    limiter.ratio.value = 20;
    limiter.attack.value = 0.003;
    limiter.release.value = 0.1;
    source.connect(gain);
    gain.connect(limiter);
    limiter.connect(context.destination);
    playbackContext = context;
  }
  await playbackContext.resume();
}

function disabled(): string {
  return busy || recording || audioLoading ? "disabled" : "";
}

function modelOptions(): string {
  return (config?.models ?? []).map((model) =>
    `<option value="${escape(model)}" ${selectedModel === model ? "selected" : ""}>${escape(model)}</option>`,
  ).join("");
}

function speedOptions(): string {
  const labels: Record<string, string> = { "0.65": "Very slow", "0.8": "Slow", "1": "Natural", "1.15": "Brisk" };
  return (config?.speeds ?? [0.65, 0.8, 1, 1.15]).map((rate) =>
    `<option value="${rate}" ${rate === speed ? "selected" : ""}>${rate}× · ${labels[String(rate)] ?? ""}</option>`,
  ).join("");
}

function sidebar(): string {
  const history = curriculum?.sessions ?? [];
  return `<aside class="sidebar ${mobileOpen ? "is-open" : ""}">
    <a class="brand" href="#" data-action="home" aria-label="Parlons home"><span class="brand-mark">${icon("volume")}</span>parlons<span class="brand-dot">.</span></a>
    <button class="new-practice" data-action="home" ${disabled()}>${icon("plus")} New practice <kbd>+</kbd></button>
    <nav aria-label="Main navigation">
      ${([["home", "chat", "Practice"], ["path", "path", "Learning path"], ["progress", "chart", "My progress"]] as const).map(([id, glyph, label]) =>
        `<button class="nav-item ${view === id && !session ? "active" : ""}" data-action="${id}" ${disabled()}>${icon(glyph)}${label}${id === "path" ? `<span class="mini-tag">${escape(selectedBand)}</span>` : ""}</button>`,
      ).join("")}
    </nav>
    <div class="history-heading">YOUR CONVERSATIONS <span>${history.length ? history.length : ""}</span></div>
    <div class="history-list">${history.length ? history.map((item) =>
      `<button class="history-item ${session?.id === item.id ? "selected" : ""}" data-action="restore" data-id="${item.id}" ${disabled()}>
        ${icon(item.status === "finished" ? "check" : "chat")}<span>${escape(item.title)}<small>${item.status === "finished" ? "Finished" : "In progress"} · ${escape(item.model)}</small></span>
      </button>`,
    ).join("") : '<p class="history-empty">Your conversations will feel<br>right at home here.</p>'}</div>
    <div class="sidebar-bottom">
      <div class="small-promise">${icon("spark")} A little practice. Real progress.</div>
      <button class="nav-item" data-action="settings" ${disabled()}>${icon("settings")} Preferences</button>
      ${account.legacy_count ? `<button class="nav-item" data-action="import-history" ${disabled()}>${icon("book")} Import local history (${account.legacy_count})</button>` : ""}
      <div class="profile"><span class="avatar">${escape(account.user?.email[0]?.toUpperCase() ?? "Y")}</span><div class="profile-account">${escape(account.user?.email ?? "")}<small>${account.user?.is_admin ? "Administrator" : "Private learning space"}</small></div></div>
      <button class="nav-item" data-action="logout" ${disabled()}>${icon("arrow")} Sign out</button>
    </div>
  </aside>`;
}

function header(): string {
  return `<header class="topbar">
    <button class="icon-button mobile-menu" data-action="menu" aria-label="Toggle navigation">${icon("menu")}</button>
    <div class="model-control"><label for="model-select">Conversation model</label><select id="model-select" aria-label="Conversation model for new lessons" ${disabled()}>${modelOptions()}</select>${session ? '<span class="next-model">for new lessons</span>' : ""}</div>
    <div class="topbar-right"><span class="language-pill"><span class="flag"><i></i><i></i><i></i></span>French</span>
      ${session || livePilot ? `<button id="support-toggle" class="support-toggle" data-action="support" aria-controls="language-support" aria-expanded="${supportOpen}" aria-label="${supportOpen ? "Close" : "Open"} word recommendations">${icon("book")}<span>Words</span></button>` : ""}
      <label class="speed-control">${icon("volume")}<span class="sr-only">Conversation playback speed</span><select id="speed-select" aria-label="Conversation playback speed">${speedOptions()}</select></label>
    </div>
  </header>`;
}

function lessonCard(lesson: Lesson, index: number): string {
  const names = ["Say your first bonjour", "Meet someone new", "Make it your own"];
  const title = lesson.cefr === "A1" && lesson.level === 1 && lesson.category === "conversation" ? names[index] ?? lesson.title : lesson.title;
  const progress = progressFor(lesson);
  return `<button class="lesson-card" data-action="brief" data-id="${lesson.id}" ${disabled()}>
    <span class="lesson-card-top"><span class="lesson-glyph glyph-${index}">${icon(["chat", "book", "spark"][index] ?? "chat")}</span><span class="card-arrow">${icon("arrow")}</span></span>
    <span class="lesson-kind">${escape(lesson.type)}</span><strong>${escape(title)}</strong><span class="lesson-subtitle">${escape(lesson.subtitle)}</span>
    <span class="task-card-progress"><span>${progress.complete ? "Complete" : progress.percent ? `${progress.percent}% practiced` : "Not started"}</span>
      <progress max="100" value="${progress.percent}" aria-label="${escape(title)} progress"></progress>
      <small>${progress.goals_done}/${progress.goals_total} goals · ${progress.accepted_replies}/${progress.minimum_replies} accepted replies</small></span>
    <span class="lesson-meta">${escape(lesson.cefr)} · Level ${lesson.level}<span>${singleAnswer(lesson) ? "2–3 min answer" : "5–10 min"}</span></span>
  </button>`;
}

function progressFor(lesson: Lesson): TaskProgress {
  const progress = curriculum?.task_progress[lesson.id];
  if (!progress) throw new Error(`Progress is missing for task ${lesson.id}. Reload the app.`);
  return progress;
}

function levelCompletion(lessons: Lesson[]): string {
  return `${lessons.filter((lesson) => progressFor(lesson).complete).length}/${lessons.length} tasks complete`;
}

function categoryTasks(lessons: Lesson[]): string {
  const level = lessons[0]?.level;
  if (level === undefined) return "";
  const selected = selectedCategories.get(level) ?? "conversation";
  const available = lessons.filter((lesson) => lesson.category === selected);
  const pilots = (curriculum?.live_pilots ?? []).filter(pilot => pilot.level === level && pilot.cefr === selectedBand);
  return `<div class="task-categories" role="group" aria-label="Task category for level ${level}">${categories.map((category) => {
    const tasks = lessons.filter((lesson) => lesson.category === category.id);
    return `<button class="task-category ${selected === category.id ? "current" : ""}" data-action="category" data-level="${level}" data-id="${category.id}" aria-pressed="${selected === category.id}" ${disabled()}>
      ${category.label}<small>${category.id === "live" ? pilots.length ? `${pilots.length} live scenario · not graded` : "Coming later" : tasks.length ? levelCompletion(tasks) : "Coming later"}</small></button>`;
  }).join("")}</div>
    ${selected === "live" ? pilots.length ? `<div class="lesson-grid">${pilots.map(pilot => `<button class="lesson-card" data-action="live" data-id="${escape(pilot.id)}"><span class="lesson-kind">Live conversation</span><strong>${escape(pilot.title)}</strong><span class="lesson-subtitle">A2 voice role-play · corrections, repeat and Words help</span><span class="lesson-meta">Up to 10 minutes · not graded</span></button>`).join("")}</div>` : '<p class="muted">Live scenarios are available at every A2 level (26–50). They do not count toward level completion.</p>' : ""}
  ${selected === "live" ? "" : available.length ? `<div class="lesson-grid ${available.length === 1 ? "single-task" : ""}">${available.map(lessonCard).join("")}</div>` : '<p class="category-planned">This task category is coming later for this level. Choose another category to practice now.</p>'}`;
}

function taskPhoto(lesson: Lesson, id: string): string {
  const image = lesson.image;
  if (!image) return "";
  return `<figure class="task-photo" id="${id}"><img src="/api/images/${encodeURIComponent(image.id)}" alt="${escape(image.alt)}">
    <figcaption>Photo: <a href="${escape(image.source_url)}" target="_blank" rel="noopener noreferrer">${escape(image.author)} · Wikimedia Commons</a>
    · <a href="${escape(image.license_url)}" target="_blank" rel="noopener noreferrer">${escape(image.license)}</a>${image.id === "cafe-interior" ? " · Cropped to the seating area" : ""}</figcaption></figure>`;
}

function practiceComplete(current: Session): boolean {
  return current.lesson.objectives.every((goal) => current.achieved.includes(goal.id))
    && current.turn >= current.lesson.minimum_replies;
}

function bandLessons(band = selectedBand): Lesson[] {
  return (curriculum?.lessons ?? []).filter((lesson) => lesson.cefr === band)
    .sort((left, right) => left.level - right.level);
}

function bandPicker(): string {
  return `<div class="band-list" role="group" aria-label="Learning band">${(curriculum?.bands ?? []).map((band) => {
    const levels = new Set(bandLessons(band).map((lesson) => lesson.level)).size;
    return `<button class="band ${band === selectedBand ? "current" : ""}" data-action="band" data-id="${escape(band)}" aria-pressed="${band === selectedBand}" ${!levels || busy ? "disabled" : ""}>${escape(band)}<small>${levels ? `${levels} ${levels === 1 ? "level" : "levels"}` : "Planned"}</small></button>`;
  }).join("")}</div>`;
}

function lessonFocus(lesson: Lesson, id: string): string {
  if (!lesson.vocabulary.length && !lesson.grammar.length) return "";
  return `<details class="lesson-focus" id="${escape(id)}"><summary>Words & patterns</summary>
    <dl class="focus-words">${lesson.vocabulary.map((item) => `<div><dt lang="fr">${escape(item.word)}</dt><dd>${escape(item.meaning)}</dd></div>`).join("")}</dl>
    <ul>${lesson.grammar.map((pattern) => `<li>${escape(pattern)}</li>`).join("")}</ul>
    ${lesson.phrases.length ? `<h3>Useful examples</h3><ul lang="fr">${lesson.phrases.map((phrase) => `<li>${escape(phrase)}</li>`).join("")}</ul>` : ""}
    </details>`;
}

function home(): string {
  const lessons = bandLessons();
  const firstLevel = lessons[0]?.level;
  return `<section class="welcome">
    <div class="eyebrow"><span></span> SMALL CONVERSATIONS. BIG POSSIBILITIES.</div>
    <h1>A little French.<br>A little more <em>you.</em></h1>
    <p class="hero-description">Find your words, one conversation at a time.<br>A patient coach. Your own pace. Room to try again.</p>
    ${bandPicker()}
    <div class="section-label"><h2>${selectedBand === "A1" ? "Let's start with a bonjour" : "Everyday French, a little further"}</h2><span>${escape(selectedBand)} · FIRST CHAPTER</span></div>
    ${categoryTasks(lessons.filter((lesson) => lesson.level === firstLevel))}
    <div class="path-banner"><span class="path-banner-icon">${icon("path")}</span><div><strong>A path, not just a chat.</strong><p>Small, guided lessons that build on each other. Start right where you are.</p></div><button class="text-button" data-action="path">Explore the path ${icon("arrow")}</button></div>
    <div class="home-note">${icon("volume")} Listen. Speak. Try again. <span>No rush, no pressure.</span></div>
  </section>`;
}

function pathView(): string {
  const levels = new Map<number, Lesson[]>();
  for (const lesson of bandLessons()) {
    const group = levels.get(lesson.level) ?? [];
    group.push(lesson);
    levels.set(lesson.level, group);
  }
  return `<section class="content-page"><div class="eyebrow">YOUR FRENCH JOURNEY</div><h1>A little further,<br><em>every day.</em></h1>
    <p class="hero-description">A structured path from first words to confident conversations.</p>
    ${bandPicker()}
    <p class="muted">Expand a level and choose a task category. Complete every available task to complete the level; planned tasks do not count. You can start anywhere.</p>
    ${[...levels].map(([level, lessons]) => {
      const first = lessons.find((lesson) => lesson.category === "conversation");
      const objective = first?.objectives[0];
      if (!first || !objective) throw new Error(`Level ${level} has no lesson objectives.`);
      return `<details class="path-unit" id="path-level-${level}">
      <summary class="path-level"><span class="level-number">${String(level).padStart(2, "0")}</span><div><span class="eyebrow">${escape(selectedBand)} · LEVEL ${level}</span><h2>${escape(first.unit_title || first.title)}</h2><p>${escape(objective.description)}</p></div><span class="tag">${levelCompletion(lessons)} · Expand</span></summary>
      ${categoryTasks(lessons)}</details>`;
    }).join("")}
    <p class="muted callout">A2 has 100 conversation lessons across 25 levels, including a vocabulary practice at every level. Q&A and explanation include focused A2 tasks; photo tasks are available at A1 level 1 and A2 levels 26–28. More categories and B1–C2 come later. Educator review is pending; progress is not CEFR certification.</p>
  </section>`;
}

function progressView(): string {
  const history = curriculum?.sessions ?? [];
  const lessons = bandLessons();
  const levels = [...new Set(lessons.map((lesson) => lesson.level))];
  const complete = lessons.filter((lesson) => progressFor(lesson).complete).length;
  const completeLevels = levels.filter((level) => lessons.filter((lesson) => lesson.level === level).every((lesson) => progressFor(lesson).complete)).length;
  return `<section class="content-page"><div class="eyebrow">LOOK HOW FAR YOU'VE COME</div><h1>Small steps.<br><em>Real progress.</em></h1>
    <p class="hero-description">Your practice is worth showing up for. No streaks to lose.</p>
    ${bandPicker()}
    <div class="stats-grid"><div><strong>${complete}/${lessons.length}</strong><span>${escape(selectedBand)} tasks complete</span></div><div><strong>${completeLevels}/${levels.length}</strong><span>Levels complete</span></div><div><strong>${lessons.filter((lesson) => !progressFor(lesson).complete && progressFor(lesson).percent > 0).length}</strong><span>Tasks in progress</span></div></div>
    <p class="muted">Completion needs all goals and the minimum accepted replies in one practice. Progress uses your best saved practice for each task across all history, not just the latest 50. Goals and reply progress each contribute half. Rewriting or deleting that practice can reduce progress.</p>
    <div class="level-progress-list">${levels.map((level) => {
      const tasks = lessons.filter((lesson) => lesson.level === level);
      return `<div class="level-progress"><h2>Level ${level} <span>${levelCompletion(tasks)}</span></h2>
      ${tasks.map((lesson) => `<button class="task-progress-row" data-action="brief" data-id="${lesson.id}" ${disabled()}><span>${escape(lesson.title)}<small>${escape(lesson.type)}</small></span>
      <span>${progressFor(lesson).complete ? "Complete" : `${progressFor(lesson).percent}%`}<progress max="100" value="${progressFor(lesson).percent}" aria-label="${escape(lesson.title)} progress"></progress></span></button>`).join("")}</div>`;
    }).join("")}</div>
    <h2 class="progress-title">Your recent practice · all bands</h2>
    <p class="muted">Latest 50 conversations. Ending a session early does not complete a task.</p>
    ${history.length ? history.map((item) => `<div class="progress-row"><button data-action="restore" data-id="${item.id}" ${disabled()}><span>${icon("chat")}${escape(item.title)}</span><small>${item.achieved}/${item.objectives} objectives · ${item.status === "finished" ? "Finished" : "In progress"} ${icon("arrow")}</small></button><button class="icon-button delete-session" data-action="confirm-delete" data-id="${item.id}" aria-label="Delete ${escape(item.title)}" ${disabled()}>${icon("trash")}</button></div>`).join("") : '<div class="empty-progress">Your story starts with one conversation.<button class="primary" data-action="home">Find your first lesson '+icon("arrow")+"</button></div>"}
  </section>`;
}

function messageView(message: Message): string {
  if (message.role === "user") {
    const attempt = session?.attempts.find((item) => item.id === message.attempt_id);
    const earlier = attempt ? session?.attempts.filter((item) => item.turn === attempt.turn && item.id !== attempt.id) ?? [] : [];
    return `<article class="message user-message"><span class="message-label">YOU ${attempt?.edited ? "· TRANSCRIPT EDITED" : ""}</span><p lang="fr">${escape(message.text)}</p>${attempt ? recordingAudioView(attempt) + feedbackView(attempt, false) : ""}
      ${earlier.length ? `<details id="earlier-${attempt?.id}" class="earlier-attempts"><summary>${earlier.length} earlier ${earlier.length === 1 ? "attempt" : "attempts"} & feedback</summary>${earlier.map((item) => `<div><p lang="fr">${escape(item.text)}</p>${recordingAudioView(item)}${feedbackView(item, false)}</div>`).join("")}</details>` : ""}${messageTools(message, disabled())}</article>`;
  }
  const show = revealed.has(message.id);
  return `<article class="message assistant-message"><div class="coach-avatar">${icon("spark")}</div><div class="assistant-content"><span class="message-label">YOUR FRENCH COACH</span>
    <button class="voice-bubble ${playing === message.id ? "is-playing" : ""}" data-action="play" data-kind="message" data-id="${message.id}" ${audioLoading ? "disabled" : ""} aria-label="${playing === message.id ? "Pause coach audio" : "Play coach audio"}">
      ${icon(playing === message.id ? "stop" : "play")}<span class="waveform" aria-hidden="true">${"<i></i>".repeat(25)}</span><span>${audioLoading === message.id ? "Loading…" : playing === message.id ? "Playing" : "Listen"} <small>${speed}×</small></span>
    </button><button class="transcript-button" data-action="transcript" data-id="${message.id}" aria-expanded="${show}">${show ? "Hide transcript" : "Show transcript"}</button>
    ${show ? `<p class="transcript" lang="fr">${escape(message.text)}</p>` : ""}
    ${messageTools(message, disabled())}
    </div></article>`;
}

function recordingAudioView(attempt: Attempt): string {
  if (!recordingUrls.has(attempt.id)) return "";
  const active = playing === `recording:${attempt.id}`;
  return `<button class="voice-bubble recording-audio ${active ? "is-playing" : ""}" data-action="play" data-kind="recording" data-id="${attempt.id}" ${audioLoading ? "disabled" : ""} aria-label="${active ? "Pause your recording" : "Play your recording"}">
    ${icon(active ? "stop" : "play")}<span class="waveform" aria-hidden="true">${"<i></i>".repeat(25)}</span><span>${active ? "Playing" : "Your recording"} <small>${speed}×</small></span>
    </button><p class="recording-note">${attempt.edited ? "Original audio · transcript edited. " : ""}Available until you leave this conversation or refresh.</p>`;
}

function singleAnswer(lesson: Lesson): boolean {
  return lesson.category === "qa" && lesson.version >= 2;
}

function responseLimit(): number {
  return session && singleAnswer(session.lesson) ? 6000 : 1500;
}

function recordingLimit(): number {
  return session && singleAnswer(session.lesson)
    ? config?.qa_max_recording_seconds ?? 180 : config?.max_recording_seconds ?? 60;
}

function recommendationPanel(): string {
  if (!supportOpen || (!session && !livePilot)) return "";
  const data = livePilot ? livePilot.support : session ? supportCache.get(session.id) : undefined;
  const error = session ? supportErrors.get(session.id) : undefined;
  const groups = [
    ["verb", "Verbs"], ["noun", "Nouns"], ["adjective", "Adjectives"],
    ["adverb", "Adverbs"], ["connector", "Connectors"], ["expression", "Useful expressions"],
  ] as const;
  return `<aside id="language-support" class="language-panel" aria-label="French word recommendations">
    <div class="language-panel-heading"><h2>Words you can use</h2><button id="support-close" class="icon-button" data-action="support" aria-label="Close word recommendations">${icon("close")}</button></div>
    <p class="support-context">${escape(livePilot?.cefr ?? session?.lesson.cefr ?? "")} · ${escape(data?.scope ?? "Loading local support")}${livePilot ? ` · ${escape(livePilot.title)}` : ""}</p>
    <p class="support-note">Ideas, not a script. Use your own words too. No AI request is needed to open this panel.</p>
    ${error ? `<p role="alert">${escape(error)}</p><button class="secondary small" data-action="support-retry">Retry word recommendations</button>` : !data ? '<p role="status">Loading word recommendations…</p>' : !data.items.length ? '<p>No word recommendations are available for this level yet.</p>' : groups.map(([kind, label]) => {
      const items = data.items.filter((item) => item.kind === kind);
      return items.length ? `<details id="support-${kind}" class="support-group"><summary>${label}<span>${items.length}</span></summary><ul>${items.map((item) => `<li><strong lang="fr">${escape(item.word)}</strong><span>${escape(item.meaning)}</span><p lang="fr">${escape(item.example)}</p></li>`).join("")}</ul></details>` : "";
    }).join("")}
    <p class="support-note">Original learning examples; educator review pending.</p>
  </aside>`;
}

async function loadRecommendations(): Promise<void> {
  if (!session) return;
  const id = session.id;
  if (supportCache.has(id) || supportLoading.has(id)) return;
  supportLoading.add(id);
  supportErrors.delete(id);
  render();
  try {
    const data = await request<Recommendations>(`/sessions/${id}/recommendations`);
    if (session?.id === id) supportCache.set(id, data);
  } catch (error) {
    if (session?.id === id) supportErrors.set(id, error instanceof Error ? error.message : "Could not load word recommendations. Please retry.");
  } finally {
    supportLoading.delete(id);
    if (session?.id === id && supportOpen) render();
  }
}

function feedbackView(attempt: Attempt, actionable: boolean): string {
  const feedback = attempt.feedback;
  if (!feedback) {
    return `<div class="feedback"><p>Your response is saved. Feedback is still needed.</p>${actionable ? `<button class="primary small" data-action="evaluate" data-id="${attempt.id}" ${disabled()}>Retry feedback ${icon("refresh")}</button>` : ""}</div>`;
  }
  const actualCorrections = feedback.corrections.filter((correction) => correction.kind !== "optional");
  const speaking = feedback.speaking;
  const suggestions = feedback.suggestions ?? [];
  const qa = session && singleAnswer(session.lesson);
  return `<div class="feedback ${actualCorrections.length ? "has-corrections" : "well-done"}">
    ${speaking ? `<section class="speaking-review" aria-label="Speaking practice feedback"><h3>Build a stronger spoken answer · ${escape(session?.lesson.cefr ?? "")}</h3>
      <p><strong>What worked:</strong> ${escape(speaking.strengths)}</p><p><strong>Compared with ${escape(session?.lesson.cefr ?? "")}:</strong> ${escape(speaking.level_comparison)}</p>
      <h4>For your next try</h4><ul>${speaking.next_steps.map((step) => `<li>${escape(step)}</li>`).join("")}</ul>
      ${speaking.upgrades.length ? `<h4>Better forms · optional</h4>${speaking.upgrades.map((upgrade) => `<div class="speaking-upgrade"><p lang="fr">${escape(upgrade.original)} → <strong>${escape(upgrade.improved)}</strong></p><p class="explanation">${escape(upgrade.explanation)}</p></div>`).join("")}` : ""}
      ${speaking.connectors.length ? `<h4>Connect ideas & find your words</h4><ul>${speaking.connectors.map((item) => `<li><strong lang="fr">${escape(item.word)}</strong> — ${escape(item.meaning)}</li>`).join("")}</ul>` : ""}
      <p class="muted">Transcript-based practice feedback, not a pronunciation or fluency assessment. NCLC and CEFR are separate scales; this is not an official exam score.</p></section>` : ""}
    <div class="feedback-heading">${icon(actualCorrections.length ? "spark" : "check")} ${actualCorrections.length ? "A little adjustment" : "Nicely said"}</div><p>${escape(feedback.encouragement)}</p>
    ${feedback.corrections.length ? `<span class="feedback-caption">${actualCorrections.length ? "TRY SAYING" : "ANOTHER WAY TO SAY IT"}</span><p class="corrected" lang="fr">${escape(feedback.corrected)}</p>${feedback.corrections.map((correction) => `<p class="explanation">${correction.kind === "optional" ? "<strong>Optional:</strong> " : ""}${escape(correction.explanation)}</p>`).join("")}<button class="text-button correction-audio" data-action="play" data-kind="correction" data-id="${attempt.id}" ${audioLoading ? "disabled" : ""}>${icon("volume")}${audioLoading === attempt.id ? "Loading…" : playing === attempt.id ? "Pause correction" : "Listen to correction"}</button>` : ""}
    ${suggestions.length ? `<details id="response-suggestions-${escape(attempt.id)}" class="response-suggestions"><summary><span>Ideas for your next try · ${escape(session?.lesson.cefr ?? "")}</span><span class="suggestions-toggle" aria-hidden="true"></span></summary><p class="muted">Optional words and phrases, not mistakes. Use any that fit your meaning, or continue as you are.</p><ul>${suggestions.map((item) => `<li><strong lang="fr">${escape(item.word)}</strong> <span class="muted">· ${escape(item.kind)}</span><p>${escape(item.meaning)}</p><p lang="fr" class="suggestion-example">${escape(item.example)}</p></li>`).join("")}</ul></details>` : ""}
    ${actionable ? `<div class="feedback-actions"><button class="secondary small" data-action="retry" ${disabled()}>${icon("refresh")} ${qa ? "Redo answer" : "Try again"}</button><button class="primary small" data-action="continue" data-id="${attempt.id}" ${disabled()}>${qa ? "Accept & finish" : "Continue"} ${icon("arrow")}</button></div>` : ""}
  </div>`;
}

function conversationView(): string {
  if (!session) return "";
  const pending = session.attempts.filter((attempt) => attempt.turn === session?.turn);
  const current = pending.at(-1);
  const achieved = session.lesson.objectives.filter((goal) => session?.achieved.includes(goal.id)).length;
  return `<section class="conversation">
    <div class="lesson-header"><div><span class="eyebrow">${escape(session.lesson.cefr)} · ${session.lesson.type === "Topic practice" ? "YOUR TOPIC" : `LEVEL ${session.lesson.level}`} · ${escape(session.lesson.type.toUpperCase())}</span><h2>${escape(session.lesson.title)}</h2><p>${escape(session.model)} <span>·</span> ${session.coach_settings.difficulty === "lesson" ? "A conversation, at your pace." : session.coach_settings.difficulty === "easier" ? "Simpler words. A little more support." : "A little more challenge."}</p></div>
    ${session.status === "active" ? `<button class="secondary small" data-action="finish" ${disabled()}>Finish practice</button>` : '<span class="tag">Practice finished</span>'}</div>
    <details id="objectives" class="lesson-objectives"><summary>${icon("path")} Your conversation goals <span>${achieved}/${session.lesson.objectives.length}</span></summary><ul>${session.lesson.objectives.map((objective) => `<li class="${session?.achieved.includes(objective.id) ? "achieved" : ""}">${icon(session?.achieved.includes(objective.id) ? "check" : "chat")}${escape(objective.description)}</li>`).join("")}</ul></details>
    <p class="task-criteria ${practiceComplete(session) ? "task-complete" : ""}">${practiceComplete(session) ? "Task complete" : "Task in progress"} · ${achieved}/${session.lesson.objectives.length} goals · ${session.turn}/${session.lesson.minimum_replies} accepted replies (minimum). Retries count only when you ${singleAnswer(session.lesson) ? "Accept & finish" : "Continue"}.</p>
    ${singleAnswer(session.lesson) ? '<p class="qa-answer-guide">One question · one extended answer · redo as needed. Aim for 2–3 minutes, but shorter answers and text are welcome. All goals must be demonstrated in the accepted answer to complete this task.</p>' : ""}
    ${taskPhoto(session.lesson, "conversation-photo")}
    ${lessonFocus(session.lesson, "conversation-focus")}
    <div class="chat-messages">${session.messages.map(messageView).join("")}
      ${pending.map((attempt, index) => `<article class="message user-message pending"><span class="message-label">YOU ${index ? "· RETRY" : ""} ${attempt.edited ? "· TRANSCRIPT EDITED" : ""}</span><p lang="fr">${escape(attempt.text)}</p>
        ${recordingAudioView(attempt)}
        ${current?.id === attempt.id && session?.status === "active" ? `<button class="transcript-button" data-action="edit" data-id="${attempt.id}" ${disabled()}>That's not what I said</button>` : ""}
        ${editing === attempt.id ? `<form class="edit-form" data-id="${attempt.id}"><label for="edit-text">Correct the transcript</label><textarea id="edit-text" name="transcript" maxlength="${responseLimit()}" required lang="fr">${escape(transcriptDraft)}</textarea><button class="primary small" type="submit" ${disabled()}>Save & check again</button><button class="text-button" type="button" data-action="cancel-edit">Cancel</button></form>` : feedbackView(attempt, current?.id === attempt.id && !retrying && session?.status === "active")}
      </article>`).join("")}
      ${busy ? `<div class="processing" role="status"><span class="loading-dots"><i></i><i></i><i></i></span>${escape(busy)}</div>` : ""}
      ${session.status === "finished" ? summaryView() : ""}
    </div>
  </section>`;
}

function summaryView(): string {
  if (!session) return "";
  return `<div class="session-summary"><span class="summary-icon">${icon("check")}</span><h2>A little more confident.</h2><p>${singleAnswer(session.lesson) ? "This answer is finished. Use Redo from here on your response to try the same question again." : "You showed up and practiced. That's a step forward."}</p>
    <div class="summary-objectives">${session.lesson.objectives.map((objective) => `<p>${icon(session?.achieved.includes(objective.id) ? "check" : "refresh")}<span>${escape(objective.description)}<small>${session?.achieved.includes(objective.id) ? "Demonstrated in this conversation" : "Keep practicing this one"}</small></span></p>`).join("")}</div>
    <p class="task-criteria">${practiceComplete(session) ? "Task complete — all goals and the reply minimum reached." : `Task still in progress — ${session.turn}/${session.lesson.minimum_replies} accepted replies; all goals are also required.`}</p>
    <button class="primary" data-action="home">Find your next task ${icon("arrow")}</button><p class="muted">Based on accepted responses. Ending a practice is not a CEFR assessment.</p></div>`;
}

function composer(): string {
  if (!session) return topicComposer();
  const pending = session?.attempts.some((attempt) => attempt.turn === session?.turn);
  const canRespond = session?.status === "active" && (!pending || retrying);
  return `<div class="composer-area">
    ${session.status === "active" ? `<div class="composer-help">${session.lesson.phrases.length ? `<details id="hints" class="phrase-hints"><summary>${icon("spark")} A little help with your words</summary><div>${session.lesson.phrases.map((phrase) => `<span lang="fr">${escape(phrase)}</span>`).join("")}</div></details>` : '<span class="topic-turn-note">One thought at a time. Your coach will guide you.</span>'}${session.lesson.image ? '<button class="text-button" data-action="view-photo">View photo</button>' : ""}${retrying ? `<button class="text-button" data-action="cancel-retry" ${disabled()}>Keep previous response</button>` : ""}</div>` : ""}
    <div class="composer ${recording ? "is-recording" : ""}">
      ${canRespond ? recorded ? `<div class="recording-preview"><audio controls src="${previewUrl}" aria-label="Preview your recording"></audio><button class="icon-button" data-action="discard" aria-label="Discard recording" ${disabled()}>${icon("trash")}</button><button class="primary" data-action="send-audio" ${disabled()}>Retry sending ${icon("arrow")}</button></div>`
      : textMode ? `<form id="text-form"><label class="sr-only" for="response-text">Your response in French</label><textarea id="response-text" name="response" placeholder="Your words, in French…" lang="fr" rows="2" maxlength="${responseLimit()}" required ${busy ? "disabled" : ""}>${escape(responseDraft)}</textarea><div class="composer-controls"><button class="text-button" type="button" data-action="voice-mode" ${busy ? "disabled" : ""}>${icon("mic")} Use voice</button><button class="send-icon" type="submit" aria-label="Send text response" ${busy ? "disabled" : ""}>${icon("arrow")}</button></div></form>`
      : `<div class="voice-composer"><div class="recording-instruction"><span class="${recording ? "recording-dot" : ""}">${recording ? "" : icon("mic")}</span><div><strong>${recording ? "Listening to you…" : retrying ? "Take your time. Try it once more." : "Your turn. Find your words."}</strong><small>${recording ? `<span id="recording-clock">0:00</span> / ${Math.floor(recordingLimit() / 60)}:00 · Stop to send, or cancel to discard.` : singleAnswer(session.lesson) ? "Aim for 2–3 minutes. Stop & send when ready; shorter answers are welcome." : "Tap record, speak in French, then stop to send automatically."}</small></div></div><button class="${recording ? "stop-recording" : "record-button"}" data-action="${recording ? "stop" : "record"}" ${busy || audioLoading ? "disabled" : ""}>${icon(recording ? "stop" : "mic")}${recording ? "Stop & send" : "Record"}</button></div><div class="composer-controls"><span class="private-note">${recording ? "Your microphone is on." : "Your microphone is off until you record."}</span>${recording ? '<button class="text-button" data-action="cancel-recording">Cancel recording</button>' : `<button class="text-button" data-action="text-mode" ${disabled()}>${icon("keyboard")} Type instead</button>`}</div>`
      : `<div class="inactive-composer">${icon("mic")}<span>${!session ? "Your next conversation starts with a little courage." : session.status === "finished" ? "Every conversation is a step forward." : "Review your feedback, then retry or continue."}</span><span class="inactive-record">${icon("arrow")}</span></div>`}
    </div>
    <p class="composer-footnote">${session ? "AI can make mistakes. Your coach is here to help, not to grade you." : "French, at your pace."}<span>Built for practice, not perfection.</span></p>
  </div>`;
}

function topicComposer(): string {
  return `<div class="composer-area topic-composer"><div class="composer">
    <form id="topic-form"><label class="field-label" for="topic-text">Or, what would you like to talk about?</label>
    <textarea id="topic-text" name="topic" rows="2" maxlength="500" placeholder="I want to practice ordering coffee, talk about travel, or discuss my favorite film…" required ${disabled()}>${escape(topicDraft)}</textarea>
    <div class="composer-controls"><label class="topic-level">Practice level <select id="topic-level" name="cefr" aria-label="Topic practice level" ${disabled()}>${["A1", "A2", "B1", "B2", "C1", "C2"].map((level) => `<option ${level === topicLevel ? "selected" : ""}>${level}</option>`).join("")}</select></label>
    <button class="primary small" type="submit" ${!config?.configured ? "disabled" : disabled()}>${busy ? escape(busy) : "Start conversation"} ${icon("arrow")}</button></div>
    <p class="topic-privacy">Starting sends your topic to OpenAI. Audio and conversation text are sent when you use AI features. Text history stays in this local app; provider retention policies apply.</p></form>
    </div><p class="composer-footnote">Your topic. Your pace.<span>Guided French practice, without a script.</span></p></div>`;
}

function modal(): string {
  if (adjustment) return adjustmentDialog(adjustment, busy, errorMessage, responseLimit());
  if (briefing) {
    return `<dialog id="modal" aria-labelledby="modal-title"><button class="icon-button modal-close" data-action="close-modal" aria-label="Close lesson briefing" ${disabled()}>${icon("close")}</button><span class="modal-symbol">${icon("chat")}</span><div class="eyebrow">${escape(briefing.cefr)} · LEVEL ${briefing.level} · ${escape(briefing.type.toUpperCase())}</div><h2 id="modal-title">${escape(briefing.title)}</h2><p>${escape(briefing.subtitle)}. Listen, try, and try again at your pace.</p>${taskPhoto(briefing, "briefing-photo")}<h3>By the end, you'll practice</h3><ul class="briefing-goals">${briefing.objectives.map((objective) => `<li>${icon("check")}${escape(objective.description)}</li>`).join("")}</ul>
      <p class="task-criteria">${singleAnswer(briefing) ? "One question and one extended answer. Aim for 2–3 minutes; shorter answers and text input are welcome. Review level-matched speaking feedback, then redo or Accept & finish. All goals must be demonstrated in that accepted answer to complete the task." : `Complete all goals and at least ${briefing.minimum_replies} accepted replies in one practice. Explanations invite connected answers. Finish practice can end early without completing the task.`}</p>
      ${lessonFocus(briefing, "briefing-focus")}<div class="briefing-settings"><span>${icon("spark")}${escape(selectedModel)}</span><span>${icon("volume")}${speed}× playback</span><span>${singleAnswer(briefing) ? "2–3 minute answer" : "5–10 minutes"}</span></div><p class="privacy-note">Your audio and conversation text${briefing.image ? ", plus this task photo," : ""} are sent to OpenAI when you use AI features. Text history stays in this local app; recordings are not saved by the backend. Provider retention policies apply.</p>${!config?.configured ? '<p class="setup-notice">Add OPENAI_API_KEY to the root .env file and restart the backend to begin.</p>' : ""}<p class="muted pilot-note">${escape(briefing.review_status)}</p><button class="primary modal-start" data-action="start" ${!config?.configured || busy ? "disabled" : ""}>${busy ? escape(busy) : "Let's talk"} ${icon("arrow")}</button>${errorMessage ? `<p class="modal-error" role="alert">${escape(errorMessage)}</p>` : ""}</dialog>`;
  }
  if (settingsOpen) {
    return `<dialog id="modal" aria-labelledby="modal-title"><button class="icon-button modal-close" data-action="close-modal" aria-label="Close preferences">${icon("close")}</button><span class="modal-symbol">${icon("settings")}</span><h2 id="modal-title">Your pace. Your space.</h2><p>Choose the AI model in the header before starting a new lesson. Existing conversations keep their original model.</p><h3>Listening speed</h3><p>Use the header's speed control anytime. Playback changes immediately, without changing your lesson difficulty or recording speed. Your choice is remembered on this device.</p><h3>Privacy & storage</h3><p>Conversation text and progress are stored in the local SQLite database. Audio is sent to OpenAI for transcription, then discarded by this server. Speech is AI-generated. OpenAI's retention policies apply.</p><p>Delete individual conversations from My progress. Browser preferences stay on this device. Accounts keep practice private, but public hosting is not enabled.    </p><h3>About this pilot</h3><p>Three A1 conversations and 100 A2 conversations are available, plus 12 starter tasks and 10 focused A2 gap-practice tasks. Each A2 level includes a vocabulary practice. Use Words during a conversation for local language suggestions. Educator review is pending. AI feedback can be wrong and does not certify your CEFR level.</p></dialog>`;
  }
  return "";
}

function render(): void {
  if (!account.user) {
    root.innerHTML = accountScreen(accountMode, busy, errorMessage, accountReady);
    return;
  }
  const scroll = root.querySelector(".workspace");
  const scrollTop = scroll?.scrollTop ?? 0;
  const supportScrollTop = root.querySelector("#language-support")?.scrollTop ?? 0;
  const followLatest = session !== null && scroll !== null
    && scroll.scrollHeight - scroll.clientHeight - scrollTop <= 24;
  const active = document.activeElement;
  const focus = active instanceof HTMLTextAreaElement
    ? { id: active.id, start: active.selectionStart, end: active.selectionEnd }
    : null;
  const expanded = [...root.querySelectorAll<HTMLDetailsElement>("details[open][id]")].map((detail) => detail.id);
  root.innerHTML = `${mobileOpen ? '<button class="sidebar-scrim" data-action="menu" aria-label="Close navigation"></button>' : ""}${sidebar()}<main class="main-shell">${header()}
    ${errorMessage ? `<div class="error-banner" role="alert"><span>${escape(errorMessage)}</span><button class="text-button" data-action="dismiss-error">Dismiss</button></div>` : ""}
    ${storageWarning ? '<div class="setup-banner">Browser preferences cannot be saved. Your conversations are still stored by the backend.</div>' : ""}
    ${config && !config.configured ? '<div class="setup-banner">Your space is ready. Add an OpenAI API key to the root .env file and restart the backend to start a real conversation.</div>' : ""}
    ${session || livePilot ? '<div class="conversation-layout"><div class="conversation-main">' : ""}
    <div class="workspace">${livePilot ? '<div id="live-workspace"></div>' : session ? conversationView() : view === "path" ? pathView() : view === "progress" ? progressView() : home()}</div>
    ${!livePilot && (session || view === "home") ? composer() : '<footer class="page-footer">Made for the joy of finding your words.</footer>'}
    ${session || livePilot ? `</div>${recommendationPanel()}</div>` : ""}
  </main>${modal()}`;
  const updatedScroll = root.querySelector(".workspace");
  const liveHost = root.querySelector<HTMLElement>("#live-workspace");
  if (livePilot && liveHost && config) live.show(liveHost, livePilot, config.realtime_models, selectedLiveModel);
  expanded.forEach((id) => {
    const detail = document.getElementById(id);
    if (detail instanceof HTMLDetailsElement) detail.open = true;
  });
  if (updatedScroll) updatedScroll.scrollTop = followLatest ? updatedScroll.scrollHeight : scrollTop;
  const supportPanel = root.querySelector("#language-support");
  if (supportPanel) supportPanel.scrollTop = supportScrollTop;
  const dialog = root.querySelector<HTMLDialogElement>("#modal");
  if (dialog) {
    dialog.showModal();
    dialog.addEventListener("cancel", (event) => {
      if (busy) event.preventDefault();
      else { briefing = null; settingsOpen = false; adjustment = null; }
    });
  }
  if (focus) {
    const textarea = document.getElementById(focus.id);
    if (textarea instanceof HTMLTextAreaElement && !textarea.disabled) {
      textarea.focus({ preventScroll: true });
      textarea.setSelectionRange(focus.start, focus.end);
    }
    if (active instanceof HTMLElement && ["support-close", "support-toggle"].includes(active.id)) {
      document.getElementById(active.id)?.focus({ preventScroll: true });
    }
  }
}

function scrollBottom(): void {
  const workspace = root.querySelector(".workspace");
  if (workspace) workspace.scrollTop = workspace.scrollHeight;
}

function stopAudio(): void {
  player.pause();
  recordingPlayer.pause();
  playing = "";
}

function clearRecordingAudio(): void {
  recordingPlayer.pause();
  recordingPlayer.removeAttribute("src");
  recordingPlayer.load();
  if (playing.startsWith("recording:")) playing = "";
  recordingUrls.forEach(url => URL.revokeObjectURL(url));
  recordingUrls.clear();
}

window.addEventListener("pagehide", clearRecordingAudio);

function discardRecording(): void {
  recorded = null;
  if (previewUrl) URL.revokeObjectURL(previewUrl);
  previewUrl = "";
  pendingRequest = crypto.randomUUID();
}

function setSession(next: Session): void {
  if (livePilot) { live.leave(); livePilot = null; }
  if (session?.id !== next.id) clearRecordingAudio();
  else {
    const retained = new Set(next.attempts.map(attempt => attempt.id));
    recordingUrls.forEach((url, id) => {
      if (!retained.has(id)) {
        if (playing === `recording:${id}`) stopAudio();
        URL.revokeObjectURL(url);
        recordingUrls.delete(id);
      }
    });
  }
  if (session?.id !== next.id || session.history_version !== next.history_version) {
    continueRequests.clear();
    pendingRequest = crypto.randomUUID();
    revealed.clear();
  }
  session = next;
  if (supportOpen) void loadRecommendations();
  if (curriculum) {
    curriculum.sessions = [{
      id: next.id,
      title: next.lesson.title,
      model: next.model,
      updated_at: next.updated_at,
      status: next.status,
      achieved: next.achieved.length,
      objectives: next.lesson.objectives.length,
    }, ...curriculum.sessions.filter((item) => item.id !== next.id)].slice(0, 50);
  }
  remember(`session-${account.user?.id}`, next.id);
  editing = null;
  retrying = false;
  responseDraft = "";
}

async function refreshHistory(): Promise<void> {
  curriculum = await request<Curriculum>("/curriculum");
  if (!bandLessons().length) selectedBand = curriculum.lessons[0]?.cefr ?? "A1";
}

async function run(label: string, task: () => Promise<void>): Promise<void> {
  if (busy || recording || audioLoading) return;
  busy = label;
  errorMessage = "";
  render();
  try {
    await task();
  } catch (error) {
    errorMessage = error instanceof Error ? error.message : "Something went wrong. Please retry.";
    if (session) {
      try {
        session = await request<Session>(`/sessions/${session.id}`);
      } catch {
        errorMessage += " The conversation could not be refreshed; reload before sending another response.";
      }
    }
  } finally {
    busy = "";
    render();
    if (session) scrollBottom();
  }
}

async function playAudio(kind: string, id: string): Promise<void> {
  if (!session || audioLoading) return;
  const sessionId = session.id;
  const playbackId = kind === "recording" ? `recording:${id}` : id;
  if (playing === playbackId) { stopAudio(); render(); return; }
  stopAudio();
  audioLoading = id;
  errorMessage = "";
  render();
  try {
    if (kind === "recording") {
      const url = recordingUrls.get(id);
      if (!url) throw new Error("This recording is no longer available.");
      recordingPlayer.src = url;
      recordingPlayer.playbackRate = speed;
      recordingPlayer.preservesPitch = true;
      await recordingPlayer.play();
      if (session?.id !== sessionId || !recordingUrls.has(id)) {
        recordingPlayer.pause();
        return;
      }
      playing = playbackId;
      return;
    }
    const source = `/api/sessions/${sessionId}/audio/${id}?kind=${encodeURIComponent(kind)}`;
    if (player.src === new URL(source, location.href).href) player.currentTime = 0;
    else player.src = source;
    player.playbackRate = speed;
    player.preservesPitch = true;
    await preparePlayback();
    await player.play();
    playing = id;
  } catch (error) {
    errorMessage = error instanceof Error ? `Audio: ${error.message} You can still reveal the transcript.` : "Audio playback failed. You can still reveal the transcript.";
  } finally {
    audioLoading = "";
    render();
  }
}

player.addEventListener("ended", () => { playing = ""; render(); });
recordingPlayer.addEventListener("ended", () => { playing = ""; render(); });
recordingPlayer.addEventListener("error", () => {
  playing = "";
  errorMessage = "Your recording could not be played. Its transcript is still available.";
  render();
});
player.addEventListener("error", () => {
  if (unlockingAudio) return;
  playing = "";
  errorMessage = "This audio could not be played. Try again or reveal the transcript.";
  render();
});

function clearAccountState(): void {
  live.leave();
  livePilot = null;
  recorder.cancel();
  if (clock) clearInterval(clock);
  clock = null;
  recording = false;
  stopAudio();
  clearRecordingAudio();
  player.removeAttribute("src");
  player.load();
  discardRecording();
  session = null;
  curriculum = null;
  selectedCategories.clear();
  account = { user: null, csrf_token: null, legacy_count: 0 };
  accountMode = "login";
  setCsrfToken(null);
  briefing = null;
  adjustment = null;
  settingsOpen = false;
  editing = null;
  mobileOpen = false;
  topicDraft = "";
  responseDraft = "";
  transcriptDraft = "";
  retrying = false;
  revealed.clear();
  continueRequests.clear();
  supportOpen = false;
  supportCache.clear();
  supportLoading.clear();
  supportErrors.clear();
  view = "home";
}

window.addEventListener("parlons-session-expired", () => {
  clearAccountState();
  accountReady = true;
  errorMessage = "Your login expired. Sign in again to continue.";
  render();
});

async function unlockAudio(): Promise<void> {
  if (unlockingAudio) return;
  unlockingAudio = true;
  const buffer = new ArrayBuffer(46);
  const data = new DataView(buffer);
  const write = (offset: number, text: string): void => {
    [...text].forEach((character, index) => data.setUint8(offset + index, character.charCodeAt(0)));
  };
  write(0, "RIFF"); data.setUint32(4, 38, true);
  write(8, "WAVEfmt "); data.setUint32(16, 16, true);
  data.setUint16(20, 1, true); data.setUint16(22, 1, true);
  data.setUint32(24, 8000, true); data.setUint32(28, 16000, true);
  data.setUint16(32, 2, true); data.setUint16(34, 16, true);
  write(36, "data"); data.setUint32(40, 2, true);
  const url = URL.createObjectURL(new Blob([buffer], { type: "audio/wav" }));
  try {
    player.src = url;
    await preparePlayback();
    await player.play();
    player.pause();
  } catch (error) {
    console.warn("Browser audio activation was blocked; a Play action may be needed.", error);
  } finally {
    URL.revokeObjectURL(url);
    unlockingAudio = false;
  }
}

async function sendRecording(): Promise<void> {
  if (!session || !recorded) return;
  const sessionId = session.id;
  const audio = recorded;
  const attemptId = pendingRequest;
  const form = new FormData();
  form.set("request_id", pendingRequest);
  form.set("turn", String(session.turn));
  form.set("history_version", String(session.history_version));
  form.set("audio", recorded, "recording");
  await run("Listening and checking your French…", async () => {
    setSession(await request<Session>(`/sessions/${sessionId}/attempts/audio`, { method: "POST", body: form }));
    discardRecording();
  });
  if (session?.id === sessionId && session.attempts.some(attempt => attempt.id === attemptId)
      && !recordingUrls.has(attemptId)) {
    recordingUrls.set(attemptId, URL.createObjectURL(audio));
    render();
  }
}

function navigate(next: "home" | "path" | "progress"): void {
  live.leave();
  livePilot = null;
  stopAudio();
  clearRecordingAudio();
  discardRecording();
  session = null;
  remember(`session-${account.user?.id}`, "");
  view = next;
  retrying = false;
  editing = null;
  adjustment = null;
  mobileOpen = false;
  supportOpen = false;
  render();
}

root.addEventListener("click", async (event) => {
  const target = event.target instanceof Element ? event.target.closest<HTMLElement>("[data-action]") : null;
  if (!target || target.hasAttribute("disabled")) return;
  const action = target.dataset.action;
  const id = target.dataset.id ?? "";
  if (action === "menu") { mobileOpen = !mobileOpen; render(); return; }
  if (action === "support" && (session || livePilot)) {
    supportOpen = !supportOpen;
    render();
    document.getElementById(supportOpen ? "support-close" : "support-toggle")?.focus({ preventScroll: true });
    if (supportOpen) await loadRecommendations();
    return;
  }
  if (action === "support-retry") { await loadRecommendations(); return; }
  if (action === "dismiss-error") { errorMessage = ""; render(); return; }
  if (action === "stop") { recorder.stop(); return; }
  if (action === "cancel-recording") {
    recorder.cancel();
    recording = false;
    if (clock) clearInterval(clock);
    clock = null;
    render();
    return;
  }
  if (action === "play") { await playAudio(target.dataset.kind ?? "message", id); return; }
  if (action === "transcript") {
    if (revealed.has(id)) revealed.delete(id); else revealed.add(id);
    render(); return;
  }
  if (action === "view-photo") {
    root.querySelector("#conversation-photo")?.scrollIntoView({ behavior: "smooth", block: "start" });
    return;
  }
  if (busy || recording || audioLoading) return;
  if (action === "account-mode") {
    accountMode = accountMode === "login" ? "signup" : "login";
    errorMessage = "";
    render();
  } else if (action === "logout") {
    if (livePilot) { await live.end(); live.leave(); livePilot = null; }
    await run("Signing out…", async () => {
      await post<void>("/auth/logout");
      clearAccountState();
      accountChannel.postMessage("changed");
    });
  } else if (action === "import-history") {
    if (!confirm("Import all unassigned local conversations into your administrator account? This one-time action cannot be undone.")) return;
    await run("Importing local history…", async () => {
      await post<{ imported: number }>("/auth/import-history");
      account = await request<Account>("/auth/me");
      await refreshHistory();
    });
  } else if (action === "home" || action === "path" || action === "progress") {
    event.preventDefault();
    if (livePilot) { live.leave(); livePilot = null; }
    await run("Updating your progress…", async () => {
      await refreshHistory();
      navigate(action);
    });
  } else if (action === "live") {
    const pilot = curriculum?.live_pilots?.find(item => item.id === id);
    if (!pilot) { errorMessage = "This live scenario is unavailable."; render(); return; }
    stopAudio();
    clearRecordingAudio();
    session = null;
    livePilot = pilot;
    mobileOpen = false;
    render();
  } else if (action === "category") {
    const category = categories.find((item) => item.id === id);
    const level = Number(target.dataset.level);
    if (!category || !Number.isInteger(level)) return;
    selectedCategories.set(level, category.id);
    render();
  } else if (action === "band") {
    if (!bandLessons(id).length) {
      errorMessage = "This learning band is not available yet.";
      render();
      return;
    }
    selectedBand = id;
    remember("band", selectedBand);
    render();
  } else if (action === "settings") {
    settingsOpen = true; render();
  } else if (action === "close-modal") {
    briefing = null; settingsOpen = false; adjustment = null; errorMessage = ""; render();
  } else if (action === "adjust" && session) {
    const message = session.messages.find((item) => item.id === id);
    const mode = target.dataset.mode;
    if (!message || (mode !== "edit" && mode !== "redo" && mode !== "regenerate")) return;
    stopAudio();
    adjustment = {
      messageId: id, mode, text: message.text,
      settings: { ...(message.coach_settings ?? { difficulty: "lesson", guidance: "" }) },
      requestId: crypto.randomUUID(), historyVersion: session.history_version,
    };
    errorMessage = "";
    render();
  } else if (action === "brief") {
    briefing = curriculum?.lessons.find((lesson) => lesson.id === id) ?? null;
    startRequest = crypto.randomUUID();
    errorMessage = ""; render();
  } else if (action === "start" && briefing) {
    await unlockAudio();
    const lesson = briefing;
    await run("Preparing your conversation…", async () => {
      setSession(await post<Session>("/sessions", { request_id: startRequest, lesson_id: lesson.id, model: selectedModel }));
      briefing = null;
      stopAudio();
      discardRecording();
    });
    await playLatestReply();
  } else if (action === "restore") {
    await run("Opening your conversation…", async () => {
      stopAudio(); discardRecording();
      setSession(await request<Session>(`/sessions/${id}`));
      mobileOpen = false;
    });
  } else if (action === "retry") {
    stopAudio(); discardRecording();
    responseDraft = "";
    retrying = true; render(); scrollBottom();
  } else if (action === "cancel-retry") {
    discardRecording();
    retrying = false;
    responseDraft = "";
    render();
  } else if (action === "edit") {
    stopAudio(); editing = id;
    transcriptDraft = session?.attempts.find((attempt) => attempt.id === id)?.text ?? "";
    render();
    root.querySelector<HTMLTextAreaElement>("#edit-text")?.focus();
  } else if (action === "cancel-edit") {
    editing = null; render();
  } else if (action === "evaluate" && session) {
    const sessionId = session.id;
    await run("Checking your words…", async () => {
      setSession(await post<Session>(`/sessions/${sessionId}/attempts/${id}/feedback`));
    });
  } else if (action === "continue" && session) {
    await unlockAudio();
    const sessionId = session.id;
    const requestId = continueRequests.get(id) ?? crypto.randomUUID();
    continueRequests.set(id, requestId);
    await run("Your coach is thinking…", async () => {
      setSession(await post<Session>(`/sessions/${sessionId}/continue`, { request_id: requestId, attempt_id: id }));
      discardRecording();
      stopAudio();
      await refreshHistory();
    });
    await playLatestReply();
  } else if (action === "finish" && session) {
    const sessionId = session.id;
    await run("Saving your practice…", async () => {
      setSession(await post<Session>(`/sessions/${sessionId}/finish`));
      stopAudio(); discardRecording();
      await refreshHistory();
    });
  } else if (action === "confirm-delete") {
    if (!confirm("Delete this conversation and its saved feedback? Task progress may decrease. This cannot be undone.")) return;
    await run("Deleting conversation…", async () => {
      await request<void>(`/sessions/${id}`, { method: "DELETE" });
      await refreshHistory();
    });
  } else if (action === "text-mode") {
    textMode = true; render();
    root.querySelector<HTMLTextAreaElement>("#response-text")?.focus();
  } else if (action === "voice-mode") {
    textMode = false; render();
  } else if (action === "discard") {
    discardRecording(); render();
  } else if (action === "record") {
    if (!VoiceRecorder.supported()) {
      errorMessage = "Voice recording is not supported here. Use text input, or open this app on localhost in a supported browser.";
      textMode = true; render(); return;
    }
    stopAudio();
    await unlockAudio();
    await run("Waiting for microphone permission…", async () => {
      await recorder.start((blob) => {
        recording = false;
        if (clock) clearInterval(clock);
        clock = null;
        if (blob.size > 10 * 1024 * 1024) {
          errorMessage = "This recording is over 10 MB. Please record a shorter response.";
        } else {
          recorded = blob;
          previewUrl = URL.createObjectURL(blob);
          pendingRequest = crypto.randomUUID();
        }
        render();
        if (recorded) void sendRecording();
      }, (message) => {
        recording = false;
        if (clock) clearInterval(clock);
        clock = null;
        errorMessage = message;
        render();
      }, recordingLimit());
      recording = true;
      recordingStarted = Date.now();
      clock = setInterval(() => {
        const elapsed = Math.floor((Date.now() - recordingStarted) / 1000);
        const label = root.querySelector("#recording-clock");
        if (label) label.textContent = `${Math.floor(elapsed / 60)}:${String(elapsed % 60).padStart(2, "0")}`;
      }, 250);
    });
  } else if (action === "send-audio") {
    await sendRecording();
  }
});

root.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && supportOpen && !root.querySelector("dialog[open]")) {
    supportOpen = false;
    render();
    document.getElementById("support-toggle")?.focus({ preventScroll: true });
  }
});

root.addEventListener("change", (event) => {
  if (!(event.target instanceof HTMLSelectElement)) return;
  if (event.target.id === "model-select") {
    selectedModel = event.target.value;
    remember("model", selectedModel);
  } else if (event.target.id === "speed-select") {
    speed = Number(event.target.value);
    remember("speed", String(speed));
    player.playbackRate = speed;
    player.preservesPitch = true;
    recordingPlayer.playbackRate = speed;
    recordingPlayer.preservesPitch = true;
    root.querySelectorAll(".voice-bubble small").forEach((label) => { label.textContent = `${speed}×`; });
  } else if (event.target.id === "topic-level") {
    topicLevel = event.target.value;
    topicRequest = crypto.randomUUID();
  } else if (event.target.id === "difficulty" && adjustment) {
    const value = event.target.value;
    if (value === "lesson" || value === "easier" || value === "harder") {
      adjustment.settings.difficulty = value;
      adjustment.requestId = crypto.randomUUID();
    }
  }
});

root.addEventListener("input", (event) => {
  if (!(event.target instanceof HTMLTextAreaElement)) return;
  if (event.target.id === "response-text") responseDraft = event.target.value;
  if (event.target.id === "edit-text") transcriptDraft = event.target.value;
  if (event.target.id === "topic-text") {
    topicDraft = event.target.value;
    topicRequest = crypto.randomUUID();
  }
  if (event.target.id === "replacement-text" && adjustment) {
    adjustment.text = event.target.value;
    adjustment.requestId = crypto.randomUUID();
  }
  if (event.target.id === "coach-guidance" && adjustment) {
    adjustment.settings.guidance = event.target.value;
    adjustment.requestId = crypto.randomUUID();
  }
});

root.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!(event.target instanceof HTMLFormElement) || busy || recording || audioLoading) return;
  const form = event.target;
  if (form.id === "account-form") {
    const data = new FormData(form);
    const signup = form.dataset.mode === "signup";
    const credentials = {
      email: String(data.get("email") ?? ""),
      password: String(data.get("password") ?? ""),
      ...(signup ? { admin_setup_token: String(data.get("admin_setup_token") ?? "") } : {}),
    };
    await run(signup ? "Creating your account…" : "Signing in…", async () => {
      account = await post<Account>(signup ? "/auth/signup" : "/auth/login", credentials);
      setCsrfToken(account.csrf_token);
      accountChannel.postMessage("changed");
      await refreshHistory();
      const saved = preference(`session-${account.user?.id}`, "");
      if (saved) {
        try { setSession(await request<Session>(`/sessions/${saved}`)); }
        catch (error) {
          if (error instanceof ApiError && error.status === 404) remember(`session-${account.user?.id}`, "");
          else throw error;
        }
      }
    });
    return;
  }
  if (form.id === "topic-form") {
    const topic = topicDraft.trim();
    if (!topic) {
      errorMessage = "Tell your coach what you would like to talk about.";
      render();
      return;
    }
    await unlockAudio();
    await run("Starting your conversation…", async () => {
      setSession(await post<Session>("/topic-sessions", {
        request_id: topicRequest, topic, cefr: topicLevel, model: selectedModel,
      }));
      topicDraft = "";
      topicRequest = crypto.randomUUID();
      stopAudio();
      discardRecording();
    });
    await playLatestReply();
    return;
  }
  if (!session) return;
  const sessionId = session.id;
  if (form.id === "adjustment-form" && adjustment) {
    const change = adjustment;
    if (change.mode === "edit" && !change.text.trim()) {
      errorMessage = "Write a replacement response first.";
      render();
      return;
    }
    if (change.mode === "regenerate") await unlockAudio();
    await run(change.mode === "edit" ? "Checking your new response…" : change.mode === "redo" ? "Reopening this turn…" : "Adjusting your coach…", async () => {
      const base = `/sessions/${sessionId}/messages/${change.messageId}`;
      const common = { request_id: change.requestId, history_version: change.historyVersion };
      const next = change.mode === "edit"
        ? await request<Session>(base, {
          method: "PATCH", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ ...common, text: change.text }),
        })
        : await post<Session>(`${base}/${change.mode}`, change.mode === "regenerate" ? { ...common, settings: change.settings } : common);
      stopAudio();
      discardRecording();
      setSession(next);
      adjustment = null;
      await refreshHistory();
    });
    if (change.mode === "regenerate") await playLatestReply();
  } else if (form.id === "text-form") {
    const text = String(new FormData(form).get("response") ?? "").trim();
    if (!text) return;
    const turn = session.turn;
    await run("Checking your French…", async () => {
      setSession(await post<Session>(`/sessions/${sessionId}/attempts/text`, { request_id: pendingRequest, turn, text, history_version: session?.history_version }));
      pendingRequest = crypto.randomUUID();
      await refreshHistory();
    });
  } else if (form.classList.contains("edit-form")) {
    const text = String(new FormData(form).get("transcript") ?? "").trim();
    const attemptId = form.dataset.id;
    if (!text || !attemptId) return;
    await run("Checking the updated transcript…", async () => {
      setSession(await request<Session>(`/sessions/${sessionId}/attempts/${attemptId}`, {
        method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text }),
      }));
    });
  }
});

window.addEventListener("beforeunload", () => {
  recorder.cancel();
  stopAudio();
  if (previewUrl) URL.revokeObjectURL(previewUrl);
});

async function initialize(): Promise<void> {
  busy = "Opening your learning space…";
  render();
  try {
    [config, account] = await Promise.all([
      request<Config>("/config"), request<Account>("/auth/me"),
    ]);
    setCsrfToken(account.csrf_token);
    accountReady = true;
    if (!config.models.includes(selectedModel)) selectedModel = config.models[0] ?? "";
    if (!config.realtime_models.includes(selectedLiveModel)) selectedLiveModel = config.realtime_default_model;
    if (!config.speeds.includes(speed)) speed = 1;
    if (!account.user) return;
    await refreshHistory();
    const saved = preference(`session-${account.user.id}`, "");
    if (saved) {
      try {
        setSession(await request<Session>(`/sessions/${saved}`));
      } catch (error) {
        if (error instanceof ApiError && error.status === 404) remember(`session-${account.user.id}`, "");
        else throw error;
      }
    }
  } catch (error) {
    errorMessage = error instanceof Error ? error.message : "Could not load the app. Please reload.";
  } finally {
    accountReady = true;
    busy = "";
    render();
    if (session) scrollBottom();
  }
}

void initialize();

async function playLatestReply(): Promise<void> {
  const latest = session?.messages.at(-1);
  if (!errorMessage && session?.status === "active" && latest?.role === "assistant") {
    await playAudio("message", latest.id);
  }
}
