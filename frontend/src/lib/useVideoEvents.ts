"use client";

import { useEffect, useRef, useState } from "react";

import { API_URL, refreshSession } from "./api";
import type { ProgressEvent, Video } from "./types";

/** Live progress over Server-Sent Events. The browser reconnects by itself after a network blip (resuming with
 *  Last-Event-ID); if the login expired, the session is refreshed and the stream reopened where it stopped. */
export function useVideoEvents(id: string, enabled: boolean, onStatus: (v: Video) => void, onEnd: () => void) {
  const [events, setEvents] = useState<ProgressEvent[]>([]);
  const [connected, setConnected] = useState(false);
  const cb = useRef({ onStatus, onEnd });
  useEffect(() => {
    cb.current = { onStatus, onEnd };
  });

  useEffect(() => {
    if (!enabled) return;
    let es: EventSource | null = null;
    let last = 0;
    let stopped = false;
    let timer: ReturnType<typeof setTimeout> | undefined;

    const open = () => {
      es = new EventSource(`${API_URL}/api/videos/${id}/events?after=${last}`, { withCredentials: true });
      es.onopen = () => setConnected(true);
      es.addEventListener("progress", (e) => {
        const me = e as MessageEvent;
        last = Number(me.lastEventId) || last;
        const data = JSON.parse(me.data) as ProgressEvent;
        setEvents((old) => [...old, data]);
      });
      es.addEventListener("status", (e) => cb.current.onStatus(JSON.parse((e as MessageEvent).data)));
      es.addEventListener("end", () => {
        stopped = true;
        es?.close();
        setConnected(false);
        cb.current.onEnd();
      });
      es.onerror = async () => {
        setConnected(false);
        if (stopped || es?.readyState !== EventSource.CLOSED) return; // CONNECTING = the browser retries itself
        if (await refreshSession()) timer = setTimeout(open, 1000);
      };
    };
    open();
    return () => {
      stopped = true;
      clearTimeout(timer);
      es?.close();
    };
  }, [id, enabled]);

  return { events, connected };
}
