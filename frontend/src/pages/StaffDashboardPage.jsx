import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  Building2,
  CheckCircle2,
  ExternalLink,
  Printer,
  Search,
  Send,
  ShieldAlert,
  ShieldCheck,
  UserCheck,
} from 'lucide-react';
import { LANGUAGES, useAuth } from '../context/AuthContext';
import { apiRequest } from '../lib/api';

export default function StaffDashboardPage() {
  const { user, language } = useAuth();
  const [overview, setOverview] = useState(null);
  const [staffList, setStaffList] = useState([]);
  const [searchQuery, setSearchQuery] = useState('');
  const [searchResults, setSearchResults] = useState([]);
  const [citizenQuery, setCitizenQuery] = useState('');
  const [appType, setAppType] = useState('fresh');
  const [selectedAppId, setSelectedAppId] = useState('');
  const [guidanceResult, setGuidanceResult] = useState(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);

  const isAdmin = user?.role === 'admin';
  const isApprovedStaff = isAdmin || user?.staff_profile?.approval_status === 'approved';

  const loadData = async () => {
    setLoading(true);
    try {
      if (isApprovedStaff) {
        const ov = await apiRequest('/api/staff/overview');
        setOverview(ov);
      }
      if (isAdmin) {
        const st = await apiRequest('/api/auth/staff/list');
        setStaffList(st.staff || []);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, [user]);

  const handleSearch = async (e) => {
    e.preventDefault();
    if (!searchQuery.trim()) return;
    try {
      const res = await apiRequest(`/api/knowledge/search?q=${encodeURIComponent(searchQuery)}`);
      setSearchResults(res.results || []);
    } catch (err) {
      setError(err.message);
    }
  };

  const handleGenerateGuidance = async (e) => {
    e.preventDefault();
    if (!citizenQuery.trim()) return;
    setError('');
    try {
      const res = await apiRequest('/api/staff/guidance', {
        method: 'POST',
        body: JSON.stringify({
          citizen_query: citizenQuery,
          language,
          service_key: 'passport',
          application_type: appType,
          application_id: selectedAppId || null,
        }),
      });
      setGuidanceResult(res);
    } catch (err) {
      setError(err.message);
    }
  };

  const handleEscalate = async (appId) => {
    try {
      const res = await apiRequest(`/api/staff/applications/${appId}/escalate`, { method: 'POST' });
      alert(res.message);
      await loadData();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleStaffApproval = async (staffUserId, status) => {
    try {
      await apiRequest(`/api/auth/staff/${staffUserId}/approve`, {
        method: 'POST',
        body: JSON.stringify({ approval_status: status }),
      });
      await loadData();
    } catch (err) {
      setError(err.message);
    }
  };

  if (loading) return <div className="text-sm text-slate-400">Loading Staff Console...</div>;

  if (!isApprovedStaff) {
    return (
      <div className="max-w-xl mx-auto glass-card rounded-3xl p-8 text-center space-y-4 mt-8">
        <ShieldAlert className="w-12 h-12 text-amber-400 mx-auto" />
        <h1 className="text-xl font-bold text-white">Staff Account Pending Approval</h1>
        <p className="text-sm text-slate-300">
          Your government staff account (<strong>{user?.staff_profile?.department}</strong> — {user?.staff_profile?.office_location}) is currently{' '}
          <span className="text-amber-300 font-semibold uppercase">{user?.staff_profile?.approval_status || 'pending'}</span>.
        </p>
        <p className="text-xs text-slate-400">
          For security, staff privileges are not granted automatically at signup. An administrator must approve your account before you can access staff tools or consented citizen cases.
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Staff Overview Header */}
      <div className="glass-card rounded-3xl p-6 flex flex-wrap items-center justify-between gap-4 no-print">
        <div>
          <h1 className="text-2xl font-bold text-white flex items-center gap-2">
            <ShieldCheck className="w-6 h-6 text-sky-400" /> Government Staff Guidance Console
          </h1>
          <p className="text-xs text-slate-400 mt-1">
            {overview?.staff_profile
              ? `${overview.staff_profile.department} • ${overview.staff_profile.office_location}`
              : 'System Administrator Console'}{' '}
            • Powered by the central AI DocMate Intelligence Engine
          </p>
        </div>
        <div className="flex items-center gap-3 text-xs">
          <div className="px-3 py-1.5 rounded-xl bg-slate-900 border border-slate-800 text-slate-300">
            Consented Cases: <strong className="text-teal-300">{overview?.consented_cases?.length || 0}</strong>
          </div>
          <div className="px-3 py-1.5 rounded-xl bg-slate-900 border border-slate-800 text-slate-300">
            Verified Sources: <strong className="text-sky-300">{overview?.official_sources_count || 0}</strong>
          </div>
        </div>
      </div>

      {error && (
        <div className="rounded-xl bg-rose-500/10 border border-rose-500/30 p-3 text-sm text-rose-200 flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 shrink-0" /> {error}
        </div>
      )}

      {/* Admin Staff Approval Panel */}
      {isAdmin && (
        <section className="glass-card rounded-3xl p-6 space-y-4 no-print">
          <h2 className="text-base font-bold text-white flex items-center gap-2">
            <UserCheck className="w-5 h-5 text-purple-400" /> Staff Approval Queue (Admin)
          </h2>
          <div className="space-y-2">
            {staffList.map((s) => (
              <div key={s.id} className="rounded-2xl bg-slate-900/80 border border-slate-800 p-3.5 flex flex-wrap items-center justify-between gap-3">
                <div>
                  <div className="text-sm font-semibold text-white">
                    {s.full_name} <span className="text-xs text-slate-400">({s.email})</span>
                  </div>
                  <div className="text-xs text-slate-400">
                    {s.department} • {s.office_location} • Code: {s.employee_code_masked}
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <span
                    className={`text-xs px-2.5 py-0.5 rounded-full capitalize ${
                      s.approval_status === 'approved'
                        ? 'bg-emerald-500/15 text-emerald-300'
                        : s.approval_status === 'rejected'
                        ? 'bg-rose-500/15 text-rose-300'
                        : 'bg-amber-500/15 text-amber-300'
                    }`}
                  >
                    {s.approval_status}
                  </span>
                  {s.approval_status !== 'approved' && (
                    <button
                      onClick={() => handleStaffApproval(s.user_id, 'approved')}
                      className="text-xs px-3 py-1 rounded-lg bg-emerald-500/20 text-emerald-300 hover:bg-emerald-500/30 cursor-pointer"
                    >
                      Approve
                    </button>
                  )}
                  {s.approval_status !== 'rejected' && (
                    <button
                      onClick={() => handleStaffApproval(s.user_id, 'rejected')}
                      className="text-xs px-3 py-1 rounded-lg bg-rose-500/15 text-rose-300 hover:bg-rose-500/25 cursor-pointer"
                    >
                      Reject
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      <div className="grid lg:grid-cols-2 gap-6">
        {/* Staff Multilingual Guidance Generator */}
        <section className="glass-card rounded-3xl p-6 space-y-4">
          <h2 className="text-base font-bold text-white flex items-center gap-2">
            <Building2 className="w-5 h-5 text-teal-400" /> Citizen Guidance Session & Printable Report
          </h2>
          <form onSubmit={handleGenerateGuidance} className="space-y-3 no-print">
            <div className="grid grid-cols-2 gap-3">
              <select
                value={appType}
                onChange={(e) => setAppType(e.target.value)}
                className="bg-slate-900 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
              >
                <option value="fresh">Fresh Passport</option>
                <option value="reissue">Re-issue Passport</option>
                <option value="tatkaal">Tatkaal Passport</option>
                <option value="minor">Minor Passport</option>
              </select>
              <select
                value={selectedAppId}
                onChange={(e) => setSelectedAppId(e.target.value)}
                className="bg-slate-900 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
              >
                <option value="">General Citizen Session (No Vault)</option>
                {(overview?.consented_cases || []).map((c) => (
                  <option key={c.id} value={c.id}>
                    Consented: {c.citizen_name} ({c.application_type})
                  </option>
                ))}
              </select>
            </div>

            <textarea
              rows={3}
              value={citizenQuery}
              onChange={(e) => setCitizenQuery(e.target.value)}
              placeholder={`Describe the citizen's situation in ${LANGUAGES.find((l) => l.code === language)?.name || 'English'}...`}
              className="w-full bg-slate-900 border border-slate-700 rounded-xl px-3.5 py-2.5 text-sm text-white"
            />
            <button
              type="submit"
              className="px-4 py-2 rounded-xl bg-teal-500 hover:bg-teal-400 text-slate-950 font-semibold text-xs inline-flex items-center gap-1.5 cursor-pointer"
            >
              <Send className="w-3.5 h-3.5" /> Generate Guidance & Checklist
            </button>
          </form>

          {guidanceResult && (
            <div className="rounded-2xl bg-slate-900/90 border border-slate-800 p-4 space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold text-teal-300">Official Staff Guidance Report</span>
                <button
                  type="button"
                  onClick={() => window.print()}
                  className="inline-flex items-center gap-1 text-xs px-2.5 py-1 rounded-lg bg-slate-800 text-slate-200 no-print cursor-pointer"
                >
                  <Printer className="w-3.5 h-3.5" /> Print
                </button>
              </div>
              <div className="text-xs text-slate-200 whitespace-pre-line leading-relaxed">{guidanceResult.guidance}</div>
              {guidanceResult.citations?.length > 0 && (
                <div className="pt-2 border-t border-slate-800 space-y-1">
                  {guidanceResult.citations.map((c) => (
                    <a
                      key={c.id}
                      href={c.official_url}
                      target="_blank"
                      rel="noreferrer"
                      className="flex items-center gap-1 text-[11px] text-sky-400 hover:underline"
                    >
                      {c.title} ({c.last_verified_date}) <ExternalLink className="w-3 h-3" />
                    </a>
                  ))}
                </div>
              )}
            </div>
          )}
        </section>

        {/* Procedure Search & Consented Cases */}
        <div className="space-y-6 no-print">
          <section className="glass-card rounded-3xl p-6 space-y-3">
            <h2 className="text-base font-bold text-white flex items-center gap-2">
              <Search className="w-4 h-4 text-sky-400" /> Official Procedure Search
            </h2>
            <form onSubmit={handleSearch} className="flex gap-2">
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search Tatkaal, Non-ECR, Minor Annexure D, Re-issue..."
                className="flex-1 bg-slate-900 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
              />
              <button type="submit" className="px-4 py-2 rounded-xl bg-sky-500 text-slate-950 font-semibold text-xs cursor-pointer">
                Search
              </button>
            </form>
            <div className="space-y-2 max-h-60 overflow-y-auto">
              {searchResults.map((r, i) => (
                <div key={i} className="rounded-xl bg-slate-900/80 border border-slate-800 p-3 text-xs space-y-1">
                  <div className="font-semibold text-teal-300">{r.source?.title}</div>
                  <div className="text-slate-200">{r.text}</div>
                  <div className="text-[11px] text-slate-400">
                    Authority: {r.source?.authority} • Verified: {r.source?.last_verified_date}
                  </div>
                </div>
              ))}
            </div>
          </section>

          <section className="glass-card rounded-3xl p-6 space-y-3">
            <h2 className="text-base font-bold text-white">Consented Citizen Cases</h2>
            <p className="text-xs text-slate-400">
              Only applications where the citizen explicitly granted consent appear here.
            </p>
            {(overview?.consented_cases || []).length === 0 ? (
              <div className="text-xs text-slate-500">No active consented citizen cases.</div>
            ) : (
              <div className="space-y-2">
                {overview.consented_cases.map((c) => (
                  <div key={c.id} className="rounded-xl bg-slate-900/80 border border-slate-800 p-3 flex items-center justify-between gap-2">
                    <div className="text-xs">
                      <div className="font-semibold text-white">{c.citizen_name}</div>
                      <div className="text-slate-400 capitalize">
                        {c.service_key} ({c.application_type}) • {c.readiness_score}% Ready • Status: {c.status}
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={() => handleEscalate(c.id)}
                      className="text-xs px-3 py-1.5 rounded-lg bg-amber-500/15 text-amber-300 hover:bg-amber-500/25 cursor-pointer"
                    >
                      Escalate to Officer
                    </button>
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>
      </div>
    </div>
  );
}
