import { useEffect, useState } from 'react';
import { api } from '../api';
import type { AuthUser, Language } from '../@types';

export function useAuth() {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [language, setLanguage] = useState<Language>('en');
  const [initializing, setInitializing] = useState(true);

  useEffect(() => {
    const token = api.getToken();
    if (!token) {
      setInitializing(false);
      return;
    }
    api
      .me()
      .then((u) => {
        setUser(u);
        setLanguage(u.preferred_language || 'en');
      })
      .catch(() => api.setToken(null))
      .finally(() => setInitializing(false));
  }, []);

  const changeLanguage = async (lang: Language) => {
    setLanguage(lang);
    if (user) {
      try {
        await api.updateLanguage(lang);
      } catch {
        // ignore
      }
    }
  };

  const logout = () => {
    api.setToken(null);
    setUser(null);
  };

  return {
    user,
    setUser,
    language,
    setLanguage,
    initializing,
    changeLanguage,
    logout,
  };
}
