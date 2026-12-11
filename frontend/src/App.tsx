import { Navigate, Route, Routes, useLocation } from 'react-router-dom';
import type { ReactNode } from 'react';

import Navbar from './components/Navbar';
import { PageLoader } from './components/ui';
import { useAuth } from './context/AuthContext';
import AdminEventsPage from './pages/AdminEventsPage';
import EventsPage from './pages/EventsPage';
import LoginPage from './pages/LoginPage';
import MyBookingsPage from './pages/MyBookingsPage';
import RegisterPage from './pages/RegisterPage';

/** Sends signed-out visitors to the sign-in page, remembering where they were. */
function RequireAuth({ children, adminOnly = false }: { children: ReactNode; adminOnly?: boolean }) {
  const { user, initialising, isAdmin } = useAuth();
  const location = useLocation();

  if (initialising) return <PageLoader label="Checking your session" />;
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  if (adminOnly && !isAdmin) return <Navigate to="/events" replace />;

  return <>{children}</>;
}

/** Keeps signed-in users away from the sign-in and registration pages. */
function RequireGuest({ children }: { children: ReactNode }) {
  const { user, initialising } = useAuth();

  if (initialising) return <PageLoader label="Checking your session" />;
  if (user) return <Navigate to="/events" replace />;

  return <>{children}</>;
}

export default function App() {
  return (
    <div className="flex min-h-full flex-col">
      <Navbar />

      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-8 sm:px-6">
        <Routes>
          <Route path="/" element={<Navigate to="/events" replace />} />

          <Route
            path="/login"
            element={
              <RequireGuest>
                <LoginPage />
              </RequireGuest>
            }
          />
          <Route
            path="/register"
            element={
              <RequireGuest>
                <RegisterPage />
              </RequireGuest>
            }
          />

          <Route
            path="/events"
            element={
              <RequireAuth>
                <EventsPage />
              </RequireAuth>
            }
          />
          <Route
            path="/bookings"
            element={
              <RequireAuth>
                <MyBookingsPage />
              </RequireAuth>
            }
          />
          <Route
            path="/admin"
            element={
              <RequireAuth adminOnly>
                <AdminEventsPage />
              </RequireAuth>
            }
          />

          <Route
            path="*"
            element={
              <div className="card px-6 py-20 text-center">
                <h1 className="text-2xl font-bold">Page not found</h1>
                <p className="mt-2 text-muted">That link does not lead anywhere.</p>
              </div>
            }
          />
        </Routes>
      </main>

      <footer className="border-t border-hairline py-6 text-center text-xs text-faint">
        Showpass &middot; Event Ticket Booking System
      </footer>
    </div>
  );
}
