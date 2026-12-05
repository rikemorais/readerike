import type { Job, JobCreateResponse, JobListItem, ProbeAudioResponse, Transcription } from "@/types";

const BASE_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE_URL}${path}`, init);
  if (!res.ok) {
    const text = await res.text().catch(() => res.statusText);
    throw new Error(`${res.status}: ${text}`);
  }
  return res.json() as Promise<T>;
}

export async function probeAudioTracks(file: File): Promise<ProbeAudioResponse> {
  const form = new FormData();
  form.append("file", file);
  return request<ProbeAudioResponse>("/api/v1/jobs/probe-audio", {
    method: "POST",
    body: form,
  });
}

interface CreateJobParams {
  uploadId: string;
  filename: string;
  language: string | null;
  model: string;
  audioTrack: number | null;
  source?: "whisper" | "subtitle";
  subtitleTrack?: number | null;
}

export async function createJob({
  uploadId,
  filename,
  language,
  model,
  audioTrack,
  source = "whisper",
  subtitleTrack = null,
}: CreateJobParams): Promise<JobCreateResponse> {
  const params = new URLSearchParams({ upload_id: uploadId, filename, model, source });
  if (language) params.set("language", language);
  if (audioTrack !== null) params.set("audio_track", String(audioTrack));
  if (subtitleTrack !== null) params.set("subtitle_track", String(subtitleTrack));
  return request<JobCreateResponse>(`/api/v1/jobs?${params}`, { method: "POST" });
}

export async function listJobs(): Promise<JobListItem[]> {
  return request<JobListItem[]>("/api/v1/jobs");
}

export async function getJob(id: string): Promise<Job> {
  return request<Job>(`/api/v1/jobs/${id}`);
}

export async function deleteJob(id: string): Promise<void> {
  const res = await fetch(`${BASE_URL}/api/v1/jobs/${id}`, { method: "DELETE" });
  if (!res.ok && res.status !== 204) {
    throw new Error(`${res.status}: ${res.statusText}`);
  }
}

export async function translateJob(id: string, targetLang: string): Promise<Transcription> {
  return request<Transcription>(
    `/api/v1/jobs/${id}/translate?target_lang=${encodeURIComponent(targetLang)}`
  );
}

/**
 * Embeds *segments* as a new subtitle track in a copy of the source video
 * (fast remux, no re-encoding) and triggers a browser download of the
 * result. Whatever segments are passed are used as-is — call this with
 * the currently displayed transcript (original or already translated).
 */
export async function downloadMuxedVideo(
  id: string,
  language: string,
  segments: { start: number; end: number; text: string }[]
): Promise<void> {
  const res = await fetch(`${BASE_URL}/api/v1/jobs/${id}/muxed-video`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ language, segments }),
  });
  if (!res.ok) {
    const text = await res.text().catch(() => res.statusText);
    throw new Error(`${res.status}: ${text}`);
  }

  const disposition = res.headers.get("Content-Disposition") ?? "";
  const filename = disposition.match(/filename="?([^"]+)"?/)?.[1] ?? `video.${language}.mp4`;

  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export function downloadUrl(id: string, format: "json" | "txt" | "srt"): string {
  return `${BASE_URL}/api/v1/jobs/${id}/download?format=${format}`;
}

export function videoUrl(filename: string): string {
  return `${BASE_URL}/uploads/${filename}`;
}

export function wsUrl(id: string): string {
  const wsBase = BASE_URL.replace(/^http/, "ws");
  return `${wsBase}/api/v1/jobs/${id}/ws`;
}
