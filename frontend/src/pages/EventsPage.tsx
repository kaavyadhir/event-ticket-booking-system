import { useCallback, useEffect, useRef, useState } from 'react';

import BookingModal from '../components/BookingModal';
import EventCard from '../components/EventCard';
import SearchFilters from '../components/SearchFilters';
import { Alert, EmptyState, SkeletonCard } from '../components/ui';
import { api, ApiError, localInputToIso } from '../lib/api';
import { EMPTY_FILTERS, type EventFilters, type EventSummary } from '../types';

/** Typing in the name or venue box should not fire a request per keystroke. */
const DEBOUNCE_MS = 300;

function hasAnyFilter(filters: EventFilters): boolean {
  return (Object.keys(EMPTY_FILTERS) as (keyof EventFilters)[]).some(
    (key) => filters[key] !== EMPTY_FILTERS[key],
  );
}

/** Convert the form's values into the query the API expects. */
function toQueryFilters(filters: EventFilters): Partial<EventFilters> {
  return {
    name: filters.name,
    venue: filters.venue,
    category: filters.category,
    starts_from: localInputToIso(filters.starts_from),
    starts_to: localInputToIso(filters.starts_to),
    min_price: filters.min_price,
    max_price: filters.max_price,
  };
}

export default function EventsPage() {
  const [events, setEvents] = useState<EventSummary[]>([]);
  const [filters, setFilters] = useState<EventFilters>(EMPTY_FILTERS);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [selected, setSelected] = useState<EventSummary | null>(null);
  const [booking, setBooking] = useState(false);
  const [bookingError, setBookingError] = useState<string | null>(null);

  // Guards against an older, slower response overwriting a newer one.
  const requestId = useRef(0);

  const load = useCallback(async (current: EventFilters) => {
    const id = ++requestId.current;
    setLoading(true);
    setError(null);

    try {
      const result = hasAnyFilter(current)
        ? await api.searchEvents(toQueryFilters(current))
        : await api.listEvents();

      if (id === requestId.current) setEvents(result);
    } catch (caught) {
      if (id === requestId.current) {
        setError(caught instanceof ApiError ? caught.message : 'Could not load events.');
      }
    } finally {
      if (id === requestId.current) setLoading(false);
    }
  }, []);

  useEffect(() => {
    const timer = setTimeout(() => void load(filters), DEBOUNCE_MS);
    return () => clearTimeout(timer);
  }, [filters, load]);

  async function confirmBooking(tickets: number) {
    if (!selected) return;

    setBooking(true);
    setBookingError(null);

    try {
      const created = await api.book(selected.id, tickets);
      setSelected(null);
      setNotice(
        `Booked ${created.tickets} ticket${created.tickets === 1 ? '' : 's'} for ${created.event.name}.`,
      );
      await load(filters);
    } catch (caught) {
      // Someone else may have taken the last seats between the page loading
      // and this click, so refresh the list behind the dialog either way.
      setBookingError(
        caught instanceof ApiError ? caught.message : 'Could not complete the booking.',
      );
      void load(filters);
    } finally {
      setBooking(false);
    }
  }

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold">Upcoming events</h1>
          <p className="mt-1 text-sm text-muted">
            Concerts, conferences, sport and theatre. Book in a couple of taps.
          </p>
        </div>
      </header>

      {notice && (
        <Alert tone="good" onDismiss={() => setNotice(null)}>
          {notice}
        </Alert>
      )}
      {error && <Alert onDismiss={() => setError(null)}>{error}</Alert>}

      <SearchFilters
        value={filters}
        onChange={setFilters}
        onReset={() => setFilters(EMPTY_FILTERS)}
        resultCount={events.length}
      />

      {loading ? (
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {[0, 1, 2, 3, 4, 5].map((key) => (
            <SkeletonCard key={key} />
          ))}
        </div>
      ) : events.length === 0 ? (
        <EmptyState
          title="No events match"
          message={
            hasAnyFilter(filters)
              ? 'Try widening your search, or clear the filters to see everything coming up.'
              : 'Nothing is scheduled yet. Check back soon.'
          }
          action={
            hasAnyFilter(filters) ? (
              <button
                type="button"
                onClick={() => setFilters(EMPTY_FILTERS)}
                className="btn-ghost mt-2"
              >
                Clear filters
              </button>
            ) : undefined
          }
        />
      ) : (
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {events.map((event) => (
            <EventCard
              key={event.id}
              event={event}
              onBook={(chosen) => {
                setBookingError(null);
                setSelected(chosen);
              }}
            />
          ))}
        </div>
      )}

      {selected && (
        <BookingModal
          event={selected}
          busy={booking}
          error={bookingError}
          onConfirm={confirmBooking}
          onClose={() => setSelected(null)}
        />
      )}
    </div>
  );
}
