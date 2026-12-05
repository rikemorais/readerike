"use client";

import { useCallback, useState } from "react";
import { useRouter } from "next/navigation";
import { createJob, probeAudioTracks } from "@/lib/api";
import type { ProbeAudioResponse } from "@/types";

const ACCEPTED = ["video/mp4", "video/quicktime", "video/x-matroska", "video/avi", "video/webm"];
const ACCEPTED_EXT = ".mp4,.mov,.mkv,.avi,.webm";

const LANGUAGES = [
  { value: "", label: "Auto-detect" },
  { value: "pt", label: "Portuguese" },
  { value: "en", label: "English" },
  { value: "ja", label: "Japanese" },
  { value: "es", label: "Spanish" },
  { value: "fr", label: "French" },
  { value: "de", label: "German" },
];

const LANGUAGE_NAMES: Record<string, string> = {
  pt: "Portuguese",
  en: "English",
  ja: "Japanese",
  es: "Spanish",
  fr: "French",
  de: "German",
  ko: "Korean",
  zh: "Chinese",
};

const MODELS = ["tiny", "base", "small", "medium", "large"];

interface Props {
  onCreated?: () => void;
}

function trackLabel(track: {
  index: number;
  language: string | null;
  codec_name: string;
  title: string | null;
  channels?: number | null;
}): string {
  const lang = track.language ? (LANGUAGE_NAMES[track.language] ?? track.language) : "Unknown language";
  const details = [track.codec_name, track.channels ? `${track.channels}ch` : null]
    .filter(Boolean)
    .join(", ");
  const title = track.title ? ` — ${track.title}` : "";
  return `Track ${track.index}: ${lang}${title} (${details})`;
}

