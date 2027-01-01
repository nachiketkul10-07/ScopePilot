import React, { useEffect, useRef, useState } from 'react';
import { FileText, Mic, MicOff, Upload, CheckCircle2, AlertCircle } from 'lucide-react';
import { parseImportedFile, type ParsedImport } from './chatParser';

interface SpeechRecognitionLike {
  continuous: boolean;
  interimResults: boolean;
  lang: string;
  onresult: ((event: { resultIndex: number; results: ArrayLike<{ isFinal: boolean; 0: { transcript: string } }> }) => void) | null;
  onerror: ((event: { error: string }) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
}

function getSpeechRecognitionCtor(): (new () => SpeechRecognitionLike) | null {
  if (typeof window === 'undefined') return null;
  const w = window as unknown as {
    SpeechRecognition?: new () => SpeechRecognitionLike;
    webkitSpeechRecognition?: new () => SpeechRecognitionLike;
  };
  return w.SpeechRecognition || w.webkitSpeechRecognition || null;
}

interface FileVoiceToolbarProps {
  onImport: (parsed: ParsedImport) => void;
  onTranscriptFinal: (text: string) => void;
}

export function FileVoiceToolbar({ onImport, onTranscriptFinal }: FileVoiceToolbarProps) {
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const recognitionRef = useRef<SpeechRecognitionLike | null>(null);

  const [dragging, setDragging] = useState(false);
  const [importNotice, setImportNotice] = useState<ParsedImport | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const [listening, setListening] = useState(false);
  const [interimText, setInterimText] = useState('');
  const speechSupported = Boolean(getSpeechRecognitionCtor());

  useEffect(() => {
    return () => {
      try {
        recognitionRef.current?.stop();
      } catch {
        // ignore cleanup error
      }
    };
  }, []);

  const handleFile = async (file: File) => {
    setErrorMsg(null);
    const allowed = ['.txt', '.md', '.eml', '.log'];
    const lower = file.name.toLowerCase();
    if (!allowed.some((ext) => lower.endsWith(ext)) && !file.type.startsWith('text/')) {
      setErrorMsg('Please drop a .txt, .md, .eml, or exported WhatsApp chat text file.');
      return;
    }
    if (file.size > 2 * 1024 * 1024) {
      setErrorMsg('File is larger than 2 MB. Please trim it or paste the relevant excerpt.');
      return;
    }
    try {
      const raw = await file.text();
      if (!raw.trim()) {
        setErrorMsg('The selected file appears to be empty.');
        return;
      }
      const parsed = parseImportedFile(raw, file.name);
      setImportNotice(parsed);
      onImport(parsed);
    } catch {
      setErrorMsg('Could not read the selected file.');
    }
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setDragging(false);
    const file = e.dataTransfer.files?.[0];
    if (file) void handleFile(file);
  };

  const toggleVoice = () => {
    setErrorMsg(null);
    if (listening) {
      try {
        recognitionRef.current?.stop();
      } catch {
        // ignore
      }
      setListening(false);
      setInterimText('');
      return;
    }

    const Ctor = getSpeechRecognitionCtor();
    if (!Ctor) {
      setErrorMsg('Voice dictation is not supported in this browser. Try Chrome or Edge.');
      return;
    }

    const recognition = new Ctor();
    recognition.continuous = true;
    recognition.interimResults = true;
    recognition.lang = navigator.language || 'en-US';

    recognition.onresult = (event) => {
      let interim = '';
      let finalChunk = '';
      for (let i = event.resultIndex; i < event.results.length; i += 1) {
        const res = event.results[i];
        const phrase = res[0]?.transcript || '';
        if (res.isFinal) finalChunk += `${phrase} `;
        else interim += phrase;
      }
      setInterimText(interim);
      if (finalChunk.trim()) {
        onTranscriptFinal(finalChunk.trim());
      }
    };

    recognition.onerror = (event) => {
      setErrorMsg(
        event.error === 'not-allowed'
          ? 'Microphone permission denied. Allow microphone access in your browser settings.'
          : `Voice recognition stopped (${event.error}).`,
      );
      setListening(false);
      setInterimText('');
    };

    recognition.onend = () => {
      setListening(false);
      setInterimText('');
    };

    recognitionRef.current = recognition;
    try {
      recognition.start();
      setListening(true);
    } catch {
      setErrorMsg('Could not start microphone dictation.');
    }
  };

  return (
    <div className="flex flex-col gap-2.5">
      <div className="grid grid-cols-1 sm:grid-cols-12 gap-2.5">
        {/* Drag-and-Drop Zone */}
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={handleDrop}
          onClick={() => fileInputRef.current?.click()}
          role="button"
          tabIndex={0}
          onKeyDown={(e) => {
            if (e.key === 'Enter' || e.key === ' ') {
              e.preventDefault();
              fileInputRef.current?.click();
            }
          }}
          className={`sm:col-span-8 rounded-xl border border-dashed px-4 py-3 flex items-center gap-3 cursor-pointer transition-all ${
            dragging
              ? 'border-teal bg-teal-tint/60'
              : 'border-line bg-canvas hover:border-teal hover:bg-teal-tint/30'
          }`}
        >
          <input
            ref={fileInputRef}
            type="file"
            accept=".txt,.md,.eml,.log,text/plain,text/markdown,message/rfc822"
            className="hidden"
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) void handleFile(file);
              e.target.value = '';
            }}
          />
          <span className="w-8 h-8 rounded-lg bg-surface border border-line text-teal flex items-center justify-center shrink-0">
            <Upload className="w-4 h-4" />
          </span>
          <div className="min-w-0">
            <div className="text-xs font-semibold text-navy">
              Drop a file or click to upload
            </div>
            <div className="text-[11px] text-ink-muted truncate">
              Supports <span className="font-mono">.txt</span>, <span className="font-mono">.md</span>, <span className="font-mono">.eml</span>, &amp; exported WhatsApp chat logs
            </div>
          </div>
        </div>

        {/* Live Voice-to-Text Button */}
        <button
          type="button"
          onClick={toggleVoice}
          title={
            speechSupported
              ? 'Dictate client call notes live into the box below'
              : 'Browser speech recognition not supported'
          }
          className={`sm:col-span-4 rounded-xl border px-3.5 py-3 flex items-center justify-center gap-2 text-xs font-semibold transition-all ${
            listening
              ? 'border-missing bg-missing-bg text-missing-text ring-1 ring-missing/40'
              : 'border-line bg-canvas text-navy hover:border-teal hover:bg-teal-tint/30'
          }`}
        >
          {listening ? (
            <>
              <MicOff className="w-4 h-4 animate-pulse shrink-0" />
              <span>Stop Dictating</span>
            </>
          ) : (
            <>
              <Mic className="w-4 h-4 text-teal shrink-0" />
              <span>Voice Note</span>
            </>
          )}
        </button>
      </div>

      {listening && (
        <div className="rounded-lg border border-missing-border bg-missing-bg/50 px-3 py-2 text-xs text-missing-text flex items-center gap-2">
          <span className="w-2 h-2 rounded-full bg-missing animate-ping shrink-0" />
          <span className="font-medium truncate">
            {interimText ? `Listening: “${interimText}”` : 'Listening… speak your client notes clearly.'}
          </span>
        </div>
      )}

      {importNotice && (
        <div className="rounded-lg border border-confirmed-border bg-confirmed-bg/60 px-3 py-2 text-xs text-confirmed-text flex items-start gap-2">
          <CheckCircle2 className="w-3.5 h-3.5 mt-0.5 shrink-0" />
          <div className="min-w-0">
            <span className="font-semibold">{importNotice.summary}</span>
            {importNotice.sourceType === 'whatsapp' && (
              <span className="ml-1.5 inline-flex items-center gap-1 font-mono text-[10px] bg-surface border border-confirmed-border px-1.5 py-0.5 rounded">
                <FileText className="w-2.5 h-2.5" />
                Speakers preserved
              </span>
            )}
          </div>
        </div>
      )}

      {errorMsg && (
        <div className="rounded-lg border border-missing-border bg-missing-bg px-3 py-2 text-xs text-missing-text flex items-center gap-2">
          <AlertCircle className="w-3.5 h-3.5 shrink-0" />
          <span>{errorMsg}</span>
        </div>
      )}
    </div>
  );
}
