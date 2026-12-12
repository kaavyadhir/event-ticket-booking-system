import { CATEGORY_STYLES, formatCountdown, formatDateTime, formatPrice } from '../lib/format';
import type { EventSummary } from '../types';

interface Props {
  event: EventSummary;
  onBook: (event: EventSummary) => void;
}

/** Why the Book button is unavailable, or null if it is available. */
function unavailableReason(event: EventSummary): string | null {
  if (event.has_started) return 'Already started';
  if (event.is_sold_out) return 'Sold out';
  return null;
}

export default function EventCard({ event, onBook }: Props) {
  const blocked = unavailableReason(event);
  const almostGone = !blocked && event.seats_available <= 10;

  return (
    <article className="card group flex flex-col p-5 transition hover:border-faint">
      <div className="flex items-start justify-between gap-3">
        <span className={`chip ${CATEGORY_STYLES[event.category] ?? 'bg-raised text-muted'}`}>
          {event.category}
        </span>
        <span className="font-mono text-xs text-faint">{event.event_code}</span>
      </div>

      <h3 className="mt-3 text-lg font-semibold leading-snug text-ink">{event.name}</h3>

      <dl className="mt-3 space-y-1.5 text-sm text-muted">
        <div className="flex gap-2">
          <dt className="sr-only">Venue</dt>
          <dd aria-hidden className="text-faint">
            &#128205;
          </dd>
          <dd className="min-w-0 truncate">{event.venue}</dd>
        </div>
        <div className="flex gap-2">
          <dt className="sr-only">Starts at</dt>
          <dd aria-hidden className="text-faint">
            &#128197;
          </dd>
          <dd>
            {formatDateTime(event.starts_at)}
            {!event.has_started && (
              <span className="ml-1.5 text-xs text-faint">
                ({formatCountdown(event.starts_at)})
              </span>
            )}
          </dd>
        </div>
      </dl>

      <div className="mt-auto flex items-end justify-between gap-3 pt-5">
        <div>
          <p className="text-xl font-bold text-ink">{formatPrice(event.ticket_price)}</p>
          <p
            className={`text-xs ${
              event.is_sold_out ? 'text-bad' : almostGone ? 'text-accent' : 'text-faint'
            }`}
          >
            {event.is_sold_out
              ? `Sold out \u00b7 ${event.total_seats} seats`
              : `${event.seats_available} of ${event.total_seats} left`}
          </p>
        </div>

        <button
          type="button"
          onClick={() => onBook(event)}
          disabled={blocked !== null}
          className="btn-primary"
          title={blocked ?? 'Book tickets'}
        >
          {blocked ?? 'Book'}
        </button>
      </div>
    </article>
  );
}
