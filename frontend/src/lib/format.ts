import type { ActionStatus, RunStatus, StreamState } from "../types";

const STATUS_LABELS: Record<RunStatus, string> = {
  created: "已登记",
  running: "运行中",
  interrupted: "已中断",
  succeeded: "成功",
  failed: "失败",
  cancelled: "已取消",
  unknown: "状态不明",
};

const STREAM_LABELS: Record<StreamState, string> = {
  idle: "未连接",
  connecting: "连接中",
  live: "实时连接",
  reconnecting: "重连中",
  closed: "连接已断开",
};

const ACTION_STATUS_LABELS: Record<ActionStatus, string> = {
  pending_approval: "待批准",
  approved: "已批准",
  running: "运行中",
  succeeded: "成功",
  failed: "失败",
  timed_out: "超时",
  cancelled: "已取消",
  rejected: "已拒绝",
  interrupted: "已中断",
};

export function statusLabel(status: RunStatus): string {
  return STATUS_LABELS[status];
}

export function actionStatusLabel(status: ActionStatus): string {
  return ACTION_STATUS_LABELS[status];
}

export function streamLabel(state: StreamState): string {
  return STREAM_LABELS[state];
}

export function formatTime(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString("zh-CN");
}

export function projectLabel(project: string | null): string {
  return project?.trim() || "未指定项目";
}

export function modelLabel(model: string | null): string {
  return model?.trim() || "未指定模型";
}

export function formatPayload(payload: Record<string, unknown>): string {
  try {
    return JSON.stringify(payload, null, 2);
  } catch {
    return String(payload);
  }
}
