import { useCallback, useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  getNotifications,
  dismissNotification,
  NOTIFICATIONS_CHANGED_EVENT,
} from '../services/notifications';
import '../styles/critical.css';

const POLL_INTERVAL_MS = 30000;

function BellIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9" />
      <path d="M13.73 21a2 2 0 0 1-3.46 0" />
    </svg>
  );
}

function AlertIcon({ className }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.25" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z" />
      <line x1="12" y1="9" x2="12" y2="13" />
      <line x1="12" y1="17" x2="12.01" y2="17" />
    </svg>
  );
}

// Ids already shown in a popup this session, so the popup only opens for new ones.
function readSeen(key) {
  try {
    return new Set(JSON.parse(sessionStorage.getItem(key) || '[]'));
  } catch {
    return new Set();
  }
}

function writeSeen(key, ids) {
  try {
    sessionStorage.setItem(key, JSON.stringify([...ids]));
  } catch {
    // Storage unavailable: the popup may simply show again.
  }
}

const formatResult = (n) =>
  n.result_numeric != null
    ? `${Number(n.result_numeric).toLocaleString('en-US', { maximumFractionDigits: 4 })}${n.units ? ` ${n.units}` : ''}`
    : n.result_text || '—';

const formatTime = (value) => (value ? new Date(value).toLocaleString() : '');

function NotificationPopup({ notifications, busyId, error, onDismiss, onView, onClose }) {
  const closeRef = useRef(null);

  useEffect(() => {
    closeRef.current?.focus();
    const onKey = (e) => {
      if (e.key === 'Escape') onClose();
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [onClose]);

  const count = notifications.length;

  return (
    <div
      className="modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-labelledby="critical-notify-title"
      style={{ zIndex: 1200 }}
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="modal-card critical-modal critical-notify-modal">
        <div className="critical-notify-header">
          <span className="critical-modal-icon">
            <AlertIcon className="modal-icon" />
          </span>
          <div className="critical-notify-heading">
            <p className="critical-modal-eyebrow">Critical result alert</p>
            <h3 id="critical-notify-title" className="critical-modal-title">
              {count} critical result{count !== 1 ? 's' : ''} need{count === 1 ? 's' : ''} your attention
            </h3>
          </div>
          <button
            ref={closeRef}
            type="button"
            className="critical-notify-close"
            onClick={onClose}
            aria-label="Close notifications"
          >
            &times;
          </button>
        </div>

        {error && (
          <div className="modal-error-banner" role="alert">
            <span>{error}</span>
          </div>
        )}

        <ul className="critical-notify-list">
          {notifications.map((n) => (
            <li key={n.id} className="critical-notify-item">
              <div className="critical-notify-item-main">
                <div className="critical-notify-item-title">
                  <strong>{n.test_name}</strong>
                  <span className="critical-notify-result">{formatResult(n)}</span>
                </div>
                <p className="critical-notify-meta">
                  {n.patient_name || `Patient #${n.patient_id}`} • Test #{n.test_id}
                  {n.created_at ? ` • Flagged ${formatTime(n.created_at)}` : ''}
                </p>
                {n.message && <p className="critical-notify-message">{n.message}</p>}
              </div>
              <div className="critical-notify-actions">
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => onDismiss(n)}
                  disabled={busyId === n.id}
                  id={`dismiss-notification-${n.id}-btn`}
                >
                  {busyId === n.id ? 'Dismissing…' : 'Dismiss'}
                </button>
                <button
                  type="button"
                  className="btn btn-critical btn-sm"
                  onClick={() => onView(n)}
                  id={`view-notification-${n.id}-btn`}
                >
                  View Test Details
                </button>
              </div>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}

/**
 * Bell with a count of open critical-result notifications. Pops up a list of
 * them on sign-in and whenever new ones arrive; each can be dismissed or opened.
 */
export default function CriticalNotificationBell({ userKey }) {
  const navigate = useNavigate();
  const [notifications, setNotifications] = useState([]);
  const [isOpen, setIsOpen] = useState(false);
  const [busyId, setBusyId] = useState(null);
  const [error, setError] = useState('');
  const seenKey = `clms_critical_seen_${userKey || 'user'}`;

  const applyLatest = useCallback(
    (latest) => {
      setNotifications(latest);

      const seen = readSeen(seenKey);
      const unseen = latest.filter((n) => !seen.has(n.id));
      if (unseen.length > 0) {
        setIsOpen(true);
        writeSeen(seenKey, new Set([...seen, ...latest.map((n) => n.id)]));
      }
    },
    [seenKey]
  );

  // A failed fetch keeps what is showing; the next poll tries again.
  const refresh = useCallback(() => {
    getNotifications().then(applyLatest).catch(() => {});
  }, [applyLatest]);

  useEffect(() => {
    getNotifications().then(applyLatest).catch(() => {});
    const timer = setInterval(refresh, POLL_INTERVAL_MS);
    const onFocus = () => refresh();
    window.addEventListener('focus', onFocus);
    window.addEventListener(NOTIFICATIONS_CHANGED_EVENT, refresh);
    return () => {
      clearInterval(timer);
      window.removeEventListener('focus', onFocus);
      window.removeEventListener(NOTIFICATIONS_CHANGED_EVENT, refresh);
    };
  }, [refresh, applyLatest]);

  const close = useCallback(() => {
    setIsOpen(false);
    setError('');
  }, []);

  const handleDismiss = async (notification) => {
    setBusyId(notification.id);
    setError('');
    try {
      await dismissNotification(notification.id);
      const remaining = notifications.filter((n) => n.id !== notification.id);
      setNotifications(remaining);
      if (remaining.length === 0) setIsOpen(false);
    } catch {
      setError('Could not dismiss the notification. Please try again.');
    } finally {
      setBusyId(null);
    }
  };

  const handleView = (notification) => {
    setIsOpen(false);
    navigate(`/patients/${notification.patient_id}/tests/${notification.test_id}`);
  };

  const count = notifications.length;
  const label =
    count > 0
      ? `${count} critical result notification${count !== 1 ? 's' : ''}`
      : 'No critical result notifications';

  return (
    <>
      <button
        type="button"
        className={`critical-bell ${count > 0 ? 'has-alerts' : ''}`}
        onClick={() => {
          refresh();
          setIsOpen(true);
        }}
        aria-label={label}
        title={label}
        id="critical-notification-bell"
      >
        <BellIcon />
        {count > 0 && (
          <span className="critical-bell-count" aria-hidden="true">
            {count > 99 ? '99+' : count}
          </span>
        )}
      </button>

      {isOpen && count > 0 && (
        <NotificationPopup
          notifications={notifications}
          busyId={busyId}
          error={error}
          onDismiss={handleDismiss}
          onView={handleView}
          onClose={close}
        />
      )}

      {isOpen && count === 0 && (
        <div
          className="modal-backdrop"
          role="dialog"
          aria-modal="true"
          aria-label="No critical result notifications"
          style={{ zIndex: 1200 }}
          onMouseDown={(e) => {
            if (e.target === e.currentTarget) close();
          }}
        >
          <div className="modal-card">
            <h3 className="modal-title">No critical results</h3>
            <p className="modal-description">You have no open critical-result notifications.</p>
            <div className="modal-actions">
              <button type="button" className="btn btn-primary" onClick={close} autoFocus>
                Close
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
