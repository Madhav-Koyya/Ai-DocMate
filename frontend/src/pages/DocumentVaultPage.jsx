import React, { useEffect, useRef, useState } from 'react';
import {
  AlertCircle,
  Camera,
  CheckCircle2,
  Eye,
  FileSearch,
  FileText,
  Lock,
  RefreshCw,
  Square,
  Trash2,
  UploadCloud,
  Volume2,
  X,
} from 'lucide-react';
import { LANGUAGES, useAuth } from '../context/AuthContext';
import { apiRequest, getToken } from '../lib/api';

const DOC_CATEGORIES = [
  { value: 'aadhaar', label: 'Aadhaar Card' },
  { value: 'pan', label: 'PAN Card' },
  { value: 'passport', label: 'Passport' },
  { value: 'driving_licence', label: 'Driving Licence' },
  { value: 'voter_id', label: 'Voter ID' },
  { value: 'birth_certificate', label: 'Birth Certificate' },
  { value: 'educational_certificate', label: 'School / 10th Certificate' },
  { value: 'bank_statement', label: 'Bank Passbook / Statement' },
  { value: 'address_proof', label: 'Electricity / Water / Gas Bill' },
  { value: 'income_certificate', label: 'Income Certificate' },
  { value: 'caste_certificate', label: 'Caste Certificate' },
  { value: 'other', label: 'Other Document' },
];

function explainDocumentPlainly(category) {
  switch (category) {
    case 'aadhaar':
      return 'This looks like an Aadhaar Card. It can be used as Address Proof and Date of Birth Proof for a passport.';
    case 'pan':
      return 'This looks like a PAN Card. It can help prove Date of Birth or Identity, but it cannot be used as Address Proof.';
    case 'birth_certificate':
      return 'This looks like a Birth Certificate. It is accepted as Proof of Date of Birth.';
    case 'educational_certificate':
      return 'This looks like an Educational Certificate. It can be used for Date of Birth and Non-ECR eligibility.';
    case 'bank_statement':
      return 'This looks like a Bank Passbook or Statement. A running bank photo passbook is accepted as Address Proof.';
    case 'address_proof':
      return 'This looks like a Utility Bill or Address Proof. It may satisfy your Present Address requirement.';
    case 'voter_id':
      return 'This looks like a Voter ID. It is accepted as Present Address Proof.';
    case 'passport':
      return 'This looks like an existing Passport. Keep it ready for passport renewal.';
    default:
      return 'We could not tell which document this is. Please choose the document type below or tap Scan My Form.';
  }
}

