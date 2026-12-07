import { api } from './api';

export const getLowStock = async () => {
  const res = await api.get('/inventory/low-stock');
  return res.data;
};

export const getExpiring = async (days = 30) => {
  const res = await api.get('/inventory/expiring', { params: { days } });
  return res.data;
};

export const getInventory = async (search) => {
  const params = search ? { search } : {};
  const res = await api.get('/inventory', { params });
  return res.data;
};

export const receiveSupplies = async (supplyData) => {
  const res = await api.post('/inventory/receive', supplyData);
  return res.data;
};

export const removeInventoryItem = async (itemId, reason) => {
  const res = await api.delete(`/inventory/${itemId}`, { params: { reason } });
  return res.data;
};

export const lookupLot = async (number) => {
  const res = await api.get('/inventory/lookup', { params: { number } });
  return res.data;
};

// Supply orders (ConOps 6.4.3): lab managers order and cancel; any lab staff
// member books a delivery in.
export const getSupplyOrders = async (status) => {
  const res = await api.get('/inventory/orders', { params: status ? { status } : {} });
  return res.data;
};

export const createSupplyOrder = async (order) => (await api.post('/inventory/orders', order)).data;

export const receiveSupplyOrder = async (orderId, delivery) =>
  (await api.post(`/inventory/orders/${orderId}/receive`, delivery)).data;

export const cancelSupplyOrder = async (orderId) => (await api.post(`/inventory/orders/${orderId}/cancel`)).data;

// ConOps 6.4.5: lab manager records supplies used outside test intake.
export const recordInventoryUse = async (itemId, quantity, reason) =>
  (await api.post(`/inventory/${itemId}/use`, { quantity, reason })).data;
