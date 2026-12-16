import type { ReactNode } from "react";

/** Empty list: says why it is empty and what to do next, instead of a bare "nothing here". */
export function EmptyState({ title, body, action }: { title: string; body?: string; action?: ReactNode }) {
  return (
    <div className="empty" role="status">
      <svg className="empty__icon" viewBox="0 0 24 24" width="40" height="40" aria-hidden="true" focusable="false">
        <rect x="3" y="4" width="18" height="16" rx="3" fill="none" stroke="currentColor" strokeWidth="1.5" />
        <path d="M3 9h18M8 14h8" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
      </svg>
      <p className="empty__title">{title}</p>
      {body && <p className="empty__body">{body}</p>}
      {action && <div className="empty__action">{action}</div>}
    </div>
  );
}
