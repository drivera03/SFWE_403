/* eslint-disable react-refresh/only-export-components */
import { createContext, useContext, useCallback, useEffect, useMemo, useState } from 'react';
import { loginUser, logoutUser, getMe, switchRoleAPI } from '../services/api';

export const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [currentUser, setCurrentUser] = useState(() => {
    const saved = localStorage.getItem('clms_user');
    return saved ? JSON.parse(saved) : null;
  });

  const [token, setToken] = useState(() => localStorage.getItem('clms_token') || localStorage.getItem('token') || '');
  const [loading, setLoading] = useState(() => !!(localStorage.getItem('clms_token') || localStorage.getItem('token')));

  const isAuthenticated = !!currentUser;

  useEffect(() => {
    if (currentUser) {
      localStorage.setItem('clms_user', JSON.stringify(currentUser));
    } else {
      localStorage.removeItem('clms_user');
    }
  }, [currentUser]);

  useEffect(() => {
    if (token) {
      localStorage.setItem('clms_token', token);
      localStorage.setItem('token', token);
    } else {
      localStorage.removeItem('clms_token');
      localStorage.removeItem('token');
    }
  }, [token]);

  // On page load, use the saved token to restore the session
  useEffect(() => {
    const savedToken = localStorage.getItem('clms_token') || localStorage.getItem('token');
    if (!savedToken) {
      return;
    }

    const controller = new AbortController();
    getMe(savedToken, controller.signal)
      .then((me) => {
        if (!controller.signal.aborted) setCurrentUser(me);
      })
      .catch((err) => {
        // React StrictMode cancels the first restoration request on mount.
        // Axios reports this as CanceledError rather than AbortError.
        if (controller.signal.aborted || err.code === 'ERR_CANCELED') return;
        // expired or invalid token
        setCurrentUser(null);
        setToken('');
        localStorage.removeItem('clms_user');
        localStorage.removeItem('clms_token');
        localStorage.removeItem('token');
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });

    return () => controller.abort();
  }, []);

  // ConOps 6.1.5: only a specimen collector or lab manager may remove a patient
  const canDeletePatient = useCallback(() => {
    return ['lab_manager', 'specimen_collector'].includes(currentUser?.role);
  }, [currentUser]);

  // Testing aid for lab managers: act as another staff role. The backend issues
  // a token for that role (the account itself is unchanged), and the profile is
  // reloaded from /auth/me so the UI always matches what the server enforces.
  const switchRole = useCallback(async (role) => {
    try {
      const data = await switchRoleAPI(role);
      if (!data?.access_token) return;
      setToken(data.access_token);
      localStorage.setItem('clms_token', data.access_token);
      localStorage.setItem('token', data.access_token);
      setCurrentUser(await getMe(data.access_token));
    } catch (err) {
      console.warn('Role switch refused:', err.response?.data?.detail || err.message);
    }
  }, []);

  // Reloads the profile from the server, e.g. after the first-login password change.
  const refreshUser = useCallback(async () => {
    const me = await getMe();
    setCurrentUser(me);
    return me;
  }, []);

  const login = useCallback(async (email, password) => {
    const data = await loginUser(email, password);
    setToken(data.access_token);
    localStorage.setItem('clms_token', data.access_token);
    localStorage.setItem('token', data.access_token);
    try {
      const me = await getMe(data.access_token);
      setCurrentUser(me);
      return me;
    } catch (err) {
      setCurrentUser(null);
      setToken('');
      localStorage.removeItem('clms_user');
      localStorage.removeItem('clms_token');
      localStorage.removeItem('token');
      throw err;
    }
  }, []);

  const logout = useCallback(() => {
    // Best effort: signing out locally must not wait on, or fail with, the server.
    logoutUser(localStorage.getItem('clms_token') || localStorage.getItem('token')).catch(() => {});
    setCurrentUser(null);
    setToken('');
    localStorage.removeItem('clms_user');
    localStorage.removeItem('clms_token');
    localStorage.removeItem('token');
  }, []);

  const value = useMemo(
    () => ({
      user: currentUser,
      currentUser,
      setCurrentUser,
      token,
      setToken,
      loading,
      isAuthenticated,
      canDeletePatient,
      switchRole,
      refreshUser,
      login,
      logout,
    }),
    [currentUser, token, loading, isAuthenticated, canDeletePatient, switchRole, refreshUser, login, logout]
  );

  return (
    <AuthContext.Provider value={value}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
}
