import type { Health } from "../types";

interface Props {
  health: Health | null;
  unreachable: boolean;
}

export function TopBar({ health, unreachable }: Props) {
  const state = unreachable ? "bad" : health ? "ok" : "wait";
  const text = unreachable
    ? "后台不可达"
    : health
      ? `v${health.version} · ${health.port} · pid ${health.pid}`
      : "连接中";

  return (
    <header className="topbar">
      <div className="brand">
        <span className="brand-mark">H</span>
        <div className="brand-copy">
          <h1>Harness</h1>
          <p>本地研究工作台 · M0.2</p>
        </div>
      </div>
      <div className="health" role="status" aria-live="polite">
        <span className={`dot dot-${state}`} />
        <span>{text}</span>
      </div>
    </header>
  );
}
