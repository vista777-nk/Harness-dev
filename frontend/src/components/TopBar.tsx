import type { Health } from "../types";

interface Props {
  health: Health | null;
  unreachable: boolean;
  onShutdown: () => void;
  shuttingDown: boolean;
  theme: "light" | "dark";
  onToggleTheme: () => void;
  inspectorOpen: boolean;
  onToggleInspector: () => void;
  showInspector?: boolean;
}

function SunIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
      <circle cx="12" cy="12" r="4" />
      <path d="M12 2v2M12 20v2M4.93 4.93l1.42 1.42M17.66 17.66l1.41 1.41M2 12h2M20 12h2M4.93 19.07l1.42-1.42M17.66 6.34l1.41-1.41" />
    </svg>
  );
}

function MoonIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
      <path d="M20.5 14.2A8.5 8.5 0 0 1 9.8 3.5 8.5 8.5 0 1 0 20.5 14.2Z" />
    </svg>
  );
}

function PanelIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
      <rect x="3" y="4" width="18" height="16" rx="2" />
      <path d="M15 4v16" />
    </svg>
  );
}

export function TopBar({
  health,
  unreachable,
  onShutdown,
  shuttingDown,
  theme,
  onToggleTheme,
  inspectorOpen,
  onToggleInspector,
  showInspector = true,
}: Props) {
  const state = unreachable ? "bad" : health ? "ok" : "wait";
  const text = unreachable
    ? "后台不可达"
    : health
      ? `v${health.version} · ${health.port} · pid ${health.pid}`
      : "连接中";

  return (
    <header className="topbar">
      <div className="brand">
        <span className="brand-mark" aria-hidden="true">
          H
        </span>
        <div className="brand-copy">
          <h1>Harness</h1>
          <p>本地研究控制台</p>
        </div>
      </div>

      <div className="topbar-actions">
        <div
          className={`health health-${state}`}
          role="status"
          aria-live="polite"
        >
          <span className={`dot dot-${state}`} />
          <span>{text}</span>
        </div>
        <button
          type="button"
          className="icon-button"
          onClick={onToggleTheme}
          aria-label={theme === "dark" ? "切换到浅色主题" : "切换到深色主题"}
          title={theme === "dark" ? "切换到浅色主题" : "切换到深色主题"}
        >
          {theme === "dark" ? <SunIcon /> : <MoonIcon />}
        </button>
        {showInspector ? (
          <button
            type="button"
            className="ghost compact control-toggle"
            onClick={onToggleInspector}
            aria-expanded={inspectorOpen}
            aria-controls="run-controls"
          >
            <PanelIcon />
            {inspectorOpen ? "隐藏控制" : "运行控制"}
          </button>
        ) : null}
        <button
          type="button"
          className="ghost compact stop-button"
          onClick={onShutdown}
          disabled={!health || shuttingDown}
        >
          {shuttingDown ? "正在停止…" : "停止后台"}
        </button>
      </div>
    </header>
  );
}
