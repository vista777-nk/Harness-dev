import { statusLabel } from "../lib/format";
import type { RunStatus } from "../types";

interface Props {
  status: RunStatus;
}

export function StatusBadge({ status }: Props) {
  return <span className={`badge ${status}`}>{statusLabel(status)}</span>;
}
