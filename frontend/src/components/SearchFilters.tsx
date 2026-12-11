import { useState } from 'react';

import { CATEGORIES, EMPTY_FILTERS, type EventFilters } from '../types';

interface Props {
  value: EventFilters;
  onChange: (next: EventFilters) => void;
  onReset: () => void;
  resultCount: number;
}

/**
 * The search panel.
 *
 * Name and venue are typed freely and the parent debounces them; the rest
 * apply as soon as they change. Keeping all seven filters in one object
 * means one request per change, not one per field.
 */
export default function SearchFilters({ value, onChange, onReset, resultCount }: Props) {
  const [expanded, setExpanded] = useState(false);

  function set<K extends keyof EventFilters>(key: K, next: EventFilters[K]) {
    onChange({ ...value, [key]: next });
  }

  const activeCount = (Object.keys(EMPTY_FILTERS) as (keyof EventFilters)[]).filter(
    (key) => value[key] !== EMPTY_FILTERS[key],
  ).length;

  return (
    <section aria-label="Search and filter events" className="card p-4 sm:p-5">
      <div className="flex flex-col gap-3 sm:flex-row">
        <div className="flex-1">
          <label className="sr-only" htmlFor="filter-name">
            Event name
          </label>
          <input
            id="filter-name"
            className="field"
            placeholder="Search by event name&hellip;"
            value={value.name}
            onChange={(event) => set('name', event.target.value)}
          />
        </div>

        <div className="flex-1">
          <label className="sr-only" htmlFor="filter-venue">
            Venue
          </label>
          <input
            id="filter-venue"
            className="field"
            placeholder="Venue or city&hellip;"
            value={value.venue}
            onChange={(event) => set('venue', event.target.value)}
          />
        </div>

        <button
          type="button"
          onClick={() => setExpanded((open) => !open)}
          aria-expanded={expanded}
          className="btn-ghost shrink-0"
        >
          Filters
          {activeCount > 0 && (
            <span className="rounded-full bg-accent px-1.5 text-xs text-canvas">
              {activeCount}
            </span>
          )}
        </button>
      </div>

      {expanded && (
        <div className="mt-4 grid gap-4 border-t border-hairline pt-4 sm:grid-cols-2 lg:grid-cols-3">
          <div>
            <label className="label" htmlFor="filter-category">
              Category
            </label>
            <select
              id="filter-category"
              className="field"
              value={value.category}
              onChange={(event) => set('category', event.target.value as EventFilters['category'])}
            >
              <option value="">All categories</option>
              {CATEGORIES.map((category) => (
                <option key={category} value={category}>
                  {category[0].toUpperCase() + category.slice(1)}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="label" htmlFor="filter-from">
              Starting on or after
            </label>
            <input
              id="filter-from"
              type="datetime-local"
              className="field"
              value={value.starts_from}
              onChange={(event) => set('starts_from', event.target.value)}
            />
          </div>

          <div>
            <label className="label" htmlFor="filter-to">
              Starting on or before
            </label>
            <input
              id="filter-to"
              type="datetime-local"
              className="field"
              value={value.starts_to}
              onChange={(event) => set('starts_to', event.target.value)}
            />
          </div>

          <div>
            <label className="label" htmlFor="filter-min">
              Minimum price (&#8377;)
            </label>
            <input
              id="filter-min"
              type="number"
              min={0}
              step="0.01"
              className="field"
              placeholder="0"
              value={value.min_price}
              onChange={(event) => set('min_price', event.target.value)}
            />
          </div>

          <div>
            <label className="label" htmlFor="filter-max">
              Maximum price (&#8377;)
            </label>
            <input
              id="filter-max"
              type="number"
              min={0}
              step="0.01"
              className="field"
              placeholder="Any"
              value={value.max_price}
              onChange={(event) => set('max_price', event.target.value)}
            />
          </div>

          <div className="flex items-end">
            <button type="button" onClick={onReset} className="btn-ghost w-full">
              Clear all filters
            </button>
          </div>
        </div>
      )}

      <p aria-live="polite" className="mt-3 text-xs text-faint">
        {resultCount} event{resultCount === 1 ? '' : 's'} found
      </p>
    </section>
  );
}
