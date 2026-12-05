export type JobStatus = "pending" | "processing" | "completed" | "failed";

export interface Segment {
  start: number;
  end: number;
  text: string;
}

export interface Transcription {
  text: string;
  language: string;
  model_name: string;
  segments: Segment[];
}

export interface Job {
  id: string;
  video_filename: string;
  language: string | null;
  model_name: string;
  audio_track?: number | null;
  source?: string;
  subtitle_track?: number | null;
  status: JobStatus;
  created_at: string;
  completed_at: string | null;
  error: string | null;
  transcription?: Transcription | null;
}

export interface JobListItem {
  id: string;
  video_filename: string;
  language: string | null;
  model_name: string;
  audio_track?: number | null;
  source?: string;
  subtitle_track?: number | null;
  status: JobStatus;
  created_at: string;
  completed_at: string | null;
  error: string | null;
}

export interface JobCreateResponse {
  id: string;
  status: JobStatus;
  message: string;
}

export interface AudioTrack {
  index: number;
  codec_name: string;
  language: string | null;
  title: string | null;
  channels: number | null;
}

export interface SubtitleTrack {
  index: number;
  codec_name: string;
  language: string | null;
  title: string | null;
  extractable: boolean;
}

export interface ProbeAudioResponse {
  upload_id: string;
  filename: string;
  audio_tracks: AudioTrack[];
  subtitle_tracks: SubtitleTrack[];
}

export interface SystemStats {
  cpu_percent: number;
  ram_percent: number;
  ram_used_mb: number;
  ram_total_mb: number;
  process_cpu_percent: number;
  process_ram_mb: number;
}

export type WsEvent =
  | { event: "progress"; step: string; pct: number }
  | ({ event: "stats" } & SystemStats)
  | { event: "completed"; job: Job }
  | { event: "error"; message: string }
  | { event: "translate_progress"; done: number; total: number; pct: number }
  | { event: "translate_completed"; target_lang: string }
  | { event: "translate_error"; message: string }
  | { event: "ping" };
