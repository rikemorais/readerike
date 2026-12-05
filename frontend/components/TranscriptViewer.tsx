"use client";

import { useEffect, useRef, useState } from "react";
import { downloadMuxedVideo, downloadUrl, translateJob, videoUrl } from "@/lib/api";
import { useTranscriptSync } from "@/hooks/useTranscriptSync";
import { useTranslationProgress } from "@/hooks/useTranslationProgress";
import type { Job, Transcription } from "@/types";

function formatTime(s: number): string {
  const m = Math.floor(s / 60);
  const sec = Math.floor(s % 60);
  return `${m}:${sec.toString().padStart(2, "0")}`;
}

const TRANSLATION_LANGUAGES: { code: string; label: string }[] = [
  { code: "pt", label: "Português (BR)" },
  { code: "en", label: "English" },
];

export function TranscriptViewer({ job }: { job: Job }) {
  const original = job.transcription;
  const [selectedLang, setSelectedLang] = useState<string>(original?.language ?? "unknown");
  const [translations, setTranslations] = useState<Record<string, Transcription>>({});
  const [translating, setTranslating] = useState(false);
  const [translateError, setTranslateError] = useState<string | null>(null);
  const translationProgress = useTranslationProgress(job.id, translating);
  const [muxing, setMuxing] = useState(false);
  const [muxError, setMuxError] = useState<string | null>(null);

  const active: Transcription | null | undefined =
    !original || selectedLang === original.language ? original : translations[selectedLang];
  const segments = active?.segments ?? [];
  const { videoRef, activeIndex, seekTo } = useTranscriptSync(segments);
  const activeSegRef = useRef<HTMLButtonElement | null>(null);

  // Auto-scroll to active segment
  useEffect(() => {
    activeSegRef.current?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [activeIndex]);

  if (!original) return null;

  const ext = job.video_filename.substring(job.video_filename.lastIndexOf("."));

  async function handleLangChange(lang: string) {
    setSelectedLang(lang);
    setTranslateError(null);
    if (!original || lang === original.language || translations[lang]) return;

    setTranslating(true);
    try {
      const result = await translateJob(job.id, lang);
      setTranslations((t) => ({ ...t, [lang]: result }));
    } catch (err) {
      setTranslateError(err instanceof Error ? err.message : "Translation failed");
      setSelectedLang(original.language);
    } finally {
      setTranslating(false);
    }
  }

  async function handleSaveToVideo() {
    if (!active) return;
    setMuxing(true);
    setMuxError(null);
    try {
      await downloadMuxedVideo(job.id, active.language, active.segments);
    } catch (err) {
      setMuxError(err instanceof Error ? err.message : "Failed to embed subtitle");
    } finally {
      setMuxing(false);
    }
  }

  return (
    <div className="flex h-full flex-col gap-6 lg:flex-row">
      <div className="lg:w-1/2">
        <video
          ref={videoRef}
          src={videoUrl(`${job.id}${ext}`)}
          controls
          className="w-full rounded-xl bg-black"
        />
        <div className="mt-4 flex flex-wrap gap-2">
          {(["json", "txt", "srt"] as const).map((fmt) => (
            <a
              key={fmt}
              href={downloadUrl(job.id, fmt)}
              download
              className="rounded-md border border-gray-200 px-3 py-1.5 text-xs font-medium text-gray-700 hover:bg-gray-50"
            >
              Export {fmt.toUpperCase()}
            </a>
          ))}
          <button
            type="button"
            onClick={handleSaveToVideo}
            disabled={muxing || !active}
            className="rounded-md border border-gray-200 px-3 py-1.5 text-xs font-medium text-gray-700 hover:bg-gray-50 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {muxing ? "Embedding…" : `Save "${active?.language ?? original.language}" subtitle to video`}
          </button>
        </div>
        {muxError && <p className="mt-2 text-xs text-red-600">{muxError}</p>}
      </div>

      <div className="flex-1 overflow-y-auto rounded-xl border border-gray-200 bg-white p-4 lg:h-[70vh]">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <p className="text-xs text-gray-500">
            Language: {active?.language ?? original.language} · {segments.length} segments
          </p>
          <div className="flex items-center gap-1.5">
            <label htmlFor="translate-lang" className="text-xs text-gray-500">
              Translate to
            </label>
            <select
              id="translate-lang"
              value={selectedLang}
              onChange={(e) => handleLangChange(e.target.value)}
              disabled={translating}
              className="rounded-md border border-gray-200 px-2 py-1 text-xs text-gray-700 disabled:opacity-50"
            >
              <option value={original.language}>Original ({original.language})</option>
              {TRANSLATION_LANGUAGES.filter((l) => l.code !== original.language).map((l) => (
                <option key={l.code} value={l.code}>
                  {l.label}
                </option>
              ))}
            </select>
          </div>
        </div>

        {translating && (
          <div className="mb-3 space-y-1">
            <div className="h-1.5 w-full overflow-hidden rounded-full bg-gray-100">
              <div
                className="h-full rounded-full bg-indigo-500 transition-all duration-300"
                style={{ width: `${translationProgress?.pct ?? 0}%` }}
              />
            </div>
            <p className="text-xs text-gray-500">
              {translationProgress
                ? `Translating… ${translationProgress.done}/${translationProgress.total} segments (${translationProgress.pct}%)`
                : "Preparing translation model… (first time may take a while)"}
            </p>
          </div>
        )}

        {translateError && <p className="mb-2 text-xs text-red-600">{translateError}</p>}

        <div className="space-y-1">
          {segments.map((seg, idx) => (
            <button
              key={idx}
              ref={idx === activeIndex ? activeSegRef : null}
              onClick={() => seekTo(seg.start)}
              className={`block w-full rounded-lg px-3 py-2 text-left text-sm transition ${
                idx === activeIndex
                  ? "bg-indigo-50 font-medium text-indigo-900"
                  : "text-gray-700 hover:bg-gray-50"
              }`}
            >
              <span className="mr-2 text-xs text-gray-400">{formatTime(seg.start)}</span>
              {seg.text}
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}
