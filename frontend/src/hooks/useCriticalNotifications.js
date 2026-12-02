import { useCallback, useEffect, useState } from 'react';
import {
  getNotifications,
  dismissNotification,
  NOTIFICATIONS_CHANGED_EVENT,
} from '../services/notifications';

const POLL_INTERVAL_MS = 30000;

// Ids already announced this session, so the alerts popup only opens for new ones.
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
    // Storage unavailable: the popup may simply open again.
  }
}

/**
 * Open critical-result notifications for the signed-in user, refreshed every
 * 30 seconds, on window focus, and when a page announces a change. Calls
 * `onNew` when notifications arrive that have not been announced this session
 * (for example right after sign-in).
 */
export function useCriticalNotifications({ enabled, userKey, onNew }) {
  const [notifications, setNotifications] = useState([]);
  const [busyId, setBusyId] = useState(null);
  const [error, setError] = useState('');
  const seenKey = `clms_critical_seen_${userKey || 'user'}`;

  const applyLatest = useCallback(
    (latest) => {
      setNotifications(latest);
      const seen = readSeen(seenKey);
      if (latest.some((n) => !seen.has(n.id))) {
        writeSeen(seenKey, new Set([...seen, ...latest.map((n) => n.id)]));
        onNew?.();
      }
    },
    [seenKey, onNew]
  );

  // A failed fetch keeps what is showing; the next poll tries again.
  const refresh = useCallback(() => {
    getNotifications().then(applyLatest).catch(() => {});
  }, [applyLatest]);

  useEffect(() => {
    if (!enabled) return undefined;
    getNotifications().then(applyLatest).catch(() => {});
    const timer = setInterval(refresh, POLL_INTERVAL_MS);
    window.addEventListener('focus', refresh);
    window.addEventListener(NOTIFICATIONS_CHANGED_EVENT, refresh);
    return () => {
      clearInterval(timer);
      window.removeEventListener('focus', refresh);
      window.removeEventListener(NOTIFICATIONS_CHANGED_EVENT, refresh);
    };
  }, [enabled, refresh, applyLatest]);

  const dismiss = useCallback(async (notification) => {
    setBusyId(notification.id);
    setError('');
    try {
      await dismissNotification(notification.id);
      setNotifications((prev) => prev.filter((n) => n.id !== notification.id));
      return true;
    } catch {
      setError('Could not dismiss the notification. Please try again.');
      return false;
    } finally {
      setBusyId(null);
    }
  }, []);

  return {
    notifications: enabled ? notifications : [],
    busyId,
    error,
    dismiss,
    refresh: enabled ? refresh : () => {},
  };
}
