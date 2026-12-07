import axios from 'axios';

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';

export const api = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    'Content-Type': 'application/json',
  },
});

api.interceptors.request.use((config) => {
  const token = localStorage.getItem('clms_token') || localStorage.getItem('token');
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

// Patient endpoints
export const getPatients = async () => {
  const res = await api.get('/patients');
  return res.data;
};

export const getPatient = async (id) => {
  const res = await api.get(`/patients/${id}`);
  return res.data;
};

export const createPatient = async (patientData) => {
  const res = await api.post('/patients', patientData);
  return res.data;
};

export const updatePatient = async (id, patientData) => {
  const res = await api.put(`/patients/${id}`, patientData);
  return res.data;
};

export const deletePatient = async (id) => {
  const res = await api.delete(`/patients/${id}`);
  return res.data;
};

// Auth endpoints
// Login errors are shown on the sign-in page, so turn them into plain messages:
// the backend's own reason (e.g. "Account temporarily locked. Try again later.")
// rather than "Request failed with status code 423".
export const loginUser = async (email, password) => {
  try {
    const res = await api.post('/auth/login', { email, password });
    return res.data;
  } catch (err) {
    const detail = err.response?.data?.detail;
    if (typeof detail === 'string') throw new Error(detail, { cause: err });
    if (!err.response) {
      throw new Error('Cannot reach the server. Check that the backend is running and try again.', { cause: err });
    }
    throw new Error('Sign in failed. Please try again.', { cause: err });
  }
};

// Records the sign-out in the activity log (ConOps 6.5.1). The token is passed
// explicitly because the caller clears the stored token straight after.
export const logoutUser = async (token) => {
  if (!token) return;
  await api.post('/auth/logout', null, { headers: { Authorization: `Bearer ${token}` } });
};

export const switchRoleAPI = async (role) => {
  const res = await api.post('/auth/switch-role', { role });
  return res.data;
};

export const registerUser = async (userData) => {
  const res = await api.post('/auth/register', userData);
  return res.data;
};

export const unlockUser = async (userId) => {
  const res = await api.post(`/auth/unlock/${userId}`);
  return res.data;
};

export const getMe = async (token, signal) => {
  const headers = {};
  const activeToken = token || localStorage.getItem('clms_token') || localStorage.getItem('token');
  if (activeToken) {
    headers.Authorization = `Bearer ${activeToken}`;
  }
  const res = await api.get('/auth/me', { headers, signal });
  return res.data;
};
