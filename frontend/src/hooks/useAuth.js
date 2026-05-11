import { useState, useCallback } from 'react';
import client from '../api/client';

export function useAuth() {
  const [user, setUser] = useState(() => {
    const stored = localStorage.getItem('distlog_user');
    return stored ? JSON.parse(stored) : null;
  });

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const login = useCallback(async (username, password) => {
    setLoading(true);
    setError(null);
    try {
      const res = await client.post('/auth/login', { username, password });
      const { access_token, role } = res.data;
      localStorage.setItem('distlog_token', access_token);
      const userData = { username, role };
      localStorage.setItem('distlog_user', JSON.stringify(userData));
      setUser(userData);
      return true;
    } catch (err) {
      const msg = err.response?.data?.detail || 'Login failed';
      setError(msg);
      return false;
    } finally {
      setLoading(false);
    }
  }, []);

  const logout = useCallback(() => {
    localStorage.removeItem('distlog_token');
    localStorage.removeItem('distlog_user');
    setUser(null);
  }, []);

  const isAuthenticated = !!user;

  return { user, login, logout, loading, error, isAuthenticated };
}
