import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { AlertCircle, ArrowRight, Lock, Mail, Mic, Shield } from 'lucide-react';
import { useAuth } from '../context/AuthContext';

export default function LoginPage() {
  const { login, systemMode } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      const user = await login(email, password);
      if (user.role === 'staff' || user.role === 'admin') {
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

  const fillDemo = (demoEmail, demoPass) => {
    setEmail(demoEmail);
    setPassword(demoPass);
  };

  return (
    <div className="min-h-screen bg-[#060d1f] flex items-center justify-center px-4 py-10">
      <div className="max-w-md w-full space-y-6">
        <div className="text-center space-y-2">
          <div className="w-14 h-14 mx-auto rounded-2xl bg-gradient-to-br from-teal-400 to-sky-600 flex items-center justify-center shadow-xl shadow-teal-500/20">
            <Mic className="w-7 h-7 text-slate-950" />
          </div>
          <h1 className="text-2xl font-bold text-white">Sign in to AI DocMate</h1>
          <p className="text-sm text-slate-400">Your voice. Your documents. Your next step.</p>
        </div>

        {systemMode && systemMode.auth_mode === 'offline' && (
          <div className="glass-card rounded-2xl p-4 border-rose-500/30 bg-rose-500/5 space-y-1.5">
            <div className="text-xs font-semibold text-rose-300 flex items-center gap-1.5">
              <AlertCircle className="w-4 h-4" /> Backend Server Unreachable
            </div>
            <p className="text-xs text-slate-300">
              Cannot connect to the AI DocMate FastAPI backend. Sign in and registration require an active backend server.
            </p>
          </div>
        )}

        {systemMode && systemMode.auth_mode !== 'offline' && !systemMode.supabase_configured && (
          <div className="glass-card rounded-2xl p-4 border-amber-500/30 bg-amber-500/5 space-y-2">
            <div className="text-xs font-semibold text-amber-300 flex items-center gap-1.5">
              <Shield className="w-4 h-4" /> Local Development / Demo Mode Active
            </div>
            <p className="text-xs text-slate-300">
              Supabase credentials are not configured. You can sign up a new account or test with local demo accounts:
            </p>
            <div className="flex flex-wrap gap-2 pt-1">
              <button
                type="button"
                onClick={() => fillDemo('citizen@docmate.in', 'DocMate@123')}
                className="text-xs px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-teal-300 border border-slate-700 cursor-pointer"
              >
                Use Citizen Demo
              </button>
              <button
                type="button"
                onClick={() => fillDemo('staff@docmate.in', 'StaffMate@123')}
                className="text-xs px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-sky-300 border border-slate-700 cursor-pointer"
              >
                Use Approved Staff Demo
              </button>
              <button
                type="button"
                onClick={() => fillDemo('admin@docmate.in', 'AdminMate@123')}
                className="text-xs px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-purple-300 border border-slate-700 cursor-pointer"
              >
                Use Admin Demo
              </button>
            </div>
          </div>
        )}

        <form onSubmit={handleSubmit} className="glass-card rounded-3xl p-6 sm:p-8 space-y-5">
          {error && (
            <div className="rounded-xl bg-rose-500/10 border border-rose-500/30 px-3.5 py-2.5 text-sm text-rose-200 flex items-center gap-2">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1.5">Email Address</label>
            <div className="relative">
              <Mail className="w-4 h-4 text-slate-400 absolute left-3.5 top-3" />
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@example.com"
                className="w-full bg-slate-900/90 border border-slate-700 rounded-xl pl-10 pr-4 py-2.5 text-sm text-white focus:outline-none focus:border-teal-500"
              />
            </div>
          </div>

          <div>
            <div className="flex items-center justify-between mb-1.5">
              <label className="text-xs font-medium text-slate-300">Password</label>
              <Link to="/forgot-password" className="text-xs text-teal-400 hover:underline">
                Forgot password?
              </Link>
            </div>
            <div className="relative">
              <Lock className="w-4 h-4 text-slate-400 absolute left-3.5 top-3" />
              <input
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                className="w-full bg-slate-900/90 border border-slate-700 rounded-xl pl-10 pr-4 py-2.5 text-sm text-white focus:outline-none focus:border-teal-500"
              />
            </div>
          </div>

          <button
            type="submit"
            disabled={loading}
            className="w-full py-2.5 rounded-xl bg-gradient-to-r from-teal-500 to-sky-500 hover:from-teal-400 hover:to-sky-400 text-slate-950 font-semibold text-sm flex items-center justify-center gap-2 transition cursor-pointer disabled:opacity-50"
          >
            {loading ? 'Signing in...' : 'Sign In'} <ArrowRight className="w-4 h-4" />
          </button>

          <p className="text-center text-xs text-slate-400">
            New to AI DocMate?{' '}
            <Link to="/register" className="text-teal-400 hover:underline font-medium">
              Create an account
            </Link>
          </p>
        </form>
      </div>
    </div>
  );
}
