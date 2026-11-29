export interface Objective {
  id: string;
  description: string;
}

export interface Recommendation {
  word: string;
  meaning: string;
  kind: "verb" | "noun" | "adjective" | "adverb" | "connector" | "expression";
  example: string;
}

export interface Recommendations {
  items: Recommendation[];
  scope: string;
}

export interface Lesson {
  id: string;
  version: number;
  level: number;
  cefr: string;
  title: string;
  subtitle: string;
  type: string;
  scenario: string;
  opening: string;
  objectives: Objective[];
  phrases: string[];
  source_urls: string[];
  review_status: string;
  unit_title: string;
  vocabulary: { word: string; meaning: string }[];
  grammar: string[];
  category: "conversation" | "qa" | "explanation" | "image-description";
  minimum_replies: number;
  image: {
    id: string;
    alt: string;
    author: string;
    source_url: string;
    license: string;
    license_url: string;
  } | null;
  recommendations?: Recommendation[];
}

export interface TaskProgress {
  lesson_id: string;
  goals_done: number;
  goals_total: number;
  accepted_replies: number;
  minimum_replies: number;
  percent: number;
  complete: boolean;
}

export interface Feedback {
  encouragement: string;
  corrected: string;
  corrections: {
    original: string;
    corrected: string;
    explanation: string;
    kind: "grammar" | "vocabulary" | "optional";
  }[];
  demonstrated: string[];
  suggestions?: Recommendation[];
  speaking?: {
    level_comparison: string;
    strengths: string;
    next_steps: string[];
    upgrades: { original: string; improved: string; explanation: string }[];
    connectors: { word: string; meaning: string }[];
  } | null;
}

export interface Attempt {
  id: string;
  turn: number;
  original_text: string;
  text: string;
  edited: boolean;
  feedback: Feedback | null;
  accepted: boolean;
}

export interface CoachSettings {
  difficulty: "easier" | "lesson" | "harder";
  guidance: string;
}

export interface Message {
  id: string;
  role: "assistant" | "user";
  text: string;
  attempt_id: string | null;
  coach_settings: CoachSettings | null;
}

export interface Session {
  id: string;
  lesson: Lesson;
  model: string;
  created_at: string;
  updated_at: string;
  status: "active" | "finished";
  turn: number;
  messages: Message[];
  attempts: Attempt[];
  achieved: string[];
  history_version: number;
  coach_settings: CoachSettings;
}

export interface SessionSummary {
  id: string;
  title: string;
  model: string;
  updated_at: string;
  status: string;
  achieved: number;
  objectives: number;
}

export interface Config {
  models: string[];
  realtime_models: string[];
  realtime_default_model: string;
  speeds: number[];
  configured: boolean;
  max_recording_seconds: number;
  qa_max_recording_seconds: number;
}

export interface Curriculum {
  live_pilots?: import("./live").LivePilot[];
  lessons: Lesson[];
  sessions: SessionSummary[];
  bands: string[];
  task_progress: Record<string, TaskProgress>;
}
