/**
 * In-app dialogs, replacing `window.confirm` and `window.prompt`.
 *
 * The native ones cannot be styled, look like a browser warning rather than
 * part of the product, and on a destructive action give no room to explain
 * what is about to happen. These say what will change before asking.
 */

import { useEffect, useRef, useState, type ReactNode } from 'react';

function Shell({
  labelledBy,
  onClose,
  children,
}: {
  labelledBy: string;
  onClose: () => void;
  children: ReactNode;
}) {
  const panel = useRef<HTMLDivElement>(null);

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === 'Escape') onClose();
    }
    document.addEventListener('keydown', onKeyDown);
    panel.current?.focus();
    return () => document.removeEventListener('keydown', onKeyDown);
  }, [onClose]);

  return (
    <div
      className="fixed inset-0 z-50 flex items-end justify-center bg-canvas/80 p-4 backdrop-blur-sm sm:items-center"
      onClick={onClose}
    >
      <div
        ref={panel}
        role="dialog"
        aria-modal="true"
        aria-labelledby={labelledBy}
        tabIndex={-1}
        onClick={(event) => event.stopPropagation()}
        className="card w-full max-w-md p-6 shadow-2xl"
      >
        {children}
      </div>
    </div>
  );
}

export function ConfirmDialog({
  title,
  body,
  confirmLabel,
  busyLabel,
  tone = 'danger',
  busy = false,
  onConfirm,
  onClose,
}: {
  title: string;
  body: ReactNode;
  confirmLabel: string;
  busyLabel: string;
  tone?: 'danger' | 'primary';
  busy?: boolean;
  onConfirm: () => void;
  onClose: () => void;
}) {
  return (
    <Shell labelledBy="confirm-title" onClose={busy ? () => {} : onClose}>
      <h2 id="confirm-title" className="text-xl font-bold">
        {title}
      </h2>
      <div className="mt-3 space-y-2 text-sm text-muted">{body}</div>

      <div className="mt-6 flex gap-3">
        <button type="button" onClick={onClose} disabled={busy} className="btn-ghost flex-1">
          Keep it
        </button>
        <button
          type="button"
          onClick={onConfirm}
          disabled={busy}
          className={tone === 'danger' ? 'btn-danger flex-1' : 'btn-primary flex-1'}
        >
          {busy ? busyLabel : confirmLabel}
        </button>
      </div>
    </Shell>
  );
}

export function NumberPromptDialog({
  title,
  body,
  label,
  initial = 50,
  min = 1,
  max = 100_000,
  confirmLabel,
  busyLabel,
  busy = false,
  onConfirm,
  onClose,
}: {
  title: string;
  body?: ReactNode;
  label: string;
  initial?: number;
  min?: number;
  max?: number;
  confirmLabel: string;
  busyLabel: string;
  busy?: boolean;
  onConfirm: (value: number) => void;
  onClose: () => void;
}) {
  const [raw, setRaw] = useState(String(initial));

  const parsed = Number.parseInt(raw, 10);
  const problem =
    raw.trim() === ''
      ? 'Enter a number.'
      : !Number.isInteger(parsed)
        ? 'Enter a whole number.'
        : parsed < min
          ? `Enter at least ${min}.`
          : parsed > max
            ? `Enter at most ${max.toLocaleString('en-IN')}.`
            : null;

  return (
    <Shell labelledBy="prompt-title" onClose={busy ? () => {} : onClose}>
      <h2 id="prompt-title" className="text-xl font-bold">
        {title}
      </h2>
      {body && <div className="mt-2 text-sm text-muted">{body}</div>}

      <div className="mt-5">
        <label className="label" htmlFor="prompt-number">
          {label}
        </label>
        <input
          id="prompt-number"
          type="number"
          inputMode="numeric"
          min={min}
          max={max}
          value={raw}
          disabled={busy}
          autoFocus
          onChange={(event) => setRaw(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === 'Enter' && !problem && !busy) onConfirm(parsed);
          }}
          className="field text-lg font-semibold"
        />
        {problem && <p className="mt-1 text-xs text-bad">{problem}</p>}
      </div>

      <div className="mt-6 flex gap-3">
        <button type="button" onClick={onClose} disabled={busy} className="btn-ghost flex-1">
          Cancel
        </button>
        <button
          type="button"
          onClick={() => onConfirm(parsed)}
          disabled={busy || problem !== null}
          className="btn-primary flex-1"
        >
          {busy ? busyLabel : confirmLabel}
        </button>
      </div>
    </Shell>
  );
}
