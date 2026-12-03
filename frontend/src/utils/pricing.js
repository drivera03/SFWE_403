// Default prices used to pre-fill checkout line items. Tests have no price in
// the database, so this is the lab's list price; cashiers can still edit amounts.
export const DEFAULT_TEST_PRICE = 40;

export const TEST_PRICES = {
  'complete blood count (cbc)': 45,
  cbc: 45,
  'basic metabolic panel (bmp)': 35,
  bmp: 35,
  'comprehensive metabolic panel (cmp)': 55,
  cmp: 55,
  'lipid panel': 40,
  'hemoglobin a1c': 30,
  a1c: 30,
  hba1c: 30,
  tsh: 50,
  'thyroid stimulating hormone (tsh)': 50,
  urinalysis: 25,
  'urine culture': 35,
  'liver function panel': 45,
  'prothrombin time (pt/inr)': 30,
  'vitamin d': 60,
  'iron panel': 40,
  glucose: 20,
  'blood culture': 65,
  'tissue biopsy': 150,
};

export const priceForTest = (name) => {
  const key = (name || '').trim().toLowerCase();
  return TEST_PRICES[key] ?? DEFAULT_TEST_PRICE;
};

export const formatMoney = (value) => `$${(Number(value) || 0).toFixed(2)}`;

// Mirrors BILLING_ROLES in backend/app/dependencies.py (RBAC matrix).
export const CHECKOUT_ROLES = ['cashier', 'billing', 'lab_manager', 'manager'];

export const canCheckout = (role) => CHECKOUT_ROLES.includes((role || '').toLowerCase());
