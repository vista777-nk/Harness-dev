import { useEffect, useState, type FormEvent } from "react";

import {
  externalStateLabel,
  latestCheckpoint,
  verifiedExternalStates,
} from "../lib/checkpoints";
import { formatTime } from "../lib/format";
import type {
  Checkpoint,
  CheckpointCreateInput,
  ExternalState,
  ResumeInput,
  Run,
  VerifiedExternalState,
} from "../types";

interface Props {
  run: Run;
  checkpoints: Checkpoint[];
  invalidSeqs: number[];
  onCreate: (input: CheckpointCreateInput) => Promise<boolean>;
  onResume: (input: ResumeInput) => Promise<boolean>;
}

export function CheckpointPanel({
  run,
  checkpoints,
  invalidSeqs,
  onCreate,
  onResume,
}: Props) {
  const [label, setLabel] = useState("");
  const [note, setNote] = useState("");
  const [externalState, setExternalState] =
    useState<ExternalState>("unknown");
  const [resumeState, setResumeState] =
    useState<VerifiedExternalState>("not_running");
  const [resumeNote, setResumeNote] = useState("");
  const [verified, setVerified] = useState(false);
  const [busy, setBusy] = useState(false);
  const latest = latestCheckpoint(checkpoints);
  const recoverable = run.status === "interrupted" || run.status === "unknown";

  useEffect(() => {
    // A newly recorded checkpoint is always the only resume target. Clear a
    // stale confirmation so the user re-checks the external state.
    setVerified(false);
    setResumeNote("");
  }, [latest?.id]);

  async function handleCreate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmed = label.trim();
    if (!trimmed) return;
    setBusy(true);
    const ok = await onCreate({
      label: trimmed,
      note: note.trim(),
      external_state: externalState,
    });
    setBusy(false);
    if (ok) {
      setLabel("");
      setNote("");
      setExternalState("unknown");
    }
  }

  async function handleResume(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!latest || !verified || !resumeNote.trim()) return;
    setBusy(true);
    const ok = await onResume({
      checkpoint_id: latest.id,
      external_state: resumeState,
      note: resumeNote.trim(),
    });
    setBusy(false);
    if (ok) {
      setVerified(false);
      setResumeNote("");
    }
  }

  return (
    <section className="checkpoint-panel" aria-labelledby="checkpoints-heading">
      <div className="section-head">
        <h2 id="checkpoints-heading">检查点与接回</h2>
        <span className="mono checkpoint-run-id" title="任务 ID">
          {run.id}
        </span>
      </div>

      <p className="hint">
        检查点是记录在事件日志里的显式位置。关闭标签页不会停止后台；重新打开
        <span className="mono"> ?run={run.id} </span>
        或粘贴任务 ID 即可接回。后台重启后，原先“运行中”的任务会被标为
        “已中断”，恢复前必须核实外部进程与产物。
      </p>

      {run.status === "interrupted" ? (
        <p className="recovery-warning" role="status">
          后台重启检测到这条任务中断过。Harness 没有重放任何外部动作；请先核实
          外部进程是否仍在运行、产物是否已经写完，再决定是否恢复。
        </p>
      ) : null}

      {invalidSeqs.length ? (
        <p className="inline-error" role="alert">
          有 {invalidSeqs.length} 条检查点事件无法解析（#
          {invalidSeqs.join("、#")}）；原始事件仍保留在时间线中，未静默丢弃。
        </p>
      ) : null}

      <form className="stack checkpoint-form" onSubmit={handleCreate}>
        <div className="field-row">
          <label>
            检查点名称
            <input
              value={label}
              onChange={(event) => setLabel(event.target.value)}
              required
              maxLength={200}
              placeholder="例如：数据预处理完成"
            />
          </label>
          <label>
            记录时的外部状态
            <select
              value={externalState}
              onChange={(event) =>
                setExternalState(event.target.value as ExternalState)
              }
            >
              <option value="unknown">未核实</option>
              <option value="not_running">外部未运行</option>
              <option value="completed">外部已完成</option>
              <option value="running">外部仍在运行</option>
            </select>
          </label>
        </div>
        <label>
          备注（参数、产物路径或下一步）
          <textarea
            value={note}
            onChange={(event) => setNote(event.target.value)}
            maxLength={4000}
            rows={2}
            placeholder="记录可复现的信息；不要写入密钥"
          />
        </label>
        <button type="submit" className="ghost" disabled={busy || !label.trim()}>
          {busy ? "写入中…" : "记录检查点"}
        </button>
      </form>

      {checkpoints.length === 0 ? (
        <p className="muted checkpoint-empty">还没有检查点。</p>
      ) : (
        <ol className="checkpoint-list" aria-label="检查点列表">
          {checkpoints.map((checkpoint, index) => (
            <li className="checkpoint-item" key={checkpoint.id}>
              <div className="checkpoint-head">
                <span className="checkpoint-name">{checkpoint.label}</span>
                {index === checkpoints.length - 1 ? (
                  <span className="checkpoint-latest">最新</span>
                ) : null}
              </div>
              <div className="checkpoint-meta">
                #{checkpoint.seq} · {formatTime(checkpoint.created_at)} ·{" "}
                {externalStateLabel(checkpoint.external_state)}
              </div>
              {checkpoint.note ? (
                <p className="checkpoint-note">{checkpoint.note}</p>
              ) : null}
            </li>
          ))}
        </ol>
      )}

      {recoverable ? (
        <form className="stack resume-form" onSubmit={handleResume}>
          <h3>核实外部状态并恢复</h3>
          {latest ? (
            <p className="hint">
              将从最新检查点 #{latest.seq}「{latest.label}」恢复；不会自动执行
              命令、重试或重做外部工作。
            </p>
          ) : (
            <p className="hint">先记录一个检查点，才能恢复。</p>
          )}
          <label>
            我已核实外部状态
            <select
              value={resumeState}
              onChange={(event) =>
                setResumeState(
                  event.target.value as VerifiedExternalState,
                )
              }
              disabled={!latest}
            >
              {verifiedExternalStates().map((state) => (
                <option key={state} value={state}>
                  {externalStateLabel(state)}
                </option>
              ))}
            </select>
          </label>
          <label>
            核实依据（必填，写入事件日志）
            <textarea
              value={resumeNote}
              onChange={(event) => setResumeNote(event.target.value)}
              required
              maxLength={4000}
              rows={2}
              disabled={!latest}
              placeholder="例如：进程 1234 已退出；results/metrics.csv 已写完"
            />
          </label>
          <label className="checkpoint-confirm">
            <input
              type="checkbox"
              checked={verified}
              onChange={(event) => setVerified(event.target.checked)}
              disabled={!latest}
            />
            我确认已核实外部进程与产物；恢复只接回 Harness 记录，不重放外部动作
          </label>
          <button
            type="submit"
            className="primary"
            disabled={!latest || !verified || !resumeNote.trim() || busy}
          >
            {busy ? "恢复中…" : "确认核实并恢复"}
          </button>
        </form>
      ) : (
        <p className="hint">
          当前状态不是“已中断”或“状态不明”，不需要接回。运行中的任务可以直接
          关闭标签页，后台会保留事件；重新打开后从 URL 或任务 ID 接回。
        </p>
      )}
    </section>
  );
}
