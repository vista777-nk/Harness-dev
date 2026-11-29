import type {
  Checkpoint,
  Event,
  ExternalState,
  VerifiedExternalState,
} from "../types";

const EXTERNAL_STATES: ExternalState[] = [
  "not_running",
  "completed",
  "running",
  "unknown",
];

const EXTERNAL_STATE_LABELS: Record<ExternalState, string> = {
  not_running: "已核实：外部未运行",
  completed: "已核实：外部已完成",
  running: "已核实：外部仍在运行",
  unknown: "未核实",
};

export function isExternalState(value: unknown): value is ExternalState {
  return (
    typeof value === "string" &&
    (EXTERNAL_STATES as string[]).includes(value)
  );
}

export function externalStateLabel(state: ExternalState): string {
  return EXTERNAL_STATE_LABELS[state];
}

export function verifiedExternalStates(): VerifiedExternalState[] {
  return ["not_running", "completed", "running"];
}

export interface ParsedCheckpoints {
  checkpoints: Checkpoint[];
  invalidSeqs: number[];
}

export function parseCheckpoints(events: Event[]): ParsedCheckpoints {
  const checkpoints: Checkpoint[] = [];
  const invalidSeqs: number[] = [];

  for (const event of events) {
    if (event.type !== "run.checkpoint") continue;
    const payload = event.payload;
    if (
      typeof payload.checkpoint_id !== "string" ||
      typeof payload.label !== "string" ||
      typeof payload.note !== "string" ||
      !isExternalState(payload.external_state)
    ) {
      invalidSeqs.push(event.seq);
      continue;
    }
    checkpoints.push({
      id: payload.checkpoint_id,
      run_id: event.run_id,
      seq: event.seq,
      created_at: event.ts,
      label: payload.label,
      note: payload.note,
      external_state: payload.external_state,
    });
  }

  return { checkpoints, invalidSeqs };
}

export function latestCheckpoint(checkpoints: Checkpoint[]): Checkpoint | null {
  return checkpoints.length ? checkpoints[checkpoints.length - 1] : null;
}
