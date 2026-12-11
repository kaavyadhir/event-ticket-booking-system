import { useState, type FormEvent } from 'react';
import { Link, useNavigate } from 'react-router-dom';

import { Alert } from '../components/ui';
import { useAuth } from '../context/AuthContext';
import { ApiError } from '../lib/api';

const MIN_PASSWORD_LENGTH = 8;

export default function RegisterPage() {
  const { register } = useAuth();
  const navigate = useNavigate();

  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setFieldErrors({});
    setBusy(true);

    try {
      await register(email, password, fullName);
      navigate('/events', { replace: true });
    } catch (caught) {
      if (caught instanceof ApiError) {
        setError(caught.message);
        // The API reports every bad field at once, so show them together.
        setFieldErrors(
          Object.fromEntries(
            caught.fieldErrors.map((issue) => [issue.field, issue.message]),
          ),
        );
      } else {
        setError('Could not create your account. Please try again.');
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto max-w-md pt-6 sm:pt-12">
      <div className="mb-8 text-center">
        <h1 className="text-3xl font-bold">Create your account</h1>
        <p className="mt-2 text-sm text-muted">It takes a few seconds.</p>
      </div>

      <form onSubmit={handleSubmit} className="card space-y-4 p-6" noValidate>
        {error && <Alert onDismiss={() => setError(null)}>{error}</Alert>}

        <div>
          <label className="label" htmlFor="full_name">
            Full name
          </label>
          <input
            id="full_name"
            className="field"
            value={fullName}
            onChange={(event) => setFullName(event.target.value)}
            autoComplete="name"
            placeholder="Kaavya Dhir"
            required
          />
          {fieldErrors.full_name && (
            <p className="mt-1 text-xs text-bad">{fieldErrors.full_name}</p>
          )}
        </div>

        <div>
          <label className="label" htmlFor="email">
            Email
          </label>
          <input
            id="email"
            type="email"
            className="field"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            autoComplete="email"
            placeholder="you@example.com"
            required
          />
          {fieldErrors.email && <p className="mt-1 text-xs text-bad">{fieldErrors.email}</p>}
        </div>

        <div>
          <label className="label" htmlFor="password">
            Password
          </label>
          <input
            id="password"
            type="password"
            className="field"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            autoComplete="new-password"
            placeholder={`At least ${MIN_PASSWORD_LENGTH} characters`}
            minLength={MIN_PASSWORD_LENGTH}
            required
          />
          {fieldErrors.password ? (
            <p className="mt-1 text-xs text-bad">{fieldErrors.password}</p>
          ) : (
            <p className="mt-1 text-xs text-faint">
              At least {MIN_PASSWORD_LENGTH} characters. Length matters more than symbols.
            </p>
          )}
        </div>

        <button type="submit" className="btn-primary w-full" disabled={busy}>
          {busy ? 'Creating account…' : 'Create account'}
        </button>

        <p className="pt-1 text-center text-sm text-muted">
          Already registered?{' '}
          <Link to="/login" className="font-semibold text-accent hover:underline">
            Sign in
          </Link>
        </p>
      </form>
    </div>
  );
}
