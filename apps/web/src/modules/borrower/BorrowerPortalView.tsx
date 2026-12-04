import React, { useEffect, useRef, useState } from 'react';
import {
  IconArrowLeft,
  IconArrowRight,
  IconBuildingStore,
  IconCheck,
  IconCircleCheck,
  IconCirclePlus,
  IconCloudUpload,
  IconFileText,
  IconIdBadge2,
  IconMicrophone,
  IconMicrophoneOff,
  IconSend,
  IconShieldCheck,
  IconTrash,
  IconUpload,
  IconVideo,
  IconVideoOff,
  IconVolume,
} from '@tabler/icons-react';
import { api } from '../../services/api';
import { formatINR, Language, TRANSLATIONS } from '../../i18n/translations';
import { AlertBanner, BannerHero, EmptyState, StatusPill, SurfaceCard } from '../../components';

const SPEECH_LANG_MAP: Record<Language, string> = {
  en: 'en-IN',
  ta: 'ta-IN',
  hi: 'hi-IN',
};

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export const BorrowerPortalView: React.FC<{
  language: Language;
  cases: any[];
  onRefresh: () => void;
}> = ({ language, cases, onRefresh }) => {
  const t = TRANSLATIONS[language];

  // Guided multi-step application state
  const [appStep, setAppStep] = useState<1 | 2 | 3>(1);
  const [businessName, setBusinessName] = useState('');
  const [ownerName, setOwnerName] = useState('');
  const [sector, setSector] = useState('Fabricated Metal Products');
  const [turnover, setTurnover] = useState(5000000);
  const [amount, setAmount] = useState(800000);
  const [tenure, setTenure] = useState(36);
  const [submittingApp, setSubmittingApp] = useState(false);

  // Active case & document upload dropzone state
  const [selectedCaseId, setSelectedCaseId] = useState<string>(cases[0]?.case_id || '');
  const [docType, setDocType] = useState('BANK_STATEMENT');
  const [file, setFile] = useState<File | null>(null);
  const [dragActive, setDragActive] = useState(false);
  const [uploadingDoc, setUploadingDoc] = useState(false);
  const [sessionDocsCount, setSessionDocsCount] = useState(0);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  // Consent cards state (Account Aggregator & DigiLocker)
  const [aaBusy, setAaBusy] = useState(false);
  const [aaStatus, setAaStatus] = useState<string | null>(null);
  const [dlBusy, setDlBusy] = useState(false);
  const [dlStatus, setDlStatus] = useState<string | null>(null);

  // Voice STT / TTS state
  const [voiceMsg, setVoiceMsg] = useState('');
  const [voiceLog, setVoiceLog] = useState<{ speaker: string; text: string; isUser?: boolean }[]>([]);
  const [listening, setListening] = useState(false);
  const [voiceSending, setVoiceSending] = useState(false);
  const [ttsEnabled, setTtsEnabled] = useState(true);
  const recognitionRef = useRef<any>(null);

  // Video KYC webcam & recording state
  const [videoConsent, setVideoConsent] = useState(true);
  const [videoSession, setVideoSession] = useState<any>(null);
  const [videoBusy, setVideoBusy] = useState(false);
  const [cameraOn, setCameraOn] = useState(false);
  const [recording, setRecording] = useState(false);
  const [videoUploaded, setVideoUploaded] = useState(false);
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

  const selectedCase = cases.find((c) => c.case_id === selectedCaseId);

  // Journey progress derived strictly from real borrower state
  const hasCase = cases.length > 0;
  const hasEvidence = sessionDocsCount > 0 || Boolean(aaStatus) || Boolean(dlStatus);
  const hasVerification = Boolean(videoSession) || videoUploaded || voiceLog.length > 0;
  const completedMilestones = [hasCase, hasEvidence, hasVerification].filter(Boolean).length;
  const progressPct = Math.round((completedMilestones / 3) * 100);

  const speakText = (text: string) => {
    if (!ttsEnabled || typeof window === 'undefined' || !('speechSynthesis' in window)) return;
    window.speechSynthesis.cancel();
    const utter = new SpeechSynthesisUtterance(text);
    utter.lang = SPEECH_LANG_MAP[language];
    window.speechSynthesis.speak(utter);
  };

  const handleCreateApp = async (e: React.FormEvent) => {
    e.preventDefault();
    if (appStep < 3) {
      setAppStep((prev) => (prev === 1 ? 2 : 3));
      return;
    }
    setError(null);
    setFeedback(null);
    setSubmittingApp(true);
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
      setFeedback(`Application submitted successfully (${res.case_id}). You can now upload statements or connect consents below.`);
      setSelectedCaseId(res.case_id);
      setBusinessName('');
      setOwnerName('');
      setAppStep(1);
      onRefresh();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setSubmittingApp(false);
    }
  };

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file || !selectedCaseId) return;
    setError(null);
    setFeedback(null);
    setUploadingDoc(true);
    try {
      const res = await api.uploadDocument(selectedCaseId, docType, file);
      setSessionDocsCount((n) => n + 1);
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
      if (fileInputRef.current) fileInputRef.current.value = '';
    } catch (err: any) {
      setError(err.message);
    } finally {
      setUploadingDoc(false);
    }
  };

  const handleDrop = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    e.stopPropagation();
    setDragActive(false);
    const dropped = e.dataTransfer.files?.[0];
    if (dropped) setFile(dropped);
  };

  const handleFetchAA = async () => {
    if (!selectedCaseId) return;
    setError(null);
    setFeedback(null);
    setAaBusy(true);
    try {
      const c = await api.createAAConsent(selectedCaseId);
      const f = await api.fetchAAData(selectedCaseId, c.consent_id);
      const summary = f.fip_sources_fetched.map((s: any) => `${s.fip}: ${s.records}`).join(', ');
      setAaStatus(`Consent ${c.consent_id} (${c.aa_handle})`);
      setFeedback(`Account Aggregator Consent ${c.consent_id} (${c.aa_handle}) fetched: ${summary}`);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setAaBusy(false);
    }
  };

  const handleFetchDigiLocker = async () => {
    if (!selectedCaseId) return;
    setError(null);
    setFeedback(null);
    setDlBusy(true);
    try {
      const dl = await api.fetchDigiLocker(selectedCaseId);
      const docsSummary =
        dl.pulled_documents.length > 0
          ? dl.pulled_documents.map((d: any) => d.doc_type).join(', ')
          : 'No KYC/Udyam records on file for this case.';
      setDlStatus(`Pull ${dl.pull_id}`);
      setFeedback(`DigiLocker Pull ${dl.pull_id}: ${docsSummary}`);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setDlBusy(false);
    }
  };

  const sendVoiceTurn = async (textToSend: string) => {
    if (!textToSend.trim() || !selectedCaseId) return;
    setError(null);
    setVoiceSending(true);
    try {
      const res = await api.voiceInteract({
        case_id: selectedCaseId,
        language,
        consent_captured: true,
        message: textToSend,
      });
      setVoiceLog((prev) => [
        ...prev,
        { speaker: 'You', text: textToSend, isUser: true },
        { speaker: `CredNexus (${res.language.toUpperCase()})`, text: res.reply_text, isUser: false },
      ]);
      speakText(res.reply_text);
      setVoiceMsg('');
    } catch (err: any) {
      setError(err.message);
    } finally {
      setVoiceSending(false);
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
          setVideoUploaded(true);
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
    setVideoBusy(true);
    try {
      const res = await api.createVideoSession({
        case_id: selectedCaseId,
        consent_captured: videoConsent,
        language,
      });
      setVideoSession(res);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setVideoBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Guided Progress Banner with ribbon-flow.jpg */}
      <BannerHero
        imageSrc="/assets/ribbon-flow.jpg"
        badge={
          <>
            <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
            MSME Borrower Onboarding &amp; Consent Portal
          </>
        }
        title="Guided MSME Credit Application &amp; Verification"
        subtitle="Complete your application at your own pace. Connect verified financial records via Account Aggregator or DigiLocker, upload statements, and verify in your preferred language."
        rightSlot={
          <div className="rounded-2xl border border-stone-200/90 bg-white/95 backdrop-blur-xs px-4 py-3 shadow-xs min-w-[230px]">
            <div className="flex items-center justify-between text-[11px] font-medium text-slate-600 mb-1.5">
              <span>Application Readiness</span>
              <span className="font-semibold text-slate-900 tabular-nums">{progressPct}%</span>
            </div>
            <div className="h-2 w-full rounded-full bg-stone-200 overflow-hidden">
              <div
                className="h-full rounded-full bg-emerald-600 transition-all duration-300"
                style={{ width: `${Math.max(progressPct, 8)}%` }}
              />
            </div>
            <div className="mt-2 flex items-center justify-between text-[11px] text-slate-500 tabular-nums">
              <span>Active Cases: <strong className="text-slate-900">{cases.length}</strong></span>
              {selectedCase && <StatusPill label={selectedCase.status} />}
            </div>
          </div>
        }
      />

      {/* Active Case Context Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-stone-200/90 bg-white px-5 py-3.5 shadow-xs">
        <div className="flex items-center gap-3 min-w-0">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-stone-100 text-slate-700 shrink-0">
            <IconBuildingStore className="h-4 w-4" stroke={1.75} />
          </div>
          <div className="min-w-0">
            <div className="text-[11px] font-medium text-slate-500">Active Case Workspace</div>
            <div className="text-xs font-semibold text-slate-900 truncate">
              {selectedCase ? `${selectedCase.case_id} — ${selectedCase.business_name}` : 'No case selected yet — submit Step 1 below'}
            </div>
          </div>
        </div>
        <div className="flex items-center gap-2.5 w-full sm:w-auto">
          <label htmlFor="portal-case-select" className="text-[11px] font-medium text-slate-500 whitespace-nowrap">
            Switch Case:
          </label>
          <select
            id="portal-case-select"
            value={selectedCaseId}
            onChange={(e) => setSelectedCaseId(e.target.value)}
            className="flex-1 sm:w-72 border border-stone-300 rounded-xl px-3 py-1.5 text-xs bg-white text-slate-800 focus:outline-none focus:ring-2 focus:ring-slate-900/10"
          >
            <option value="">Select Case...</option>
            {cases.map((c) => (
              <option key={c.case_id} value={c.case_id}>
                {c.case_id} — {c.business_name} ({c.status})
              </option>
            ))}
          </select>
        </div>
      </div>

      {error && <AlertBanner variant="error" message={error} onDismiss={() => setError(null)} />}
      {feedback && <AlertBanner variant="success" message={feedback} onDismiss={() => setFeedback(null)} />}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* 1. Guided Multi-Step Loan Application (6 cols) */}
        <div className="lg:col-span-6">
          <SurfaceCard
            eyebrow={`Step ${appStep} of 3`}
            title={t.newApplication}
            description="Share your business profile and requested facility in three quick steps."
            icon={<IconCirclePlus className="h-4.5 w-4.5" stroke={1.75} />}
          >
            {/* Interactive Step Markers */}
            <div className="mb-5">
              <div className="grid grid-cols-3 gap-2">
                {[
                  { step: 1 as const, label: 'Business Profile' },
                  { step: 2 as const, label: 'Loan & Turnover' },
                  { step: 3 as const, label: 'Review & Submit' },
                ].map((s) => {
                  const isActive = appStep === s.step;
                  const isDone = appStep > s.step;
                  return (
                    <button
                      key={s.step}
                      type="button"
                      onClick={() => setAppStep(s.step)}
                      className={`flex items-center gap-2 rounded-xl border px-3 py-2 text-left text-xs transition-all cursor-pointer ${
                        isActive
                          ? 'border-slate-900 bg-slate-900 text-white shadow-xs'
                          : isDone
                          ? 'border-emerald-200 bg-emerald-50 text-emerald-900'
                          : 'border-stone-200 bg-stone-50/70 text-slate-600 hover:bg-stone-100'
                      }`}
                    >
                      <span
                        className={`flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-[10px] font-semibold ${
                          isActive
                            ? 'bg-white text-slate-900'
                            : isDone
                            ? 'bg-emerald-600 text-white'
                            : 'bg-white border border-stone-300 text-slate-600'
                        }`}
                      >
                        {isDone ? <IconCheck className="h-3 w-3" stroke={2.5} /> : s.step}
                      </span>
                      <span className="font-medium truncate">{s.label}</span>
                    </button>
                  );
                })}
              </div>
            </div>

            <form onSubmit={handleCreateApp} className="space-y-4 text-xs">
              {appStep === 1 && (
                <div className="space-y-3.5">
                  <div>
                    <label className="block text-xs font-medium text-slate-700 mb-1.5">
                      MSME Business Legal / Trade Name
                    </label>
                    <input
                      required
                      placeholder="e.g. Sri Murugan Precision Works"
                      value={businessName}
                      onChange={(e) => setBusinessName(e.target.value)}
                      className="w-full border border-stone-300 rounded-xl px-3.5 py-2.5 text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-slate-900/10 focus:border-slate-500"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-slate-700 mb-1.5">
                      Promoter / Primary Owner Name
                    </label>
                    <input
                      required
                      placeholder="e.g. Karthik Subramanian"
                      value={ownerName}
                      onChange={(e) => setOwnerName(e.target.value)}
                      className="w-full border border-stone-300 rounded-xl px-3.5 py-2.5 text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-slate-900/10 focus:border-slate-500"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-slate-700 mb-1.5">
                      Industry Sector
                    </label>
                    <input
                      required
                      value={sector}
                      onChange={(e) => setSector(e.target.value)}
                      placeholder="e.g. Fabricated Metal Products"
                      className="w-full border border-stone-300 rounded-xl px-3.5 py-2.5 text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-slate-900/10 focus:border-slate-500"
                    />
                  </div>
                </div>
              )}

              {appStep === 2 && (
                <div className="space-y-3.5">
                  <div>
                    <div className="flex items-center justify-between mb-1.5">
                      <label className="text-xs font-medium text-slate-700">Annual Turnover (TTM, INR)</label>
                      <span className="text-[11px] font-semibold text-slate-800 tabular-nums">
                        {formatINR(turnover)}
                      </span>
                    </div>
                    <input
                      type="number"
                      min={100000}
                      required
                      value={turnover}
                      onChange={(e) => setTurnover(Number(e.target.value))}
                      className="w-full border border-stone-300 rounded-xl px-3.5 py-2.5 text-sm tabular-nums focus:outline-none focus:ring-2 focus:ring-slate-900/10 focus:border-slate-500"
                    />
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <div>
                      <div className="flex items-center justify-between mb-1.5">
                        <label className="text-xs font-medium text-slate-700">Requested Loan (INR)</label>
                        <span className="text-[11px] font-semibold text-emerald-700 tabular-nums">
                          {formatINR(amount)}
                        </span>
                      </div>
                      <input
                        type="number"
                        min={50000}
                        required
                        value={amount}
                        onChange={(e) => setAmount(Number(e.target.value))}
                        className="w-full border border-stone-300 rounded-xl px-3.5 py-2.5 text-sm tabular-nums focus:outline-none focus:ring-2 focus:ring-slate-900/10 focus:border-slate-500"
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-medium text-slate-700 mb-1.5">
                        Repayment Tenure (Months)
                      </label>
                      <input
                        type="number"
                        min={6}
                        max={84}
                        required
                        value={tenure}
                        onChange={(e) => setTenure(Number(e.target.value))}
                        className="w-full border border-stone-300 rounded-xl px-3.5 py-2.5 text-sm tabular-nums focus:outline-none focus:ring-2 focus:ring-slate-900/10 focus:border-slate-500"
                      />
                    </div>
                  </div>
                </div>
              )}

              {appStep === 3 && (
                <div className="rounded-xl border border-stone-200 bg-stone-50/70 p-4 space-y-2.5">
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                    Application Summary
                  </div>
                  <div className="grid grid-cols-2 gap-y-2 gap-x-4 text-xs">
                    <div>
                      <div className="text-slate-500">Business Name</div>
                      <div className="font-semibold text-slate-900">{businessName || '—'}</div>
                    </div>
                    <div>
                      <div className="text-slate-500">Promoter</div>
                      <div className="font-semibold text-slate-900">{ownerName || '—'}</div>
                    </div>
                    <div>
                      <div className="text-slate-500">Sector</div>
                      <div className="font-semibold text-slate-900">{sector || '—'}</div>
                    </div>
                    <div>
                      <div className="text-slate-500">Annual Turnover</div>
                      <div className="font-semibold text-slate-900 tabular-nums">{formatINR(turnover)}</div>
                    </div>
                    <div>
                      <div className="text-slate-500">Requested Facility</div>
                      <div className="font-semibold text-emerald-700 tabular-nums">{formatINR(amount)}</div>
                    </div>
                    <div>
                      <div className="text-slate-500">Tenure</div>
                      <div className="font-semibold text-slate-900 tabular-nums">{tenure} months</div>
                    </div>
                  </div>
                  {(!businessName.trim() || !ownerName.trim()) && (
                    <p className="text-[11px] text-amber-700 pt-1">
                      Please fill in Business Name and Promoter Name in Step 1 before submitting.
                    </p>
                  )}
                </div>
              )}

              <div className="flex items-center justify-between gap-3 pt-2">
                {appStep > 1 ? (
                  <button
                    type="button"
                    onClick={() => setAppStep((prev) => (prev === 3 ? 2 : 1))}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-stone-300 bg-white px-4 py-2.5 text-xs font-medium text-slate-700 hover:bg-stone-50 cursor-pointer"
                  >
                    <IconArrowLeft className="h-3.5 w-3.5" stroke={1.75} />
                    Back
                  </button>
                ) : (
                  <span className="text-[11px] text-slate-400">Draft saved locally until submitted</span>
                )}

                {appStep < 3 ? (
                  <button
                    type="submit"
                    className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900 px-5 py-2.5 text-xs font-medium text-white hover:bg-slate-800 transition-colors cursor-pointer"
                  >
                    Continue
                    <IconArrowRight className="h-3.5 w-3.5" stroke={1.75} />
                  </button>
                ) : (
                  <button
                    type="submit"
                    disabled={submittingApp || !businessName.trim() || !ownerName.trim()}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-700 px-5 py-2.5 text-xs font-medium text-white hover:bg-emerald-800 disabled:opacity-50 transition-colors cursor-pointer"
                  >
                    <IconCircleCheck className="h-4 w-4" stroke={1.75} />
                    {submittingApp ? 'Submitting...' : 'Submit MSME Loan Application'}
                  </button>
                )}
              </div>
            </form>
          </SurfaceCard>
        </div>

        {/* 2. Drag-and-Drop Document Dropzone & Consent Cards (6 cols) */}
        <div className="lg:col-span-6 space-y-5">
          <SurfaceCard
            eyebrow="Evidence Upload"
            title="Financial Documents &amp; PyMuPDF Extraction"
            description="Drag &amp; drop PDF or CSV statements for instant OCR verification."
            icon={<IconUpload className="h-4.5 w-4.5" stroke={1.75} />}
          >
            <form onSubmit={handleUpload} className="space-y-3.5 text-xs">
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1.5">Document Type</label>
                <select
                  value={docType}
                  onChange={(e) => setDocType(e.target.value)}
                  className="w-full border border-stone-300 rounded-xl px-3 py-2.5 bg-white text-slate-800 focus:outline-none focus:ring-2 focus:ring-slate-900/10"
                >
                  <option value="BANK_STATEMENT">Bank Statement (PDF/CSV)</option>
                  <option value="GST_RETURN">GST Return (GSTR-1/3B)</option>
                  <option value="ITR">Income Tax Return (ITR-V)</option>
                  <option value="FINANCIAL_STATEMENT">Financial Statement</option>
                  <option value="KYC_PAN">PAN / KYC Document</option>
                  <option value="UDYAM_CERT">Udyam Certificate</option>
                </select>
              </div>

              {/* Dropzone */}
              <div
                onDragOver={(e) => {
                  e.preventDefault();
                  setDragActive(true);
                }}
                onDragLeave={() => setDragActive(false)}
                onDrop={handleDrop}
                onClick={() => fileInputRef.current?.click()}
                className={`rounded-2xl border-2 border-dashed p-6 text-center transition-colors cursor-pointer ${
                  dragActive
                    ? 'border-slate-900 bg-stone-100'
                    : 'border-stone-300 bg-stone-50/70 hover:border-slate-400 hover:bg-stone-100/70'
                }`}
              >
                <input
                  ref={fileInputRef}
                  type="file"
                  onChange={(e) => setFile(e.target.files?.[0] || null)}
                  className="hidden"
                />
                <div className="mx-auto mb-2.5 flex h-10 w-10 items-center justify-center rounded-full bg-white border border-stone-200 text-slate-700 shadow-xs">
                  <IconCloudUpload className="h-5 w-5" stroke={1.75} />
                </div>
                <p className="text-xs font-semibold text-slate-800">
                  Drag and drop your file here, or <span className="underline">click to browse</span>
                </p>
                <p className="mt-1 text-[11px] text-slate-500">
                  Supports PDF, CSV, PNG/JPG · Auto-checked for readability &amp; document match
                </p>
              </div>

              {file && (
                <div className="flex items-center justify-between gap-3 rounded-xl border border-stone-200 bg-stone-50 px-3.5 py-2.5">
                  <div className="flex items-center gap-2.5 min-w-0">
                    <IconFileText className="h-4 w-4 text-slate-600 shrink-0" stroke={1.75} />
                    <div className="min-w-0">
                      <div className="text-xs font-medium text-slate-900 truncate">{file.name}</div>
                      <div className="text-[11px] text-slate-500 tabular-nums">{formatBytes(file.size)}</div>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => {
                      setFile(null);
                      if (fileInputRef.current) fileInputRef.current.value = '';
                    }}
                    aria-label="Remove selected file"
                    className="rounded-lg p-1 text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition-colors cursor-pointer"
                  >
                    <IconTrash className="h-4 w-4" stroke={1.75} />
                  </button>
                </div>
              )}

              <button
                type="submit"
                disabled={!file || !selectedCaseId || uploadingDoc}
                className="w-full rounded-xl bg-slate-900 text-white py-2.5 font-medium hover:bg-slate-800 disabled:opacity-50 transition-colors cursor-pointer"
              >
                {uploadingDoc ? 'Extracting Evidence...' : 'Upload & Extract Evidence'}
              </button>
            </form>
          </SurfaceCard>

          {/* Consent Cards: Account Aggregator + DigiLocker */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div className="rounded-2xl border border-stone-200/90 bg-white p-4 shadow-xs flex flex-col justify-between gap-3">
              <div>
                <div className="flex items-center justify-between gap-2 mb-2">
                  <div className="flex items-center gap-2">
                    <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-700">
                      <IconShieldCheck className="h-4 w-4" stroke={1.75} />
                    </div>
                    <span className="text-xs font-semibold text-slate-900">Account Aggregator</span>
                  </div>
                  {aaStatus && <StatusPill label="FETCHED" tone="success" />}
                </div>
                <p className="text-[11px] text-slate-600 leading-relaxed">
                  Consent-based read-only fetch of Deposit, GSTR, ITR &amp; Bureau FIPs.
                </p>
                {aaStatus && (
                  <p className="mt-1.5 text-[11px] font-mono text-emerald-800 truncate">{aaStatus}</p>
                )}
              </div>
              <button
                type="button"
                disabled={!selectedCaseId || aaBusy}
                onClick={handleFetchAA}
                className="w-full rounded-xl border border-stone-300 bg-stone-50 text-slate-900 py-2 px-3 text-xs font-medium hover:bg-stone-100 disabled:opacity-50 transition-colors cursor-pointer"
              >
                {aaBusy ? 'Connecting AA...' : 'Approve & Fetch AA Data'}
              </button>
            </div>

            <div className="rounded-2xl border border-stone-200/90 bg-white p-4 shadow-xs flex flex-col justify-between gap-3">
              <div>
                <div className="flex items-center justify-between gap-2 mb-2">
                  <div className="flex items-center gap-2">
                    <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-sky-50 border border-sky-200 text-sky-700">
                      <IconIdBadge2 className="h-4 w-4" stroke={1.75} />
                    </div>
                    <span className="text-xs font-semibold text-slate-900">DigiLocker KYC</span>
                  </div>
                  {dlStatus && <StatusPill label="PULLED" tone="info" />}
                </div>
                <p className="text-[11px] text-slate-600 leading-relaxed">
                  Instantly pull verified PAN, Aadhaar KYC, and Udyam MSME registration.
                </p>
                {dlStatus && (
                  <p className="mt-1.5 text-[11px] font-mono text-sky-800 truncate">{dlStatus}</p>
                )}
              </div>
              <button
                type="button"
                disabled={!selectedCaseId || dlBusy}
                onClick={handleFetchDigiLocker}
                className="w-full rounded-xl border border-stone-300 bg-stone-50 text-slate-900 py-2 px-3 text-xs font-medium hover:bg-stone-100 disabled:opacity-50 transition-colors cursor-pointer"
              >
                {dlBusy ? 'Pulling DigiLocker...' : 'Fetch KYC / Udyam'}
              </button>
            </div>
          </div>
        </div>

        {/* 3. Voice Assistant Card (6 cols) */}
        <div className="lg:col-span-6">
          <SurfaceCard
            eyebrow="Multilingual Guidance"
            title={`${t.voiceAssistant} (EN / தமிழ் / हिन्दी)`}
            description="Ask questions about required documents, eligibility, or application progress."
            icon={<IconMicrophone className="h-4.5 w-4.5" stroke={1.75} />}
            action={
              <label className="inline-flex items-center gap-1.5 text-[11px] text-slate-700 cursor-pointer bg-stone-50 border border-stone-200 rounded-lg px-2.5 py-1.5">
                <input
                  type="checkbox"
                  checked={ttsEnabled}
                  onChange={(e) => setTtsEnabled(e.target.checked)}
                />
                <IconVolume className="h-3.5 w-3.5" stroke={1.75} />
                Speak Reply
              </label>
            }
          >
            <div className="space-y-3.5">
              <div className="h-48 overflow-y-auto rounded-xl border border-stone-200 bg-stone-50/60 p-3 space-y-2.5 text-xs">
                {voiceLog.length === 0 ? (
                  <EmptyState
                    compact
                    icon={<IconMicrophone className="h-4 w-4" stroke={1.75} />}
                    title="Ready when you are"
                    description={
                      selectedCaseId
                        ? 'Tap Speak or type a question in English, Tamil, or Hindi.'
                        : 'Select or submit an application case first to start voice guidance.'
                    }
                  />
                ) : (
                  voiceLog.map((m, i) => (
                    <div
                      key={i}
                      className={`rounded-xl px-3.5 py-2.5 max-w-[90%] ${
                        m.isUser
                          ? 'ml-auto bg-slate-900 text-white'
                          : 'bg-white border border-stone-200 text-slate-800 shadow-xs'
                      }`}
                    >
                      <div
                        className={`text-[10px] font-semibold mb-0.5 ${
                          m.isUser ? 'text-slate-300' : 'text-slate-500'
                        }`}
                      >
                        {m.speaker}
                      </div>
                      <div className="leading-relaxed">{m.text}</div>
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
                  disabled={!selectedCaseId}
                  className={`inline-flex items-center gap-1.5 rounded-xl px-3.5 py-2.5 font-medium border transition-colors cursor-pointer disabled:opacity-50 ${
                    listening
                      ? 'bg-rose-600 text-white border-rose-600'
                      : 'bg-white text-slate-700 border-stone-300 hover:bg-stone-50'
                  }`}
                >
                  {listening ? (
                    <IconMicrophoneOff className="h-3.5 w-3.5" stroke={1.75} />
                  ) : (
                    <IconMicrophone className="h-3.5 w-3.5" stroke={1.75} />
                  )}
                  {listening ? 'Listening...' : 'Speak'}
                </button>
                <input
                  value={voiceMsg}
                  onChange={(e) => setVoiceMsg(e.target.value)}
                  placeholder="Type or speak your question..."
                  className="flex-1 border border-stone-300 rounded-xl px-3.5 py-2.5 focus:outline-none focus:ring-2 focus:ring-slate-900/10 focus:border-slate-500"
                />
                <button
                  type="submit"
                  disabled={!selectedCaseId || !voiceMsg.trim() || voiceSending}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900 text-white px-4 py-2.5 font-medium hover:bg-slate-800 disabled:opacity-50 transition-colors cursor-pointer"
                >
                  <IconSend className="h-3.5 w-3.5" stroke={1.75} />
                  Send
                </button>
              </form>
            </div>
          </SurfaceCard>
        </div>

        {/* 4. Video Verification Card (6 cols) */}
        <div className="lg:col-span-6">
          <SurfaceCard
            eyebrow="Consent-Based KYC"
            title={t.videoKyc}
            description="Complete a short recorded verification for Credit Officer sign-off."
            icon={<IconVideo className="h-4.5 w-4.5" stroke={1.75} />}
            action={
              videoSession ? (
                <StatusPill label={videoSession.review_status || 'CREATED'} />
              ) : videoUploaded ? (
                <StatusPill label="UPLOADED" tone="success" />
              ) : null
            }
          >
            <div className="space-y-3.5">
              <label className="flex items-start gap-2.5 text-xs text-slate-700 bg-stone-50 border border-stone-200 rounded-xl px-3.5 py-2.5 cursor-pointer">
                <input
                  type="checkbox"
                  checked={videoConsent}
                  onChange={(e) => setVideoConsent(e.target.checked)}
                  className="mt-0.5"
                />
                <span className="leading-relaxed">
                  I explicitly consent to recording this live verification session for Credit Officer review and audit retention.
                </span>
              </label>

              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={handleStartVideoSession}
                  disabled={!selectedCaseId || videoBusy}
                  className="rounded-xl bg-slate-900 text-white px-4 py-2.5 text-xs font-medium hover:bg-slate-800 disabled:opacity-50 transition-colors cursor-pointer"
                >
                  {videoBusy ? 'Creating Session...' : 'Create Video Session'}
                </button>
                {!cameraOn ? (
                  <button
                    type="button"
                    onClick={handleStartCamera}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-stone-300 bg-white px-4 py-2.5 text-xs font-medium text-slate-700 hover:bg-stone-50 transition-colors cursor-pointer"
                  >
                    <IconVideo className="h-3.5 w-3.5" stroke={1.75} /> Enable Camera
                  </button>
                ) : (
                  <>
                    <button
                      type="button"
                      onClick={handleToggleRecord}
                      disabled={!selectedCaseId}
                      className={`rounded-xl px-4 py-2.5 text-xs font-medium text-white transition-colors cursor-pointer ${
                        recording ? 'bg-rose-600 hover:bg-rose-700' : 'bg-emerald-700 hover:bg-emerald-800'
                      }`}
                    >
                      {recording ? 'Stop & Upload Recording' : 'Start Recording'}
                    </button>
                    <button
                      type="button"
                      onClick={handleStopCamera}
                      className="inline-flex items-center gap-1.5 rounded-xl border border-stone-300 bg-white px-4 py-2.5 text-xs font-medium text-slate-700 hover:bg-stone-50 cursor-pointer"
                    >
                      <IconVideoOff className="h-3.5 w-3.5" stroke={1.75} /> Stop Camera
                    </button>
                  </>
                )}
              </div>

              <video
                ref={videoElRef}
                autoPlay
                muted
                playsInline
                className={`w-full rounded-xl border border-stone-200 bg-slate-900 object-cover ${
                  cameraOn ? 'h-48' : 'hidden'
                }`}
              />

              {videoSession ? (
                <div className="p-3.5 bg-stone-50 border border-stone-200 rounded-xl text-xs space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-slate-900 font-mono">
                      {videoSession.video_session_id}
                    </span>
                    <StatusPill label={videoSession.review_status} />
                  </div>
                  <div className="space-y-1.5 pt-1">
                    {videoSession.checklist.map((item: any) => (
                      <div key={item.item_id} className="flex items-center gap-2 text-[11px] text-slate-700">
                        <span
                          className={`flex h-4 w-4 items-center justify-center rounded border ${
                            item.checked
                              ? 'bg-emerald-600 border-emerald-600 text-white'
                              : 'bg-white border-stone-300 text-transparent'
                          }`}
                        >
                          <IconCheck className="h-2.5 w-2.5" stroke={2.5} />
                        </span>
                        <span>{item.label}</span>
                      </div>
                    ))}
                  </div>
                </div>
              ) : (
                !cameraOn && (
                  <EmptyState
                    compact
                    icon={<IconVideo className="h-4 w-4" stroke={1.75} />}
                    title="No active video session"
                    description="Create a verification session or enable your camera when you are ready."
                  />
                )
              )}
            </div>
          </SurfaceCard>
        </div>
      </div>
    </div>
  );
};
