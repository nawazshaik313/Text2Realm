// Shapes returned by the FastAPI backend (backend/app/routes/*).
export type User = {
  id: string;
  name: string;
  email: string;
  avatar_url: string | null;
  email_verified: boolean;
  has_password: boolean;
  google_linked: boolean;
  created_at: string | null;
};

export type VideoStatus = "queued" | "reading" | "planning" | "voicing" | "rendering" | "done" | "failed";

export type Video = {
  id: string;
  title: string;
  topic: string;
  audience: string;
  subject: string | null;
  options: Record<string, unknown>;
  status: VideoStatus;
  progress: number;
  stage_message: string;
  error: string | null;
  duration_s: number | null;
  parent_video_id: string | null;
  attempts: number;
  created_at: string | null;
  started_at: string | null;
  finished_at: string | null;
  files: Partial<Record<"video" | "gif" | "thumbnail" | "plan" | "srt" | "timeline", string>>;
};

export type SceneRow = {
  index: number;
  narration: string;
  made_by: "qwen" | "claude" | "fallback_layout" | "plan" | string;
  model: string | null;
  outcome: string | null;
  retries: number;
  quality_issues: string[];
  start_time: number | null;
  duration: number | null;
  background: string | null;
  elements: Record<string, unknown>[];
};

export type UsageRow = {
  step: string;
  model: string;
  provider: string;
  tokens_in: number;
  tokens_out: number;
  seconds: number;
  attempts: number;
  ok: boolean;
  fell_back: boolean;
};

export type ClaudeStatus = { user_key: boolean; user_key_last4: string | null; server_key: boolean };

export type Options = {
  audiences: { value: string; label: string; duration: number; quiz: boolean }[];
  voices: { value: string; label: string; language: string; accent: string }[];
  languages: { value: string; label: string; voices: string[] }[];
  upload: { types: string[]; max_files: number; max_mb: number };
  claude: ClaudeStatus;
  model: string;
  limits: { videos_per_hour: number; max_queued: number };
};

export type Stats = {
  videos: { total: number; done: number; failed: number; queued: number; active: number };
  minutes_made: number;
  avg_make_seconds: number | null;
  scenes_by: Record<string, number>;
  llm: {
    calls: number;
    tokens_in: number;
    tokens_out: number;
    seconds: number;
    claude_calls: number;
    failed_calls: number;
  };
  per_day: { date: string; count: number }[];
};

export type ProgressEvent = {
  stage: string;
  status?: string;
  index?: number;
  total?: number;
  made_by?: string;
  message?: string;
  [k: string]: unknown;
};
