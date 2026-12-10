import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  IconAlertCircle,
  IconArrowRight,
  IconBuildingBank,
  IconCheck,
  IconCircleCheck,
  IconCloudUpload,
  IconFileCheck,
  IconFilePlus,
  IconIdBadge2,
  IconLoader2,
  IconMicrophone,
  IconMicrophoneOff,
  IconPlus,
  IconSend,
  IconSparkles,
  IconVideo,
  IconVideoOff,
  IconVolume,
} from '@tabler/icons-react';
import { api } from '../../api';
import { formatINR, Language, TRANSLATIONS } from '../../i18n/translations';
import { IconBadge, StatusPill } from '../../components/ui';
import { AlertBanner } from '../../components';

const SPEECH_LANG_MAP: Record<Language, string> = {
  en: 'en-IN',
  ta: 'ta-IN',
  hi: 'hi-IN',
};

type BorrowerStep = 'apply' | 'documents' | 'kyc';

const DOC_CHECKLIST = [
  { type: 'BANK_STATEMENT', label: 'Bank Statement (6–12m)', hint: 'PDF or CSV' },
  { type: 'GST_RETURN', label: 'GST Returns (GSTR-1 / 3B)', hint: 'PDF or JSON/CSV' },
  { type: 'ITR', label: 'Income Tax Return (ITR-V)', hint: 'Latest assessment year' },
  { type: 'KYC_PAN', label: 'Business / Promoter PAN', hint: 'Or pull via DigiLocker' },
  { type: 'UDYAM_CERT', label: 'Udyam Registration', hint: 'MSME certificate' },
];

function estimateMonthlyEmi(principal: number, annualRatePct: number, months: number): number {
  if (!principal || !months || months <= 0) return 0;
  const r = annualRatePct / 12 / 100;
  if (r <= 0) return principal / months;
  const factor = Math.pow(1 + r, months);
  return (principal * r * factor) / (factor - 1);
}

