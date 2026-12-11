import { useState } from 'react';
import { Link, NavLink, useNavigate } from 'react-router-dom';

import { useAuth } from '../context/AuthContext';

function linkClass({ isActive }: { isActive: boolean }): string {
  return [
    'rounded-lg px-3 py-2 text-sm font-medium transition',
    isActive ? 'bg-raised text-ink' : 'text-muted hover:bg-raised/60 hover:text-ink',
  ].join(' ');
}

export default function Navbar() {
  const { user, isAdmin, logout } = useAuth();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);

  function signOut() {
    logout();
    setOpen(false);
    navigate('/login', { replace: true });
  }

  const links = (
    <>
      <NavLink to="/events" className={linkClass} onClick={() => setOpen(false)}>
        Events
      </NavLink>
      <NavLink to="/bookings" className={linkClass} onClick={() => setOpen(false)}>
        My bookings
      </NavLink>
      {isAdmin && (
        <NavLink to="/admin" className={linkClass} onClick={() => setOpen(false)}>
          Manage
        </NavLink>
      )}
    </>
  );

  return (
    <header className="sticky top-0 z-40 border-b border-hairline bg-canvas/80 backdrop-blur-md">
      <nav
        aria-label="Main"
        className="mx-auto flex max-w-6xl items-center gap-3 px-4 py-3 sm:px-6"
      >
        <Link to="/events" className="flex items-center gap-2.5">
          <span
            aria-hidden
            className="grid h-9 w-9 place-items-center rounded-xl bg-accent text-lg text-canvas"
          >
            &#127915;
          </span>
          <span className="font-display text-lg font-bold tracking-tight">Showpass</span>
        </Link>

        {user && <div className="ml-4 hidden items-center gap-1 sm:flex">{links}</div>}

        <div className="ml-auto flex items-center gap-2">
          {user ? (
            <>
              <div className="hidden text-right sm:block">
                <p className="text-sm font-medium leading-tight">{user.full_name}</p>
                <p className="text-xs leading-tight text-faint">
                  {isAdmin ? 'Administrator' : user.email}
                </p>
              </div>
              <button type="button" onClick={signOut} className="btn-ghost hidden sm:inline-flex">
                Sign out
              </button>
              <button
                type="button"
                onClick={() => setOpen((value) => !value)}
                aria-expanded={open}
                aria-label="Toggle menu"
                className="btn-ghost px-3 sm:hidden"
              >
                {open ? '✕' : '☰'}
              </button>
            </>
          ) : (
            <>
              <Link to="/login" className="btn-ghost">
                Sign in
              </Link>
              <Link to="/register" className="btn-primary">
                Create account
              </Link>
            </>
          )}
        </div>
      </nav>

      {user && open && (
        <div className="flex flex-col gap-1 border-t border-hairline px-4 py-3 sm:hidden">
          {links}
          <button type="button" onClick={signOut} className="btn-ghost mt-2">
            Sign out
          </button>
        </div>
      )}
    </header>
  );
}
