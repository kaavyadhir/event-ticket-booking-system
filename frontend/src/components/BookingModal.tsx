import { useEffect, useRef, useState } from 'react';

import { formatDateTime, formatMoney, formatPrice } from '../lib/format';
import type { EventSummary } from '../types';
import { Alert } from './ui';

interface Props {
  event: EventSummary;
  busy: boolean;
  error: string | null;
  onConfirm: (tickets: number) => void;
  onClose: () => void;
}

export default function BookingModal({ event, busy, error, onConfirm, onClose }: Props) {
  const [tickets, setTickets] = useState(1);
  // Explains the clamp when someone types a number we cannot honour;
  // silently changing their input under them is worse than saying why.
  const [note, setNote] = useState<string | null>(null);
  const dialogRef = useRef<HTMLDivElement>(null);

  const maximum = Math.max(1, event.seats_available);
  const total = event.ticket_price * tickets;

  useEffect(() => {
    function onKeyDown(keyEvent: KeyboardEvent) {
      if (keyEvent.key === 'Escape') onClose();
    }
    document.addEventListener('keydown', onKeyDown);
    dialogRef.current?.focus();
    return () => document.removeEventListener('keydown', onKeyDown);
  }, [onClose]);

  function change(delta: number) {
    setNote(null);
    setTickets((current) => Math.min(maximum, Math.max(1, current + delta)));
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-end justify-center bg-canvas/80 p-4 backdrop-blur-sm sm:items-center"
      onClick={onClose}
    >
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby="booking-title"
        tabIndex={-1}
        onClick={(clickEvent) => clickEvent.stopPropagation()}
        className="card w-full max-w-md p-6 shadow-2xl"
      >
        <h2 id="booking-title" className="text-xl font-bold">
          {event.name}
        </h2>
        <p className="mt-1 text-sm text-muted">
          {event.venue} &middot; {formatDateTime(event.starts_at)}
        </p>

        {error && (
          <div className="mt-4">
            <Alert>{error}</Alert>
          </div>
        )}

        <div className="mt-6">
          <label className="label" htmlFor="tickets">
            How many tickets?
          </label>

          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => change(-1)}
              disabled={tickets <= 1 || busy}
              aria-label="One fewer ticket"
              className="btn-ghost h-11 w-11 text-lg"
            >
              &minus;
            </button>

            <input
              id="tickets"
              type="number"
              inputMode="numeric"
              min={1}
              max={maximum}
              value={tickets}
              disabled={busy}
              onChange={(changeEvent) => {
                const next = Number.parseInt(changeEvent.target.value, 10);
                if (Number.isNaN(next)) {
                  setNote('Enter a whole number of tickets.');
                  return;
                }
                if (next > maximum) {
                  setNote(
                    `Only ${maximum} seat${maximum === 1 ? '' : 's'} left, so ${maximum} is the most you can book.`,
                  );
                } else if (next < 1) {
                  setNote('You need at least one ticket.');
                } else {
                  setNote(null);
                }
                setTickets(Math.min(maximum, Math.max(1, next)));
              }}
              className="field h-11 text-center text-lg font-semibold"
            />

            <button
              type="button"
              onClick={() => change(1)}
              disabled={tickets >= maximum || busy}
              aria-label="One more ticket"
              className="btn-ghost h-11 w-11 text-lg"
            >
              +
            </button>
          </div>

          <p className={`mt-2 text-xs ${note ? 'text-accent' : 'text-faint'}`} aria-live="polite">
            {note ??
              `${event.seats_available} seat${event.seats_available === 1 ? '' : 's'} available`}
          </p>
        </div>

        <dl className="mt-6 space-y-2 border-t border-hairline pt-4 text-sm">
          <div className="flex justify-between">
            <dt className="text-muted">Price per ticket</dt>
            <dd>{formatPrice(event.ticket_price)}</dd>
          </div>
          <div className="flex justify-between text-base font-semibold">
            <dt>Total</dt>
            <dd className="text-accent">{formatMoney(total)}</dd>
          </div>
        </dl>

        <div className="mt-6 flex gap-3">
          <button type="button" onClick={onClose} disabled={busy} className="btn-ghost flex-1">
            Cancel
          </button>
          <button
            type="button"
            onClick={() => onConfirm(tickets)}
            disabled={busy}
            className="btn-primary flex-1"
          >
            {busy ? 'Booking…' : `Confirm ${tickets} ticket${tickets === 1 ? '' : 's'}`}
          </button>
        </div>
      </div>
    </div>
  );
}
