import { formatTime } from "../lib/format";
import type { UsageBucket, UsageLedger } from "../types";

interface Props {
  usage: UsageLedger | null;
  loading: boolean;
  error: string | null;
}

function tokenLabel(bucket: UsageBucket): string {
  if (bucket.known_usage_calls === 0) return "未知";
  return bucket.total_tokens.toLocaleString("zh-CN");
}

function BucketTable({
  title,
  buckets,
}: {
  title: string;
  buckets: UsageBucket[];
}) {
  if (buckets.length === 0) {
    return (
      <div className="usage-table">
        <h3>{title}</h3>
        <p className="muted">暂无调用。</p>
      </div>
    );
  }
  return (
    <div className="usage-table">
      <h3>{title}</h3>
      <table>
        <thead>
          <tr>
            <th>分类</th>
            <th>调用</th>
            <th>已知/未知</th>
            <th>token（已知）</th>
            <th>失败/未决</th>
          </tr>
        </thead>
        <tbody>
          {buckets.map((bucket) => (
            <tr key={bucket.key || "none"}>
              <td>{bucket.label}</td>
              <td>{bucket.calls}</td>
              <td>
                {bucket.known_usage_calls}/{bucket.unknown_usage_calls}
              </td>
              <td>{tokenLabel(bucket)}</td>
              <td>
                {bucket.failures}/{bucket.unresolved}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function UsagePanel({ usage, loading, error }: Props) {
  if (loading) return <p className="muted">正在汇总 token 台账…</p>;
  if (error) {
    return (
      <p className="inline-error" role="alert">
        {error}
      </p>
    );
  }
  if (!usage) {
    return <p className="muted">还没有台账：启动 Agent 循环后再查看。</p>;
  }
  return (
    <div className="usage-panel">
      <p className="hint">
        token 台账从事件日志派生，只统计供应商报告了用量的调用；缺失用量不估算，
        因此总量可能不完整。统计范围最近 {usage.scanned_runs} 个任务
        {usage.truncated ? `（已截断到 ${usage.run_limit} 个）` : ""}，
        生成于 {formatTime(usage.generated_at)}。
      </p>
      {usage.incomplete ? (
        <p className="inline-warning" role="status">
          台账不完整：未知用量 {usage.unknown_usage_calls} 次，未决{" "}
          {usage.unresolved} 次。这里不估算缺失 token。
        </p>
      ) : null}
      <div className="usage-summary">
        <span>调用 {usage.calls}</span>
        <span>已知 {usage.known_usage_calls}</span>
        <span>未知 {usage.unknown_usage_calls}</span>
        <span>失败 {usage.failures}</span>
        <span>未决 {usage.unresolved}</span>
        <span>token {usage.total_tokens.toLocaleString("zh-CN")}</span>
        <span>延迟 {usage.latency_ms} 毫秒</span>
      </div>
      {usage.issues.length > 0 ? (
        <ul className="usage-issues">
          {usage.issues.slice(0, 5).map((issue) => (
            <li key={issue}>{issue}</li>
          ))}
        </ul>
      ) : null}
      <div className="usage-grid">
        <BucketTable title="按项目" buckets={usage.by_project} />
        <BucketTable title="按模型" buckets={usage.by_model} />
        <BucketTable title="按工具" buckets={usage.by_tool} />
        <BucketTable title="按数据类别" buckets={usage.by_data_class} />
      </div>
    </div>
  );
}
