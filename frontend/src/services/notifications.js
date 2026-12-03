import { api } from './api';

// Open notifications for the signed-in user (critical results), newest first.
export const getNotifications = async () => {
  const res = await api.get('/notifications');
  return Array.isArray(res.data) ? res.data : [];
};

export const dismissNotification = async (notificationId) => {
  await api.post(`/notifications/${notificationId}/dismiss`);
};

// Pages that change test results fire this so the notification bell refreshes right away.
export const NOTIFICATIONS_CHANGED_EVENT = 'clms:notifications-changed';

export const announceNotificationsChanged = () => {
  window.dispatchEvent(new Event(NOTIFICATIONS_CHANGED_EVENT));
};
