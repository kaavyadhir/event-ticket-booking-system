import { useCallback, useEffect, useState, type FormEvent } from 'react';

import { ConfirmDialog, NumberPromptDialog } from '../components/Dialog';
import { Alert, EmptyState, PageLoader, Spinner } from '../components/ui';
import { api, ApiError, localInputToIso } from '../lib/api';
import {
  CATEGORY_STYLES,
  formatDateTime,
  formatPrice,
  isoToLocalInput,
} from '../lib/format';
import { CATEGORIES, type Category, type EventSummary } from '../types';

interface FormState {
  event_code: string;
  name: string;
  venue: string;
  category: Category;
  starts_at: string;
  ticket_price: string;
  seats_available: string;
}

const BLANK_FORM: FormState = {
  event_code: '',
  name: '',
  venue: '',
  category: 'concert',
  starts_at: '',
  ticket_price: '',
  seats_available: '',
};

export default function AdminEventsPage() {
  const [events, setEvents] = useState<EventSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [form, setForm] = useState<FormState>(BLANK_FORM);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState(false);

  // Which row is mid-action, and what it is doing - so the button can say so.
  const [working, setWorking] = useState<{ id: number; what: 'seats' | 'delete' } | null>(
    null,
  );
  const [pendingSeats, setPendingSeats] = useState<EventSummary | null>(null);
  const [pendingDelete, setPendingDelete] = useState<EventSummary | null>(null);

  /**
   * `quiet` refreshes the list without tearing the page down to a spinner.
   * A full loader after every small action makes the screen flash.
   */
  const load = useCallback(async (quiet = false) => {
    if (quiet) setRefreshing(true);
    else setLoading(true);

    try {
      setEvents(await api.listAllEvents());
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'Could not load events.');
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  function set<K extends keyof FormState>(key: K, value: FormState[K]) {
    setForm((current) => ({ ...current, [key]: value }));
  }

  function startEditing(event: EventSummary) {
    setEditingId(event.id);
    setFieldErrors({});
    setError(null);
    setForm({
      event_code: event.event_code,
      name: event.name,
      venue: event.venue,
      category: event.category,
      starts_at: isoToLocalInput(event.starts_at),
      ticket_price: String(event.ticket_price),
      seats_available: String(event.total_seats),
    });
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  function stopEditing() {
    setEditingId(null);
    setForm(BLANK_FORM);
    setFieldErrors({});
  }

  function reportFailure(caught: unknown, fallback: string) {
    if (caught instanceof ApiError) {
      setError(caught.message);
      setFieldErrors(
        Object.fromEntries(caught.fieldErrors.map((issue) => [issue.field, issue.message])),
      );
    } else {
      setError(fallback);
    }
  }

  async function handleSubmit(submitEvent: FormEvent) {
    submitEvent.preventDefault();
    setSaving(true);
    setError(null);
    setNotice(null);
    setFieldErrors({});

    const payload = {
      event_code: form.event_code.trim(),
      name: form.name.trim(),
      venue: form.venue.trim(),
      category: form.category,
      starts_at: localInputToIso(form.starts_at),
      ticket_price: Number(form.ticket_price),
      // On create the two are the same: nothing is sold yet. On edit we send
      // capacity, and the server recomputes availability from what is booked.
      ...(editingId === null
        ? { seats_available: Number(form.seats_available) }
        : { total_seats: Number(form.seats_available) }),
    };

    try {
      if (editingId === null) {
        await api.createEvent(payload);
        setNotice(`Created "${payload.name}".`);
      } else {
        await api.updateEvent(editingId, payload);
        setNotice(`Updated "${payload.name}".`);
      }
      stopEditing();
      await load(true);
    } catch (caught) {
      reportFailure(caught, 'Could not save the event.');
    } finally {
      setSaving(false);
    }
  }

  async function confirmDelete(event: EventSummary) {
    setWorking({ id: event.id, what: 'delete' });
    setError(null);
    try {
      await api.deleteEvent(event.id);
      setNotice(`Deleted "${event.name}".`);
      if (editingId === event.id) stopEditing();
      setPendingDelete(null);
      await load(true);
    } catch (caught) {
      reportFailure(caught, 'Could not delete that event.');
      setPendingDelete(null);
    } finally {
      setWorking(null);
    }
  }

  async function confirmAddSeats(event: EventSummary, seats: number) {
    setWorking({ id: event.id, what: 'seats' });
    setError(null);
    try {
      const updated = await api.addSeats(event.id, seats);
      setNotice(
        `Added ${seats} seats. "${updated.name}" now holds ${updated.total_seats}.`,
      );
      setPendingSeats(null);
      await load(true);
    } catch (caught) {
      reportFailure(caught, 'Could not add seats.');
      setPendingSeats(null);
    } finally {
      setWorking(null);
    }
  }

  const busyOn = (id: number, what: 'seats' | 'delete') =>
    working?.id === id && working.what === what;

  // The picker refuses past dates when creating. An event already in the
  // past must stay editable, so the bound is not applied while editing;
  // the server allows its unchanged date through for the same reason.
  const earliestStart = isoToLocalInput(new Date().toISOString());

  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-3xl font-bold">Manage events</h1>
        <p className="mt-1 text-sm text-muted">
          Create, edit and remove events, and top up their capacity.
        </p>
      </header>

      {notice && (
        <Alert tone="good" onDismiss={() => setNotice(null)}>
          {notice}
        </Alert>
      )}
      {error && <Alert onDismiss={() => setError(null)}>{error}</Alert>}

      <form onSubmit={handleSubmit} className="card space-y-4 p-5 sm:p-6" noValidate>
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-semibold">
            {editingId === null ? 'New event' : 'Editing event'}
          </h2>
          {editingId !== null && (
            <button type="button" onClick={stopEditing} className="btn-ghost">
              Cancel edit
            </button>
          )}
        </div>

        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <div>
            <label className="label" htmlFor="event_code">
              Event code
            </label>
            <input
              id="event_code"
              className="field font-mono"
              placeholder="ROCK-LIVE"
              value={form.event_code}
              onChange={(changed) => set('event_code', changed.target.value)}
              required
            />
            {fieldErrors.event_code && (
              <p className="mt-1 text-xs text-bad">{fieldErrors.event_code}</p>
            )}
          </div>

          <div className="lg:col-span-2">
            <label className="label" htmlFor="name">
              Name
            </label>
            <input
              id="name"
              className="field"
              placeholder="Midnight Echoes Live"
              value={form.name}
              onChange={(changed) => set('name', changed.target.value)}
              required
            />
            {fieldErrors.name && <p className="mt-1 text-xs text-bad">{fieldErrors.name}</p>}
          </div>

          <div className="lg:col-span-2">
            <label className="label" htmlFor="venue">
              Venue
            </label>
            <input
              id="venue"
              className="field"
              placeholder="Phoenix Arena, Pune"
              value={form.venue}
              onChange={(changed) => set('venue', changed.target.value)}
              required
            />
            {fieldErrors.venue && <p className="mt-1 text-xs text-bad">{fieldErrors.venue}</p>}
          </div>

          <div>
            <label className="label" htmlFor="category">
              Category
            </label>
            <select
              id="category"
              className="field"
              value={form.category}
              onChange={(changed) => set('category', changed.target.value as Category)}
            >
              {CATEGORIES.map((category) => (
                <option key={category} value={category}>
                  {category[0].toUpperCase() + category.slice(1)}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="label" htmlFor="starts_at">
              Starts at
            </label>
            <input
              id="starts_at"
              type="datetime-local"
              className="field"
              value={form.starts_at}
              min={editingId === null ? earliestStart : undefined}
              onChange={(changed) => set('starts_at', changed.target.value)}
              required
            />
            {fieldErrors.starts_at ? (
              <p className="mt-1 text-xs text-bad">{fieldErrors.starts_at}</p>
            ) : editingId === null ? (
              <p className="mt-1 text-xs text-faint">Must be in the future.</p>
            ) : null}
          </div>

          <div>
            <label className="label" htmlFor="ticket_price">
              Ticket price (&#8377;)
            </label>
            <input
              id="ticket_price"
              type="number"
              min={0}
              step="0.01"
              className="field"
              placeholder="1499.00"
              value={form.ticket_price}
              onChange={(changed) => set('ticket_price', changed.target.value)}
              required
            />
            {fieldErrors.ticket_price && (
              <p className="mt-1 text-xs text-bad">{fieldErrors.ticket_price}</p>
            )}
          </div>

          <div>
            <label className="label" htmlFor="seats_available">
              {editingId === null ? 'Seats available' : 'Total seats (capacity)'}
            </label>
            <input
              id="seats_available"
              type="number"
              min={0}
              step="1"
              className="field"
              placeholder="250"
              value={form.seats_available}
              onChange={(changed) => set('seats_available', changed.target.value)}
              required
            />
            {fieldErrors.seats_available || fieldErrors.total_seats ? (
              <p className="mt-1 text-xs text-bad">
                {fieldErrors.seats_available ?? fieldErrors.total_seats}
              </p>
            ) : editingId !== null ? (
              <p className="mt-1 text-xs text-faint">
                Availability is recalculated from the tickets already booked.
              </p>
            ) : null}
          </div>
        </div>

        <div className="flex justify-end">
          <button type="submit" className="btn-primary" disabled={saving}>
            {saving ? 'Saving…' : editingId === null ? 'Create event' : 'Save changes'}
          </button>
        </div>
      </form>

      {loading ? (
        <PageLoader label="Loading the catalogue" />
      ) : events.length === 0 ? (
        <EmptyState title="No events yet" message="Create your first event with the form above." />
      ) : (
        <section className="card overflow-hidden">
          <div className="flex items-center justify-between border-b border-hairline px-5 py-4">
            <h2 className="text-lg font-semibold">All events ({events.length})</h2>
            {refreshing && <Spinner label="Updating" />}
          </div>

          <ul className="divide-y divide-hairline">
            {events.map((event) => (
              <li
                key={event.id}
                className="flex flex-wrap items-center gap-4 px-5 py-4 transition hover:bg-raised/40"
              >
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-xs text-faint">{event.event_code}</span>
                    <span
                      className={`chip ${CATEGORY_STYLES[event.category] ?? 'bg-raised text-muted'}`}
                    >
                      {event.category}
                    </span>
                    {event.has_started && (
                      <span className="chip bg-raised text-faint">Past</span>
                    )}
                    {event.is_sold_out && !event.has_started && (
                      <span className="chip bg-bad-soft text-bad">Sold out</span>
                    )}
                  </div>

                  <p className="mt-1 truncate font-semibold">{event.name}</p>
                  <p className="truncate text-sm text-muted">
                    {event.venue} &middot; {formatDateTime(event.starts_at)}
                  </p>
                </div>

                <div className="text-right text-sm">
                  <p className="font-semibold">{formatPrice(event.ticket_price)}</p>
                  <p className="text-faint">
                    {event.seats_available} / {event.total_seats} free
                  </p>
                  {event.seats_booked > 0 && (
                    <p className="text-xs text-faint">{event.seats_booked} booked</p>
                  )}
                </div>

                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => setPendingSeats(event)}
                    disabled={working?.id === event.id}
                    className="btn-ghost"
                  >
                    {busyOn(event.id, 'seats') ? 'Adding…' : 'Add seats'}
                  </button>
                  <button
                    type="button"
                    onClick={() => startEditing(event)}
                    disabled={working?.id === event.id}
                    className="btn-ghost"
                  >
                    Edit
                  </button>
                  <button
                    type="button"
                    onClick={() => setPendingDelete(event)}
                    disabled={working?.id === event.id}
                    className="btn-danger"
                  >
                    {busyOn(event.id, 'delete') ? 'Deleting…' : 'Delete'}
                  </button>
                </div>
              </li>
            ))}
          </ul>
        </section>
      )}

      {pendingSeats && (
        <NumberPromptDialog
          title={`Add seats to ${pendingSeats.name}`}
          body={
            <>
              It currently holds {pendingSeats.total_seats} seats, {pendingSeats.seats_available}{' '}
              of them unsold.
            </>
          }
          label="How many seats to add?"
          initial={50}
          min={1}
          max={100_000}
          confirmLabel="Add seats"
          busyLabel="Adding&hellip;"
          busy={busyOn(pendingSeats.id, 'seats')}
          onConfirm={(seats) => void confirmAddSeats(pendingSeats, seats)}
          onClose={() => setPendingSeats(null)}
        />
      )}

      {pendingDelete && (
        <ConfirmDialog
          title={`Delete ${pendingDelete.name}?`}
          body={
            <>
              <p>
                This removes the event from the catalogue. It cannot be undone.
              </p>
              {pendingDelete.seats_booked > 0 && (
                <p className="text-bad">
                  {pendingDelete.seats_booked} ticket(s) are booked for this event, so the
                  deletion will be refused. Those bookings must be cancelled first.
                </p>
              )}
            </>
          }
          confirmLabel="Delete event"
          busyLabel="Deleting&hellip;"
          busy={busyOn(pendingDelete.id, 'delete')}
          onConfirm={() => void confirmDelete(pendingDelete)}
          onClose={() => setPendingDelete(null)}
        />
      )}
    </div>
  );
}
