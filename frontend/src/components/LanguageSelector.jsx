import React from 'react';
import { Globe } from 'lucide-react';
import { LANGUAGES, useAuth } from '../context/AuthContext';

export default function LanguageSelector({ compact = false }) {
  const { language, setLanguage } = useAuth();

  return (
    <div className="inline-flex items-center gap-2 rounded-xl bg-slate-900/80 border border-slate-700/70 px-3 py-1.5">
      <Globe className="w-4 h-4 text-teal-400 shrink-0" />
      <select
        aria-label="Select preferred language"
        value={language}
        onChange={(e) => setLanguage(e.target.value)}
        className="bg-transparent text-sm font-medium text-slate-100 focus:outline-none cursor-pointer"
      >
        {LANGUAGES.map((l) => (
          <option key={l.code} value={l.code} className="bg-slate-900 text-slate-100">
            {compact ? l.native : `${l.name} (${l.native})`}
          </option>
        ))}
      </select>
    </div>
  );
}
