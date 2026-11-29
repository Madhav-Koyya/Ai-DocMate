import React, { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  ExternalLink,
  HelpCircle,
  Printer,
  Upload,
} from 'lucide-react';
import { apiRequest } from '../lib/api';

const PASSPORT_TYPES = [
  { key: 'fresh', title: 'New Passport', desc: 'I have never had an Indian passport before.' },
  { key: 'reissue', title: 'Renew / Update Passport', desc: 'My old passport expired, is full, or needs changes.' },
  { key: 'tatkaal', title: 'Urgent (Tatkaal) Passport', desc: 'I need my passport urgently.' },
  { key: 'minor', title: 'Child Passport (Under 18)', desc: 'Applying for a child below 18 years old.' },
];

export default function PassportJourneyPage() {
  const [searchParams] = useSearchParams();
  const [activeApp, setActiveApp] = useState(null);
  const [step, setStep] = useState(1); // 1: Type, 2: Documents, 3: Details, 4: Next Steps
  const [fieldEdits, setFieldEdits] = useState({});
  const [readinessReport, setReadinessReport] = useState(null);
  const [openAltCode, setOpenAltCode] = useState(null);
  const [loading, setLoading] = useState(true);
  const [savingMsg, setSavingMsg] = useState('');

  const loadApp = async (appId) => {
    const res = await apiRequest(`/api/applications/${appId}`);
    setActiveApp(res.application);
    const edits = {};
    (res.application.form_fields || []).forEach((f) => {
      edits[f.field_key] = f.confirmed_value || f.suggested_value || '';
    });
    setFieldEdits(edits);
  };

  useEffect(() => {
    async function init() {
      try {
        const listRes = await apiRequest('/api/applications');
        const apps = listRes.applications || [];
        const targetId = searchParams.get('appId') || (apps[0] && apps[0].id);
        if (targetId) {
          await loadApp(targetId);
          setStep(2);
        }
      } finally {
        setLoading(false);
      }
    }
    init();
  }, []);

  const chooseTypeAndStart = async (typeKey) => {
    const res = await apiRequest('/api/applications', {
      method: 'POST',
      body: JSON.stringify({
        service_key: 'passport',
        application_type: typeKey,
        applicant_category: typeKey === 'minor' ? 'minor' : 'adult',
      }),
    });
    setActiveApp(res.application);
    const edits = {};
    (res.application.form_fields || []).forEach((f) => {
      edits[f.field_key] = f.confirmed_value || f.suggested_value || '';
    });
    setFieldEdits(edits);
    setStep(2);
  };

  const saveField = async (fieldKey) => {
    if (!activeApp) return;
    const val = (fieldEdits[fieldKey] || '').trim();
    if (!val) return;
    const res = await apiRequest(`/api/applications/${activeApp.id}/form-fields`, {
      method: 'PATCH',
      body: JSON.stringify({ field_key: fieldKey, confirmed_value: val, status: 'confirmed' }),
    });
    setActiveApp(res.application);
    setSavingMsg('Saved!');
    setTimeout(() => setSavingMsg(''), 2000);
  };

  const goToFinalStep = async () => {
    if (!activeApp) return;
    const res = await apiRequest(`/api/applications/${activeApp.id}/readiness-report`);
    setReadinessReport(res.report);
    setStep(4);
  };

  if (loading) return <div className="text-base text-slate-400">Loading your application...</div>;

  const checklist = activeApp?.checklist_evaluation?.checklist || [];
  const schemaMap = {};
  (activeApp?.form_schema || []).forEach((s) => {
    schemaMap[s.field_key] = s;
  });

  return (
    <div className="space-y-6">
      {/* Simple Step Header */}
      <div className="space-y-2 no-print">
        <div className="flex items-center justify-between">
          <h1 className="text-2xl sm:text-3xl font-bold text-white">My Passport Application</h1>
          {activeApp && (
            <button
              type="button"
              onClick={() => setStep(1)}
              className="text-xs px-3 py-1.5 rounded-xl bg-slate-800 text-slate-300 hover:text-white cursor-pointer"
            >
              Change Type
            </button>
          )}
        </div>

        {activeApp && (
          <div className="space-y-1.5">
            <div className="text-sm text-teal-300 font-medium">
              Step {step} of 4:{' '}
              {step === 1
                ? 'Choose Passport Type'
                : step === 2
                ? 'Check Your Documents'
                : step === 3
                ? 'Review Your Details'
                : 'Your Next Steps'}
            </div>
            <div className="w-full h-2 bg-slate-800 rounded-full overflow-hidden">
              <div className="h-full bg-teal-400 transition-all" style={{ width: `${(step / 4) * 100}%` }} />
            </div>
          </div>
        )}
      </div>

      {/* STEP 1: Choose Passport Type */}
      {step === 1 && (
        <div className="space-y-4">
          <p className="text-base text-slate-300">What kind of passport help do you need?</p>
          <div className="grid sm:grid-cols-2 gap-4">
            {PASSPORT_TYPES.map((t) => (
              <button
                key={t.key}
                type="button"
                onClick={() => chooseTypeAndStart(t.key)}
                className="glass-card rounded-3xl p-6 text-left hover:border-teal-400 transition cursor-pointer space-y-1.5"
              >
                <div className="text-lg font-bold text-white">{t.title}</div>
                <div className="text-sm text-slate-300">{t.desc}</div>
              </button>
            ))}
          </div>
        </div>
      )}

      {/* STEP 2: Check Your Documents */}
      {step === 2 && activeApp && (
        <div className="space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-base text-slate-300">
              Here are the documents needed for your{' '}
              <strong className="text-white capitalize">{activeApp.application_type}</strong> passport:
            </p>
            <Link
              to="/vault"
              className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-teal-500 hover:bg-teal-400 text-slate-950 font-semibold text-sm"
            >
              <Upload className="w-4 h-4" /> Upload a Document
            </Link>
          </div>

          <div className="space-y-4">
            {checklist.map((item) => {
              const isReady = item.match_status === 'available';
              const needsConfirm = item.match_status === 'needs_user_confirmation';
              return (
                <div key={item.requirement_code} className="glass-card rounded-3xl p-5 sm:p-6 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="text-lg font-semibold text-white">{item.document_name}</div>
                    <span
                      className={`text-xs px-3 py-1 rounded-full font-semibold ${
                        isReady
                          ? 'bg-emerald-500/20 text-emerald-300'
                          : needsConfirm
                          ? 'bg-amber-500/20 text-amber-300'
                          : 'bg-rose-500/20 text-rose-300'
                      }`}
                    >
                      {isReady ? 'Ready' : needsConfirm ? 'Please Confirm in My Documents' : 'Not Uploaded Yet'}
                    </span>
                  </div>

                  <p className="text-sm text-slate-300">{item.why_required}</p>

                  {!isReady && item.alternatives && item.alternatives.length > 0 && (
                    <div>
                      <button
                        type="button"
                        onClick={() =>
                          setOpenAltCode(openAltCode === item.requirement_code ? null : item.requirement_code)
                        }
                        className="inline-flex items-center gap-1.5 text-sm text-sky-300 hover:underline cursor-pointer"
                      >
                        <HelpCircle className="w-4 h-4" />
                        {openAltCode === item.requirement_code ? 'Hide other options' : "I don't have this — see other options"}
                      </button>

                      {openAltCode === item.requirement_code && (
                        <div className="mt-3 rounded-2xl bg-slate-900/90 border border-slate-800 p-4 space-y-2 text-sm text-slate-200">
                          <div className="font-semibold text-teal-300">You can use any of these instead:</div>
                          {item.alternatives.map((alt) => (
                            <div key={alt.label}>
                              • <strong>{alt.label}</strong> — {alt.condition}
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  )}
                </div>
              );
            })}
          </div>

          <div className="flex justify-end pt-2">
            <button
              type="button"
              onClick={() => setStep(3)}
              className="inline-flex items-center gap-2 px-6 py-3.5 rounded-2xl bg-teal-500 hover:bg-teal-400 text-slate-950 font-semibold text-base cursor-pointer"
            >
              Next: Review Your Details <ArrowRight className="w-5 h-5" />
            </button>
          </div>
        </div>
      )}

      {/* STEP 3: Review Your Details */}
      {step === 3 && activeApp && (
        <div className="space-y-5">
          <div className="flex items-center justify-between">
            <p className="text-base text-slate-300">
              Check your details below. This helps you prepare before filling the official government website.
            </p>
            {savingMsg && <span className="text-sm text-emerald-300 font-medium">{savingMsg}</span>}
          </div>

          <div className="space-y-4">
            {(activeApp.form_fields || []).map((field) => (
              <div key={field.field_key} className="glass-card rounded-2xl p-5 space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <label className="text-base font-semibold text-white">{field.field_label}</label>
                  {field.status === 'confirmed' && (
                    <span className="text-xs text-emerald-300 flex items-center gap-1">
                      <CheckCircle2 className="w-4 h-4" /> Confirmed
                    </span>
                  )}
                </div>

                {schemaMap[field.field_key]?.plain_explanation && (
                  <p className="text-xs text-slate-400">{schemaMap[field.field_key].plain_explanation}</p>
                )}

                <div className="flex gap-2 pt-1">
                  <input
                    type="text"
                    value={fieldEdits[field.field_key] || ''}
                    onChange={(e) => setFieldEdits({ ...fieldEdits, [field.field_key]: e.target.value })}
                    placeholder="Type here..."
                    className="flex-1 bg-slate-900 border border-slate-700 rounded-xl px-4 py-2.5 text-base text-white focus:outline-none focus:border-teal-400"
                  />
                  <button
                    type="button"
                    onClick={() => saveField(field.field_key)}
                    className="px-4 py-2.5 rounded-xl bg-teal-500/20 hover:bg-teal-500/30 text-teal-300 font-semibold text-sm cursor-pointer"
                  >
                    Save
                  </button>
                </div>
              </div>
            ))}
          </div>

          <div className="flex items-center justify-between pt-2">
            <button
              type="button"
              onClick={() => setStep(2)}
              className="inline-flex items-center gap-2 px-5 py-3 rounded-2xl bg-slate-800 text-white text-sm font-medium cursor-pointer"
            >
              <ArrowLeft className="w-4 h-4" /> Back
            </button>
            <button
              type="button"
              onClick={goToFinalStep}
              className="inline-flex items-center gap-2 px-6 py-3.5 rounded-2xl bg-teal-500 hover:bg-teal-400 text-slate-950 font-semibold text-base cursor-pointer"
            >
              Next: See Final Steps <ArrowRight className="w-5 h-5" />
            </button>
          </div>
        </div>
      )}

      {/* STEP 4: Final Readiness & Simple Submission Steps */}
      {step === 4 && readinessReport && (
        <div className="glass-card rounded-3xl p-6 sm:p-8 space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-xl font-bold text-white flex items-center gap-2">
              <CheckCircle2 className="w-6 h-6 text-teal-400" /> Your Simple Next Steps
            </h2>
            <button
              type="button"
              onClick={() => window.print()}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-slate-800 text-sm text-white no-print cursor-pointer"
            >
              <Printer className="w-4 h-4" /> Print Summary
            </button>
          </div>

          <div className="space-y-3 text-base text-slate-200">
            {readinessReport.official_submission_steps.map((s) => (
              <div key={s} className="p-3 rounded-xl bg-slate-900/70 border border-slate-800">
                {s}
              </div>
            ))}
          </div>

          <div className="pt-2 flex flex-wrap items-center justify-between gap-4 no-print">
            <button
              type="button"
              onClick={() => setStep(3)}
              className="inline-flex items-center gap-2 px-5 py-3 rounded-2xl bg-slate-800 text-white text-sm font-medium cursor-pointer"
            >
              <ArrowLeft className="w-4 h-4" /> Back to Details
            </button>
            <a
              href="https://www.passportindia.gov.in/"
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-2 px-6 py-3.5 rounded-2xl bg-sky-500 hover:bg-sky-400 text-slate-950 font-semibold text-base"
            >
              Open Official Passport Website <ExternalLink className="w-5 h-5" />
            </a>
          </div>

          <p className="text-xs text-slate-400 pt-2 border-t border-slate-800">{readinessReport.disclaimer}</p>
        </div>
      )}
    </div>
  );
}
