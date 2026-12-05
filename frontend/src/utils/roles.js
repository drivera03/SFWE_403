// Patient and provider (physician) accounts only see their own, or their
// linked patients', records. They use the portal pages, never the lab pages.
// Mirrors EXTERNAL_ROLES in backend/app/dependencies.py.
export const PATIENT_ROLE = 'patient';
export const PHYSICIAN_ROLE = 'physician';

export const PATIENT_PORTAL_PATH = '/my-records';
export const PROVIDER_PORTAL_PATH = '/provider';

const normalize = (role) => (role || '').toLowerCase();

export const isExternalRole = (role) => [PATIENT_ROLE, PHYSICIAN_ROLE].includes(normalize(role));

// Where each role lands after signing in, or when it opens a page it may not use.
export function homePathFor(role) {
  if (normalize(role) === PATIENT_ROLE) return PATIENT_PORTAL_PATH;
  if (normalize(role) === PHYSICIAN_ROLE) return PROVIDER_PORTAL_PATH;
  return '/patients';
}
