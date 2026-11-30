import React, { createContext, useContext, useEffect, useState } from 'react';
import { apiRequest, getToken, setToken } from '../lib/api';

const AuthContext = createContext(null);

export const LANGUAGES = [
  { code: 'en', name: 'English', native: 'English', speechLocale: 'en-IN' },
  { code: 'hi', name: 'Hindi', native: 'हिन्दी', speechLocale: 'hi-IN' },
  { code: 'te', name: 'Telugu', native: 'తెలుగు', speechLocale: 'te-IN' },
  { code: 'kn', name: 'Kannada', native: 'ಕನ್ನಡ', speechLocale: 'kn-IN' },
  { code: 'ta', name: 'Tamil', native: 'தமிழ்', speechLocale: 'ta-IN' },
  { code: 'ml', name: 'Malayalam', native: 'മലയാളം', speechLocale: 'ml-IN' },
  { code: 'bn', name: 'Bengali', native: 'বাংলা', speechLocale: 'bn-IN' },
  { code: 'mr', name: 'Marathi', native: 'मराठी', speechLocale: 'mr-IN' },
  { code: 'gu', name: 'Gujarati', native: 'ગુજરાતી', speechLocale: 'gu-IN' },
  { code: 'pa', name: 'Punjabi', native: 'ਪੰਜਾਬੀ', speechLocale: 'pa-IN' },
  { code: 'ur', name: 'Urdu', native: 'اردو', speechLocale: 'ur-IN' },
  { code: 'or', name: 'Odia', native: 'ଓଡ଼ିଆ', speechLocale: 'or-IN' },
  { code: 'as', name: 'Assamese', native: 'অসমীয়া', speechLocale: 'as-IN' },
];

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [systemMode, setSystemMode] = useState(null);
  const [loading, setLoading] = useState(true);
  const [language, setLanguage] = useState(() => localStorage.getItem('docmate_lang') || 'en');

  useEffect(() => {
    localStorage.setItem('docmate_lang', language);
  }, [language]);

  useEffect(() => {
    async function bootstrap() {
      try {
        const mode = await apiRequest('/api/auth/mode');
        setSystemMode(mode);
      } catch {
        setSystemMode({ auth_mode: 'offline', supabase_configured: false, bhashini_configured: false, llm_provider: 'unknown' });
      }

      if (getToken()) {
        try {
          const data = await apiRequest('/api/auth/me');
          setUser(data.user);
          if (data.user?.preferred_language) {
            setLanguage(data.user.preferred_language);
          }
        } catch {
          setToken(null);
          setUser(null);
        }
      }
      setLoading(false);
    }
    bootstrap();

    const handleUnauthorized = () => {
      setToken(null);
      setUser(null);
    };
    window.addEventListener('docmate:unauthorized', handleUnauthorized);
    return () => window.removeEventListener('docmate:unauthorized', handleUnauthorized);
  }, []);

  const login = async (email, password) => {
    const data = await apiRequest('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email: email.trim(), password }),
    });
    setToken(data.access_token);
    setUser(data.user);
    if (data.user?.preferred_language) {
      setLanguage(data.user.preferred_language);
    }
    return data.user;
  };

  const register = async (payload) => {
    const data = await apiRequest('/api/auth/register', {
      method: 'POST',
      body: JSON.stringify({
        ...payload,
        email: payload.email.trim(),
        full_name: payload.full_name.trim(),
      }),
    });
    setToken(data.access_token);
    setUser(data.user);
    return data;
  };

  const updateLanguage = async (langCode) => {
    setLanguage(langCode);
    if (user) {
      try {
        const data = await apiRequest('/api/auth/me', {
          method: 'PATCH',
          body: JSON.stringify({ preferred_language: langCode }),
        });
        setUser(data.user);
      } catch {
        // Keep local language preference even if offline
      }
    }
  };

  const signout = async () => {
    try {
      await apiRequest('/api/auth/signout', { method: 'POST' });
    } catch {
      // Ignore network errors on signout
    }
    setToken(null);
    setUser(null);
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        setUser,
        systemMode,
        loading,
        language,
        setLanguage: updateLanguage,
        login,
        register,
        signout,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  return useContext(AuthContext);
}
