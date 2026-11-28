import { useEffect, useRef, useState, type FormEvent } from "react";

import {
  formatPayload,
  formatTime,
  modelLabel,
  projectLabel,
  streamLabel,
} from "../lib/format";
import type { Event, Run, RunStatus, StreamState } from "../types";
import { StatusBadge } from "./StatusBadge";

const STATUS_ACTIONS: Array<{ status: RunStatus; label: string }> = [
  { status: "running", label: "标为运行中" },
  { status: "succeeded", label: "标为成功" },
  { status: "failed", label: "标为失败" },
  { status: "unknown", label: "标为状态不明" },
];

interface Props {
  run: Run;
  events: Event[];
  streamState: StreamState;
  onStatus: (status: RunStatus) => Promise<void>;
  onAddNote: (text: string) => Promise<boolean>;
}

export function RunDetail({
  run,
  events,
  streamState,
  onStatus,
  onAddNote,
}: Props) {
  const [note, setNote] = useState("");
  const eventListRef = useRef<HTMLOListElement>(null);

  useEffect(() => {
    const list = eventListRef.current;
    if (list) list.scrollTop = list.scrollHeight;
  }, [events.length]);

  async function handleNoteSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const text = note.trim();
    if (!text) return;
    if (await onAddNote(text)) setNote("");
  }

  return (
    <>
      <div className="detail-head">
        <div>
          <p className="eyebrow">RUN {run.id}</p>
          <h2>{run.title}</h2>
          <p className="detail-meta">
            {projectLabel(run.project)} · {modelLabel(run.model)} · 创建{" "}
            {formatTime(run.created_at)}
          </p>
        </div>
        <StatusBadge status={run.status} />
      </div>

      <div className="actions" role="group" aria-label="更新任务状态">
        {STATUS_ACTIONS.map((action) => (
          <button
            key={action.status}
            type="button"
            className="ghost compact"
            disabled={run.status === action.status}
            onClick={() => void onStatus(action.status)}
          >
            {action.label}
          </button>
        ))}
      </div>

      <section className="events" aria-labelledby="events-heading">
        <div className="section-head">
          <h2 id="events-heading">事件时间线</h2>
          <span className={`stream stream-${streamState}`} aria-live="polite">
            <span className="stream-dot" />
            {streamLabel(streamState)}
          </span>
        </div>

        <form className="note-form" onSubmit={handleNoteSubmit}>
          <input
            value={note}
            onChange={(event) => setNote(event.target.value)}
            required
            maxLength={2000}
            autoComplete="off"
            placeholder="追加一条人工备注，写入同一事件日志"
            aria-label="人工备注"
          />
          <button type="submit" disabled={!note.trim()}>
            追加
          </button>
        </form>

        {events.length === 0 ? (
          <p className="muted events-empty">这条任务还没有事件。</p>
        ) : (
          <ol className="event-list" ref={eventListRef} aria-label="事件列表">
            {events.map((event) => (
              <li className="event" key={event.seq}>
                <div className="event-head">
                  <span className="event-seq">#{event.seq}</span>
                  <time dateTime={event.ts}>{formatTime(event.ts)}</time>
                  <span className="event-type">{event.type}</span>
                </div>
                <pre>{formatPayload(event.payload)}</pre>
              </li>
            ))}
          </ol>
        )}
      </section>
    </>
  );
}
