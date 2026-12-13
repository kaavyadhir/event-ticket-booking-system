/**
 * Typed client for the backend API.
 *
 * One module owns every network call, which means the token header, the
 * error envelope and the base URL are each handled in exactly one place.
 */

import type {
  AuthResponse,
  Booking,
  EventFilters,
  EventInput,
  EventSummary,
  User,
} from '../types';

/** Empty by default, so calls go to /api/... and Vite proxies them in dev. */
const BASE_URL = import.meta.env.VITE_API_BASE_URL ?? '';

const TOKEN_KEY = 'etbs.token';

/** A failure the API reported, carrying its machine-readable code. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    readonly details?: unknown,
  ) {
    super(message);
    this.name = 'ApiError';
  }

  /** Field-level problems, when the server sent any. */
  get fieldErrors(): { field: string; message: string }[] {
    return Array.isArray(this.details)
      ? (this.details as { field: string; message: string }[])
      : [];
  }
}

export function getToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    // Private browsing modes can throw on storage access.
    return null;
  }
}

export function setToken(token: string | null): void {
  try {
    if (token) localStorage.setItem(TOKEN_KEY, token);
    else localStorage.removeItem(TOKEN_KEY);
  } catch {
    /* Not fatal: the session simply will not survive a reload. */
  }
}

async function request<T>(
  path: string,
  options: { method?: string; body?: unknown } = {},
): Promise<T> {
  const token = getToken();

  let response: Response;
  try {
    response = await fetch(`${BASE_URL}${path}`, {
      method: options.method ?? 'GET',
      headers: {
        ...(options.body !== undefined ? { 'Content-Type': 'application/json' } : {}),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
    });
  } catch {
    // Shown to whoever is using the app, so it says what happened and what
    // to do - not how the developer should debug it.
    throw new ApiError(
      0,
      'NETWORK_ERROR',
      'We could not reach the server. Check your connection and try again.',
    );
  }

  if (response.status === 204) return undefined as T;

  const text = await response.text();
  const payload = text ? safeParse(text) : null;

  if (!response.ok) {
    const error = (payload as { error?: { code?: string; message?: string; details?: unknown } })
      ?.error;
    throw new ApiError(
      response.status,
      error?.code ?? `HTTP_${response.status}`,
      error?.message ?? 'Something went wrong.',
      error?.details,
    );
  }

  return payload as T;
}

function safeParse(text: string): unknown {
  try {
    return JSON.parse(text);
  } catch {
    return null;
  }
}

function toQuery(filters: Partial<EventFilters>): string {
  const params = new URLSearchParams();

  for (const [key, value] of Object.entries(filters)) {
    const trimmed = typeof value === 'string' ? value.trim() : value;
    if (trimmed !== '' && trimmed !== undefined && trimmed !== null) {
      params.set(key, String(trimmed));
    }
  }

  const query = params.toString();
  return query ? `?${query}` : '';
}

/**
 * Turn a value from a `datetime-local` input into what the API expects.
 *
 * The input gives "2030-03-01T18:30" with no zone. Appending the browser's
 * own offset makes the intent explicit: the admin means 18:30 where they are.
 */
export function localInputToIso(value: string): string {
  if (!value) return '';
  const local = new Date(value);
  if (Number.isNaN(local.getTime())) return value;
  return local.toISOString();
}

export const api = {
  register: (body: { email: string; password: string; full_name: string }) =>
    request<AuthResponse>('/api/auth/register', { method: 'POST', body }),

  login: (body: { email: string; password: string }) =>
    request<AuthResponse>('/api/auth/login', { method: 'POST', body }),

  me: () => request<User>('/api/auth/me'),

  listEvents: () => request<EventSummary[]>('/api/events'),

  searchEvents: (filters: Partial<EventFilters>) =>
    request<EventSummary[]>(`/api/events/search${toQuery(filters)}`),

  /** Admin view: past events included, so the whole catalogue is manageable. */
  listAllEvents: () =>
    request<EventSummary[]>('/api/events/search?include_past=true'),

  getEvent: (id: number) => request<EventSummary>(`/api/events/${id}`),

  createEvent: (body: EventInput) =>
    request<EventSummary>('/api/events', { method: 'POST', body }),

  updateEvent: (id: number, body: Partial<EventInput>) =>
    request<EventSummary>(`/api/events/${id}`, { method: 'PUT', body }),

  deleteEvent: (id: number) =>
    request<void>(`/api/events/${id}`, { method: 'DELETE' }),

  addSeats: (id: number, seats: number) =>
    request<EventSummary>(`/api/events/${id}/add-seats`, {
      method: 'POST',
      body: { seats },
    }),

  book: (eventId: number, tickets: number) =>
    request<Booking>(`/api/events/${eventId}/book`, {
      method: 'POST',
      body: { tickets },
    }),

  myBookings: () => request<Booking[]>('/api/bookings/me'),

  cancelBooking: (id: number) =>
    request<Booking>(`/api/bookings/${id}/cancel`, { method: 'POST' }),
};