export default function DocumentVaultPage() {
  const { language } = useAuth();
  const [documents, setDocuments] = useState([]);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState('');
  const [selectedDoc, setSelectedDoc] = useState(null);
  const [previewUrl, setPreviewUrl] = useState(null);
  const [previewMime, setPreviewMime] = useState('');
  const [editCategory, setEditCategory] = useState('other');
  const [editFields, setEditFields] = useState([]);

  // Camera capture state
  const [cameraOpen, setCameraOpen] = useState(false);
  const [cameraError, setCameraError] = useState('');
  const videoRef = useRef(null);
  const streamRef = useRef(null);

  // Scan My Form state
  const [scanningId, setScanningId] = useState(null);
  const [scanResult, setScanResult] = useState(null);
  const [speaking, setSpeaking] = useState(false);
  const [docQuestion, setDocQuestion] = useState('');
  const [docAnswer, setDocAnswer] = useState('');
  const [askingDoc, setAskingDoc] = useState(false);

  const currentLangObj = LANGUAGES.find((l) => l.code === language) || LANGUAGES[0];

  const loadDocs = async () => {
    try {
      const data = await apiRequest('/api/documents');
      setDocuments(data.documents || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadDocs();
    return () => {
      stopCamera();
      stopSpeaking();
    };
  }, []);

  const stopSpeaking = () => {
    if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
      window.speechSynthesis.cancel();
    }
    setSpeaking(false);
  };

  const speakText = (text) => {
    stopSpeaking();
    if (!text || typeof window === 'undefined' || !('speechSynthesis' in window)) return;
    const utter = new SpeechSynthesisUtterance(text);
    utter.lang = currentLangObj.speechLocale;
    setSpeaking(true);
    utter.onend = () => setSpeaking(false);
    utter.onerror = () => setSpeaking(false);
    window.speechSynthesis.speak(utter);
  };

  const handleFiles = async (fileList) => {
    if (!fileList || fileList.length === 0) return;
    setError('');
    setUploading(true);
    const formData = new FormData();
    Array.from(fileList).forEach((f) => formData.append('files', f));
    formData.append('consent_for_analysis', 'true');

    try {
      const res = await apiRequest('/api/documents/upload', {
        method: 'POST',
        body: formData,
      });
      if (res.errors && res.errors.length > 0) {
        setError(res.errors.map((e) => `${e.file_name}: ${e.error}`).join(' | '));
      }
      await loadDocs();
    } catch (err) {
      setError(err.message);
    } finally {
      setUploading(false);
    }
  };

  const handleReplaceFile = async (docId, fileList) => {
    if (!fileList || fileList.length === 0) return;
    setError('');
    setUploading(true);
    const formData = new FormData();
    formData.append('file', fileList[0]);
    try {
      await apiRequest(`/api/documents/${docId}/replace`, {
        method: 'POST',
        body: formData,
      });
      await loadDocs();
    } catch (err) {
      setError(err.message);
    } finally {
      setUploading(false);
    }
  };

  const openCamera = async () => {
    setCameraError('');
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      setCameraError('Camera is not supported in this browser. Please upload a photo instead.');
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment' } });
      streamRef.current = stream;
      setCameraOpen(true);
      setTimeout(() => {
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
        }
      }, 100);
    } catch {
      setCameraError('Camera permission was denied or no camera was found. Please allow camera access or choose a file.');
    }
  };

  const stopCamera = () => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    setCameraOpen(false);
  };

  const capturePhoto = () => {
    if (!videoRef.current) return;
    const canvas = document.createElement('canvas');
    canvas.width = videoRef.current.videoWidth || 1280;
    canvas.height = videoRef.current.videoHeight || 720;
    const ctx = canvas.getContext('2d');
    ctx.drawImage(videoRef.current, 0, 0, canvas.width, canvas.height);
    canvas.toBlob(
      async (blob) => {
        stopCamera();
        if (blob) {
          const file = new File([blob], `camera-capture-${Date.now()}.jpg`, { type: 'image/jpeg' });
          await handleFiles([file]);
        }
      },
      'image/jpeg',
      0.92
    );
  };

  const handleScanForm = async (doc) => {
    setError('');
    setDocAnswer('');
    setDocQuestion('');
    setScanningId(doc.id);
    const formData = new FormData();
    formData.append('language', language);
    try {
      const res = await apiRequest(`/api/documents/${doc.id}/scan-form`, {
        method: 'POST',
        body: formData,
      });
      setScanResult(res);
      if (res.scan_status === 'success' && res.guidance_summary) {
        speakText(res.guidance_summary);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setScanningId(null);
    }
  };

  const askAboutScannedDoc = async (questionText) => {
    const q = (questionText || docQuestion).trim();
    if (!q) return;
    setAskingDoc(true);
    setError('');
    try {
      const convRes = await apiRequest('/api/conversations', {
        method: 'POST',
        body: JSON.stringify({ preferred_language: language }),
      });
      const cid = convRes.conversation.id;
      const msgRes = await apiRequest(`/api/conversations/${cid}/messages`, {
        method: 'POST',
        body: JSON.stringify({
          content: q,
          language,
          input_mode: 'text',
          include_vault_context: true,
        }),
      });
      const ans = msgRes.assistant_message?.content || '';
      setDocAnswer(ans);
      setDocQuestion('');
      if (ans) speakText(ans);
    } catch (err) {
      setError(err.message);
    } finally {
      setAskingDoc(false);
    }
  };

  const openConfirmModal = (doc) => {
    setSelectedDoc(doc);
    setEditCategory(doc.doc_category || 'other');
    setEditFields(
      doc.extracted_fields?.length
        ? doc.extracted_fields
        : [
            { field_key: 'full_name', field_value_masked: '', is_sensitive: false },
            { field_key: 'date_of_birth', field_value_masked: '', is_sensitive: false },
            { field_key: 'address', field_value_masked: '', is_sensitive: false },
          ]
    );
  };

  const handlePreview = async (doc) => {
    try {
      const API_BASE = import.meta.env.VITE_API_BASE_URL || '';
      const res = await fetch(`${API_BASE}/api/documents/${doc.id}/preview`, {
        headers: { Authorization: `Bearer ${getToken()}` },
      });
      if (!res.ok) throw new Error('Could not open document preview.');
      const blob = await res.blob();
      setPreviewMime(doc.mime_type);
      setPreviewUrl(URL.createObjectURL(blob));
    } catch (err) {
      setError(err.message);
    }
  };

  const handleConfirmDoc = async () => {
    if (!selectedDoc) return;
    try {
      await apiRequest(`/api/documents/${selectedDoc.id}/confirm`, {
        method: 'PATCH',
        body: JSON.stringify({
          doc_category: editCategory,
          user_confirmed: true,
          fields: editFields.filter((f) => f.field_value_masked?.trim()),
        }),
      });
      setSelectedDoc(null);
      await loadDocs();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleDelete = async (docId) => {
    try {
      await apiRequest(`/api/documents/${docId}`, { method: 'DELETE' });
      setDocuments((prev) => prev.filter((d) => d.id !== docId));
      if (scanResult?.document_id === docId) {
        setScanResult(null);
        stopSpeaking();
      }
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <div className="space-y-6">
      <div className="space-y-1">
        <h1 className="text-2xl sm:text-3xl font-bold text-white">My Documents & Form Scanner</h1>
        <p className="text-sm sm:text-base text-slate-300 flex items-center gap-2">
          <Lock className="w-4 h-4 text-teal-400 shrink-0" />
          Upload or take a photo of any document or government form, then tap <strong>Scan My Form</strong>.
        </p>
      </div>

      {/* Upload & Camera Box */}
      <div className="glass-card rounded-3xl p-6 sm:p-8 text-center border-2 border-dashed border-slate-700 space-y-4">
        <UploadCloud className="w-12 h-12 text-teal-400 mx-auto" />
        <div className="space-y-1">
          <h2 className="text-lg font-semibold text-white">Upload or Capture a Document</h2>
          <p className="text-sm text-slate-400">Accepted files: PDF, JPG, PNG, or DOCX</p>
        </div>

        <div className="flex flex-wrap items-center justify-center gap-3">
          <label className="inline-block px-6 py-3.5 rounded-2xl bg-teal-500 hover:bg-teal-400 text-slate-950 font-semibold text-base cursor-pointer transition">
            {uploading ? 'Reading Document...' : 'Choose a File'}
            <input
              type="file"
              multiple
              accept=".pdf,.jpg,.jpeg,.png,.docx"
              className="hidden"
              onChange={(e) => handleFiles(e.target.files)}
              disabled={uploading}
            />
          </label>

          <button
            type="button"
            onClick={openCamera}
            disabled={uploading}
            className="inline-flex items-center gap-2 px-6 py-3.5 rounded-2xl bg-sky-500 hover:bg-sky-400 text-slate-950 font-semibold text-base cursor-pointer transition"
          >
            <Camera className="w-5 h-5" /> Open Camera
          </button>
        </div>

        {cameraError && <p className="text-sm text-amber-300">{cameraError}</p>}
      </div>

      {error && (
        <div className="rounded-2xl bg-rose-500/10 border border-rose-500/30 p-4 text-sm text-rose-200 flex items-center gap-2">
          <AlertCircle className="w-5 h-5 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Scan My Form Result Panel */}
      {scanResult && (
        <div className="glass-card rounded-3xl p-6 border-teal-400/50 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-lg font-bold text-white flex items-center gap-2">
              <FileSearch className="w-5 h-5 text-teal-400" /> Form Scan Result: {scanResult.file_name}
            </h2>
            <div className="flex items-center gap-2">
              {scanResult.guidance_summary && (
                <>
                  <button
                    type="button"
                    onClick={() => speakText(scanResult.guidance_summary)}
                    className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-teal-500/20 text-teal-300 text-sm font-medium cursor-pointer"
                  >
                    <Volume2 className="w-4 h-4" /> Replay Audio
                  </button>
                  {speaking && (
                    <button
                      type="button"
                      onClick={stopSpeaking}
                      className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-rose-500/20 text-rose-200 text-sm font-medium cursor-pointer"
                    >
                      <Square className="w-4 h-4 fill-current" /> Stop Audio
                    </button>
                  )}
                </>
              )}
              <button
                type="button"
                onClick={() => {
                  stopSpeaking();
                  setScanResult(null);
                }}
                className="p-2 text-slate-400 hover:text-white"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
          </div>

          {scanResult.scan_status !== 'success' ? (
            <div className="rounded-2xl bg-rose-500/10 border border-rose-500/30 p-4 text-sm text-rose-200 space-y-2">
              <div className="font-semibold">Could Not Scan This File</div>
              <p>{scanResult.error_message}</p>
            </div>
          ) : (
            <div className="space-y-4">
              <div className="rounded-2xl bg-teal-500/10 border border-teal-500/30 p-4 text-base text-slate-100 leading-relaxed">
                <div className="text-xs font-semibold uppercase tracking-wider text-teal-300 mb-1">Simple Guidance</div>
                {scanResult.guidance_summary}
              </div>

              {scanResult.missing_info_required_from_user?.length > 0 && (
                <div className="rounded-2xl bg-amber-500/10 border border-amber-500/25 p-4 text-sm text-amber-200">
                  <strong>Information You Must Fill In Yourself:</strong>{' '}
                  {scanResult.missing_info_required_from_user.join(', ')}
                </div>
              )}

              {scanResult.identified_fields?.length > 0 && (
                <div className="space-y-2">
                  <div className="text-sm font-semibold text-white">Fields & Questions Found on Form:</div>
                  <div className="grid sm:grid-cols-2 gap-2.5">
                    {scanResult.identified_fields.map((f, idx) => (
                      <div key={idx} className="rounded-xl bg-slate-900/90 border border-slate-800 p-3 text-sm space-y-1">
                        <div className="font-semibold text-teal-300">{f.field_name}</div>
                        <div className="text-xs text-slate-300">{f.simple_explanation}</div>
                        <div className="text-xs text-slate-400">
                          {f.needs_user_input ? 'Status: Blank — you must provide this' : `Found: ${f.detected_value}`}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              <details className="rounded-2xl bg-slate-900/70 border border-slate-800 p-3 text-xs text-slate-300">
                <summary className="cursor-pointer font-semibold text-slate-200">View Extracted Text</summary>
                <pre className="mt-2 whitespace-pre-wrap font-sans text-slate-300">{scanResult.extracted_text}</pre>
              </details>

              {/* Ask a Question About This Document */}
              <div className="rounded-2xl bg-slate-900/90 border border-slate-800 p-4 space-y-3">
                <div className="text-sm font-semibold text-white">Ask a Question About This Document</div>
                <div className="flex flex-wrap gap-2">
                  {['What is this document?', 'How do I fill this form?', 'What should I do next?'].map((q) => (
                    <button
                      key={q}
                      type="button"
                      onClick={() => askAboutScannedDoc(q)}
                      disabled={askingDoc}
                      className="text-xs px-3 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-teal-300 cursor-pointer"
                    >
                      {q}
                    </button>
                  ))}
                </div>
                <div className="flex gap-2">
                  <input
                    type="text"
                    value={docQuestion}
                    onChange={(e) => setDocQuestion(e.target.value)}
                    placeholder="Ask anything about this form (e.g. What does this field mean?)..."
                    className="flex-1 bg-slate-950 border border-slate-700 rounded-xl px-3.5 py-2 text-sm text-white"
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') askAboutScannedDoc(docQuestion);
                    }}
                  />
                  <button
                    type="button"
                    onClick={() => askAboutScannedDoc(docQuestion)}
                    disabled={askingDoc || !docQuestion.trim()}
                    className="px-4 py-2 rounded-xl bg-teal-500 hover:bg-teal-400 disabled:opacity-40 text-slate-950 font-semibold text-sm cursor-pointer"
                  >
                    {askingDoc ? 'Asking...' : 'Ask'}
                  </button>
                </div>
                {docAnswer && (
                  <div className="rounded-xl bg-teal-500/10 border border-teal-500/30 p-3 text-sm text-slate-100 whitespace-pre-line">
                    {docAnswer}
                  </div>
                )}
              </div>
            </div>
          )}
        </div>
      )}

      {/* Document List */}
      {loading ? (
        <div className="text-base text-slate-400">Loading your documents...</div>
      ) : documents.length === 0 ? (
        <div className="glass-card rounded-2xl p-6 text-center text-base text-slate-300">
          You have not uploaded any documents yet.
        </div>
      ) : (
        <div className="space-y-4">
          {documents.map((doc) => (
            <div key={doc.id} className="glass-card rounded-3xl p-5 sm:p-6 space-y-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="flex items-start gap-3">
                  <div className="p-3 rounded-2xl bg-sky-500/10 text-sky-400">
                    <FileText className="w-6 h-6" />
                  </div>
                  <div>
                    <div className="text-base font-semibold text-white break-all">{doc.file_name}</div>
                    <div className="text-sm text-teal-300 mt-0.5">
                      {DOC_CATEGORIES.find((c) => c.value === doc.doc_category)?.label || 'Document'}
                    </div>
                  </div>
                </div>

                <span
                  className={`text-xs px-3 py-1 rounded-full font-medium ${
                    doc.user_confirmed ? 'bg-emerald-500/15 text-emerald-300' : 'bg-amber-500/15 text-amber-300'
                  }`}
                >
                  {doc.user_confirmed ? 'Confirmed by you' : 'Please check & confirm'}
                </span>
              </div>

              <p className="text-sm text-slate-300 leading-relaxed">{explainDocumentPlainly(doc.doc_category)}</p>

              {doc.processing_error && (
                <div className="rounded-xl bg-amber-500/10 border border-amber-500/25 p-3 text-sm text-amber-200">
                  {doc.processing_error}
                </div>
              )}

              {doc.extracted_fields && doc.extracted_fields.length > 0 && (
                <div className="rounded-2xl bg-slate-900/80 border border-slate-800 p-4 space-y-2">
                  <div className="text-xs font-semibold text-slate-400">Information Found (Please Check):</div>
                  {doc.extracted_fields.map((f) => (
                    <div key={f.field_key} className="flex justify-between text-sm gap-2">
                      <span className="text-slate-400 capitalize">{f.field_key.replace(/_/g, ' ')}:</span>
                      <span className="text-white font-medium text-right">{f.field_value_masked}</span>
                    </div>
                  ))}
                </div>
              )}

              <div className="flex flex-wrap items-center gap-2.5 pt-1">
                <button
                  type="button"
                  onClick={() => handleScanForm(doc)}
                  disabled={scanningId === doc.id}
                  className="inline-flex items-center gap-2 text-sm px-4 py-2.5 rounded-xl bg-sky-500 hover:bg-sky-400 text-slate-950 font-semibold cursor-pointer"
                >
                  <FileSearch className="w-4 h-4" />
                  {scanningId === doc.id ? 'Scanning...' : 'Scan My Form'}
                </button>

                <button
                  type="button"
                  onClick={() => openConfirmModal(doc)}
                  className="inline-flex items-center gap-2 text-sm px-4 py-2.5 rounded-xl bg-teal-500 hover:bg-teal-400 text-slate-950 font-semibold cursor-pointer"
                >
                  <CheckCircle2 className="w-4 h-4" /> Confirm Details
                </button>

                <button
                  type="button"
                  onClick={() => handlePreview(doc)}
                  className="inline-flex items-center gap-2 text-sm px-4 py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-white cursor-pointer"
                >
                  <Eye className="w-4 h-4" /> View File
                </button>

                <label className="inline-flex items-center gap-1.5 text-sm px-4 py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 cursor-pointer">
                  <RefreshCw className="w-4 h-4" /> Replace
                  <input
                    type="file"
                    accept=".pdf,.jpg,.jpeg,.png,.docx"
                    className="hidden"
                    onChange={(e) => handleReplaceFile(doc.id, e.target.files)}
                  />
                </label>

                <button
                  type="button"
                  onClick={() => handleDelete(doc.id)}
                  className="inline-flex items-center gap-1.5 text-sm px-4 py-2.5 rounded-xl text-rose-300 hover:bg-rose-500/15 cursor-pointer ml-auto"
                >
                  <Trash2 className="w-4 h-4" /> Delete
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Camera Modal */}
      {cameraOpen && (
        <div className="fixed inset-0 z-50 bg-black/85 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="glass-card rounded-3xl max-w-xl w-full p-5 space-y-4 text-center">
            <div className="flex items-center justify-between">
              <span className="text-base font-semibold text-white">Take Photo of Document or Form</span>
              <button onClick={stopCamera} className="text-slate-400 hover:text-white">
                <X className="w-6 h-6" />
              </button>
            </div>
            <video ref={videoRef} autoPlay playsInline className="w-full rounded-2xl bg-black max-h-[60vh]" />
            <div className="flex justify-center gap-3">
              <button
                type="button"
                onClick={stopCamera}
                className="px-5 py-2.5 rounded-xl bg-slate-800 text-sm text-slate-200 cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={capturePhoto}
                className="px-6 py-2.5 rounded-xl bg-teal-500 hover:bg-teal-400 text-slate-950 font-semibold text-sm cursor-pointer"
              >
                Capture Photo
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Confirm Details Modal */}
      {selectedDoc && (
        <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="glass-card rounded-3xl max-w-lg w-full p-6 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-lg font-bold text-white">Check & Confirm Document</h3>
              <button onClick={() => setSelectedDoc(null)} className="text-slate-400 hover:text-white">
                <X className="w-5 h-5" />
              </button>
            </div>
            <p className="text-sm text-slate-300">
              Please check if this document type and information are correct. (Official verification happens only at the government office.)
            </p>

            <div>
              <label className="block text-sm font-medium text-slate-200 mb-1.5">What document is this?</label>
              <select
                value={editCategory}
                onChange={(e) => setEditCategory(e.target.value)}
                className="w-full bg-slate-900 border border-slate-700 rounded-xl px-3.5 py-2.5 text-base text-white"
              >
                {DOC_CATEGORIES.map((c) => (
                  <option key={c.value} value={c.value}>
                    {c.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-3">
              {editFields.map((field, idx) => (
                <div key={field.field_key}>
                  <label className="block text-xs text-slate-400 capitalize mb-1">
                    {field.field_key.replace(/_/g, ' ')}
                  </label>
                  <input
                    type="text"
                    value={field.field_value_masked}
                    onChange={(e) => {
                      const next = [...editFields];
                      next[idx] = { ...next[idx], field_value_masked: e.target.value };
                      setEditFields(next);
                    }}
                    placeholder="Enter or correct value..."
                    className="w-full bg-slate-900 border border-slate-700 rounded-xl px-3.5 py-2 text-sm text-white"
                  />
                </div>
              ))}
            </div>

            <div className="flex justify-end gap-3 pt-2">
              <button
                type="button"
                onClick={() => setSelectedDoc(null)}
                className="px-4 py-2.5 rounded-xl bg-slate-800 text-sm text-slate-200"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleConfirmDoc}
                className="px-5 py-2.5 rounded-xl bg-teal-500 hover:bg-teal-400 text-slate-950 font-semibold text-sm cursor-pointer"
              >
                Save & Confirm
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Preview Modal */}
      {previewUrl && (
        <div className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="glass-card rounded-3xl max-w-3xl w-full p-4 space-y-3">
            <div className="flex items-center justify-between">
              <span className="text-base font-semibold text-white">Document Preview</span>
              <button
                onClick={() => {
                  URL.revokeObjectURL(previewUrl);
                  setPreviewUrl(null);
                }}
                className="text-slate-400 hover:text-white"
              >
                <X className="w-6 h-6" />
              </button>
            </div>
            {previewMime === 'application/pdf' ? (
              <iframe src={previewUrl} title="Document Preview" className="w-full h-[70vh] rounded-xl bg-white" />
            ) : (
              <img src={previewUrl} alt="Document Preview" className="max-h-[70vh] mx-auto rounded-xl object-contain" />
            )}
          </div>
        </div>
      )}
    </div>
  );
}
