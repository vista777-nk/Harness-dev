import { useCallback, useEffect, useState, type FormEvent } from "react";

import { api } from "../api";
import { formatTime } from "../lib/format";
import type {
  MemoryDocKind,
  MemorySearchResult,
  MemoryStatus,
  MemoryTimeline,
  ResumeSummary,
} from "../types";

interface Props {
  onOpenRun: (runId: string) => void;
}

const KIND_LABELS: Record<MemoryDocKind, string> = {
  run: "任务",
  event: "事件",
  artifact: "产物",
};

const MODEL_CALL_LABELS: Record<string, string> = {
  requested: "请求",
  responded: "回复",
  failed: "失败",
};

function messageOf(caught: unknown): string {
  return caught instanceof Error ? caught.message : String(caught);
}

export function MemoryPanel({ onOpenRun }: Props) {
  const [status, setStatus] = useState<MemoryStatus | null>(null);
  const [timeline, setTimeline] = useState<MemoryTimeline | null>(null);
  const [query, setQuery] = useState("");
  const [project, setProject] = useState("");
  const [results, setResults] = useState<MemorySearchResult | null>(null);
  const [summary, setSummary] = useState<ResumeSummary | null>(null);
  const [loading, setLoading] = useState(false);
  const [searching, setSearching] = useState(false);
  const [rebuilding, setRebuilding] = useState(false);
  const [summaryBusy, setSummaryBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadOverview = useCallback(async (projectFilter: string) => {
    setLoading(true);
    setError(null);
    try {
      // Timeline syncs the index server-side; read status afterwards so the
      // counts never lag one load behind.
      const nextTimeline = await api.memoryTimeline(
        projectFilter.trim() || undefined,
        30,
      );
      setTimeline(nextTimeline);
      setStatus(await api.memoryStatus());
    } catch (caught) {
      setError(messageOf(caught));
      try {
        setStatus(await api.memoryStatus());
      } catch {
        // Keep whatever status the panel already shows.
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadOverview("");
  }, [loadOverview]);

  async function handleSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmed = query.trim();
    if (!trimmed) return;
    setSearching(true);
    setError(null);
    try {
      setResults(
        await api.searchMemory({
          q: trimmed,
          project: project.trim() || undefined,
        }),
      );
    } catch (caught) {
      setError(messageOf(caught));
    } finally {
      setSearching(false);
    }
  }

  async function showSummary(runId: string) {
    setSummaryBusy(runId);
    setError(null);
    try {
      setSummary(await api.resumeSummary(runId));
    } catch (caught) {
      setError(messageOf(caught));
    } finally {
      setSummaryBusy(null);
    }
  }

  async function rebuild() {
    if (
      !window.confirm(
        "重建本地检索索引？索引是派生数据，只重建索引副本，不会删除任务、事件或产物。",
      )
    ) {
      return;
    }
    setRebuilding(true);
    setError(null);
    try {
      await api.rebuildMemory();
      setResults(null);
      await loadOverview(project);
    } catch (caught) {
      setError(messageOf(caught));
    } finally {
      setRebuilding(false);
    }
  }

  return (
    <section className="memory-section" aria-labelledby="memory-heading">
      <div className="section-head">
        <h2 id="memory-heading">工作记忆与检索</h2>
        <div className="memory-actions">
          <button
            type="button"
            className="ghost compact"
            onClick={() => void loadOverview(project)}
            disabled={loading}
          >
            {loading ? "读取中" : "刷新"}
          </button>
          <button
            type="button"
            className="ghost compact"
            onClick={() => void rebuild()}
            disabled={rebuilding || status?.available === false}
          >
            {rebuilding ? "重建中" : "重建索引"}
          </button>
        </div>
      </div>
      <p className="hint">
        只索引任务标题、事件摘要与产物名，不索引正文、提示词或输出；索引保存在本机
        SQLite FTS5，不调用模型，也不会出机。
      </p>

      {status ? (
        status.available ? (
          <p className="memory-status" role="status">
            已索引 {status.docs} 项（任务 {status.runs_indexed} · 事件{" "}
            {status.events_indexed} · 产物 {status.artifacts_indexed}）
            {status.last_sync_at
              ? ` · 最近同步 ${formatTime(status.last_sync_at)}`
              : ""}
            {status.runs_truncated ? " · 已截断到最近的同步上限" : ""}
          </p>
        ) : (
          <p className="inline-error" role="alert">
            检索不可用：{status.detail}
          </p>
        )
      ) : null}
      {status?.sync_error ? (
        <p className="inline-error" role="alert">
          索引同步失败：{status.sync_error}
        </p>
      ) : null}
      {error ? (
        <p className="inline-error" role="alert">
          {error}
        </p>
      ) : null}

      <form className="stack memory-search" onSubmit={handleSearch}>
        <label>
          关键词
          <input
            name="memoryQuery"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="例如：实验作业、verify、baseline"
            maxLength={200}
            disabled={searching}
            autoComplete="off"
            spellCheck={false}
          />
        </label>
        <label>
          项目（可选，精确匹配）
          <input
            name="memoryProject"
            value={project}
            onChange={(event) => setProject(event.target.value)}
            maxLength={500}
            disabled={searching}
            autoComplete="off"
            spellCheck={false}
          />
        </label>
        <button
          type="submit"
          className="primary"
          disabled={searching || !query.trim()}
        >
          {searching ? "检索中…" : "检索"}
        </button>
        <p className="hint">
          两字及以下按子串回退匹配；三字起使用 FTS5 trigram。结果不会自动读取产物内容。
        </p>
      </form>

      {results ? (
        <div className="memory-results" aria-label="检索结果">
          <h3>检索结果 · {results.total}</h3>
          {results.hits.length === 0 ? (
            <p className="muted">没有命中。</p>
          ) : (
            <ul className="memory-list">
              {results.hits.map((hit) => (
                <li key={hit.doc_id}>
                  <button
                    type="button"
                    className="memory-hit"
                    onClick={() => onOpenRun(hit.run_id)}
                  >
                    <span className={`memory-kind memory-kind-${hit.kind}`}>
                      {KIND_LABELS[hit.kind]}
                    </span>
                    <span className="memory-hit-title">{hit.title}</span>
                    <span className="memory-hit-meta">
                      {hit.project || "未登记项目"}
                      {hit.status ? ` · ${hit.status}` : ""}
                      {hit.model ? ` · ${hit.model}` : ""}
                      {" · "}
                      {formatTime(hit.updated_at)}
                    </span>
                    {hit.snippet ? (
                      <span className="memory-hit-snippet">{hit.snippet}</span>
                    ) : null}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      ) : null}

      <div className="memory-timeline">
        <div className="section-head">
          <h3>
            项目时间线
            {timeline?.project ? ` · ${timeline.project}` : ""}
          </h3>
        </div>
        {timeline && timeline.entries.length > 0 ? (
          <ul className="memory-list">
            {timeline.entries.map((entry) => (
              <li key={entry.run_id} className="memory-entry">
                <div className="memory-entry-head">
                  <span className="memory-hit-title">{entry.title}</span>
                  <span className={`badge ${entry.status}`}>{entry.status}</span>
                </div>
                <span className="memory-hit-meta">
                  {entry.project || "未登记项目"}
                  {entry.model ? ` · ${entry.model}` : ""}
                  {" · "}
                  {entry.event_count} 事件 · {formatTime(entry.updated_at)}
                </span>
                <div className="memory-entry-actions">
                  <button
                    type="button"
                    className="ghost compact"
                    onClick={() => onOpenRun(entry.run_id)}
                  >
                    打开
                  </button>
                  <button
                    type="button"
                    className="ghost compact"
                    onClick={() => void showSummary(entry.run_id)}
                    disabled={summaryBusy === entry.run_id}
                  >
                    {summaryBusy === entry.run_id ? "生成中…" : "续跑摘要"}
                  </button>
                </div>
              </li>
            ))}
          </ul>
        ) : (
          <p className="muted">
            {timeline ? "还没有可展示的任务。" : "正在读取时间线…"}
          </p>
        )}
      </div>

      {summary ? (
        <div className="memory-summary" aria-label="续跑摘要" role="status">
          <div className="section-head">
            <h3>{summary.title}</h3>
            <button
              type="button"
              className="ghost compact"
              onClick={() => setSummary(null)}
            >
              关闭
            </button>
          </div>
          <p className="memory-hit-meta">
            {summary.project || "未登记项目"}
            {summary.model ? ` · ${summary.model}` : ""}
            {" · "}
            {summary.status} · {summary.event_count} 事件 ·{" "}
            {formatTime(summary.generated_at)}
          </p>
          <ul className="memory-steps">
            {summary.next_steps.map((step) => (
              <li key={step}>{step}</li>
            ))}
          </ul>
          {summary.checkpoints.length > 0 ? (
            <div className="memory-summary-block">
              <h4>检查点</h4>
              <ul>
                {summary.checkpoints.map((checkpoint) => (
                  <li key={checkpoint.id}>
                    #{checkpoint.seq}「{checkpoint.label}」（
                    {checkpoint.external_state}）
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
          {summary.latest_events.length > 0 ? (
            <div className="memory-summary-block">
              <h4>最近事件</h4>
              <ul>
                {summary.latest_events.map((event) => (
                  <li key={event.seq}>
                    #{event.seq} {event.type} · {event.summary}
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
          {summary.artifacts.length > 0 ? (
            <div className="memory-summary-block">
              <h4>产物</h4>
              <ul>
                {summary.artifacts.map((artifact) => (
                  <li key={artifact.sha256}>
                    {artifact.name} · {artifact.media_type} · {artifact.size} 字节
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
          {summary.actions.length > 0 ? (
            <div className="memory-summary-block">
              <h4>最近动作</h4>
              <ul>
                {summary.actions.map((action) => (
                  <li key={action.action_id}>
                    {action.tool} · {action.status} · {action.purpose || "无说明"}
                    {action.exit_code === null ? "" : ` · exit ${action.exit_code}`}
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
          {summary.recent_model_calls.length > 0 ? (
            <div className="memory-summary-block">
              <h4>模型调用</h4>
              <ul>
                {summary.recent_model_calls.map((call, index) => (
                  <li key={`${call.ts}:${index}`}>
                    {call.provider || "未知提供方"} · {call.model} ·{" "}
                    {MODEL_CALL_LABELS[call.status] ?? call.status} ·{" "}
                    {formatTime(call.ts)}
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}
