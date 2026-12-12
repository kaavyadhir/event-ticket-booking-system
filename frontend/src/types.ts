/** Shapes returned by the backend API. */

export type Role = 'USER' | 'ADMIN';

export type Category = 'concert' | 'conference' | 'sports' | 'theatre';

export const CATEGORIES: Category[] = ['concert', 'conference', 'sports', 'theatre'];

export interface User {
  id: number;
  email: string;
  full_name: string;
  role: Role;
}

export interface AuthResponse {
  user: User;
  access_token: string;
  token_type: string;
  expires_in: number;
}

export interface EventSummary {
  id: number;
  event_code: string;
  name: string;
  venue: string;
  category: Category;
  /** ISO 8601 UTC, e.g. 2030-03-01T13:00:00Z */
  starts_at: string;
  /** In rupees. Stored as integer paise on the server. */
  ticket_price: number;
  /** Total capacity of the event. */
  total_seats: number;
  /** Of that capacity, how many are still unsold. */
  seats_available: number;
  /** Held by confirmed bookings; always total_seats - seats_available. */
  seats_booked: number;
  is_sold_out: boolean;
  has_started: boolean;
}

export type BookingStatus = 'CONFIRMED' | 'CANCELLED';

export interface Booking {
  id: number;
  tickets: number;
  total_price: number;
  booked_at: string;
  status: BookingStatus;
  cancelled_at: string | null;
  event: EventSummary;
  /** Worked out by the server, so the UI does not duplicate the rule. */
  can_cancel: boolean;
}

/** Filters for GET /api/events/search. */
export interface EventFilters {
  name: string;
  venue: string;
  category: Category | '';
  starts_from: string;
  starts_to: string;
  min_price: string;
  max_price: string;
}

export const EMPTY_FILTERS: EventFilters = {
  name: '',
  venue: '',
  category: '',
  starts_from: '',
  starts_to: '',
  min_price: '',
  max_price: '',
};

/** Body for creating or updating an event. */
export interface EventInput {
  event_code: string;
  name: string;
  venue: string;
  category: Category;
  starts_at: string;
  ticket_price: number;
  seats_available?: number;
  /** Capacity. Sent instead of seats_available when editing. */
  total_seats?: number;
}
