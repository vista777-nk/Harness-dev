import type { DataClass } from "../types";

export const DATA_CLASS_OPTIONS: ReadonlyArray<{ value: DataClass; label: string }> = [
  { value: "prompt", label: "指令/上下文" },
  { value: "metadata", label: "运行元数据" },
  { value: "code", label: "代码" },
  { value: "logs", label: "日志" },
  { value: "screenshots", label: "截图" },
  { value: "memory", label: "记忆检索" },
  { value: "metrics", label: "指标" },
  { value: "artifacts", label: "产物" },
];

export const DATA_CLASS_LABELS = new Map(
  DATA_CLASS_OPTIONS.map((option) => [option.value, option.label]),
);