export function VideoUpload({ onCreated }: Props) {
  const router = useRouter();
  const [file, setFile] = useState<File | null>(null);
  const [language, setLanguage] = useState("");
  const [model, setModel] = useState("large");
  const [dragging, setDragging] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [probe, setProbe] = useState<ProbeAudioResponse | null>(null);
  const [probing, setProbing] = useState(false);
  const [audioTrack, setAudioTrack] = useState<number | null>(null);
  const [source, setSource] = useState<"whisper" | "subtitle">("whisper");
  const [subtitleTrack, setSubtitleTrack] = useState<number | null>(null);

  const handleFile = useCallback(async (f: File) => {
    setFile(f);
    setError(null);
    setProbe(null);
    setAudioTrack(null);
    setSource("whisper");
    setSubtitleTrack(null);
    setProbing(true);
    try {
      const result = await probeAudioTracks(f);
      setProbe(result);
      if (result.audio_tracks.length > 1) setAudioTrack(result.audio_tracks[0].index);
      const extractable = result.subtitle_tracks.filter((t) => t.extractable);
      if (extractable.length > 0) {
        setSubtitleTrack(extractable[0].index);
        if (extractable[0].language) setLanguage(extractable[0].language);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to analyze video");
    } finally {
      setProbing(false);
    }
  }, []);

  const onDrop = useCallback(
    (e: React.DragEvent) => {
      e.preventDefault();
      setDragging(false);
      const f = e.dataTransfer.files[0];
      if (f) handleFile(f);
    },
    [handleFile]
  );

  const extractableSubtitles = probe?.subtitle_tracks.filter((t) => t.extractable) ?? [];

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file || !probe) return;
    if (source === "subtitle" && subtitleTrack === null) return;
    setLoading(true);
    setError(null);
    try {
      const job = await createJob({
        uploadId: probe.upload_id,
        filename: probe.filename,
        language: language || null,
        model,
        audioTrack,
        source,
        subtitleTrack: source === "subtitle" ? subtitleTrack : null,
      });
      onCreated?.();
      router.push(`/jobs/${job.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed");
      setLoading(false);
    }
  };

  return (
    <form onSubmit={onSubmit} className="mx-auto max-w-xl space-y-6">
      <div
        className={`flex flex-col items-center justify-center rounded-2xl border-2 border-dashed p-12 transition ${
          dragging
            ? "border-indigo-500 bg-indigo-50"
            : "border-gray-300 bg-gray-50 hover:border-gray-400"
        }`}
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
      >
        <svg
          className="mb-4 h-12 w-12 text-gray-400"
          fill="none"
          viewBox="0 0 48 48"
          stroke="currentColor"
        >
          <path
            strokeLinecap="round"
            strokeLinejoin="round"
            strokeWidth={1.5}
            d="M16 24l8-8 8 8M24 16v24M8 40h32"
          />
        </svg>
        {file ? (
          <p className="text-sm font-medium text-gray-900">{file.name}</p>
        ) : (
          <>
            <p className="text-sm text-gray-600">Drag & drop your video here, or</p>
            <label className="mt-2 cursor-pointer rounded-md bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700">
              Browse
              <input
                type="file"
                accept={ACCEPTED_EXT}
                className="hidden"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) handleFile(f);
                }}
              />
            </label>
            <p className="mt-2 text-xs text-gray-400">MP4, MOV, MKV, AVI, WebM</p>
          </>
        )}
      </div>

      {probing && <p className="text-xs text-gray-500">Analyzing audio & subtitle tracks…</p>}

      {extractableSubtitles.length > 0 && (
        <div>
          <label className="mb-1 block text-xs font-medium text-gray-700">Source</label>
          <div className="flex gap-3 text-sm">
            <label className="flex items-center gap-1.5">
              <input
                type="radio"
                checked={source === "whisper"}
                onChange={() => setSource("whisper")}
              />
              Transcribe audio (Whisper)
            </label>
            <label className="flex items-center gap-1.5">
              <input
                type="radio"
                checked={source === "subtitle"}
                onChange={() => setSource("subtitle")}
              />
              Use embedded subtitle
            </label>
          </div>
          <p className="mt-1 text-xs text-gray-400">
            This video already has an embedded subtitle track — extracting it is instant and
            more accurate than speech recognition.
          </p>
        </div>
      )}

      {source === "subtitle" && extractableSubtitles.length > 0 && (
        <div>
          <label className="mb-1 block text-xs font-medium text-gray-700">
            Subtitle track ({extractableSubtitles.length} found)
          </label>
          <select
            value={subtitleTrack ?? extractableSubtitles[0].index}
            onChange={(e) => {
              const idx = Number(e.target.value);
              setSubtitleTrack(idx);
              const track = extractableSubtitles.find((t) => t.index === idx);
              if (track?.language) setLanguage(track.language);
            }}
            className="w-full rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
          >
            {extractableSubtitles.map((t) => (
              <option key={t.index} value={t.index}>
                {trackLabel(t)}
              </option>
            ))}
          </select>
        </div>
      )}

      {source === "whisper" && probe && probe.audio_tracks.length > 1 && (
        <div>
          <label className="mb-1 block text-xs font-medium text-gray-700">
            Audio track ({probe.audio_tracks.length} found)
          </label>
          <select
            value={audioTrack ?? 0}
            onChange={(e) => setAudioTrack(Number(e.target.value))}
            className="w-full rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
          >
            {probe.audio_tracks.map((t) => (
              <option key={t.index} value={t.index}>
                {trackLabel(t)}
              </option>
            ))}
          </select>
          <p className="mt-1 text-xs text-gray-400">
            This video has multiple audio tracks (e.g. original + dub) — pick which one to transcribe.
          </p>
        </div>
      )}

      <div className="grid grid-cols-2 gap-4">
        <div>
          <label className="mb-1 block text-xs font-medium text-gray-700">Language</label>
          <select
            value={language}
            onChange={(e) => setLanguage(e.target.value)}
            className="w-full rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
          >
            {LANGUAGES.map((l) => (
              <option key={l.value} value={l.value}>
                {l.label}
              </option>
            ))}
          </select>
        </div>
        {source === "whisper" && (
          <div>
            <label className="mb-1 block text-xs font-medium text-gray-700">Whisper model</label>
            <select
              value={model}
              onChange={(e) => setModel(e.target.value)}
              className="w-full rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
            >
              {MODELS.map((m) => (
                <option key={m} value={m}>
                  {m}
                </option>
              ))}
            </select>
          </div>
        )}
      </div>

      {error && <p className="text-sm text-red-600">{error}</p>}

      <button
        type="submit"
        disabled={!file || !probe || probing || loading || (source === "subtitle" && subtitleTrack === null)}
        className="w-full rounded-xl bg-indigo-600 px-4 py-3 font-semibold text-white transition hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-50"
      >
        {loading ? "Uploading…" : probing ? "Analyzing…" : "Transcribe"}
      </button>
    </form>
  );
}
