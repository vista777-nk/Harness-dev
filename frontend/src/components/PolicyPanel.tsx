import { useEffect, useState, type FormEvent } from "react";

import type {
  DataClass,
  EgressCheckInput,
  EgressDecision,
  PolicySummary,
} from "../types";

interface Props {
  summary: PolicySummary | null;
  loading: boolean;
  error: string | null;
  onRefresh: () => void;
  onCheck: (input: EgressCheckInput) => Promise<EgressDecision>;
}

const DATA_CLASS_OPTIONS: ReadonlyArray<{ value: DataClass; label: string }> = [
  { value: "prompt", label: "指令/上下文" },
  { value: "metadata", label: "运行元数据" },
  { value: "code", label: "代码" },
  { value: "logs", label: "日志" },
  { value: "screenshots", label: "截图" },
  { value: "memory", label: "记忆检索" },
  { value: "metrics", label: "指标" },
  { value: "artifacts", label: "产物" },
];

const DATA_CLASS_LABELS = new Map(
  DATA_CLASS_OPTIONS.map((option) => [option.value, option.label]),
);

export function PolicyPanel({
  summary,
  loading,
  error,
  onRefresh,
  onCheck,
}: Props) {
  const [project, setProject] = useState("");
  const [model, setModel] = useState("deepseek-chat");
  const [selected, setSelected] = useState<DataClass[]>(["metadata"]);
  const [checking, setChecking] = useState(false);
  const [decision, setDecision] = useState<EgressDecision | null>(null);
  const [checkError, setCheckError] = useState<string | null>(null);

  useEffect(() => {
    if (!summary || summary.projects.length === 0) return;
    setProject((current) => current || summary.projects[0].project);
  }, [summary]);

  function toggleDataClass(value: DataClass, checked: boolean) {
    setSelected((current) =>
      checked
        ? current.includes(value)
          ? current
          : [...current, value]
        : current.filter((item) => item !== value),
    );
  }

  async function handleCheck(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!project.trim() || !model.trim() || selected.length === 0) {
      setCheckError("项目、模型与至少一个数据类别都不能为空。");
      return;
    }
    setChecking(true);
    setCheckError(null);
    setDecision(null);
    try {
      const result = await onCheck({
        project: project.trim(),
        model: model.trim(),
        data_classes: selected,
      });
      setDecision(result);
    } catch (caught) {
      setCheckError(caught instanceof Error ? caught.message : String(caught));
    } finally {
      setChecking(false);
    }
  }

  return (
    <section className="policy-section" aria-labelledby="policies-heading">
      <div className="section-head">
        <h2 id="policies-heading">数据出机策略</h2>
        <button
          type="button"
          className="ghost compact"
          onClick={onRefresh}
          disabled={loading}
        >
          {loading ? "读取中" : "刷新"}
        </button>
      </div>
      <p className="hint">
        策略文件由你手工维护，Harness 只读展示与检查，不代改。未配置项目默认拒绝
        云模型出机；仅本地项目不会回退到云模型。
      </p>

      {error ? (
        <p className="inline-error" role="alert">
          {error}
        </p>
      ) : null}

      {loading && !summary ? (
        <p className="muted">正在读取策略…</p>
      ) : summary ? (
        <>
          <p className="policy-path mono" title={summary.path}>
            {summary.path}
          </p>
          {!summary.exists ? (
            <p className="policy-empty">
              尚未创建策略文件。当前所有云模型出机都会被拒绝。
            </p>
          ) : null}

          {summary.issues.length > 0 ? (
            <div className="inline-error" role="alert">
              <strong>策略文件有错误，相关项目按拒绝处理：</strong>
              <ul className="policy-issues">
                {summary.issues.map((issue, index) => (
                  <li key={`${issue.project}:${index}`}>
                    {issue.project ? `${issue.project}：` : "文件："}
                    {issue.message}
                  </li>
                ))}
              </ul>
            </div>
          ) : null}

          {summary.projects.length === 0 ? (
            <p className="muted">尚未配置任何项目。</p>
          ) : (
            <ul className="policy-list" aria-label="项目策略">
              {summary.projects.map((policy) => (
                <li key={policy.project} className="policy-item">
                  <div className="policy-item-head">
                    <span className="policy-project">{policy.project}</span>
                    <span
                      className={`badge ${
                        policy.mode === "local_only" ? "failed" : "succeeded"
                      }`}
                    >
                      {policy.mode === "local_only" ? "仅本地" : "允许云"}
                    </span>
                  </div>
                  {policy.mode === "local_only" ? (
                    <p className="policy-detail">云模型出机始终拒绝。</p>
                  ) : (
                    <>
                      <p className="policy-detail">
                        模型：{policy.allowed_models.join("、")}
                      </p>
                      <p className="policy-detail">
                        数据：
                        {policy.allowed_data
                          .map((item) => DATA_CLASS_LABELS.get(item) ?? item)
                          .join("、")}
                      </p>
                      <p className="policy-detail">
                        授权：{policy.authorized_by} · {policy.authorized_at}
                      </p>
                    </>
                  )}
                  {policy.notes ? (
                    <p className="policy-note">{policy.notes}</p>
                  ) : null}
                </li>
              ))}
            </ul>
          )}

          <form className="stack policy-check-form" onSubmit={handleCheck}>
            <label>
              项目
              <input
                name="policyProject"
                value={project}
                onChange={(event) => setProject(event.target.value)}
                list="policy-project-options"
                maxLength={500}
                disabled={checking}
                autoComplete="off"
                spellCheck={false}
              />
            </label>
            <datalist id="policy-project-options">
              {summary.projects.map((policy) => (
                <option key={policy.project} value={policy.project} />
              ))}
            </datalist>
            <label>
              模型
              <input
                name="policyModel"
                value={model}
                onChange={(event) => setModel(event.target.value)}
                maxLength={200}
                disabled={checking}
                autoComplete="off"
                spellCheck={false}
              />
            </label>
            <fieldset className="policy-classes">
              <legend>准备发送的数据类别</legend>
              <div className="policy-check-grid">
                {DATA_CLASS_OPTIONS.map((option) => (
                  <label key={option.value} className="policy-check">
                    <input
                      type="checkbox"
                      checked={selected.includes(option.value)}
                      onChange={(event) =>
                        toggleDataClass(option.value, event.target.checked)
                      }
                      disabled={checking}
                    />
                    <span>{option.label}</span>
                  </label>
                ))}
              </div>
            </fieldset>
            <button
              type="submit"
              className="primary"
              disabled={
                checking ||
                !project.trim() ||
                !model.trim() ||
                selected.length === 0
              }
            >
              {checking ? "检查中…" : "检查出机"}
            </button>
            <p className="hint">
              这里只做发送前检查，不会发送任何内容；真实请求必须经过同一检查。
            </p>
          </form>

          {checkError ? (
            <p className="inline-error" role="alert">
              {checkError}
            </p>
          ) : null}

          {decision ? (
            <div
              className={`policy-result ${
                decision.allowed ? "allowed" : "blocked"
              }`}
              role={decision.allowed ? "status" : "alert"}
            >
              <strong>{decision.allowed ? "允许出机" : "拒绝出机"}</strong>
              {decision.allowed ? (
                <p className="policy-detail">
                  策略指纹 sha256:{decision.policy_fingerprint}
                </p>
              ) : (
                <>
                  <p className="policy-detail">
                    原因：{decision.reasons.join("、") || "未知"}
                  </p>
                  <p className="policy-detail">{decision.detail}</p>
                </>
              )}
            </div>
          ) : null}
        </>
      ) : null}
    </section>
  );
}
