import { useState, type FormEvent } from "react";

import { DATA_CLASS_OPTIONS } from "../lib/dataClasses";
import type {
  Credential,
  DataClass,
  ModelChatInput,
  ModelChatResult,
  ModelProbeInput,
  ModelProbeResult,
  Run,
} from "../types";

const DEFAULT_PROMPT = "请用一句话确认你已收到 Harness 的本机测试消息。";

interface Props {
  run: Run | null;
  credentials: Credential[];
  onProbe: (input: ModelProbeInput) => Promise<ModelProbeResult>;
  onChat: (runId: string, input: ModelChatInput) => Promise<ModelChatResult>;
}

function errorText(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}

function parseOptionalNumber(value: string, label: string): number | null {
  const trimmed = value.trim();
  if (!trimmed) return null;
  const parsed = Number(trimmed);
  if (!Number.isFinite(parsed)) {
    throw new Error(`${label}必须是数字。`);
  }
  return parsed;
}

export function ModelPanel({ run, credentials, onProbe, onChat }: Props) {
  const [provider, setProvider] = useState("deepseek");
  const [profile, setProfile] = useState("default");
  const [model, setModel] = useState("deepseek-chat");
  const [prompt, setPrompt] = useState(DEFAULT_PROMPT);
  const [selected, setSelected] = useState<DataClass[]>(["prompt"]);
  const [temperature, setTemperature] = useState("0");
  const [maxTokens, setMaxTokens] = useState("64");
  const [probing, setProbing] = useState(false);
  const [calling, setCalling] = useState(false);
  const [probe, setProbe] = useState<ModelProbeResult | null>(null);
  const [probeError, setProbeError] = useState<string | null>(null);
  const [result, setResult] = useState<ModelChatResult | null>(null);
  const [callError, setCallError] = useState<string | null>(null);

  const project = run?.project?.trim() ?? "";
  const saved = credentials.find(
    (credential) =>
      credential.provider === provider && credential.profile === profile,
  );
  const busy = probing || calling;

  function toggleDataClass(value: DataClass, checked: boolean) {
    setSelected((current) =>
      checked
        ? current.includes(value)
          ? current
          : [...current, value]
        : current.filter((item) => item !== value),
    );
  }

  function changeProvider(value: string) {
    setProvider(value);
    setModel(value === "openai" ? "gpt-4o-mini" : "deepseek-chat");
    setProbe(null);
    setProbeError(null);
  }

  async function handleProbe() {
    const cleanProvider = provider.trim().toLowerCase();
    const cleanProfile = profile.trim().toLowerCase();
    if (!cleanProvider || !cleanProfile) {
      setProbeError("provider 与 profile 不能为空。");
      return;
    }
    setProbing(true);
    setProbeError(null);
    setProbe(null);
    try {
      setProbe(await onProbe({ provider: cleanProvider, profile: cleanProfile }));
    } catch (caught) {
      setProbeError(errorText(caught));
    } finally {
      setProbing(false);
    }
  }

  async function handleCall(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!run) {
      setCallError("请先在左侧选择一个任务。");
      return;
    }
    if (!project) {
      setCallError("任务未设置项目，无法执行数据出机检查。");
      return;
    }
    if (!prompt.trim() || selected.length === 0) {
      setCallError("提示词与至少一个数据类别都不能为空。");
      return;
    }

    setCalling(true);
    setCallError(null);
    setResult(null);
    try {
      const next = await onChat(run.id, {
        provider: provider.trim().toLowerCase(),
        profile: profile.trim().toLowerCase(),
        model: model.trim(),
        prompt,
        data_classes: selected,
        temperature: parseOptionalNumber(temperature, "temperature"),
        max_tokens: parseOptionalNumber(maxTokens, "max_tokens"),
      });
      setResult(next);
    } catch (caught) {
      setCallError(errorText(caught));
    } finally {
      setCalling(false);
    }
  }

  return (
    <section className="model-section" aria-labelledby="model-heading">
      <div className="section-head">
        <h2 id="model-heading">模型调用</h2>
        <span className="muted">DeepSeek / OpenAI 兼容</span>
      </div>
      <p className="hint">
        真实调用先经过数据出机策略；提示词始终按 prompt 类别检查。事件只记录模型、
        参数、用量与错误，不记录提示词或回复正文。
      </p>

      {run ? (
        <p className="model-run">
          <span>任务：{run.title}</span>
          <span className={project ? "mono" : "model-run-warn"}>
            项目：{project || "未设置，无法调用"}
          </span>
        </p>
      ) : (
        <p className="muted">先在左侧选择一个任务，才能发送真实调用。</p>
      )}

      <form className="stack model-form" onSubmit={handleCall}>
        <div className="field-row">
          <label>
            Provider
            <select
              value={provider}
              onChange={(event) => changeProvider(event.target.value)}
              disabled={busy}
            >
              <option value="deepseek">deepseek</option>
              <option value="openai">openai</option>
            </select>
          </label>
          <label>
            Profile
            <input
              value={profile}
              onChange={(event) => setProfile(event.target.value)}
              maxLength={64}
              disabled={busy}
              autoComplete="off"
              spellCheck={false}
            />
          </label>
        </div>
        <label>
          模型
          <input
            value={model}
            onChange={(event) => setModel(event.target.value)}
            maxLength={200}
            disabled={busy}
            autoComplete="off"
            spellCheck={false}
          />
        </label>
        <label>
          提示词
          <textarea
            value={prompt}
            onChange={(event) => setPrompt(event.target.value)}
            rows={3}
            maxLength={20_000}
            disabled={busy}
            spellCheck={false}
          />
        </label>
        <fieldset className="policy-classes">
          <legend>本次发送的数据类别</legend>
          <div className="policy-check-grid">
            {DATA_CLASS_OPTIONS.map((option) => (
              <label key={option.value} className="policy-check">
                <input
                  type="checkbox"
                  checked={selected.includes(option.value)}
                  onChange={(event) =>
                    toggleDataClass(option.value, event.target.checked)
                  }
                  disabled={busy}
                />
                <span>{option.label}</span>
              </label>
            ))}
          </div>
        </fieldset>
        <div className="field-row">
          <label>
            temperature
            <input
              type="number"
              value={temperature}
              onChange={(event) => setTemperature(event.target.value)}
              min={0}
              max={2}
              step={0.1}
              disabled={busy}
            />
          </label>
          <label>
            max_tokens
            <input
              type="number"
              value={maxTokens}
              onChange={(event) => setMaxTokens(event.target.value)}
              min={1}
              max={8192}
              step={1}
              disabled={busy}
            />
          </label>
        </div>
        <div className="model-actions">
          <button
            type="button"
            className="ghost"
            onClick={() => void handleProbe()}
            disabled={busy || !provider.trim() || !profile.trim()}
          >
            {probing ? "探测中…" : "探测模型"}
          </button>
          <button
            type="submit"
            className="primary"
            disabled={
              busy ||
              !run ||
              !project ||
              !prompt.trim() ||
              selected.length === 0 ||
              !model.trim()
            }
          >
            {calling ? "调用中…" : "发送调用"}
          </button>
        </div>
        <p className={saved ? "hint" : "policy-empty"}>
          {saved
            ? `已保存凭证：${saved.masked}（sha256:${saved.fingerprint}）`
            : "该 provider/profile 尚未保存凭证；请先在上方「模型凭证」面板录入。"}
        </p>
      </form>

      {probeError ? (
        <p className="inline-error" role="alert">
          {probeError}
        </p>
      ) : null}

      {probe ? (
        <div className="model-probe" role="status">
          <strong>可用模型（{probe.models.length}）</strong>
          <ul className="model-models">
            {probe.models.map((name) => (
              <li key={name} className="mono">
                {name}
              </li>
            ))}
          </ul>
          <p className="muted">
            {probe.base_url} · {probe.latency_ms} ms
          </p>
        </div>
      ) : null}

      {callError ? (
        <p className="inline-error" role="alert">
          {callError}
        </p>
      ) : null}

      {result ? (
        <div className="model-result" role="status">
          <div className="model-result-head">
            <strong>{result.response_model || result.model}</strong>
            <span>
              {result.usage.total_tokens ?? "?"} tokens · {result.latency_ms} ms
            </span>
          </div>
          <pre>{result.content}</pre>
          <p className="model-result-meta">
            request {result.request_id || "无"} · finish{" "}
            {result.finish_reason || "未知"} · 策略 sha256:
            {result.policy_fingerprint}
          </p>
        </div>
      ) : null}
    </section>
  );
}
