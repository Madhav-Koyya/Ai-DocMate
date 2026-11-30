import { env, pipeline } from '@huggingface/transformers';

// Always fetch from Hugging Face Hub on first run and cache in browser Cache API (works offline afterwards)
env.allowLocalModels = false;

const MODEL_ID = 'onnx-community/whisper-tiny';

const WHISPER_LANG_MAP = {
  en: 'english',
  hi: 'hindi',
  te: 'telugu',
  kn: 'kannada',
  ta: 'tamil',
  ml: 'malayalam',
  bn: 'bengali',
  mr: 'marathi',
  gu: 'gujarati',
  pa: 'punjabi',
  ur: 'urdu',
  as: 'assamese',
};

let transcriberPromise = null;

async function getTranscriber() {
  if (!transcriberPromise) {
    self.postMessage({ type: 'status', message: 'Loading free offline voice model (first time only)...' });
    transcriberPromise = pipeline('automatic-speech-recognition', MODEL_ID, {
      dtype: 'q8',
      device: 'wasm',
      progress_callback: (info) => {
        if (info && typeof info.progress === 'number') {
          self.postMessage({
            type: 'progress',
            progress: Math.round(info.progress),
            file: info.file || '',
          });
        }
      },
    }).catch((err) => {
      transcriberPromise = null;
      throw err;
    });
  }
  return transcriberPromise;
}

self.onmessage = async (event) => {
  const { type, audio, language } = event.data || {};
  if (type !== 'transcribe') return;

  try {
    const transcriber = await getTranscriber();
    self.postMessage({ type: 'status', message: 'Transcribing your voice...' });

    const options = {
      task: 'transcribe',
      return_timestamps: false,
    };
    const whisperLang = WHISPER_LANG_MAP[language];
    if (whisperLang) {
      options.language = whisperLang;
    }

    const output = await transcriber(audio, options);
    const text = (output?.text || '').trim();
    self.postMessage({ type: 'result', text });
  } catch (err) {
    self.postMessage({
      type: 'error',
      message: err?.message || 'Local voice transcription failed.',
    });
  }
};
