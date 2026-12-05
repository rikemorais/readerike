"use client";

import { useEffect, useRef, useState } from "react";
import { wsUrl } from "@/lib/api";
import type { WsEvent } from "@/types";

export interface TranslationProgress {
  done: number;
  total: number;
  pct: number;
}

/**
 * Subscribes to a job's WebSocket for translate_progress events while
 * *active*. Independent from useJobWebSocket since translation happens
 * after the job is already completed (when that hook is no longer
 * connected) — this opens its own short-lived connection for the
 * duration of a single translation call.
 */
export function useTranslationProgress(jobId: string, active: boolean): TranslationProgress | null {
  const [progress, setProgress] = useState<TranslationProgress | null>(null);
  const wsRef = useRef<WebSocket | null>(null);

  useEffect(() => {
    if (!active) {
      setProgress(null);
      return;
    }

    const ws = new WebSocket(wsUrl(jobId));
    wsRef.current = ws;

    ws.onmessage = (ev) => {
      const data = JSON.parse(ev.data as string) as WsEvent;
      if (data.event === "translate_progress") {
        setProgress({ done: data.done, total: data.total, pct: data.pct });
      } else if (data.event === "translate_completed" || data.event === "translate_error") {
        ws.close();
      }
    };

    return () => {
      ws.close();
      wsRef.current = null;
    };
  }, [jobId, active]);

  return progress;
}
