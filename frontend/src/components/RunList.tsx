import { projectLabel } from "../lib/format";
import type { Run } from "../types";
import { StatusBadge } from "./StatusBadge";

interface Props {
  runs: Run[];
  selectedId: string | null;
  loading: boolean;
  onSelect: (runId: string) => void;
  onRefresh: () => void;
}

export function RunList({
  runs,
  selectedId,
  loading,
  onSelect,
  onRefresh,
}: Props) {
  return (
    <section className="runs-section" aria-labelledby="runs-heading">
      <div className="section-head">
        <h2 id="runs-heading">任务</h2>
        <button
          type="button"
          className="ghost compact"
          onClick={onRefresh}
          disabled={loading}
        >
          {loading ? "刷新中" : "刷新"}
        </button>
      </div>

      {loading && runs.length === 0 ? (
        <p className="muted">正在加载任务…</p>
      ) : runs.length === 0 ? (
        <p className="muted">还没有任务。先在左侧登记一条。</p>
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
