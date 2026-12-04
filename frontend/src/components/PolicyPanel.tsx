import { useEffect, useState, type FormEvent } from "react";

import { DATA_CLASS_LABELS, DATA_CLASS_OPTIONS } from "../lib/dataClasses";
import type {
  DataClass,
  EgressCheckInput,
  EgressDecision,
  PolicyDraft,
  PolicyMode,
  PolicyPreviewResult,
  PolicySaveResult,
  PolicySummary,
  PolicyUpdateInput,
} from "../types";

interface Props {
  summary: PolicySummary | null;
  loading: boolean;
  error: string | null;
  onRefresh: () => void;
  onCheck: (input: EgressCheckInput) => Promise<EgressDecision>;
  onPreview: (draft: PolicyDraft) => Promise<PolicyPreviewResult>;
  onSave: (input: PolicyUpdateInput) => Promise<PolicySaveResult>;
  onSaved: (summary: PolicySummary) => void;
}

function todayIso(): string {
  return new Date().toISOString().slice(0, 10);
}

export function PolicyPanel({
  summary,
  loading,
  error,
  onRefresh,
  onCheck,
  onPreview,
  onSave,
  onSaved,
}: Props) {
  const [project, setProject] = useState("");
  const [model, setModel] = useState("deepseek-chat");
  const [selected, setSelected] = useState<DataClass[]>(["metadata"]);
  const [checking, setChecking] = useState(false);
  const [decision, setDecision] = useState<EgressDecision | null>(null);
  const [checkError, setCheckError] = useState<string | null>(null);
  const [selectedProject, setSelectedProject] = useState("");
  const [editProject, setEditProject] = useState("");
  const [editMode, setEditMode] = useState<PolicyMode>("local_only");
  const [editModels, setEditModels] = useState("");
  const [editData, setEditData] = useState<DataClass[]>(["metadata"]);
  const [editAuthorizedBy, setEditAuthorizedBy] = useState("");
  const [editAuthorizedAt, setEditAuthorizedAt] = useState(todayIso);
  const [editNotes, setEditNotes] = useState("");
  const [preview, setPreview] = useState<PolicyPreviewResult | null>(null);
  const [previewing, setPreviewing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [editorError, setEditorError] = useState<string | null>(null);
  const [savedMessage, setSavedMessage] = useState<string | null>(null);

  useEffect(() => {
    setPreview(null);
  }, [
    editProject,
    editMode,
    editModels,
    editData,
    editAuthorizedBy,
    editAuthorizedAt,
    editNotes,
  ]);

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

  function buildDraft(): PolicyDraft {
    const models = editModels
      .split(/[,，\n]/)
      .map((item) => item.trim())
      .filter((item) => item.length > 0);
    return {
      project: editProject.trim(),
      mode: editMode,
      allowed_models: editMode === "cloud_allowed" ? models : [],
      allowed_data: editMode === "cloud_allowed" ? editData : [],
      authorized_by: editMode === "cloud_allowed" ? editAuthorizedBy.trim() : "",
      authorized_at: editMode === "cloud_allowed" ? editAuthorizedAt : "",
      notes: editNotes.trim(),
    };
  }

  function handleSelectProject(name: string) {
    setSelectedProject(name);
    setPreview(null);
    setEditorError(null);
    setSavedMessage(null);
    const policy = summary?.projects.find((item) => item.project === name);
    if (!policy) {
      setEditProject("");
      setEditMode("local_only");
      setEditModels("");
      setEditData(["metadata"]);
      setEditAuthorizedBy("");
      setEditAuthorizedAt(todayIso());
      setEditNotes("");
      return;
    }
    setEditProject(policy.project);
    setEditMode(policy.mode);
    setEditModels(policy.allowed_models.join(", "));
    setEditData(policy.allowed_data.length > 0 ? policy.allowed_data : ["metadata"]);
    setEditAuthorizedBy(policy.authorized_by);
    setEditAuthorizedAt(policy.authorized_at || todayIso());
    setEditNotes(policy.notes);
  }

  function toggleEditDataClass(value: DataClass, checked: boolean) {
    setEditData((current) =>
      checked
        ? current.includes(value)
          ? current
          : [...current, value]
        : current.filter((item) => item !== value),
    );
  }

  async function handlePreview() {
    setPreviewing(true);
    setEditorError(null);
    setSavedMessage(null);
    setPreview(null);
    try {
      const result = await onPreview(buildDraft());
      setPreview(result);
    } catch (caught) {
      setEditorError(caught instanceof Error ? caught.message : String(caught));
    } finally {
      setPreviewing(false);
    }
  }

  async function handleSave(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!preview || !preview.valid) {
      setEditorError("请先预览差异，确认后再保存。");
      return;
    }
    setSaving(true);
    setEditorError(null);
    setSavedMessage(null);
    try {
      const draft = buildDraft();
      const result = await onSave({
        ...draft,
        expected_fingerprint: summary?.fingerprint ?? "",
      });
      onSaved(result.summary);
      setSelectedProject(draft.project);
      setPreview(null);
      setSavedMessage(
        result.backup
          ? `已保存；旧文件已备份为 ${result.backup}`
          : "已保存（首次创建策略文件）",
      );
    } catch (caught) {
      setEditorError(caught instanceof Error ? caught.message : String(caught));
    } finally {
      setSaving(false);
    }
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
        策略文件可手工编辑，也可在下方可视化编辑；保存前必须预览差异。Harness
        不会自动保存，也不会把仅本地自动放宽为允许云模型。未配置项目默认拒绝
        云模型出机。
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

          <details className="policy-editor">
            <summary>可视化编辑策略</summary>
            <form className="stack policy-check-form" onSubmit={handleSave}>
              <label>
                编辑已有项目
                <select
                  value={selectedProject}
                  onChange={(event) => handleSelectProject(event.target.value)}
                  disabled={previewing || saving}
                >
                  <option value="">新建项目…</option>
                  {summary.projects.map((policy) => (
                    <option key={policy.project} value={policy.project}>
                      {policy.project}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                项目名
                <input
                  value={editProject}
                  onChange={(event) => setEditProject(event.target.value)}
                  maxLength={500}
                  placeholder="例如：University studies/实验作业2"
                  disabled={previewing || saving}
                  autoComplete="off"
                  spellCheck={false}
                />
              </label>
              <label>
                模式
                <select
                  value={editMode}
                  onChange={(event) =>
                    setEditMode(event.target.value as PolicyMode)
                  }
                  disabled={previewing || saving}
                >
                  <option value="local_only">仅本地（拒绝云模型）</option>
                  <option value="cloud_allowed">允许云模型（需白名单）</option>
                </select>
              </label>
              {editMode === "cloud_allowed" ? (
                <>
                  <label>
                    允许模型（逗号分隔）
                    <input
                      value={editModels}
                      onChange={(event) => setEditModels(event.target.value)}
                      maxLength={2000}
                      placeholder="deepseek-chat"
                      disabled={previewing || saving}
                      autoComplete="off"
                      spellCheck={false}
                    />
                  </label>
                  <fieldset className="policy-classes">
                    <legend>允许发送的数据类别</legend>
                    <div className="policy-check-grid">
                      {DATA_CLASS_OPTIONS.map((option) => (
                        <label key={option.value} className="policy-check">
                          <input
                            type="checkbox"
                            checked={editData.includes(option.value)}
                            onChange={(event) =>
                              toggleEditDataClass(
                                option.value,
                                event.target.checked,
                              )
                            }
                            disabled={previewing || saving}
                          />
                          <span>{option.label}</span>
                        </label>
                      ))}
                    </div>
                  </fieldset>
                  <label>
                    授权人
                    <input
                      value={editAuthorizedBy}
                      onChange={(event) =>
                        setEditAuthorizedBy(event.target.value)
                      }
                      maxLength={100}
                      disabled={previewing || saving}
                      autoComplete="off"
                    />
                  </label>
                  <label>
                    授权日期
                    <input
                      type="date"
                      value={editAuthorizedAt}
                      onChange={(event) =>
                        setEditAuthorizedAt(event.target.value)
                      }
                      disabled={previewing || saving}
                    />
                  </label>
                </>
              ) : null}
              <label>
                备注（可选）
                <textarea
                  value={editNotes}
                  onChange={(event) => setEditNotes(event.target.value)}
                  maxLength={500}
                  rows={2}
                  disabled={previewing || saving}
                />
              </label>
              <div className="policy-editor-actions">
                <button
                  type="button"
                  className="ghost"
                  onClick={() => void handlePreview()}
                  disabled={previewing || saving || !editProject.trim()}
                >
                  {previewing ? "预览中…" : "预览差异"}
                </button>
                <button
                  type="submit"
                  className="primary"
                  disabled={
                    previewing || saving || !preview || !preview.valid
                  }
                >
                  {saving ? "保存中…" : "确认保存"}
                </button>
              </div>
              <p className="hint">
                保存前必须预览差异；Harness 不自动保存、不自动放宽
                <code> local_only </code>。手工编辑文件仍然是合法路径。
              </p>
            </form>

            {editorError ? (
              <p className="inline-error" role="alert">
                {editorError}
              </p>
            ) : null}
            {savedMessage ? (
              <p className="policy-saved" role="status">
                {savedMessage}
              </p>
            ) : null}
            {preview ? (
              <div className="policy-preview">
                {preview.valid ? (
                  <>
                    <p className="hint">
                      确认差异后点击“确认保存”；保存后 `CloudEgressGate`
                      会立即读取新文件。
                    </p>
                    <pre className="policy-diff" aria-label="策略差异">
                      {preview.diff || "与当前文件无差异。"}
                    </pre>
                    <details>
                      <summary>查看完整 TOML</summary>
                      <pre className="policy-diff" aria-label="完整 TOML">
                        {preview.toml}
                      </pre>
                    </details>
                  </>
                ) : (
                  <div className="inline-error" role="alert">
                    <strong>策略表单未通过校验：</strong>
                    <ul className="policy-issues">
                      {preview.issues.map((issue, index) => (
                        <li key={index}>{issue}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            ) : null}
          </details>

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
