/** Presentation helpers shared across the interface. */

const rupees = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

const dateTime = new Intl.DateTimeFormat('en-IN', {
  weekday: 'short',
  day: 'numeric',
  month: 'short',
  year: 'numeric',
  hour: 'numeric',
  minute: '2-digit',
  hour12: true,
});

const shortDate = new Intl.DateTimeFormat('en-IN', {
  day: 'numeric',
  month: 'short',
  year: 'numeric',
});

/** ₹1,499.55 */
export function formatMoney(amount: number): string {
  return rupees.format(amount);
}

/** "Free" reads better than ₹0.00 on a ticket. */
export function formatPrice(amount: number): string {
  return amount === 0 ? 'Free' : rupees.format(amount);
}

/** Renders a UTC timestamp in the reader's own timezone. */
export function formatDateTime(iso: string): string {
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? iso : dateTime.format(date);
}

export function formatDate(iso: string): string {
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? iso : shortDate.format(date);
}

/** "in 3 days", "in 4 hours", "started". */
export function formatCountdown(iso: string): string {
  const target = new Date(iso).getTime();
  if (Number.isNaN(target)) return '';

  const diffMs = target - Date.now();
  if (diffMs <= 0) return 'started';

  const minutes = Math.round(diffMs / 60_000);
  if (minutes < 60) return `in ${minutes} min`;

  const hours = Math.round(minutes / 60);
  if (hours < 24) return `in ${hours} hr`;

  const days = Math.round(hours / 24);
  if (days < 30) return `in ${days} day${days === 1 ? '' : 's'}`;

  const months = Math.round(days / 30);
  return `in ${months} month${months === 1 ? '' : 's'}`;
}

/**
 * Turn a UTC timestamp into the value a `datetime-local` input expects,
 * expressed in the reader's own timezone.
 */
export function isoToLocalInput(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return '';

  const offsetMs = date.getTimezoneOffset() * 60_000;
  return new Date(date.getTime() - offsetMs).toISOString().slice(0, 16);
}

export const CATEGORY_STYLES: Record<string, string> = {
  concert: 'bg-violet-soft text-violet',
  conference: 'bg-accent-soft text-accent',
  sports: 'bg-good-soft text-good',
  theatre: 'bg-bad-soft text-bad',
};
