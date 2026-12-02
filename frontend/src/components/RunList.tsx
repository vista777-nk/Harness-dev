import { useState, type FormEvent } from "react";

import { projectLabel } from "../lib/format";
import type { Run } from "../types";
import { StatusBadge } from "./StatusBadge";

interface Props {
  runs: Run[];
  selectedId: string | null;
  loading: boolean;
  onSelect: (runId: string) => void;
  onOpenId: (runId: string) => void;
  onRefresh: () => void;
}

function normalizeRunId(value: string): string {
  const match = value.match(/[?&]run=([^&#]+)/);
  if (!match) return value.trim();
  try {
    return decodeURIComponent(match[1]).trim();
  } catch {
    return match[1].trim();
  }
}

export function RunList({
  runs,
  selectedId,
  loading,
  onSelect,
  onOpenId,
  onRefresh,
}: Props) {
  const [openId, setOpenId] = useState("");

  function handleOpen(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const runId = normalizeRunId(openId);
    if (!runId) return;
    onOpenId(runId);
    setOpenId("");
  }

  return (
    <section className="runs-section" aria-labelledby="runs-heading">
      <div className="section-head">
        <span className="section-heading">
          <h2 id="runs-heading">任务</h2>
          <span className="count-pill">{runs.length}</span>
        </span>
        <button
          type="button"
          className="ghost compact"
          onClick={onRefresh}
          disabled={loading}
        >
          {loading ? "刷新中" : "刷新"}
        </button>
      </div>

      <form className="open-run-form" onSubmit={handleOpen}>
        <input
          value={openId}
          onChange={(event) => setOpenId(event.target.value)}
          placeholder="粘贴任务 ID 或 ?run=… 链接"
          aria-label="按任务 ID 接回"
          autoComplete="off"
        />
        <button type="submit" className="ghost compact" disabled={!openId.trim()}>
          接回
        </button>
      </form>

      {loading && runs.length === 0 ? (
        <p className="muted">正在加载任务…</p>
      ) : runs.length === 0 ? (
        <p className="muted empty-runs">
          还没有任务。点击上方「新建任务」，在运行控制中登记一条。
        </p>
      ) : (
        <ul className="run-list" aria-label="任务列表">
          {runs.map((run) => (
            <li key={run.id}>
              <button
                type="button"
                className={`run-item${run.id === selectedId ? " active" : ""}`}
                aria-current={run.id === selectedId ? "true" : undefined}
                onClick={() => onSelect(run.id)}
              >
                <span className="run-title">{run.title}</span>
                <span className="run-sub">
                  <span className="run-project">{projectLabel(run.project)}</span>
                  <StatusBadge status={run.status} />
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
