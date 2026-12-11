/** Small presentational pieces shared across pages. */

import type { ReactNode } from 'react';

export function Spinner({ label = 'Loading' }: { label?: string }) {
  return (
    <span className="inline-flex items-center gap-2 text-muted" role="status">
      <span
        aria-hidden
        className="h-4 w-4 animate-spin rounded-full border-2 border-hairline border-t-accent"
      />
      <span className="text-sm">{label}</span>
    </span>
  );
}

export function PageLoader({ label = 'Loading' }: { label?: string }) {
  return (
    <div className="flex min-h-[40vh] items-center justify-center">
      <Spinner label={label} />
    </div>
  );
}

export function Alert({
  tone = 'bad',
  children,
  onDismiss,
}: {
  tone?: 'bad' | 'good';
  children: ReactNode;
  onDismiss?: () => void;
}) {
  const palette =
    tone === 'good'
      ? 'border-good/35 bg-good-soft text-good'
      : 'border-bad/35 bg-bad-soft text-bad';

  return (
    <div
      role={tone === 'bad' ? 'alert' : 'status'}
      className={`flex items-start justify-between gap-3 rounded-xl border px-4 py-3 text-sm ${palette}`}
    >
      <div className="min-w-0">{children}</div>
      {onDismiss && (
        <button
          type="button"
          onClick={onDismiss}
          aria-label="Dismiss"
          className="shrink-0 text-lg leading-none opacity-70 hover:opacity-100"
        >
          &times;
        </button>
      )}
    </div>
  );
}

export function EmptyState({
  title,
  message,
  action,
}: {
  title: string;
  message: string;
  action?: ReactNode;
}) {
  return (
    <div className="card flex flex-col items-center gap-3 px-6 py-16 text-center">
      <div
        aria-hidden
        className="grid h-12 w-12 place-items-center rounded-full bg-raised text-2xl"
      >
        &#127915;
      </div>
      <h3 className="text-lg font-semibold text-ink">{title}</h3>
      <p className="max-w-sm text-sm text-muted">{message}</p>
      {action}
    </div>
  );
}

export function SkeletonCard() {
  return (
    <div className="card animate-pulse p-5">
      <div className="h-3 w-20 rounded bg-raised" />
      <div className="mt-4 h-5 w-3/4 rounded bg-raised" />
      <div className="mt-2 h-4 w-1/2 rounded bg-raised" />
      <div className="mt-6 h-9 w-full rounded-xl bg-raised" />
    </div>
  );
}
