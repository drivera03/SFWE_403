import { isPatientRole } from '../services/portal';
import { isProviderRole } from '../services/provider';

// Landing page for a signed-in user. External users (patients, providers)
// have their own views; everyone else is laboratory staff.
export const homePathForRole = (role) => {
  if (isPatientRole(role)) return '/portal';
  if (isProviderRole(role)) return '/provider';
  return '/patients';
};
