import React, { useEffect, useRef, useState } from 'react';
import {
  AlertCircle,
  ArrowLeft,
  Keyboard,
  Mic,
  MicOff,
  RotateCcw,
  Send,
  Square,
  Upload,
  Volume2,
} from 'lucide-react';
import { Link } from 'react-router-dom';
import { LANGUAGES, useAuth } from '../context/AuthContext';
import { apiRequest } from '../lib/api';
import LanguageSelector from './LanguageSelector';

const NEED_HELP_TOPICS = [
  { label: 'Understanding a document', prompt: 'Help me understand my uploaded document' },
  { label: 'Filling out a form', prompt: 'How do I fill out my passport application form?' },
  { label: 'Understanding application procedures', prompt: 'Explain the passport application steps simply' },
  { label: 'Checking eligibility', prompt: 'What are the eligibility requirements for a passport?' },
  { label: 'Understanding required documents', prompt: 'What documents are required for a new passport?' },
];

export default function VoiceAssistant() {
  const { language } = useAuth();
  const [convId, setConvId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [status, setStatus] = useState('idle'); // idle | recording | thinking | speaking
  const [transcript, setTranscript] = useState('');
  const [showTextMode, setShowTextMode] = useState(false);
  const [error, setError] = useState('');

  const recognitionRef = useRef(null);
  const isRecognizingRef = useRef(false);
  const cancelledRef = useRef(false);
  const finalTranscriptRef = useRef('');
  const latestTranscriptRef = useRef('');
  const sentOnStopRef = useRef(false);
  const bottomRef = useRef(null);

  const currentLangObj = LANGUAGES.find((l) => l.code === language) || LANGUAGES[0];
  const speechSupported =
    typeof window !== 'undefined' && ('SpeechRecognition' in window || 'webkitSpeechRecognition' in window);
  const ttsSupported = typeof window !== 'undefined' && 'speechSynthesis' in window;

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  const abortRecognition = () => {
    if (recognitionRef.current) {
      try {
        recognitionRef.current.abort();
      } catch {
        // ignore
      }
      recognitionRef.current = null;
    }
    isRecognizingRef.current = false;
  };

  const stopSpeechOutput = () => {
    if (ttsSupported) {
      window.speechSynthesis.cancel();
    }
    setStatus((prev) => (prev === 'speaking' ? 'idle' : prev));
  };

  const startFreshConversation = async () => {
    setError('');
    setTranscript('');
    setMessages([]);
    setShowTextMode(false);
    abortRecognition();
    stopSpeechOutput();
    try {
      const data = await apiRequest('/api/conversations', {
        method: 'POST',
        body: JSON.stringify({ preferred_language: language }),
      });
      setConvId(data.conversation.id);
    } catch (err) {
      setError(err.message);
    }
  };

  useEffect(() => {
    startFreshConversation();
    return () => {
      abortRecognition();
      stopSpeechOutput();
    };
  }, []);

  const playTTS = (text) => {
    stopSpeechOutput();
    if (!ttsSupported) return;

    const cleanText = text.replace(/\*\*/g, '').replace(/#+\s/g, '');
    const utter = new SpeechSynthesisUtterance(cleanText);
    utter.lang = currentLangObj.speechLocale;

    // Pick a matching installed voice if available, otherwise browser default handles it gracefully
    const voices = window.speechSynthesis.getVoices();
    const match =
      voices.find((v) => v.lang.toLowerCase() === currentLangObj.speechLocale.toLowerCase()) ||
      voices.find((v) => v.lang.toLowerCase().startsWith(language.toLowerCase()));
    if (match) {
      utter.voice = match;
    }

    setStatus('speaking');
    utter.onend = () => setStatus('idle');
    utter.onerror = () => setStatus('idle');
    window.speechSynthesis.speak(utter);
  };

  const startRecording = async () => {
    if (isRecognizingRef.current || status === 'recording') {
      stopRecording();
      return;
    }
    if (status === 'thinking') return;

    setError('');
    stopSpeechOutput();
    cancelledRef.current = false;

    if (!speechSupported) {
      setShowTextMode(true);
      setError(
        'Voice recognition is not supported in this browser. Please use Google Chrome or Microsoft Edge, or tap "Type Instead" below.'
      );
      return;
    }

    // Verify microphone permission & hardware availability first
    if (navigator.mediaDevices && navigator.mediaDevices.getUserMedia) {
      try {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        stream.getTracks().forEach((t) => t.stop());
      } catch (micErr) {
        setShowTextMode(true);
        if (micErr.name === 'NotAllowedError' || micErr.name === 'PermissionDeniedError') {
          setError('Microphone permission was denied. Please allow microphone access in your browser, or type below.');
        } else if (micErr.name === 'NotFoundError' || micErr.name === 'DevicesNotFoundError') {
          setError('No microphone was detected on this device. Please connect a microphone or type below.');
        } else if (micErr.name === 'NotReadableError' || micErr.name === 'TrackStartError') {
          setError('Your microphone is currently in use by another app. Please close it and try again.');
        } else {
          setError(`Could not access microphone (${micErr.message || micErr.name}). Please type below.`);
        }
        return;
      }
    }

    abortRecognition();

    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    const recognition = new SpeechRecognition();
    recognition.lang = currentLangObj.speechLocale;
    recognition.interimResults = true;
    recognition.continuous = true;
    recognition.maxAlternatives = 1;

    finalTranscriptRef.current = '';
    latestTranscriptRef.current = '';
    sentOnStopRef.current = false;

    recognition.onstart = () => {
      isRecognizingRef.current = true;
      setStatus('recording');
    };

    recognition.onresult = (event) => {
      let interim = '';
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const piece = event.results[i][0]?.transcript || '';
        if (event.results[i].isFinal) {
          finalTranscriptRef.current = `${finalTranscriptRef.current} ${piece}`.trim();
        } else {
          interim += piece;
        }
      }
      const combined = `${finalTranscriptRef.current} ${interim}`.trim();
      latestTranscriptRef.current = combined;
      setTranscript(combined);
    };

    recognition.onerror = (event) => {
      isRecognizingRef.current = false;
      setStatus('idle');
      if (event.error === 'aborted' || cancelledRef.current) return;

      setShowTextMode(true);
      if (event.error === 'not-allowed') {
        setError('Microphone permission was denied. Please allow microphone access or type below.');
      } else if (event.error === 'service-not-allowed') {
        setError(
          'Browser speech recognition is blocked (e.g. Brave privacy shields). Please use Google Chrome or type below.'
        );
      } else if (event.error === 'audio-capture') {
        setError('No microphone was detected or it could not capture audio.');
      } else if (event.error === 'network') {
        setError(
          'Browser speech recognition requires an active internet connection. Please check your connection or type below.'
        );
      } else if (event.error === 'no-speech') {
        setError('No speech was detected. Please tap the microphone and speak clearly.');
      } else if (event.error === 'language-not-supported') {
        setError(
          `Voice recognition for ${currentLangObj.name} is not supported by this browser. Try English or type below.`
        );
      } else {
        setError(`Voice recognition error (${event.error}). Please try again or type below.`);
      }
    };

    recognition.onend = () => {
      isRecognizingRef.current = false;
      recognitionRef.current = null;
      if (cancelledRef.current) {
        cancelledRef.current = false;
        setTranscript('');
        setStatus('idle');
        return;
      }
      const textToSend = latestTranscriptRef.current.trim();
      if (textToSend && !sentOnStopRef.current) {
        sentOnStopRef.current = true;
        sendMessage(textToSend, 'voice');
      } else {
        setStatus((prev) => (prev === 'recording' ? 'idle' : prev));
      }
    };

    recognitionRef.current = recognition;
    try {
      recognition.start();
    } catch (startErr) {
      isRecognizingRef.current = false;
      recognitionRef.current = null;
      setStatus('idle');
      setShowTextMode(true);
      setError(`Could not start voice recognition (${startErr.message}). Please type below.`);
    }
  };

  const stopRecording = () => {
    if (recognitionRef.current) {
      try {
        recognitionRef.current.stop();
      } catch {
        isRecognizingRef.current = false;
        setStatus('idle');
      }
    } else {
      isRecognizingRef.current = false;
      setStatus('idle');
    }
  };

  const cancelRecording = () => {
    cancelledRef.current = true;
    abortRecognition();
    setTranscript('');
    setStatus('idle');
  };

  const sendMessage = async (textToSend, mode = 'voice') => {
    const trimmed = (textToSend || transcript).trim();
    if (!trimmed || !convId) return;
    setError('');
    stopSpeechOutput();

    const optimisticUserMsg = {
      id: `tmp-${Date.now()}`,
      sender: 'user',
      content: trimmed,
      language,
      input_mode: mode,
    };
    setMessages((prev) => [...prev, optimisticUserMsg]);
    setTranscript('');
    setStatus('thinking');

    try {
      const data = await apiRequest(`/api/conversations/${convId}/messages`, {
        method: 'POST',
        body: JSON.stringify({ content: trimmed, language, input_mode: mode }),
      });
      setMessages((prev) => [
        ...prev.filter((m) => m.id !== optimisticUserMsg.id),
        data.user_message,
        data.assistant_message,
      ]);
      setStatus('idle');
      playTTS(data.assistant_message.content);
    } catch (err) {
      setError(err.message);
      setStatus('idle');
    }
  };

  const inConversation = messages.length > 0;

  const statusLabel =
    status === 'recording'
      ? 'Listening... Tap to stop'
      : status === 'thinking'
      ? 'Thinking...'
      : status === 'speaking'
      ? 'Speaking...'
      : 'Tap and speak';

  // 1. ULTRA-SIMPLE HOME SCREEN
  if (!inConversation) {
    return (
      <div className="flex flex-col items-center justify-center text-center py-6 sm:py-10 space-y-7">
        <div className="space-y-3">
          <h1 className="text-3xl sm:text-4xl font-bold text-white tracking-tight">AI DocMate</h1>
          <p className="text-xl sm:text-2xl text-teal-300 font-medium">Hello! How can I help you today?</p>
        </div>

        {/* Central Prominent Microphone */}
        <div className="flex flex-col items-center space-y-4">
          <button
            type="button"
            onClick={status === 'recording' ? stopRecording : startRecording}
            disabled={status === 'thinking'}
            aria-label={status === 'recording' ? 'Stop listening' : 'Tap and speak'}
            className={`relative w-36 h-36 sm:w-44 sm:h-44 rounded-full flex items-center justify-center transition-all shadow-2xl cursor-pointer disabled:opacity-60 ${
              status === 'recording'
                ? 'bg-rose-500 hover:bg-rose-600 text-white mic-pulse shadow-rose-500/40'
                : 'bg-gradient-to-br from-teal-400 to-sky-500 hover:from-teal-300 hover:to-sky-400 text-slate-950 shadow-teal-500/30'
            }`}
          >
            {status === 'recording' ? <MicOff className="w-14 h-14" /> : <Mic className="w-14 h-14" />}
          </button>

          <div className="space-y-1">
            <p className="text-lg font-semibold text-white">{statusLabel}</p>
            <p className="text-sm text-slate-400">Tap here and tell us what help you need.</p>
            {status === 'recording' && (
              <button
                type="button"
                onClick={cancelRecording}
                className="mt-2 px-4 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs text-slate-200 cursor-pointer"
              >
                Cancel
              </button>
            )}
          </div>

          {status === 'recording' && (
            <div className="max-w-md w-full rounded-2xl bg-slate-900/90 border border-teal-500/40 px-4 py-3 text-base text-teal-200">
              {transcript ? `"${transcript}"` : 'Listening for your voice...'}
            </div>
          )}
        </div>

        {/* Simple Language Selector */}
        <div>
          <LanguageSelector />
        </div>

        {!speechSupported && (
          <p className="text-xs text-amber-300 max-w-md">
            Voice recognition is not supported in this browser. Please use Google Chrome/Edge or &ldquo;Type Instead&rdquo; below.
          </p>
        )}

        {error && (
          <div className="max-w-md w-full rounded-2xl bg-rose-500/10 border border-rose-500/30 px-4 py-3 text-sm text-rose-200 flex items-start gap-2.5 text-left">
            <AlertCircle className="w-5 h-5 shrink-0 mt-0.5" />
            <div className="space-y-2">
              <div>{error}</div>
              <button
                type="button"
                onClick={startRecording}
                className="inline-flex items-center gap-1.5 text-xs font-semibold text-teal-300 hover:underline cursor-pointer"
              >
                <RotateCcw className="w-3.5 h-3.5" /> Try Voice Again
              </button>
            </div>
          </div>
        )}

        {/* Two Secondary Actions */}
        <div className="flex flex-wrap items-center justify-center gap-4 pt-1">
          <Link
            to="/vault"
            className="inline-flex items-center gap-2.5 px-6 py-3.5 rounded-2xl bg-slate-800/90 hover:bg-slate-700 border border-slate-700 text-base font-medium text-white transition"
          >
            <Upload className="w-5 h-5 text-teal-400" />
            Upload a Document
          </Link>

          <button
            type="button"
            onClick={() => setShowTextMode(!showTextMode)}
            className="inline-flex items-center gap-2.5 px-6 py-3.5 rounded-2xl bg-slate-800/90 hover:bg-slate-700 border border-slate-700 text-base font-medium text-white transition cursor-pointer"
          >
            <Keyboard className="w-5 h-5 text-sky-400" />
            Type Instead
          </button>
        </div>

        {showTextMode && (
          <div className="max-w-lg w-full flex gap-2 pt-1">
            <input
              type="text"
              value={transcript}
              onChange={(e) => setTranscript(e.target.value)}
              placeholder={`Type in ${currentLangObj.name} (e.g. I want a passport)...`}
              className="flex-1 bg-slate-900 border border-slate-700 rounded-2xl px-4 py-3.5 text-base text-white placeholder:text-slate-500 focus:outline-none focus:border-teal-400"
              onKeyDown={(e) => {
                if (e.key === 'Enter') sendMessage(transcript, 'text');
              }}
            />
            <button
              type="button"
              onClick={() => sendMessage(transcript, 'text')}
              disabled={!transcript.trim()}
              className="px-5 py-3.5 rounded-2xl bg-teal-500 hover:bg-teal-400 disabled:opacity-40 text-slate-950 font-semibold text-base flex items-center gap-2 cursor-pointer"
            >
              <Send className="w-5 h-5" /> Send
            </button>
          </div>
        )}

        {/* Need Help? Section */}
        <div className="max-w-xl w-full pt-4 border-t border-slate-800/80 space-y-3 text-left">
          <div className="flex items-center justify-between">
            <h2 className="text-lg font-semibold text-white">Need Help?</h2>
            <Link to="/vault" className="text-sm font-semibold text-teal-300 hover:underline">
              Scan My Form →
            </Link>
          </div>
          <p className="text-sm text-slate-400">
            Not sure where to start? Tap any topic below and I will explain it simply:
          </p>
          <div className="grid sm:grid-cols-2 gap-2.5">
            {NEED_HELP_TOPICS.map((topic) => (
              <button
                key={topic.label}
                type="button"
                onClick={() => sendMessage(topic.prompt, 'text')}
                className="p-3.5 rounded-2xl bg-slate-900/80 hover:bg-slate-800 border border-slate-800 hover:border-teal-500/40 text-sm font-medium text-slate-100 text-left transition cursor-pointer"
              >
                {topic.label}
              </button>
            ))}
          </div>
        </div>
      </div>
    );
  }

  // 2. SIMPLE CONVERSATION VIEW
  return (
    <div className="glass-card rounded-3xl p-5 sm:p-8 space-y-6">
      <div className="flex items-center justify-between gap-3">
        <button
          type="button"
          onClick={startFreshConversation}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-sm font-medium text-white cursor-pointer"
        >
          <ArrowLeft className="w-4 h-4" /> Back
        </button>
        <LanguageSelector compact />
      </div>

      <div className="space-y-4 max-h-[460px] overflow-y-auto pr-1">
        {messages.map((m) => (
          <div
            key={m.id}
            className={`rounded-2xl p-4 sm:p-5 ${
              m.sender === 'user'
                ? 'bg-sky-500/15 border border-sky-500/30 ml-6 sm:ml-16'
                : 'bg-slate-900/90 border border-slate-800 mr-4 sm:mr-12'
            }`}
          >
            <div className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1.5">
              {m.sender === 'user' ? 'You' : 'AI DocMate'}
            </div>
            <div className="text-base sm:text-lg text-slate-100 whitespace-pre-line leading-relaxed">{m.content}</div>

            {m.sender === 'assistant' && ttsSupported && (
              <div className="mt-3 flex flex-wrap items-center gap-3">
                <button
                  type="button"
                  onClick={() => playTTS(m.content)}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-teal-500/15 hover:bg-teal-500/25 text-teal-300 text-sm font-medium cursor-pointer"
                >
                  <Volume2 className="w-4 h-4" /> Replay Audio
                </button>
                {status === 'speaking' && (
                  <button
                    type="button"
                    onClick={stopSpeechOutput}
                    className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-rose-500/15 hover:bg-rose-500/25 text-rose-200 text-sm font-medium cursor-pointer"
                  >
                    <Square className="w-4 h-4 fill-current" /> Stop Audio
                  </button>
                )}
              </div>
            )}
          </div>
        ))}
        <div ref={bottomRef} />
      </div>

      {error && (
        <div className="rounded-xl bg-rose-500/10 border border-rose-500/30 px-4 py-3 text-sm text-rose-200 flex items-center gap-2">
          <AlertCircle className="w-5 h-5 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      <div className="pt-2 border-t border-slate-800/80 flex flex-col items-center gap-4">
        <div className="flex items-center gap-4">
          <button
            type="button"
            onClick={status === 'recording' ? stopRecording : startRecording}
            disabled={status === 'thinking'}
            aria-label={status === 'recording' ? 'Stop listening' : 'Tap and speak'}
            className={`w-16 h-16 rounded-full flex items-center justify-center transition shadow-lg cursor-pointer disabled:opacity-60 ${
              status === 'recording'
                ? 'bg-rose-500 text-white mic-pulse'
                : 'bg-gradient-to-br from-teal-400 to-sky-500 text-slate-950'
            }`}
          >
            {status === 'recording' ? <MicOff className="w-7 h-7" /> : <Mic className="w-7 h-7" />}
          </button>
          <span className="text-sm font-medium text-slate-200">{statusLabel}</span>
          {status === 'recording' && (
            <button
              type="button"
              onClick={cancelRecording}
              className="px-3 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs text-slate-200 cursor-pointer"
            >
              Cancel
            </button>
          )}
        </div>

        {status === 'recording' && transcript && (
          <div className="w-full rounded-xl bg-slate-900/90 border border-teal-500/40 px-4 py-2 text-sm text-teal-200">
            &ldquo;{transcript}&rdquo;
          </div>
        )}

        <div className="w-full flex gap-2">
          <input
            type="text"
            value={transcript}
            onChange={(e) => setTranscript(e.target.value)}
            placeholder="Or type your answer here..."
            className="flex-1 bg-slate-900 border border-slate-700 rounded-2xl px-4 py-3 text-base text-white placeholder:text-slate-500 focus:outline-none focus:border-teal-400"
            onKeyDown={(e) => {
              if (e.key === 'Enter') sendMessage(transcript, 'text');
            }}
          />
          <button
            type="button"
            onClick={() => sendMessage(transcript, 'text')}
            disabled={!transcript.trim() || status === 'thinking'}
            className="px-5 py-3 rounded-2xl bg-teal-500 hover:bg-teal-400 disabled:opacity-40 text-slate-950 font-semibold text-base flex items-center gap-1.5 cursor-pointer"
          >
            <Send className="w-4 h-4" /> Send
          </button>
        </div>
      </div>
    </div>
  );
}
