import { useState, type ReactNode } from "react";

interface Props {
  title: string;
  meta?: string;
  initialOpen?: boolean;
  children: ReactNode;
}

export function Disclosure({
  title,
  meta,
  initialOpen = true,
  children,
}: Props) {
  const [open, setOpen] = useState(initialOpen);

  return (
    <details
      className="disclosure"
      open={open}
      onToggle={(event) => setOpen(event.currentTarget.open)}
    >
      <summary>
        <span className="disclosure-title">{title}</span>
        {meta ? <span className="disclosure-meta">{meta}</span> : null}
        <span className="disclosure-caret" aria-hidden="true" />
      </summary>
      <div className="disclosure-body">{children}</div>
    </details>
  );
}
