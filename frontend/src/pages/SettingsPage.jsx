import React, { useState } from 'react';
import { CheckCircle2, Globe, Lock, Server, Shield } from 'lucide-react';
import { LANGUAGES, useAuth } from '../context/AuthContext';
import { apiRequest } from '../lib/api';

export default function SettingsPage() {
  const { user, setUser, language, setLanguage, systemMode } = useAuth();
  const [fullName, setFullName] = useState(user?.full_name || '');
  const [saved, setSaved] = useState(false);

  const handleSave = async (e) => {
    e.preventDefault();
    const res = await apiRequest('/api/auth/me', {
      method: 'PATCH',
      body: JSON.stringify({ full_name: fullName, preferred_language: language }),
    });
    setUser(res.user);
    setSaved(true);
    setTimeout(() => setSaved(false), 3000);
  };

  return (
    <div className="max-w-3xl mx-auto space-y-6">
      <h1 className="text-2xl font-bold text-white">Settings, Language & Privacy</h1>

      <form onSubmit={handleSave} className="glass-card rounded-3xl p-6 space-y-4">
        <h2 className="text-base font-semibold text-white flex items-center gap-2">
          <Globe className="w-4 h-4 text-teal-400" /> Profile & Language Preferences
        </h2>

        <div className="grid sm:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs text-slate-300 mb-1">Full Name</label>
            <input
              type="text"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              className="w-full bg-slate-900 border border-slate-700 rounded-xl px-3.5 py-2 text-sm text-white"
            />
          </div>
          <div>
            <label className="block text-xs text-slate-300 mb-1">Preferred AI Voice & UI Language</label>
            <select
              value={language}
              onChange={(e) => setLanguage(e.target.value)}
              className="w-full bg-slate-900 border border-slate-700 rounded-xl px-3.5 py-2 text-sm text-white"
            >
              {LANGUAGES.map((l) => (
                <option key={l.code} value={l.code}>
                  {l.name} ({l.native})
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="flex items-center gap-3">
          <button type="submit" className="px-4 py-2 rounded-xl bg-teal-500 hover:bg-teal-400 text-slate-950 font-semibold text-xs cursor-pointer">
            Save Preferences
          </button>
          {saved && (
            <span className="text-xs text-emerald-300 flex items-center gap-1">
              <CheckCircle2 className="w-4 h-4" /> Saved
            </span>
          )}
        </div>
      </form>

      <div className="glass-card rounded-3xl p-6 space-y-3">
        <h2 className="text-base font-semibold text-white flex items-center gap-2">
          <Server className="w-4 h-4 text-sky-400" /> Integration & Provider Status
        </h2>
        <div className="grid sm:grid-cols-3 gap-3 text-xs">
          <div className="rounded-xl bg-slate-900/80 border border-slate-800 p-3">
            <div className="text-slate-400">Database & Auth</div>
            <div className="font-semibold text-white mt-0.5">
              {systemMode?.supabase_configured ? 'Supabase Connected' : 'Local Dev/Demo SQLite'}
            </div>
          </div>
          <div className="rounded-xl bg-slate-900/80 border border-slate-800 p-3">
            <div className="text-slate-400">Voice (ASR / TTS)</div>
            <div className="font-semibold text-white mt-0.5">
              {systemMode?.bhashini_configured ? 'BHASHINI Dhruva' : 'Browser Web Speech Fallback'}
            </div>
          </div>
          <div className="rounded-xl bg-slate-900/80 border border-slate-800 p-3">
            <div className="text-slate-400">AI Reasoning Engine</div>
            <div className="font-semibold text-white mt-0.5 capitalize">
              {systemMode?.llm_provider?.replace(/_/g, ' ') || 'Grounded RAG'}
            </div>
          </div>
        </div>
      </div>

      <div className="glass-card rounded-3xl p-6 space-y-2">
        <h2 className="text-base font-semibold text-white flex items-center gap-2">
          <Shield className="w-4 h-4 text-teal-400" /> Privacy & Security Notice
        </h2>
        <ul className="text-xs text-slate-300 space-y-1.5 list-disc pl-5">
          <li>All uploaded documents are stored in private storage with strict owner-only access checks.</li>
          <li>Aadhaar, PAN, and Passport numbers are masked (e.g., XXXX-XXXX-1234) in extracted fields, UI, and logs.</li>
          <li>AI DocMate never requests your passwords or OTPs and never auto-submits government applications.</li>
          <li>Your personal documents are never used for AI model training without explicit informed consent.</li>
        </ul>
      </div>
    </div>
  );
}
