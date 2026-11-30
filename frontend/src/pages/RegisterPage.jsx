import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { AlertCircle, Building2, CheckCircle2, Mic, User } from 'lucide-react';
import { LANGUAGES, useAuth } from '../context/AuthContext';

export default function RegisterPage() {
  const { register } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({
    full_name: '',
    email: '',
    password: '',
    role: 'citizen',
    preferred_language: 'en',
    department: '',
    office_location: '',
    employee_code: '',
    privacy_consent: true,
  });
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');

    const trimmedName = form.full_name.trim();
    const trimmedEmail = form.email.trim();
    if (trimmedName.length < 2) {
      setError('Full name must be at least 2 characters.');
      return;
    }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(trimmedEmail)) {
      setError('Please enter a valid email address.');
      return;
    }
    if (form.password.length < 8) {
      setError('Password must be at least 8 characters long.');
      return;
    }
    if (!form.privacy_consent) {
      setError('Please acknowledge the AI DocMate Privacy Notice to create an account.');
      return;
    }
    if (form.role === 'staff' && (!form.department.trim() || !form.office_location.trim())) {
      setError('Department and office location are required for government staff registration.');
      return;
    }

    setLoading(true);
    try {
      const res = await register(form);
      if (res.user.role === 'staff') {
        navigate('/staff');
      } else {
        navigate('/dashboard');
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#060d1f] flex items-center justify-center px-4 py-10">
      <div className="max-w-lg w-full space-y-6">
        <div className="text-center space-y-2">
          <div className="w-12 h-12 mx-auto rounded-2xl bg-gradient-to-br from-teal-400 to-sky-600 flex items-center justify-center">
            <Mic className="w-6 h-6 text-slate-950" />
          </div>
          <h1 className="text-2xl font-bold text-white">Create AI DocMate Account</h1>
          <p className="text-sm text-slate-400">Select your role and preferred Indian language.</p>
        </div>

        <form onSubmit={handleSubmit} className="glass-card rounded-3xl p-6 sm:p-8 space-y-4">
          {error && (
            <div className="rounded-xl bg-rose-500/10 border border-rose-500/30 px-3.5 py-2.5 text-sm text-rose-200 flex items-center gap-2">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          {/* Account Type */}
          <div className="grid grid-cols-2 gap-3">
            <button
              type="button"
              onClick={() => setForm({ ...form, role: 'citizen' })}
              className={`p-3 rounded-2xl border text-left transition cursor-pointer ${
                form.role === 'citizen'
                  ? 'bg-teal-500/15 border-teal-400 text-white'
                  : 'bg-slate-900/70 border-slate-800 text-slate-400 hover:border-slate-700'
              }`}
            >
              <User className="w-5 h-5 text-teal-400 mb-1" />
              <div className="text-sm font-semibold">Citizen</div>
              <div className="text-[11px] text-slate-400">Personal document & service guidance</div>
            </button>
            <button
              type="button"
              onClick={() => setForm({ ...form, role: 'staff' })}
              className={`p-3 rounded-2xl border text-left transition cursor-pointer ${
                form.role === 'staff'
                  ? 'bg-sky-500/15 border-sky-400 text-white'
                  : 'bg-slate-900/70 border-slate-800 text-slate-400 hover:border-slate-700'
              }`}
            >
              <Building2 className="w-5 h-5 text-sky-400 mb-1" />
              <div className="text-sm font-semibold">Government Staff</div>
              <div className="text-[11px] text-slate-400">Requires admin approval</div>
            </button>
          </div>

          <div className="grid sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">Full Name</label>
              <input
                type="text"
                required
                value={form.full_name}
                onChange={(e) => setForm({ ...form, full_name: e.target.value })}
                className="w-full bg-slate-900/90 border border-slate-700 rounded-xl px-3.5 py-2 text-sm text-white focus:outline-none focus:border-teal-500"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">Preferred Language</label>
              <select
                value={form.preferred_language}
                onChange={(e) => setForm({ ...form, preferred_language: e.target.value })}
                className="w-full bg-slate-900/90 border border-slate-700 rounded-xl px-3.5 py-2 text-sm text-white focus:outline-none focus:border-teal-500"
              >
                {LANGUAGES.map((l) => (
                  <option key={l.code} value={l.code}>
                    {l.name} ({l.native})
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1">Email Address</label>
            <input
              type="email"
              required
              value={form.email}
              onChange={(e) => setForm({ ...form, email: e.target.value })}
              className="w-full bg-slate-900/90 border border-slate-700 rounded-xl px-3.5 py-2 text-sm text-white focus:outline-none focus:border-teal-500"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1">Password (min 8 characters)</label>
            <input
              type="password"
              required
              minLength={8}
              value={form.password}
              onChange={(e) => setForm({ ...form, password: e.target.value })}
              className="w-full bg-slate-900/90 border border-slate-700 rounded-xl px-3.5 py-2 text-sm text-white focus:outline-none focus:border-teal-500"
            />
          </div>

          {form.role === 'staff' && (
            <div className="rounded-2xl bg-sky-500/5 border border-sky-500/25 p-4 space-y-3">
              <div className="text-xs text-sky-300 font-medium">
                Staff Verification Details (Privileges activate only after administrator approval)
              </div>
              <div className="grid sm:grid-cols-2 gap-3">
                <input
                  type="text"
                  required
                  placeholder="Department (e.g., Passport Seva Kendra)"
                  value={form.department}
                  onChange={(e) => setForm({ ...form, department: e.target.value })}
                  className="bg-slate-900/90 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
                />
                <input
                  type="text"
                  required
                  placeholder="Office Location (e.g., Bengaluru)"
                  value={form.office_location}
                  onChange={(e) => setForm({ ...form, office_location: e.target.value })}
                  className="bg-slate-900/90 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
                />
              </div>
              <input
                type="text"
                placeholder="Employee Code (masked in storage)"
                value={form.employee_code}
                onChange={(e) => setForm({ ...form, employee_code: e.target.value })}
                className="w-full bg-slate-900/90 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
              />
            </div>
          )}

          <label className="flex items-start gap-2.5 text-xs text-slate-300 cursor-pointer">
            <input
              type="checkbox"
              checked={form.privacy_consent}
              onChange={(e) => setForm({ ...form, privacy_consent: e.target.checked })}
              className="mt-0.5 accent-teal-500"
            />
            <span>
              I acknowledge the AI DocMate Privacy Notice: my uploaded documents are kept private, sensitive IDs (Aadhaar/PAN/Passport) are masked, and documents are never used for AI model training without explicit consent.
            </span>
          </label>

          <button
            type="submit"
            disabled={loading}
            className="w-full py-2.5 rounded-xl bg-gradient-to-r from-teal-500 to-sky-500 hover:from-teal-400 hover:to-sky-400 text-slate-950 font-semibold text-sm flex items-center justify-center gap-2 transition cursor-pointer disabled:opacity-50"
          >
            <CheckCircle2 className="w-4 h-4" /> {loading ? 'Creating account...' : 'Create Account'}
          </button>

          <p className="text-center text-xs text-slate-400">
            Already have an account?{' '}
            <Link to="/login" className="text-teal-400 hover:underline font-medium">
              Sign in
            </Link>
          </p>
        </form>
      </div>
    </div>
  );
}
