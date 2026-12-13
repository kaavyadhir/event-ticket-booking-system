import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';

import { ConfirmDialog } from '../components/Dialog';
import { Alert, EmptyState, PageLoader, Spinner } from '../components/ui';
import { api, ApiError } from '../lib/api';
import { formatDateTime, formatMoney } from '../lib/format';
import type { Booking } from '../types';

export default function MyBookingsPage() {
  const [bookings, setBookings] = useState<Booking[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [cancelling, setCancelling] = useState<number | null>(null);
  const [pendingCancel, setPendingCancel] = useState<Booking | null>(null);

  /** `quiet` refreshes without replacing the page with a spinner. */
  const load = useCallback(async (quiet = false) => {
    if (quiet) setRefreshing(true);
    else setLoading(true);
    setError(null);
    try {
      setBookings(await api.myBookings());
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'Could not load your bookings.');
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function cancel(booking: Booking) {
    setCancelling(booking.id);
    setError(null);
    setNotice(null);

    try {
      await api.cancelBooking(booking.id);
      setNotice(`Cancelled your booking for ${booking.event.name}.`);
      setPendingCancel(null);
      await load(true);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'Could not cancel that booking.');
      setPendingCancel(null);
      void load(true);
    } finally {
      setCancelling(null);
    }
  }

  if (loading) return <PageLoader label="Loading your bookings" />;

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-3xl font-bold">My bookings</h1>
          <p className="mt-1 text-sm text-muted">
            Everything you have booked, newest first. Cancelled bookings stay here as a record.
          </p>
        </div>
        {refreshing && <Spinner label="Updating" />}
      </header>

      {notice && (
        <Alert tone="good" onDismiss={() => setNotice(null)}>
          {notice}
        </Alert>
      )}
      {error && <Alert onDismiss={() => setError(null)}>{error}</Alert>}

      {bookings.length === 0 ? (
        <EmptyState
          title="No bookings yet"
          message="Once you book tickets they will appear here, with the option to cancel."
          action={
            <Link to="/events" className="btn-primary mt-2">
              Browse events
            </Link>
          }
        />
      ) : (
        <ul className="space-y-4">
          {bookings.map((booking) => {
            const cancelled = booking.status === 'CANCELLED';

            return (
              <li
                key={booking.id}
                className={`card p-5 ${cancelled ? 'opacity-65' : ''}`}
              >
                <div className="flex flex-wrap items-start justify-between gap-4">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <h2 className="text-lg font-semibold">{booking.event.name}</h2>
                      <span
                        className={`chip ${
                          cancelled ? 'bg-bad-soft text-bad' : 'bg-good-soft text-good'
                        }`}
                      >
                        {cancelled ? 'Cancelled' : 'Confirmed'}
                      </span>
                    </div>

                    <p className="mt-1 text-sm text-muted">
                      {booking.event.venue} &middot; {formatDateTime(booking.event.starts_at)}
                    </p>

                    <dl className="mt-3 flex flex-wrap gap-x-6 gap-y-1 text-sm">
                      <div className="flex gap-1.5">
                        <dt className="text-faint">Tickets</dt>
                        <dd className="font-medium">{booking.tickets}</dd>
                      </div>
                      <div className="flex gap-1.5">
                        <dt className="text-faint">Total paid</dt>
                        <dd className="font-medium">{formatMoney(booking.total_price)}</dd>
                      </div>
                      <div className="flex gap-1.5">
                        <dt className="text-faint">Booked</dt>
                        <dd className="font-medium">{formatDateTime(booking.booked_at)}</dd>
                      </div>
                    </dl>
                  </div>

                  <div className="shrink-0">
                    {booking.can_cancel ? (
                      <button
                        type="button"
                        onClick={() => cancel(booking)}
                        disabled={cancelling === booking.id}
                        className="btn-danger"
                      >
                        {cancelling === booking.id ? 'Cancelling…' : 'Cancel booking'}
                      </button>
                    ) : (
                      <p className="max-w-[12rem] text-right text-xs text-faint">
                        {cancelled
                          ? `Cancelled ${booking.cancelled_at ? formatDateTime(booking.cancelled_at) : ''}`
                          : 'This event has started, so it can no longer be cancelled.'}
                      </p>
                    )}
                  </div>
                </div>
              </li>
            );
          })}
        </ul>
      )}

      {pendingCancel && (
        <ConfirmDialog
          title="Cancel this booking?"
          body={
            <>
              <p>
                {pendingCancel.tickets} ticket{pendingCancel.tickets === 1 ? '' : 's'} for{' '}
                <span className="text-ink">{pendingCancel.event.name}</span>, worth{' '}
                {formatMoney(pendingCancel.total_price)}.
              </p>
              <p>
                The seats go back on sale straight away, and the booking cannot be
                reinstated &mdash; you would have to book again.
              </p>
            </>
          }
          confirmLabel="Cancel booking"
          busyLabel="Cancelling&hellip;"
          busy={cancelling === pendingCancel.id}
          onConfirm={() => void cancel(pendingCancel)}
          onClose={() => setPendingCancel(null)}
        />
      )}
    </div>
  );
}
