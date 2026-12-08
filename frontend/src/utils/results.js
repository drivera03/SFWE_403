// Who may enter and validate test results (ConOps section 4: results are
// approved by a technician, then validated by a pathologist).
// Mirrors RESULT_ENTRY_ROLES / RESULT_VALIDATION_ROLES in backend/app/dependencies.py.
const RESULT_ENTRY_ROLES = ['lab_manager', 'manager', 'technician', 'lab_technician', 'pathologist'];
const RESULT_VALIDATION_ROLES = ['lab_manager', 'manager', 'pathologist'];

const norm = (role) => (role || '').toLowerCase();

export const canEnterResults = (role) => RESULT_ENTRY_ROLES.includes(norm(role));
export const canValidateResults = (role) => RESULT_VALIDATION_ROLES.includes(norm(role));
