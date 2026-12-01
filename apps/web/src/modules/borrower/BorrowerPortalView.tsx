import React, { useEffect, useRef, useState } from 'react';
import {
  IconUpload,
  IconMicrophone,
  IconMicrophoneOff,
  IconVolume,
  IconVideo,
  IconVideoOff,
  IconCirclePlus,
} from '@tabler/icons-react';
import { api } from '../../services/api';
import { Language, TRANSLATIONS } from '../../i18n/translations';

const SPEECH_LANG_MAP: Record<Language, string> = {
  en: 'en-IN',
  ta: 'ta-IN',
  hi: 'hi-IN',
};

export const BorrowerPortalView: React.FC<{
  language: Language;
  cases: any[];
  onRefresh: () => void;
}> = ({ language, cases, onRefresh }) => {
  const t = TRANSLATIONS[language];
  const [businessName, setBusinessName] = useState('');
  const [ownerName, setOwnerName] = useState('');
  const [sector, setSector] = useState('Fabricated Metal Products');
  const [turnover, setTurnover] = useState(5000000);
  const [amount, setAmount] = useState(800000);
  const [tenure, setTenure] = useState(36);
  const [selectedCaseId, setSelectedCaseId] = useState<string>(cases[0]?.case_id || '');
  const [docType, setDocType] = useState('BANK_STATEMENT');
  const [file, setFile] = useState<File | null>(null);

  // Voice STT / TTS state
  const [voiceMsg, setVoiceMsg] = useState('');
  const [voiceLog, setVoiceLog] = useState<{ speaker: string; text: string }[]>([]);
  const [listening, setListening] = useState(false);
  const [ttsEnabled, setTtsEnabled] = useState(true);
  const recognitionRef = useRef<any>(null);

  // Video KYC webcam & recording state
  const [videoConsent, setVideoConsent] = useState(true);
  const [videoSession, setVideoSession] = useState<any>(null);
  const [cameraOn, setCameraOn] = useState(false);
  const [recording, setRecording] = useState(false);
  const videoElRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);

  const [feedback, setFeedback] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!selectedCaseId && cases.length > 0) {
      setSelectedCaseId(cases[0].case_id);
    }
  }, [cases, selectedCaseId]);

  useEffect(() => {
    return () => {
      streamRef.current?.getTracks().forEach((tr) => tr.stop());
    };
  }, []);

  const speakText = (text: string) => {
    if (!ttsEnabled || typeof window === 'undefined' || !('speechSynthesis' in window)) return;
    window.speechSynthesis.cancel();
    const utter = new SpeechSynthesisUtterance(text);
    utter.lang = SPEECH_LANG_MAP[language];
    window.speechSynthesis.speak(utter);
  };

  const handleCreateApp = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      const res = await api.createApplication({
        business_name: businessName,
        owner_name: ownerName,
        sector,
        vintage_years: 3.5,
        annual_turnover_ttm_inr: turnover,
        requested_amount_inr: amount,
        requested_tenure_months: tenure,
        submit_immediately: true,
      });
      setFeedback(`Application submitted: ${res.case_id}`);
      setSelectedCaseId(res.case_id);
      setBusinessName('');
      setOwnerName('');
      onRefresh();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file || !selectedCaseId) return;
    setError(null);
    setFeedback(null);
    try {
      const res = await api.uploadDocument(selectedCaseId, docType, file);
      if (res.extraction?.needs_manual_review || res.extraction?.doc_type_match === false) {
        setError(
          `Flagged for Manual Review (${res.processing_status}, OCR conf: ${res.extraction.ocr_confidence}, engine: ${res.extraction.ocr_engine}): ` +
            (res.extraction.review_reason || 'Document type mismatch or low readability.')
        );
      } else {
        setFeedback(
          `Uploaded ${res.doc_type} (${res.processing_status}, OCR conf: ${res.extraction.ocr_confidence}, engine: ${res.extraction.ocr_engine})`
        );
      }
      setFile(null);
    } catch (err: any) {
      setError(err.message);
    }
  };

  const sendVoiceTurn = async (textToSend: string) => {
    if (!textToSend.trim() || !selectedCaseId) return;
    setError(null);
    try {
      const res = await api.voiceInteract({
        case_id: selectedCaseId,
        language,
        consent_captured: true,
        message: textToSend,
      });
      setVoiceLog((prev) => [
        ...prev,
        { speaker: 'You', text: textToSend },
        { speaker: `CredNexus (${res.language.toUpperCase()})`, text: res.reply_text },
      ]);
      speakText(res.reply_text);
      setVoiceMsg('');
    } catch (err: any) {
      setError(err.message);
    }
  };

  const handleToggleMic = () => {
    const SpeechRec = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!SpeechRec) {
      setError('Browser SpeechRecognition is not supported in this browser; please type your question.');
      return;
    }
    if (listening && recognitionRef.current) {
      recognitionRef.current.stop();
      setListening(false);
      return;
    }
    const rec = new SpeechRec();
    rec.lang = SPEECH_LANG_MAP[language];
    rec.interimResults = false;
    rec.maxAlternatives = 1;
    rec.onresult = (evt: any) => {
      const transcript = evt.results?.[0]?.[0]?.transcript || '';
      if (transcript) {
        setVoiceMsg(transcript);
        sendVoiceTurn(transcript);
      }
      setListening(false);
    };
    rec.onerror = () => setListening(false);
    rec.onend = () => setListening(false);
    recognitionRef.current = rec;
    setListening(true);
    rec.start();
  };

  const handleStartCamera = async () => {
    setError(null);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: true });
      streamRef.current = stream;
      if (videoElRef.current) {
        videoElRef.current.srcObject = stream;
      }
      setCameraOn(true);
    } catch (err: any) {
      setError(`Camera access denied or unavailable: ${err.message}`);
    }
  };

  const handleStopCamera = () => {
    streamRef.current?.getTracks().forEach((tr) => tr.stop());
    streamRef.current = null;
    if (videoElRef.current) videoElRef.current.srcObject = null;
    setCameraOn(false);
    setRecording(false);
  };

  const handleToggleRecord = () => {
    if (!streamRef.current || !selectedCaseId) return;
    if (!recording) {
      chunksRef.current = [];
      const mr = new MediaRecorder(streamRef.current, { mimeType: 'video/webm' });
      mr.ondataavailable = (e) => {
        if (e.data.size > 0) chunksRef.current.push(e.data);
      };
      mr.onstop = async () => {
        const blob = new Blob(chunksRef.current, { type: 'video/webm' });
        const videoFile = new File([blob], `video_kyc_${selectedCaseId}.webm`, { type: 'video/webm' });
        try {
          await api.uploadDocument(selectedCaseId, 'VIDEO_KYC', videoFile);
          setFeedback(`Recorded Video KYC uploaded for ${selectedCaseId} and queued for Officer review.`);
        } catch (err: any) {
          setError(err.message);
        }
      };
      recorderRef.current = mr;
      mr.start();
      setRecording(true);
    } else {
      recorderRef.current?.stop();
      setRecording(false);
    }
  };

  const handleStartVideoSession = async () => {
    if (!selectedCaseId) return;
    setError(null);
    try {
      const res = await api.createVideoSession({
        case_id: selectedCaseId,
        consent_captured: videoConsent,
        language,
      });
      setVideoSession(res);
    } catch (err: any) {
      setError(err.message);
    }
  };

  return (
    <div className="space-y-4">
      {error && <div className="p-2.5 rounded bg-rose-50 border border-rose-200 text-xs text-rose-800">{error}</div>}
      {feedback && <div className="p-2.5 rounded bg-emerald-50 border border-emerald-200 text-xs text-emerald-800">{feedback}</div>}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        {/* New Application */}
        <div className="bg-white border border-slate-200 rounded-lg p-4 space-y-3">
          <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
            <IconCirclePlus className="h-4 w-4" stroke={1.75} />
            {t.newApplication}
          </div>
          <form onSubmit={handleCreateApp} className="space-y-2.5 text-xs">
            <input required placeholder="MSME Business Name" value={businessName} onChange={(e) => setBusinessName(e.target.value)} className="w-full border border-slate-300 rounded px-2.5 py-2" />
            <input required placeholder="Promoter / Owner Name" value={ownerName} onChange={(e) => setOwnerName(e.target.value)} className="w-full border border-slate-300 rounded px-2.5 py-2" />
            <div className="grid grid-cols-2 gap-2">
              <input type="number" value={turnover} onChange={(e) => setTurnover(Number(e.target.value))} placeholder="Annual Turnover (INR)" className="border border-slate-300 rounded px-2.5 py-2" />
              <input type="number" value={amount} onChange={(e) => setAmount(Number(e.target.value))} placeholder="Requested Loan (INR)" className="border border-slate-300 rounded px-2.5 py-2" />
            </div>
            <div className="grid grid-cols-2 gap-2">
              <input value={sector} onChange={(e) => setSector(e.target.value)} placeholder="Sector" className="border border-slate-300 rounded px-2.5 py-2" />
              <input type="number" value={tenure} onChange={(e) => setTenure(Number(e.target.value))} placeholder="Tenure (Months)" className="border border-slate-300 rounded px-2.5 py-2" />
            </div>
            <button type="submit" className="w-full rounded bg-slate-900 text-white py-2 font-medium hover:bg-slate-800">
              Submit MSME Loan Application
            </button>
          </form>
        </div>

        {/* Document Upload */}
        <div className="bg-white border border-slate-200 rounded-lg p-4 space-y-3">
          <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
            <IconUpload className="h-4 w-4" stroke={1.75} />
            Document Upload & PyMuPDF Extraction
          </div>
          <form onSubmit={handleUpload} className="space-y-2.5 text-xs">
            <select value={selectedCaseId} onChange={(e) => setSelectedCaseId(e.target.value)} className="w-full border border-slate-300 rounded px-2.5 py-2">
              <option value="">Select Case...</option>
              {cases.map((c) => (
                <option key={c.case_id} value={c.case_id}>{c.case_id} — {c.business_name}</option>
              ))}
            </select>
            <select value={docType} onChange={(e) => setDocType(e.target.value)} className="w-full border border-slate-300 rounded px-2.5 py-2">
              <option value="BANK_STATEMENT">Bank Statement (PDF/CSV)</option>
              <option value="GST_RETURN">GST Return (GSTR-1/3B)</option>
              <option value="ITR">Income Tax Return (ITR-V)</option>
              <option value="FINANCIAL_STATEMENT">Financial Statement</option>
              <option value="KYC_PAN">PAN / KYC Document</option>
              <option value="UDYAM_CERT">Udyam Certificate</option>
            </select>
            <input type="file" onChange={(e) => setFile(e.target.files?.[0] || null)} className="w-full text-xs" />
            <button type="submit" disabled={!file || !selectedCaseId} className="w-full rounded bg-slate-900 text-white py-2 font-medium disabled:opacity-50">
              Upload & Extract Evidence
            </button>
          </form>
          <div className="pt-3 border-t border-slate-100 grid grid-cols-1 sm:grid-cols-2 gap-2">
            <button
              type="button"
              disabled={!selectedCaseId}
              onClick={async () => {
                if (!selectedCaseId) return;
                setError(null);
                try {
                  const c = await api.createAAConsent(selectedCaseId);
                  const f = await api.fetchAAData(selectedCaseId, c.consent_id);
                  setFeedback(
                    `AA Consent ${c.consent_id} (${c.aa_handle}) fetched: ` +
                      f.fip_sources_fetched.map((s: any) => `${s.fip}: ${s.records}`).join(', ')
                  );
                } catch (err: any) {
                  setError(err.message);
                }
              }}
              className="w-full rounded border border-slate-300 bg-slate-50 text-slate-800 py-2 px-2 text-xs font-medium hover:bg-slate-100 disabled:opacity-50"
            >
              Fetch via Account Aggregator
            </button>
            <button
              type="button"
              disabled={!selectedCaseId}
              onClick={async () => {
                if (!selectedCaseId) return;
                setError(null);
                try {
                  const dl = await api.fetchDigiLocker(selectedCaseId);
                  setFeedback(
                    `DigiLocker Pull ${dl.pull_id}: ` +
                      (dl.pulled_documents.length > 0
                        ? dl.pulled_documents.map((d: any) => d.doc_type).join(', ')
                        : 'No KYC/Udyam records on file for this case.')
                  );
                } catch (err: any) {
                  setError(err.message);
                }
              }}
              className="w-full rounded border border-slate-300 bg-slate-50 text-slate-800 py-2 px-2 text-xs font-medium hover:bg-slate-100 disabled:opacity-50"
            >
              Fetch KYC / Udyam via DigiLocker
            </button>
          </div>
        </div>

        {/* Voice Assistant with Live Mic STT & TTS */}
        <div className="bg-white border border-slate-200 rounded-lg p-4 space-y-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
              <IconMicrophone className="h-4 w-4" stroke={1.75} />
              {t.voiceAssistant} (EN / தமிழ் / हिन्दी)
            </div>
            <label className="inline-flex items-center gap-1 text-[11px] text-slate-600 cursor-pointer">
              <input type="checkbox" checked={ttsEnabled} onChange={(e) => setTtsEnabled(e.target.checked)} />
              <IconVolume className="h-3.5 w-3.5" stroke={1.75} /> Speak Reply
            </label>
          </div>
          <div className="h-36 overflow-y-auto border border-slate-100 bg-slate-50 rounded p-2.5 space-y-2 text-xs">
            {voiceLog.length === 0 ? (
              <p className="text-slate-400">Click the mic or type to ask about your application status or pending documents...</p>
            ) : (
              voiceLog.map((m, i) => (
                <div key={i}>
                  <span className="font-semibold text-slate-800">{m.speaker}: </span>
                  <span className="text-slate-700">{m.text}</span>
                </div>
              ))
            )}
          </div>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              sendVoiceTurn(voiceMsg);
            }}
            className="flex gap-2 text-xs"
          >
            <button
              type="button"
              onClick={handleToggleMic}
              className={`inline-flex items-center gap-1 rounded px-3 py-2 font-medium border ${
                listening ? 'bg-rose-600 text-white border-rose-600' : 'bg-white text-slate-700 border-slate-300 hover:bg-slate-50'
              }`}
            >
              {listening ? <IconMicrophoneOff className="h-3.5 w-3.5" stroke={1.75} /> : <IconMicrophone className="h-3.5 w-3.5" stroke={1.75} />}
              {listening ? 'Listening...' : 'Speak'}
            </button>
            <input value={voiceMsg} onChange={(e) => setVoiceMsg(e.target.value)} placeholder="Type or speak your question..." className="flex-1 border border-slate-300 rounded px-2.5 py-2" />
            <button type="submit" className="rounded bg-slate-900 text-white px-4 py-2 font-medium">Send</button>
          </form>
        </div>

        {/* Video Verification with Live Webcam & Recording */}
        <div className="bg-white border border-slate-200 rounded-lg p-4 space-y-3">
          <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
            <IconVideo className="h-4 w-4" stroke={1.75} />
            {t.videoKyc} (Consent-Based)
          </div>
          <label className="flex items-center gap-2 text-xs text-slate-700">
            <input type="checkbox" checked={videoConsent} onChange={(e) => setVideoConsent(e.target.checked)} />
            I consent to recording this verification session for Credit Officer review.
          </label>
          <div className="flex flex-wrap gap-2">
            <button onClick={handleStartVideoSession} disabled={!selectedCaseId} className="rounded bg-slate-900 text-white px-3 py-2 text-xs font-medium disabled:opacity-50">
              Create Video Session
            </button>
            {!cameraOn ? (
              <button type="button" onClick={handleStartCamera} className="inline-flex items-center gap-1 rounded border border-slate-300 px-3 py-2 text-xs font-medium hover:bg-slate-50">
                <IconVideo className="h-3.5 w-3.5" stroke={1.75} /> Enable Camera
              </button>
            ) : (
              <>
                <button type="button" onClick={handleToggleRecord} className={`rounded px-3 py-2 text-xs font-medium text-white ${recording ? 'bg-rose-600' : 'bg-emerald-700'}`}>
                  {recording ? 'Stop & Upload Recording' : 'Start Recording'}
                </button>
                <button type="button" onClick={handleStopCamera} className="inline-flex items-center gap-1 rounded border border-slate-300 px-3 py-2 text-xs font-medium">
                  <IconVideoOff className="h-3.5 w-3.5" stroke={1.75} /> Stop Camera
                </button>
              </>
            )}
          </div>
          <video ref={videoElRef} autoPlay muted playsInline className={`w-full rounded border border-slate-200 bg-slate-900 ${cameraOn ? 'h-44' : 'hidden'}`} />
          {videoSession && (
            <div className="p-2.5 bg-slate-50 border border-slate-200 rounded text-xs space-y-1">
              <div className="font-semibold">Session: {videoSession.video_session_id} ({videoSession.review_status})</div>
              {videoSession.checklist.map((item: any) => (
                <div key={item.item_id} className="text-[11px] text-slate-600">
                  [{item.checked ? 'x' : ' '}] {item.label}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