export const BorrowerPortalView: React.FC<{
  language: Language;
  cases: any[];
  onRefresh: () => void;
}> = ({ language, cases, onRefresh }) => {
  const t = TRANSLATIONS[language];

  const [step, setStep] = useState<BorrowerStep>(cases.length > 0 ? 'documents' : 'apply');
  const [selectedCaseId, setSelectedCaseId] = useState<string>(cases[0]?.case_id || '');
  const [caseDetail, setCaseDetail] = useState<any>(null);
  const [videoSessions, setVideoSessions] = useState<any[]>([]);
  const [products, setProducts] = useState<any[]>([]);

  // Application form state
  const [businessName, setBusinessName] = useState('');
  const [ownerName, setOwnerName] = useState('');
  const [constitution, setConstitution] = useState('Proprietorship');
  const [promoterMobile, setPromoterMobile] = useState('');
  const [promoterEmail, setPromoterEmail] = useState('');
  const [promoterDob, setPromoterDob] = useState('');
  const [entityPan, setEntityPan] = useState('');
  const [businessAddress, setBusinessAddress] = useState('');
  const [pincode, setPincode] = useState('');
  const [declaredMonthlyEmi, setDeclaredMonthlyEmi] = useState('0');
  const [primaryBankName, setPrimaryBankName] = useState('HDFC Bank');
  const [accountType, setAccountType] = useState('Current');
  const [collateralType, setCollateralType] = useState('Commercial');
  const [estimatedPropertyValue, setEstimatedPropertyValue] = useState('');
  const [collateralAddress, setCollateralAddress] = useState('');
  const [consentBureau, setConsentBureau] = useState(false);
  const [consentGst, setConsentGst] = useState(false);
  const [consentAa, setConsentAa] = useState(false);
  const [gstin, setGstin] = useState('');
  const [udyamNumber, setUdyamNumber] = useState('');
  const [panNumber, setPanNumber] = useState('');
  const [productCode, setProductCode] = useState('WORKING_CAPITAL_TERM');
  const [sector, setSector] = useState('Fabricated Metal Products');
  const [stateName, setStateName] = useState('Tamil Nadu');
  const [vintageYears, setVintageYears] = useState(3.5);
  const [turnover, setTurnover] = useState(5000000);
  const [amount, setAmount] = useState(800000);
  const [tenure, setTenure] = useState(36);
  const [loanPurpose, setLoanPurpose] = useState('Working Capital & Inventory');

  // Document upload & AA/DigiLocker state
  const [docType, setDocType] = useState('BANK_STATEMENT');
  const [linkedGapId, setLinkedGapId] = useState<string | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [isDragging, setIsDragging] = useState(false);

  // Busy flags
  const [submittingApp, setSubmittingApp] = useState(false);
  const [uploadingDoc, setUploadingDoc] = useState(false);
  const [fetchingAA, setFetchingAA] = useState(false);
  const [fetchingDigi, setFetchingDigi] = useState(false);
  const [sendingVoice, setSendingVoice] = useState(false);
  const [creatingVideo, setCreatingVideo] = useState(false);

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
    api
      .listProducts()
      .then((rows) => {
        if (rows?.length) {
          setProducts(rows);
          setProductCode(rows[0].product_code);
        }
      })
      .catch(() => {
        // Fallback to default product code if catalog unavailable
      });
  }, []);

  useEffect(() => {
    if (!selectedCaseId && cases.length > 0) {
      setSelectedCaseId(cases[0].case_id);
      setStep((prev) => (prev === 'apply' ? 'documents' : prev));
    }
  }, [cases, selectedCaseId]);

  const loadCaseDetails = async (cid: string) => {
    if (!cid) {
      setCaseDetail(null);
      setVideoSessions([]);
      return;
    }
    try {
      const [ws, vs] = await Promise.all([
        api.getCaseWorkspace(cid).catch(() => null),
        api.listVideoSessions(cid).catch(() => []),
      ]);
      setCaseDetail(ws);
      setVideoSessions(vs || []);
      if (vs?.length && !videoSession) {
        setVideoSession(vs[0]);
      }
    } catch {
      // ignore background detail fetch errors
    }
  };

  useEffect(() => {
    loadCaseDetails(selectedCaseId);
  }, [selectedCaseId]);

  useEffect(() => {
    return () => {
      streamRef.current?.getTracks().forEach((tr) => tr.stop());
    };
  }, []);

  const activeCase = useMemo(
    () => cases.find((c) => c.case_id === selectedCaseId) || null,
    [cases, selectedCaseId]
  );

  const selectedProduct = useMemo(
    () => products.find((p) => p.product_code === productCode) || null,
    [products, productCode]
  );

  const illustrativeRate = selectedProduct?.base_interest_rate_pct ?? 11.25;
  const estimatedEmi = useMemo(
    () => estimateMonthlyEmi(amount, illustrativeRate, tenure),
    [amount, illustrativeRate, tenure]
  );

  const uploadedDocs: any[] = caseDetail?.documents || [];
  const openGaps: any[] = (caseDetail?.evidence_gaps || []).filter(
    (g: any) => g.status === 'OPEN' || g.status === 'REQUESTED'
  );
  const uploadedDocTypes = new Set(uploadedDocs.map((d) => d.doc_type));
  const hasVideoKyc =
    videoSessions.length > 0 || uploadedDocTypes.has('VIDEO_KYC');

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
    setFeedback(null);
    setSubmittingApp(true);
    try {
      const res = await api.createApplication({
        business_name: businessName,
        constitution,
        owner_name: ownerName,
        product_code: productCode,
        sector,
        state: stateName,
        vintage_years: vintageYears,
        annual_turnover_ttm_inr: turnover,
        requested_amount_inr: amount,
        requested_tenure_months: tenure,
        loan_purpose: loanPurpose,
        gstin: gstin.trim() ? gstin.trim().toUpperCase() : undefined,
        udyam_number: udyamNumber.trim() ? udyamNumber.trim().toUpperCase() : undefined,
        pan_number: panNumber.trim() ? panNumber.trim().toUpperCase() : undefined,
        submit_immediately: true,
      });
      setFeedback(
        `Application ${res.case_id} created! Next: upload your bank/GST documents or fetch them in one click.`
      );
      setSelectedCaseId(res.case_id);
      setBusinessName('');
      setOwnerName('');
      onRefresh();
      setStep('documents');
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
      const res = await api.uploadDocument(
        selectedCaseId,
        docType,
        file,
        linkedGapId || undefined
      );
      if (res.extraction?.needs_manual_review || res.extraction?.doc_type_match === false) {
        setError(
          `Uploaded ${res.doc_type}, flagged for quick officer check: ` +
            (res.extraction.review_reason || 'Low readability or category mismatch.')
        );
      } else {
        setFeedback(
          `${res.doc_type.replace(/_/g, ' ')} verified and attached to ${selectedCaseId}.`
        );
      }
      setFile(null);
      setLinkedGapId(null);
      await loadCaseDetails(selectedCaseId);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setUploadingDoc(false);
    }
  };

  const handleAAFetch = async () => {
    if (!selectedCaseId) return;
    setError(null);
    setFeedback(null);
    setFetchingAA(true);
    try {
      const c = await api.createAAConsent(selectedCaseId);
      const f = await api.fetchAAData(selectedCaseId, c.consent_id);
      setFeedback(
        `Account Aggregator linked (${c.aa_handle}): ` +
          f.fip_sources_fetched.map((s: any) => `${s.fip}: ${s.records} records`).join(', ')
      );
      await loadCaseDetails(selectedCaseId);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setFetchingAA(false);
    }
  };

  const handleDigiLockerFetch = async () => {
    if (!selectedCaseId) return;
    setError(null);
    setFeedback(null);
    setFetchingDigi(true);
    try {
      const dl = await api.fetchDigiLocker(selectedCaseId);
      setFeedback(
        `DigiLocker Pull ${dl.pull_id}: ` +
          (dl.pulled_documents.length > 0
            ? dl.pulled_documents.map((d: any) => d.doc_type).join(', ')
            : 'No KYC/Udyam records found on file for this case.')
      );
      await loadCaseDetails(selectedCaseId);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setFetchingDigi(false);
    }
  };

  const sendVoiceTurn = async (textToSend: string) => {
    if (!textToSend.trim() || !selectedCaseId) return;
    setError(null);
    setSendingVoice(true);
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
    } finally {
      setSendingVoice(false);
    }
  };

  const handleToggleMic = () => {
    const SpeechRec =
      (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!SpeechRec) {
      setError(
        'Voice microphone is not supported in this browser; please type your question below.'
      );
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
        const videoFile = new File([blob], `video_kyc_${selectedCaseId}.webm`, {
          type: 'video/webm',
        });
        try {
          await api.uploadDocument(selectedCaseId, 'VIDEO_KYC', videoFile);
          setFeedback(
            `Recorded Video KYC uploaded for ${selectedCaseId} and sent to your Credit Officer.`
          );
          await loadCaseDetails(selectedCaseId);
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
    setCreatingVideo(true);
    try {
      const res = await api.createVideoSession({
        case_id: selectedCaseId,
        consent_captured: videoConsent,
        language,
      });
      setVideoSession(res);
      setFeedback('Video KYC session started. Enable your camera to record a short clip.');
      await loadCaseDetails(selectedCaseId);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setCreatingVideo(false);
    }
  };

  const journeySteps = [
    { id: 'apply', num: 1, title: 'Loan Request', done: Boolean(activeCase) },
    {
      id: 'documents',
      num: 2,
      title: 'Documents & Bank Fetch',
      done: uploadedDocs.length > 0,
    },
    { id: 'kyc', num: 3, title: 'Video KYC & Help', done: hasVideoKyc },
  ] as const;

  return (
    <div className="space-y-5">
      {/* Branded MSME Summary & Progress Card (Reference-inspired Indigo Card) */}
      <div
        className="rounded-2xl border border-indigo-950/15 px-5 sm:px-6 py-5 text-white shadow-sm space-y-5"
        style={{
          background: 'linear-gradient(135deg, #271a5c 0%, #3b2878 55%, #4c1d95 100%)',
        }}
      >
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3.5 min-w-0">
            <img
              src="/assets/advisor-portrait.jpg"
              alt="CredNexus MSME Desk"
              className="h-11 w-11 rounded-full object-cover border-2 border-white/25 shrink-0"
            />
            <div className="min-w-0">
              <div className="text-[11px] font-medium text-indigo-200 uppercase tracking-wider">
                {activeCase ? `${activeCase.case_id} · ${activeCase.business_name}` : 'CredNexus MSME Desk'}
              </div>
              <div className="text-2xl sm:text-3xl font-bold tracking-tight text-white tabular-nums mt-0.5">
                {activeCase ? formatINR(activeCase.requested_amount_inr) : 'MSME Loan Portal'}
              </div>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            {cases.length > 0 && (
              <select
                aria-label="Select active application"
                value={selectedCaseId}
                onChange={(e) => setSelectedCaseId(e.target.value)}
                className="text-xs font-medium rounded-full border border-white/25 bg-white/10 text-white px-3.5 py-2 focus:outline-none cursor-pointer [&>option]:text-slate-900"
              >
                {cases.map((c) => (
                  <option key={c.case_id} value={c.case_id}>
                    {c.case_id} — {c.business_name}
                  </option>
                ))}
              </select>
            )}
            <button
              type="button"
              onClick={() => setStep('apply')}
              className="inline-flex items-center gap-1.5 rounded-full bg-white text-[#3b2878] px-4 py-2 text-xs font-semibold hover:bg-indigo-50 active:scale-[0.98] transition-all duration-150 cursor-pointer shrink-0"
            >
              <IconPlus className="h-3.5 w-3.5" stroke={2.25} />
              New Loan Request
            </button>
          </div>
        </div>

        {/* 4-Stage Line Progress Bar (Apply -> Docs & KYC -> Review -> Approval) */}
        <div className="pt-1">
          <div className="grid grid-cols-4 gap-2 text-[11px]">
            {[
              { label: 'Apply', done: Boolean(activeCase) },
              { label: 'Docs & KYC', done: uploadedDocs.length > 0 || hasVideoKyc },
              {
                label: 'Review',
                done:
                  activeCase?.status === 'READY_FOR_REVIEW' ||
                  activeCase?.status === 'APPROVED' ||
                  activeCase?.status === 'REJECTED',
              },
              { label: 'Approval', done: activeCase?.status === 'APPROVED' },
            ].map((stage, idx) => (
              <div key={stage.label} className="space-y-1.5">
                <div className="flex items-center gap-1.5">
                  <span
                    className={`h-2.5 w-2.5 rounded-full shrink-0 ${
                      stage.done ? 'bg-emerald-400 ring-4 ring-emerald-400/20' : 'bg-white/30'
                    }`}
                  />
                  {idx < 3 && <div className={`h-0.5 flex-1 rounded-full ${stage.done ? 'bg-emerald-400/70' : 'bg-white/20'}`} />}
                </div>
                <div className={`font-medium ${stage.done ? 'text-white' : 'text-indigo-200/75'}`}>
                  {stage.label}
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Step Navigation Pills */}
      {cases.length > 0 && (
        <div className="bg-white border border-slate-200 rounded-2xl p-3.5 shadow-xs space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
            <div className="flex items-center gap-2">
              {activeCase && <StatusPill label={activeCase.status} />}
              <span className="text-slate-500">
                Stage:{' '}
                <strong className="text-slate-800 capitalize">
                  {(activeCase?.current_stage || 'DOCUMENT_INTAKE').replace(/_/g, ' ').toLowerCase()}
                </strong>
              </span>
            </div>
            <span className="text-slate-500 tabular-nums">
              Docs uploaded: <strong className="text-slate-900">{uploadedDocs.length}</strong>
            </span>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
            {journeySteps.map((s) => {
              const isCurrent = step === s.id;
              return (
                <button
                  key={s.id}
                  type="button"
                  onClick={() => setStep(s.id)}
                  className={`flex items-center justify-between gap-2 rounded-xl border px-3.5 py-2.5 text-left transition-all duration-150 active:scale-[0.99] cursor-pointer ${
                    isCurrent
                      ? 'border-[#3b2878] bg-[#3b2878] text-white shadow-xs'
                      : s.done
                        ? 'border-emerald-200 bg-emerald-50/70 text-emerald-950 hover:bg-emerald-50'
                        : 'border-slate-200 bg-slate-50/70 text-slate-700 hover:bg-slate-100'
                  }`}
                >
                  <div className="flex items-center gap-2.5">
                    <span
                      className={`h-6 w-6 rounded-full text-[11px] font-semibold flex items-center justify-center shrink-0 ${
                        isCurrent
                          ? 'bg-white text-[#3b2878]'
                          : s.done
                            ? 'bg-emerald-600 text-white'
                            : 'bg-slate-200 text-slate-700'
                      }`}
                    >
                      {s.done && !isCurrent ? <IconCheck className="h-3.5 w-3.5" stroke={2.25} /> : s.num}
                    </span>
                    <span className="text-xs font-semibold">{s.title}</span>
                  </div>
                  <IconArrowRight className="h-3.5 w-3.5 opacity-60 shrink-0" stroke={1.75} />
                </button>
              );
            })}
          </div>
        </div>
      )}

      {/* Bank Action Required Banner (Open Evidence Gaps) */}
      {openGaps.length > 0 && (
        <div className="rounded-xl border border-amber-300 bg-amber-50/90 p-4 space-y-2.5">
          <div className="flex items-center gap-2 text-xs font-semibold text-amber-950">
            <IconAlertCircle className="h-4 w-4 text-amber-700 shrink-0" stroke={2} />
            Action Requested by Credit Officer ({openGaps.length})
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
            {openGaps.map((g: any) => (
              <div
                key={g.gap_id}
                className="rounded-lg bg-white border border-amber-200 p-3 flex items-center justify-between gap-3 text-xs"
              >
                <div className="min-w-0">
                  <div className="font-semibold text-slate-900 truncate">{g.required_evidence}</div>
                  <div className="text-[11px] text-slate-600 truncate">{g.description}</div>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    setLinkedGapId(g.gap_id);
                    setStep('documents');
                  }}
                  className="shrink-0 rounded-lg bg-amber-600 text-white px-2.5 py-1.5 text-[11px] font-medium hover:bg-amber-700 cursor-pointer"
                >
                  Upload Now
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {error && <AlertBanner variant="error" message={error} onDismiss={() => setError(null)} />}
      {feedback && (
        <AlertBanner variant="success" message={feedback} onDismiss={() => setFeedback(null)} />
      )}

      {/* STEP 1: Loan Application */}
      {step === 'apply' && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
          <div className="lg:col-span-8 bg-white border border-slate-200 rounded-xl p-5 space-y-4 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
            <div className="flex items-center gap-3">
              <IconBadge tone="indigo">
                <IconFilePlus className="h-4 w-4" stroke={1.75} />
              </IconBadge>
              <div>
                <h2 className="text-sm font-semibold text-slate-900">{t.newApplication}</h2>
                <p className="text-[11px] text-slate-500">
                  Tell us about your business and how much working capital or term loan you need.
                </p>
              </div>
            </div>

            <form onSubmit={handleCreateApp} className="space-y-3.5 text-xs">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-[11px] font-medium text-slate-700 mb-1">
                    MSME Legal / Business Name
                  </label>
                  <input
                    required
                    placeholder="e.g. Sri Murugan Auto Components"
                    value={businessName}
                    onChange={(e) => setBusinessName(e.target.value)}
                    className="w-full border border-slate-200 rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-slate-900/15"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-medium text-slate-700 mb-1">
                    Promoter / Authorized Signatory
                  </label>
                  <input
                    required
                    placeholder="e.g. Karthik Subramanian"
                    value={ownerName}
                    onChange={(e) => setOwnerName(e.target.value)}
                    className="w-full border border-slate-200 rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-slate-900/15"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
                <div>
                  <label className="block text-[11px] font-medium text-slate-700 mb-1">
                    Constitution
                  </label>
                  <select
                    aria-label="Constitution"
                    value={constitution}
                    onChange={(e) => setConstitution(e.target.value)}
                    className="w-full border border-slate-200 rounded-lg px-2.5 py-2 bg-white"
                  >
                    <option value="Proprietorship">Proprietorship</option>
                    <option value="Partnership">Partnership</option>
                    <option value="Private Limited">Private Limited</option>
                    <option value="LLP">LLP</option>
                  </select>
                </div>
                <div>
                  <label className="block text-[11px] font-medium text-slate-700 mb-1">
                    Udyam Number (Optional)
                  </label>
                  <input
                    maxLength={24}
                    placeholder="UDYAM-TN-01-0012345"
                    value={udyamNumber}
                    onChange={(e) => setUdyamNumber(e.target.value.toUpperCase())}
                    className="w-full border border-slate-200 rounded-lg px-3 py-2 font-mono text-[11px]"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-medium text-slate-700 mb-1">
                    GSTIN (Optional)
                  </label>
                  <input
                    maxLength={15}
                    placeholder="33AABCU9603R1ZM"
                    value={gstin}
                    onChange={(e) => setGstin(e.target.value.toUpperCase())}
                    className="w-full border border-slate-200 rounded-lg px-3 py-2 font-mono text-[11px]"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-medium text-slate-700 mb-1">
                    Promoter PAN
                  </label>
                  <input
                    maxLength={10}
                    placeholder="ABCDE1234F"
                    value={panNumber}
                    onChange={(e) => setPanNumber(e.target.value.toUpperCase())}
                    className="w-full border border-slate-200 rounded-lg px-3 py-2 font-mono text-[11px]"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div>
                  <label className="block text-[11px] font-medium text-slate-700 mb-1">
                    Loan Product
                  </label>
                  <select
                    aria-label="Loan Product"
                    value={productCode}
                    onChange={(e) => setProductCode(e.target.value)}
                    className="w-full border border-slate-200 rounded-lg px-2.5 py-2 bg-white"
                  >
                    {products.length > 0 ? (
                      products.map((p) => (
                        <option key={p.product_code} value={p.product_code}>
                          {p.product_name} ({p.base_interest_rate_pct}%)
                        </option>
                      ))
                    ) : (
                      <option value="WORKING_CAPITAL_TERM">Working Capital Term Loan</option>
                    )}
                  </select>
                </div>
                <div>
                  <label className="block text-[11px] font-medium text-slate-700 mb-1">
                    Industry Sector
                  </label>
                  <input
                    aria-label="Industry Sector"
                    value={sector}
                    onChange={(e) => setSector(e.target.value)}
                    className="w-full border border-slate-200 rounded-lg px-3 py-2"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-medium text-slate-700 mb-1">
                    State &amp; Vintage (Years)
                  </label>
                  <div className="flex gap-2">
                    <input
                      aria-label="State"
                      value={stateName}
                      onChange={(e) => setStateName(e.target.value)}
                      className="flex-1 min-w-0 border border-slate-200 rounded-lg px-2.5 py-2"
                    />
                    <input
                      aria-label="Business Vintage in Years"
                      type="number"
                      step="0.5"
                      min="0"
                      max="60"
                      value={vintageYears}
                      onChange={(e) => setVintageYears(Number(e.target.value))}
                      className="w-20 border border-slate-200 rounded-lg px-2.5 py-2 tabular-nums"
                    />
                  </div>
                </div>
              </div>

              <div className="rounded-xl border border-slate-200 bg-slate-50/60 p-3.5 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <div className="text-[11px] font-medium text-slate-600">Requested Loan Amount</div>
                    <div className="text-xl font-bold text-slate-900 tabular-nums">{formatINR(amount)}</div>
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      aria-label="Decrease loan amount"
                      onClick={() => setAmount((prev) => Math.max(50000, prev - 100000))}
                      className="compact-chip h-9 w-9 rounded-xl border border-slate-200 bg-white text-base font-semibold text-slate-700 hover:bg-slate-100 active:scale-95 transition-all cursor-pointer"
                    >
                      −
                    </button>
                    <input
                      aria-label="Requested Loan Amount"
                      type="number"
                      min={50000}
                      step={25000}
                      value={amount}
                      onChange={(e) => setAmount(Number(e.target.value))}
                      className="w-28 border border-slate-200 bg-white rounded-xl px-2.5 py-1.5 text-xs text-center font-semibold tabular-nums"
                    />
                    <button
                      type="button"
                      aria-label="Increase loan amount"
                      onClick={() => setAmount((prev) => Math.min(50000000, prev + 100000))}
                      className="compact-chip h-9 w-9 rounded-xl border border-slate-200 bg-white text-base font-semibold text-slate-700 hover:bg-slate-100 active:scale-95 transition-all cursor-pointer"
                    >
                      +
                    </button>
                  </div>
                </div>

                <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-slate-200/70">
                  <span className="text-[11px] font-medium text-slate-600">Repayment Tenure</span>
                  <div className="flex flex-wrap gap-1.5">
                    {[12, 24, 36, 48, 60].map((m) => (
                      <button
                        key={m}
                        type="button"
                        onClick={() => setTenure(m)}
                        className={`compact-chip rounded-full px-3 py-1 text-[11px] font-semibold transition-all duration-150 cursor-pointer ${
                          tenure === m
                            ? 'bg-[#3b2878] text-white'
                            : 'bg-white border border-slate-200 text-slate-600 hover:bg-slate-100'
                        }`}
                      >
                        {m}m
                      </button>
                    ))}
                  </div>
                </div>
              </div>

              <div>
                <label className="block text-[11px] font-medium text-slate-700 mb-1">
                  Annual Turnover ({formatINR(turnover)})
                </label>
                <input
                  type="number"
                  min={100000}
                  step={50000}
                  value={turnover}
                  onChange={(e) => setTurnover(Number(e.target.value))}
                  className="w-full border border-slate-200 rounded-lg px-3 py-2 tabular-nums"
                />
              </div>

              <div>
                <label className="block text-[11px] font-medium text-slate-700 mb-1">
                  Purpose of Loan
                </label>
                <input
                  value={loanPurpose}
                  onChange={(e) => setLoanPurpose(e.target.value)}
                  placeholder="e.g. Machinery purchase, raw material inventory"
                  className="w-full border border-slate-200 rounded-lg px-3 py-2"
                />
              </div>

              {/* Contact, KYC & Registered Address */}
              <div className="pt-2 border-t border-slate-100 space-y-3">
                <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                  Contact, KYC &amp; Registered Premises
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                  <input
                    type="tel"
                    required
                    placeholder="Promoter Mobile (10-digit)*"
                    value={promoterMobile}
                    onChange={(e) => setPromoterMobile(e.target.value)}
                    className="rounded-lg border border-slate-200 px-3 py-2 text-xs"
                  />
                  <input
                    type="email"
                    required
                    placeholder="Promoter Email*"
                    value={promoterEmail}
                    onChange={(e) => setPromoterEmail(e.target.value)}
                    className="rounded-lg border border-slate-200 px-3 py-2 text-xs"
                  />
                  <input
                    type="date"
                    required
                    title="Promoter Date of Birth"
                    value={promoterDob}
                    onChange={(e) => setPromoterDob(e.target.value)}
                    className="rounded-lg border border-slate-200 px-3 py-2 text-xs"
                  />
                </div>
                {constitution !== 'Proprietorship' && (
                  <input
                    type="text"
                    required
                    placeholder="Entity PAN (Required for Partnership / Pvt Ltd / LLP)*"
                    value={entityPan}
                    onChange={(e) => setEntityPan(e.target.value.toUpperCase())}
                    className="w-full rounded-lg border border-slate-200 px-3 py-2 text-xs"
                  />
                )}
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                  <input
                    type="text"
                    required
                    placeholder="Registered Business Address (for GPS Geofence)*"
                    value={businessAddress}
                    onChange={(e) => setBusinessAddress(e.target.value)}
                    className="sm:col-span-2 rounded-lg border border-slate-200 px-3 py-2 text-xs"
                  />
                  <input
                    type="text"
                    required
                    maxLength={6}
                    placeholder="Pin Code (6-digit)*"
                    value={pincode}
                    onChange={(e) => setPincode(e.target.value)}
                    className="rounded-lg border border-slate-200 px-3 py-2 text-xs"
                  />
                </div>
              </div>

              {/* Financial & Debt Obligations */}
              <div className="pt-2 border-t border-slate-100 space-y-3">
                <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                  Existing Debt &amp; Primary Bank
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                  <input
                    type="number"
                    min={0}
                    placeholder="Declared Monthly EMIs (₹)"
                    value={declaredMonthlyEmi}
                    onChange={(e) => setDeclaredMonthlyEmi(e.target.value)}
                    className="rounded-lg border border-slate-200 px-3 py-2 text-xs"
                  />
                  <input
                    type="text"
                    required
                    placeholder="Primary Operating Bank*"
                    value={primaryBankName}
                    onChange={(e) => setPrimaryBankName(e.target.value)}
                    className="rounded-lg border border-slate-200 px-3 py-2 text-xs"
                  />
                  <select
                    aria-label="Bank Account Type"
                    value={accountType}
                    onChange={(e) => setAccountType(e.target.value)}
                    className="rounded-lg border border-slate-200 px-3 py-2 text-xs bg-white"
                  >
                    <option value="Current">Current Account</option>
                    <option value="CC">Cash Credit (CC)</option>
                    <option value="OD">Overdraft (OD)</option>
                  </select>
                </div>
              </div>

              {/* Conditional Collateral Section (> ₹20L) */}
              {Number(amount || 0) > 2000000 && (
                <div className="p-3 rounded-xl border border-amber-200 bg-amber-50/60 space-y-3">
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-amber-900">
                    Collateral Details (Required Above ₹20,00,000 RBI MSE Cap)
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                    <select
                      aria-label="Collateral Type"
                      value={collateralType}
                      onChange={(e) => setCollateralType(e.target.value)}
                      className="rounded-lg border border-amber-200 px-3 py-2 text-xs bg-white"
                    >
                      <option value="Commercial">Commercial Property</option>
                      <option value="Residential">Residential Property</option>
                      <option value="Industrial">Industrial Shed</option>
                      <option value="Open Land">Open Land</option>
                      <option value="CGTMSE">CGTMSE Guarantee Cover</option>
                    </select>
                    <input
                      type="number"
                      required
                      placeholder="Estimated Value (₹)*"
                      value={estimatedPropertyValue}
                      onChange={(e) => setEstimatedPropertyValue(e.target.value)}
                      className="rounded-lg border border-amber-200 px-3 py-2 text-xs bg-white"
                    />
                    <input
                      type="text"
                      required
                      placeholder="Property Address / GPS*"
                      value={collateralAddress}
                      onChange={(e) => setCollateralAddress(e.target.value)}
                      className="rounded-lg border border-amber-200 px-3 py-2 text-xs bg-white"
                    />
                  </div>
                </div>
              )}

              {/* Mandatory Regulatory Consents */}
              <div className="pt-2 border-t border-slate-100 space-y-2 text-xs text-slate-700">
                <label className="flex items-center gap-2 cursor-pointer">
                  <input type="checkbox" checked={consentBureau} onChange={(e) => setConsentBureau(e.target.checked)} />
                  <span>I consent to Consumer &amp; Commercial Credit Bureau (CIBIL/CMR) pull.</span>
                </label>
                <label className="flex items-center gap-2 cursor-pointer">
                  <input type="checkbox" checked={consentGst} onChange={(e) => setConsentGst(e.target.checked)} />
                  <span>I consent to GSTIN &amp; Udyam API verification.</span>
                </label>
                <label className="flex items-center gap-2 cursor-pointer">
                  <input type="checkbox" checked={consentAa} onChange={(e) => setConsentAa(e.target.checked)} />
                  <span>I consent to Account Aggregator (AA) &amp; Bank Statement analysis.</span>
                </label>
              </div>

              <button
                type="submit"
                disabled={submittingApp || !consentBureau || !consentGst || !consentAa}
                className="w-full inline-flex items-center justify-center gap-2 rounded-full bg-[#3b2878] text-white py-2.5 font-semibold hover:bg-[#4c1d95] active:scale-[0.99] disabled:opacity-50 transition-all duration-150 cursor-pointer"
              >
                {submittingApp && <IconLoader2 className="h-4 w-4 animate-spin" />}
                {submittingApp ? 'Submitting Application...' : 'Submit & Continue to Documents'}
              </button>
            </form>
          </div>

          {/* Live EMI Preview & Recommended Facilities */}
          <div className="lg:col-span-4 space-y-4">
            <div className="bg-white border border-slate-200 rounded-xl p-5 space-y-4 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
              <div className="flex items-center gap-2.5">
                <IconBadge tone="emerald">
                  <IconSparkles className="h-4 w-4" stroke={1.75} />
                </IconBadge>
                <div>
                  <h3 className="text-sm font-semibold text-slate-900">Indicative Loan Estimate</h3>
                  <p className="text-[11px] text-slate-500">Updates live as you adjust amount or tenure</p>
                </div>
              </div>

              <div className="rounded-xl bg-slate-50 border border-slate-200 p-4 space-y-2.5">
                <div>
                  <div className="text-[11px] text-slate-500">Estimated Monthly EMI</div>
                  <div className="mt-1 inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
                    {Number(amount || 0) <= 2000000
                      ? 'RBI Collateral-Free Eligible (≤ ₹20L)'
                      : 'Collateral / CGTMSE Required (> ₹20L)'}
                  </div>
                  <div className="text-2xl font-bold text-[#3b2878] tabular-nums mt-0.5">
                    {formatINR(Math.round(estimatedEmi))}
                    <span className="text-xs font-normal text-slate-500"> / mo</span>
                  </div>
                </div>
                <div className="pt-2 border-t border-slate-200/80 grid grid-cols-2 gap-2 text-xs">
                  <div>
                    <div className="text-[10px] text-slate-500">Base Rate</div>
                    <div className="font-semibold text-slate-800 tabular-nums">{illustrativeRate}% p.a.</div>
                  </div>
                  <div>
                    <div className="text-[10px] text-slate-500">Tenure</div>
                    <div className="font-semibold text-slate-800 tabular-nums">{tenure} months</div>
                  </div>
                </div>
              </div>
            </div>

            {products.length > 0 && (
              <div className="bg-white border border-slate-200 rounded-xl p-4 space-y-2.5 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
                <div className="text-xs font-semibold text-slate-900">Recommended MSME Facilities</div>
                <div className="space-y-2">
                  {products.map((p) => {
                    const isPicked = p.product_code === productCode;
                    return (
                      <div
                        key={p.product_code}
                        className={`rounded-xl border p-3 text-xs transition-all duration-150 ${
                          isPicked
                            ? 'border-[#3b2878] bg-[#3b2878]/[0.04]'
                            : 'border-slate-200 bg-slate-50/60'
                        }`}
                      >
                        <div className="flex items-start justify-between gap-2">
                          <div className="min-w-0">
                            <div className="font-semibold text-slate-900 truncate">{p.product_name}</div>
                            <div className="text-[11px] text-slate-600 tabular-nums mt-0.5">
                              From {p.base_interest_rate_pct}% p.a. · Up to {formatINR(p.max_amount_inr)}
                            </div>
                          </div>
                          <button
                            type="button"
                            onClick={() => setProductCode(p.product_code)}
                            className={`compact-chip shrink-0 rounded-full px-3 py-1 text-[10px] font-semibold transition-colors cursor-pointer ${
                              isPicked
                                ? 'bg-[#3b2878] text-white'
                                : 'bg-white border border-slate-200 text-slate-700 hover:bg-slate-100'
                            }`}
                          >
                            {isPicked ? 'Selected' : 'Select'}
                          </button>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* STEP 2: Documents & Instant Bank/KYC Fetch */}
      {step === 'documents' && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
          {/* Left: Document Checklist + Uploaded List */}
          <div className="lg:col-span-5 bg-white border border-slate-200 rounded-xl p-5 space-y-4 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">Required Document Checklist</h2>
              <p className="text-[11px] text-slate-500 mt-0.5">
                Select a document type to upload, or use Instant Fetch for Account Aggregator and DigiLocker.
              </p>
            </div>

            <div className="space-y-2">
              {DOC_CHECKLIST.map((item) => {
                const isUploaded = uploadedDocTypes.has(item.type);
                const isSelected = docType === item.type;
                return (
                  <button
                    key={item.type}
                    type="button"
                    onClick={() => setDocType(item.type)}
                    className={`w-full flex items-center justify-between gap-3 rounded-xl border px-3.5 py-2.5 text-left transition-all duration-150 cursor-pointer ${
                      isSelected
                        ? 'border-[#3b2878] bg-[#3b2878]/[0.04] ring-1 ring-[#3b2878]/15'
                        : 'border-slate-200 hover:bg-slate-50/70'
                    }`}
                  >
                    <div className="min-w-0">
                      <div className="text-xs font-semibold text-slate-900">{item.label}</div>
                      <div className="text-[11px] text-slate-500">{item.hint}</div>
                    </div>
                    {isUploaded ? (
                      <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 border border-emerald-200 px-2.5 py-0.5 text-[10px] font-semibold text-emerald-700 shrink-0">
                        <IconCircleCheck className="h-3 w-3" stroke={2} />
                        Uploaded
                      </span>
                    ) : (
                      <span
                        className={`rounded-full px-2.5 py-0.5 text-[10px] font-semibold shrink-0 ${
                          isSelected
                            ? 'bg-[#3b2878] text-white'
                            : 'bg-slate-100 text-slate-600'
                        }`}
                      >
                        {isSelected ? 'Selected' : 'Select'}
                      </span>
                    )}
                  </button>
                );
              })}
            </div>

            {uploadedDocs.length > 0 && (
              <div className="pt-3 border-t border-slate-100 space-y-2">
                <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                  Uploaded Files ({uploadedDocs.length})
                </div>
                <div className="space-y-1.5 max-h-48 overflow-y-auto pr-1">
                  {uploadedDocs.map((d: any) => (
                    <div
                      key={d.document_id}
                      className="flex items-center justify-between gap-2 rounded-lg bg-slate-50 border border-slate-200 px-3 py-2 text-[11px]"
                    >
                      <div className="min-w-0">
                        <div className="font-medium text-slate-800 truncate">{d.file_name}</div>
                        <div className="text-[10px] text-slate-500">{d.doc_type}</div>
                      </div>
                      <StatusPill label={d.processing_status} />
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>

          {/* Right: Upload Dropzone + 1-Click AA / DigiLocker */}
          <div className="lg:col-span-7 bg-white border border-slate-200 rounded-xl p-5 space-y-4 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
            <div className="flex items-center justify-between gap-3">
              <div className="flex items-center gap-3">
                <IconBadge tone="blue">
                  <IconCloudUpload className="h-4 w-4" stroke={1.75} />
                </IconBadge>
                <div>
                  <h2 className="text-sm font-semibold text-slate-900">Upload or Auto-Fetch Records</h2>
                  <p className="text-[11px] text-slate-500">
                    Instant smart verification — or pull verified records directly via RBI Account Aggregator &amp; DigiLocker.
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setStep('kyc')}
                className="shrink-0 text-xs font-medium text-indigo-700 hover:text-indigo-900 cursor-pointer"
              >
                Next: Video KYC →
              </button>
            </div>

            {linkedGapId && (
              <div className="flex items-center justify-between rounded-lg bg-amber-50 border border-amber-200 px-3 py-2 text-xs text-amber-900">
                <span>Uploading to resolve officer request ({linkedGapId})</span>
                <button
                  type="button"
                  onClick={() => setLinkedGapId(null)}
                  className="text-[11px] underline cursor-pointer"
                >
                  Clear
                </button>
              </div>
            )}

            <form onSubmit={handleUpload} className="space-y-3 text-xs">
              <div>
                <label className="block text-[11px] font-medium text-slate-700 mb-1">
                  Document Category
                </label>
                <select
                  value={docType}
                  onChange={(e) => setDocType(e.target.value)}
                  className="w-full border border-slate-200 rounded-lg px-3 py-2 bg-white"
                >
                  <option value="BANK_STATEMENT">Bank Statement (PDF/CSV)</option>
                  <option value="GST_RETURN">GST Return (GSTR-1/3B)</option>
                  <option value="ITR">Income Tax Return (ITR-V)</option>
                  <option value="FINANCIAL_STATEMENT">Financial Statement</option>
                  <option value="KYC_PAN">PAN / KYC Document</option>
                  <option value="UDYAM_CERT">Udyam Certificate</option>
                </select>
              </div>

              <label
                onDragOver={(e) => {
                  e.preventDefault();
                  setIsDragging(true);
                }}
                onDragLeave={() => setIsDragging(false)}
                onDrop={(e) => {
                  e.preventDefault();
                  setIsDragging(false);
                  const dropped = e.dataTransfer.files?.[0];
                  if (dropped) setFile(dropped);
                }}
                className={`flex flex-col items-center justify-center rounded-xl border-2 border-dashed px-4 py-6 cursor-pointer transition-colors ${
                  isDragging
                    ? 'border-indigo-500 bg-indigo-50/50'
                    : 'border-slate-300 bg-slate-50/70 hover:bg-slate-50'
                }`}
              >
                <span className="h-10 w-10 rounded-xl bg-white border border-slate-200 shadow-xs flex items-center justify-center mb-2 text-slate-700">
                  <IconCloudUpload className="h-5 w-5" stroke={1.75} />
                </span>
                <span className="font-medium text-slate-800">
                  {file ? file.name : 'Drop file here or click to browse'}
                </span>
                <span className="text-[11px] text-slate-500 mt-0.5">
                  {file
                    ? `${(file.size / 1024).toFixed(1)} KB selected`
                    : 'PDF, CSV, PNG, or JPG · max 25 MB'}
                </span>
                <input
                  type="file"
                  className="hidden"
                  onChange={(e) => setFile(e.target.files?.[0] || null)}
                />
              </label>

              <button
                type="submit"
                disabled={!file || !selectedCaseId || uploadingDoc}
                className="w-full inline-flex items-center justify-center gap-1.5 rounded-full bg-[#3b2878] text-white py-2.5 font-semibold hover:bg-[#4c1d95] active:scale-[0.99] disabled:opacity-50 transition-all duration-150 cursor-pointer"
              >
                {uploadingDoc ? (
                  <IconLoader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <IconFileCheck className="h-4 w-4" stroke={1.75} />
                )}
                {uploadingDoc ? 'Verifying & Uploading...' : 'Upload & Verify Document'}
              </button>
            </form>

            <div className="pt-3 border-t border-slate-100 space-y-2">
              <div className="text-[11px] font-medium text-slate-500">
                Prefer instant digital verification? Fetch verified data in one click:
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                <button
                  type="button"
                  disabled={!selectedCaseId || fetchingAA}
                  onClick={handleAAFetch}
                  className="inline-flex items-center justify-center gap-2 rounded-xl border border-slate-200 bg-slate-50/80 text-slate-800 py-2.5 px-3 text-xs font-medium hover:bg-slate-100 disabled:opacity-50 transition-colors cursor-pointer"
                >
                  {fetchingAA ? (
                    <IconLoader2 className="h-4 w-4 animate-spin text-indigo-600" />
                  ) : (
                    <IconBuildingBank className="h-4 w-4 text-indigo-600" stroke={1.75} />
                  )}
                  {fetchingAA ? 'Fetching via AA...' : 'Account Aggregator Fetch'}
                </button>
                <button
                  type="button"
                  disabled={!selectedCaseId || fetchingDigi}
                  onClick={handleDigiLockerFetch}
                  className="inline-flex items-center justify-center gap-2 rounded-xl border border-slate-200 bg-slate-50/80 text-slate-800 py-2.5 px-3 text-xs font-medium hover:bg-slate-100 disabled:opacity-50 transition-colors cursor-pointer"
                >
                  {fetchingDigi ? (
                    <IconLoader2 className="h-4 w-4 animate-spin text-emerald-600" />
                  ) : (
                    <IconIdBadge2 className="h-4 w-4 text-emerald-600" stroke={1.75} />
                  )}
                  {fetchingDigi ? 'Pulling DigiLocker...' : 'DigiLocker KYC / Udyam'}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* STEP 3: Video KYC & Multilingual Voice Help */}
      {step === 'kyc' && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          {/* Video Verification */}
          <div className="bg-white border border-slate-200 rounded-xl p-5 space-y-3.5 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-3">
                <IconBadge tone="amber">
                  <IconVideo className="h-4 w-4" stroke={1.75} />
                </IconBadge>
                <div>
                  <h2 className="text-sm font-semibold text-slate-900">{t.videoKyc}</h2>
                  <p className="text-[11px] text-slate-500">
                    30-second self-recorded verification reviewed by a human Credit Officer
                  </p>
                </div>
              </div>
              {videoSession && <StatusPill label={videoSession.review_status} />}
            </div>

            <label className="flex items-center gap-2 text-xs text-slate-700 bg-slate-50 border border-slate-200/80 rounded-lg px-3 py-2">
              <input
                type="checkbox"
                checked={videoConsent}
                onChange={(e) => setVideoConsent(e.target.checked)}
              />
              I consent to recording this verification session for Credit Officer review.
            </label>

            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={handleStartVideoSession}
                disabled={!selectedCaseId || creatingVideo || !videoConsent}
                className="inline-flex items-center gap-1.5 rounded-full bg-[#3b2878] text-white px-4 py-2 text-xs font-semibold disabled:opacity-50 hover:bg-[#4c1d95] active:scale-[0.98] transition-all duration-150 cursor-pointer"
              >
                {creatingVideo && <IconLoader2 className="h-3.5 w-3.5 animate-spin" />}
                1. Start Video Session
              </button>
              {!cameraOn ? (
                <button
                  type="button"
                  onClick={handleStartCamera}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 px-3.5 py-2 text-xs font-medium hover:bg-slate-50 cursor-pointer"
                >
                  <IconVideo className="h-3.5 w-3.5" stroke={1.75} /> 2. Enable Camera
                </button>
              ) : (
                <>
                  <button
                    type="button"
                    onClick={handleToggleRecord}
                    className={`rounded-xl px-3.5 py-2 text-xs font-medium text-white cursor-pointer ${
                      recording ? 'bg-rose-600' : 'bg-emerald-700'
                    }`}
                  >
                    {recording ? 'Stop & Upload Clip' : '3. Start Recording'}
                  </button>
                  <button
                    type="button"
                    onClick={handleStopCamera}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 px-3.5 py-2 text-xs font-medium cursor-pointer"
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
              className={`w-full rounded-xl border border-slate-200 bg-slate-900 smart-compact-video ${
                cameraOn ? 'h-44 sm:h-52' : 'hidden'
              }`}
            />

            {videoSession && (
              <div className="p-3 bg-slate-50 border border-slate-200 rounded-xl text-xs space-y-1">
                <div className="font-semibold text-slate-800">
                  Session: {videoSession.video_session_id}
                </div>
                {videoSession.checklist?.map((item: any) => (
                  <div key={item.item_id} className="text-[11px] text-slate-600">
                    [{item.checked ? '✓' : ' '}] {item.label}
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Multilingual Voice & Chat Assistant */}
          <div className="bg-white border border-slate-200 rounded-xl p-5 space-y-3.5 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-3">
                <IconBadge tone="emerald">
                  <IconMicrophone className="h-4 w-4" stroke={1.75} />
                </IconBadge>
                <div>
                  <h2 className="text-sm font-semibold text-slate-900">{t.voiceAssistant}</h2>
                  <p className="text-[11px] text-slate-500">
                    Ask in English · தமிழ் · हिन्दी
                  </p>
                </div>
              </div>
              <label className="inline-flex items-center gap-1.5 text-[11px] text-slate-600 cursor-pointer bg-slate-50 border border-slate-200 rounded-lg px-2.5 py-1">
                <input
                  type="checkbox"
                  checked={ttsEnabled}
                  onChange={(e) => setTtsEnabled(e.target.checked)}
                />
                <IconVolume className="h-3.5 w-3.5" stroke={1.75} /> Speak Reply
              </label>
            </div>

            {/* Quick-ask starter chips */}
            <div className="flex flex-wrap gap-1.5">
              {[
                'What is my application status?',
                'Which documents are pending?',
                'How long does sanction take?',
              ].map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  disabled={!selectedCaseId || sendingVoice}
                  onClick={() => sendVoiceTurn(prompt)}
                  className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1 text-[11px] text-slate-700 hover:bg-slate-100 disabled:opacity-50 cursor-pointer"
                >
                  {prompt}
                </button>
              ))}
            </div>

            <div className="h-36 overflow-y-auto border border-slate-200/70 bg-slate-50/70 rounded-xl p-3 space-y-2 text-xs">
              {voiceLog.length === 0 ? (
                <p className="text-slate-400">
                  Tap a quick question above, click Speak, or type below...
                </p>
              ) : (
                voiceLog.map((m, i) => (
                  <div key={i} className="leading-relaxed">
                    <span className="font-semibold text-slate-900">{m.speaker}: </span>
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
              className="flex flex-wrap sm:flex-nowrap gap-2 text-xs"
            >
              <button
                type="button"
                onClick={handleToggleMic}
                className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-2 font-medium border transition-colors cursor-pointer shrink-0 ${
                  listening
                    ? 'bg-rose-600 text-white border-rose-600'
                    : 'bg-white text-slate-700 border-slate-200 hover:bg-slate-50'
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
                type="text"
                value={voiceMsg}
                onChange={(e) => setVoiceMsg(e.target.value)}
                placeholder="Type or speak your question..."
                className="flex-1 min-w-[160px] border border-slate-200 rounded-xl px-3 py-2 focus:outline-none focus:ring-2 focus:ring-slate-900/15"
              />
              <button
                type="submit"
                disabled={!selectedCaseId || sendingVoice || !voiceMsg.trim()}
                className="inline-flex items-center justify-center gap-1 rounded-full bg-[#3b2878] text-white px-5 py-2 font-semibold hover:bg-[#4c1d95] active:scale-[0.98] disabled:opacity-50 transition-all duration-150 cursor-pointer shrink-0"
              >
                <IconSend className="h-3.5 w-3.5" stroke={1.75} />
                Send
              </button>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
