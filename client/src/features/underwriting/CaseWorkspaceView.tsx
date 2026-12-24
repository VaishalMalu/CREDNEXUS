import React, { useEffect, useState } from 'react';
import {
  IconAlertTriangle,
  IconArrowLeft,
  IconCalculator,
  IconCircleCheck,
  IconCircleX,
  IconClock,
  IconDownload,
  IconFileDescription,
  IconFiles,
  IconGavel,
  IconGitFork,
  IconLoader2,
  IconPlayerPlay,
  IconRefresh,
  IconScale,
  IconShieldCheck,
  IconShieldExclamation,
  IconVideo,
  IconX,
} from '@tabler/icons-react';
import { api } from '../../api';
import { formatINR, Language, TRANSLATIONS } from '../../i18n/translations';
import { EvidenceGraphView } from './EvidenceGraphView';
import {
  AlertBanner,
  BannerHero,
  EmptyState,
  KpiTile,
  LoadingSkeleton,
  StatusPill,
  SurfaceCard,
} from '../../components';

interface Props {
  caseId: string;
  language: Language;
  onBack: () => void;
}

type TabKey = 'overview' | 'docs' | 'fraud' | 'policies' | 'graph' | 'simulator' | 'cam' | 'timeline';

function calcMonthlyEmi(principal: number, annualRatePct: number, months: number): number {
  if (!principal || !months || months <= 0) return 0;
  const r = annualRatePct / 12 / 100;
  if (r <= 0) return principal / months;
  const factor = Math.pow(1 + r, months);
  return (principal * r * factor) / (factor - 1);
}

export const CaseWorkspaceView: React.FC<Props> = ({ caseId, language, onBack }) => {
  const t = TRANSLATIONS[language];
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [tab, setTab] = useState<TabKey>('overview');
  const [drawerOpen, setDrawerOpen] = useState(false);

  // Delta recalculation selector
  const [deltaModule, setDeltaModule] = useState('gst_reconciliation');

  // Latest dual-agent pipeline test report
  const [testReport, setTestReport] = useState<any>(null);
  const [copiedLogs, setCopiedLogs] = useState(false);

  // Evidence gap request form
  const [gapDesc, setGapDesc] = useState('');
  const [gapEvidence, setGapEvidence] = useState('');

  // Simulator state
  const [simAmount, setSimAmount] = useState(1000000);
  const [simTenure, setSimTenure] = useState(36);
  const [simRate, setSimRate] = useState(10.75);
  const [simStress, setSimStress] = useState(10);
  const [simResult, setSimResult] = useState<any>(null);

  // Officer decision state
  const [decisionReason, setDecisionReason] = useState('');
  const [approvedAmount, setApprovedAmount] = useState(1000000);
  const [approvedTenure, setApprovedTenure] = useState(36);
  const [approvedRate, setApprovedRate] = useState(10.75);

  // Video KYC sessions state
  const [videoSessions, setVideoSessions] = useState<any[]>([]);
  const [videoReviewNotes, setVideoReviewNotes] = useState('Verified promoter identity and live consent.');
  const [previewVideoUrl, setPreviewVideoUrl] = useState<string | null>(null);
  const [previewVideoName, setPreviewVideoName] = useState<string>('');

  const loadWorkspace = async () => {
    setLoading(true);
    setError(null);
    try {
      const [res, vs] = await Promise.all([
        api.getCaseWorkspace(caseId),
        api.listVideoSessions(caseId).catch(() => []),
      ]);
      setData(res);
      setVideoSessions(vs || []);
      const reqAmt = Number(res.application?.requested_amount_inr || 1000000);
      const reqTen = Number(res.application?.requested_tenure_months || 36);
      setSimAmount(reqAmt);
      setSimTenure(reqTen);
      setApprovedAmount(Number(res.proposal?.recommended_amount_inr || reqAmt));
      setApprovedTenure(Number(res.proposal?.recommended_tenure_months || reqTen));
      setApprovedRate(Number(res.proposal?.illustrative_rate_pct || 10.75));
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    setTestReport(null);
    loadWorkspace();
  }, [caseId]);

  const handleRunUnderwriting = async (changedModules: string[] | null = null) => {
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      const res = await api.runUnderwriting(caseId, changedModules);
      if (res.test_report) {
        setTestReport(res.test_report);
      }
      setNotice(
        changedModules
          ? `Delta recalculation completed (Loop #${res.loop_no}, Correlation ${res.correlation_id}).`
          : `Multi-agent pipeline finished (${res.test_report?.overall_status || 'DONE'} · ${res.executions.length} agents · ${res.test_report?.latency?.total_ms ?? '—'} ms).`
      );
      setTab('timeline');
      await loadWorkspace();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleRequestGap = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!gapDesc.trim() || !gapEvidence.trim()) return;
    setBusy(true);
    try {
      await api.requestEvidenceGap(caseId, {
        gap_type: 'OFFICER_EVIDENCE_REQUEST',
        severity: 'High',
        description: gapDesc,
        required_evidence: gapEvidence,
        affected_module: deltaModule,
      });
      setGapDesc('');
      setGapEvidence('');
      setNotice('Evidence request raised and borrower notified.');
      await loadWorkspace();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleSimulate = async () => {
    setBusy(true);
    try {
      const res = await api.simulateScenario(caseId, {
        requested_amount_inr: simAmount,
        tenure_months: simTenure,
        annual_rate_pct: simRate,
        cashflow_stress_pct: simStress,
      });
      setSimResult(res);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleViewDocument = async (doc: any) => {
    setError(null);
    try {
      const url = await api.fetchDocumentBlobUrl(doc.document_id);
      if (doc.doc_type === 'VIDEO_KYC' || String(doc.mime_type || '').startsWith('video/')) {
        setPreviewVideoUrl(url);
        setPreviewVideoName(doc.file_name || doc.document_id);
      } else {
        window.open(url, '_blank', 'noopener');
      }
    } catch (err: any) {
      setError(err.message);
    }
  };

  const handleReviewVideo = async (
    videoSessionId: string,
    review_status: 'VERIFIED_BY_OFFICER' | 'FLAGGED_FOR_FOLLOWUP' | 'REJECTED'
  ) => {
    setBusy(true);
    setError(null);
    try {
      await api.reviewVideoSession(
        videoSessionId,
        review_status,
        videoReviewNotes.trim() || 'Reviewed by Credit Officer'
      );
      setNotice(`Video KYC ${videoSessionId} marked ${review_status}.`);
      await loadWorkspace();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleDecision = async (decision: 'APPROVE' | 'REJECT' | 'RETURN_FOR_REWORK') => {
    if (decisionReason.trim().length < 5) {
      setError('Mandatory officer decision reason (min 5 characters) is required.');
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const res = await api.submitDecision(caseId, {
        decision,
        decision_reason: decisionReason,
        approved_amount_inr: approvedAmount,
        approved_tenure_months: approvedTenure,
        approved_rate_pct: approvedRate,
      });
      setNotice(
        res.ledger_id
          ? `Sanction APPROVED & posted to Mock Ledger (${res.ledger_id}).`
          : `Decision recorded: ${res.decision}.`
      );
      setDecisionReason('');
      setDrawerOpen(false);
      await loadWorkspace();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleDownloadCamPdf = async () => {
    const token = api.getToken();
    const res = await fetch(`/api/v1/underwriting/cases/${encodeURIComponent(caseId)}/cam/pdf`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) {
      setError('CAM PDF not generated yet. Run Multi-Agent Underwriting first.');
      return;
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `CredNexus_CAM_${caseId}.pdf`;
    a.click();
    URL.revokeObjectURL(url);
  };

  if (loading) return <LoadingSkeleton rows={5} label={t.loading} />;
  if (!data) {
    return (
      <AlertBanner
        variant="error"
        message={error || 'Unable to load case workspace.'}
      />
    );
  }

  const { application, borrower, bureau, financial_metrics: fm, findings, policy_evaluations, proposal, cam } = data;
  const passCount = policy_evaluations.filter((p: any) => p.result === 'PASS').length;
  const failCount = policy_evaluations.filter((p: any) => p.result === 'FAIL').length;

  const renderDecisionControls = () => {
    const liveEmi = Math.round(calcMonthlyEmi(approvedAmount, approvedRate, approvedTenure));
    return (
      <div className="space-y-3.5">
        <div className="rounded-xl border border-amber-200/90 bg-amber-50/70 px-3.5 py-2.5 text-[11px] text-amber-950 leading-relaxed flex items-start gap-2">
          <IconShieldCheck className="h-4 w-4 text-amber-700 shrink-0 mt-0.5" stroke={1.75} />
          <span>{t.humanGateNote}</span>
        </div>

        <div className="rounded-xl border border-stone-200 bg-stone-50/80 p-3 text-xs space-y-2.5">
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
              Sanction Terms (Editable)
            </span>
            <span className="text-[11px] font-semibold text-slate-800 tabular-nums">
              Est. EMI: {formatINR(liveEmi)}/mo
            </span>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
            <div>
              <label className="block text-[10px] text-slate-500 mb-0.5">Amount (INR)</label>
              <input
                type="number"
                step={25000}
                value={approvedAmount}
                onChange={(e) => setApprovedAmount(Number(e.target.value))}
                className="w-full rounded-lg border border-stone-300 bg-white px-2 py-1.5 text-xs tabular-nums"
              />
            </div>
            <div>
              <label className="block text-[10px] text-slate-500 mb-0.5">Tenure (m)</label>
              <input
                type="number"
                min={6}
                max={120}
                value={approvedTenure}
                onChange={(e) => setApprovedTenure(Number(e.target.value))}
                className="w-full rounded-lg border border-stone-300 bg-white px-2 py-1.5 text-xs tabular-nums"
              />
            </div>
            <div>
              <label className="block text-[10px] text-slate-500 mb-0.5">Rate (%)</label>
              <input
                type="number"
                step={0.25}
                value={approvedRate}
                onChange={(e) => setApprovedRate(Number(e.target.value))}
                className="w-full rounded-lg border border-stone-300 bg-white px-2 py-1.5 text-xs tabular-nums"
              />
            </div>
          </div>
          {proposal && (
            <div className="text-[11px] text-slate-600 tabular-nums">
              AI Suggested: {formatINR(proposal.recommended_amount_inr)} · {proposal.recommended_tenure_months}m · {proposal.illustrative_rate_pct}%
            </div>
          )}
        </div>

        <div>
          <div className="flex items-center justify-between mb-1.5">
            <label className="text-xs font-medium text-slate-700">Officer Rationale (Mandatory)</label>
            <span className="text-[10px] text-slate-400 tabular-nums">{decisionReason.trim().length}/5 min</span>
          </div>
          <div className="flex flex-wrap gap-1.5 mb-2">
            {[
              'Strong DSCR & clean GST/Bank reconciliation.',
              'Sanctioned with conservative exposure for DSCR comfort.',
              'Returned for updated bank statement / GST clarification.',
            ].map((tpl) => (
              <button
                key={tpl}
                type="button"
                onClick={() => setDecisionReason(tpl)}
                className="rounded-full border border-stone-200 bg-stone-50 px-2.5 py-1 text-[10px] text-slate-700 hover:bg-stone-100 cursor-pointer"
              >
                {tpl}
              </button>
            ))}
          </div>
          <textarea
            rows={3}
            placeholder="Document your underwriting rationale and supporting evidence references..."
            value={decisionReason}
            onChange={(e) => setDecisionReason(e.target.value)}
            className="w-full rounded-xl border border-stone-300 bg-white p-3 text-xs text-slate-900 focus:outline-none focus:ring-2 focus:ring-slate-900/10 focus:border-slate-500"
          />
        </div>

        <div className="space-y-2">
          <button
            type="button"
            disabled={busy}
            onClick={() => handleDecision('APPROVE')}
            className="w-full rounded-xl bg-emerald-700 text-white py-2.5 px-3 text-xs font-medium hover:bg-emerald-800 disabled:opacity-50 transition-colors cursor-pointer"
          >
            {t.approve} &amp; Post Mock Ledger
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => handleDecision('RETURN_FOR_REWORK')}
            className="w-full rounded-xl bg-amber-600 text-white py-2.5 px-3 text-xs font-medium hover:bg-amber-700 disabled:opacity-50 transition-colors cursor-pointer"
          >
            {t.returnRework}
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => handleDecision('REJECT')}
            className="w-full rounded-xl bg-rose-700 text-white py-2.5 px-3 text-xs font-medium hover:bg-rose-800 disabled:opacity-50 transition-colors cursor-pointer"
          >
            {t.reject}
          </button>
        </div>
      </div>
    );
  };

  return (
    <div className="space-y-5">
      {/* Dark-Dots Case Workspace Header */}
      <BannerHero
        variant="dark"
        imageSrc="/assets/dark-dots.jpg"
        topSlot={
          <button
            type="button"
            onClick={onBack}
            className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-300 hover:text-white transition-colors cursor-pointer"
          >
            <IconArrowLeft className="h-3.5 w-3.5" stroke={1.75} />
            Back to Queue
          </button>
        }
        badge={
          <span className="font-mono text-slate-200">{caseId}</span>
        }
        title={
          <span className="flex flex-wrap items-center gap-2.5">
            <span>{borrower.business_name}</span>
            <StatusPill label={application.status} />
          </span>
        }
        subtitle={
          <span>
            {borrower.sector} · {borrower.state} · Vintage: {borrower.vintage_years} yrs · Requested:{' '}
            <strong className="text-white tabular-nums">{formatINR(application.requested_amount_inr)}</strong> (
            <span className="tabular-nums">{application.requested_tenure_months}m</span>)
          </span>
        }
        rightSlot={
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={busy}
              onClick={() => handleRunUnderwriting(null)}
              className="inline-flex items-center gap-1.5 rounded-xl bg-white text-slate-900 px-3.5 py-2 text-xs font-semibold hover:bg-stone-100 disabled:opacity-50 transition-colors cursor-pointer"
            >
              {busy ? (
                <IconLoader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <IconPlayerPlay className="h-3.5 w-3.5" stroke={1.75} />
              )}
              {busy ? 'Running...' : t.runUnderwriting}
            </button>

            <div className="flex flex-wrap sm:flex-nowrap items-center border border-white/20 rounded-xl overflow-hidden bg-white max-w-full">
              <select
                value={deltaModule}
                onChange={(e) => setDeltaModule(e.target.value)}
                className="text-xs px-2.5 py-2 bg-white text-slate-800 border-b sm:border-b-0 sm:border-r border-stone-200 focus:outline-none min-w-0 flex-1"
              >
                <option value="gst_reconciliation">GST Reconciliation</option>
                <option value="bank_statement_analysis">Bank Statement</option>
                <option value="financial_spreading">Financial Statements</option>
                <option value="credit_bureau_analysis">Bureau Debt</option>
                <option value="kyc_verification">KYC Verification</option>
              </select>
              <button
                type="button"
                disabled={busy}
                onClick={() => handleRunUnderwriting([deltaModule])}
                className="inline-flex items-center gap-1 px-3 py-2 text-xs font-medium text-slate-800 hover:bg-stone-100 disabled:opacity-50 cursor-pointer"
              >
                <IconRefresh className="h-3.5 w-3.5" stroke={1.75} />
                {t.deltaRecalc}
              </button>
            </div>

            <button
              type="button"
              onClick={() => setDrawerOpen(true)}
              className="inline-flex items-center gap-1.5 rounded-xl bg-amber-500 text-slate-950 px-3.5 py-2 text-xs font-semibold hover:bg-amber-400 transition-colors cursor-pointer"
            >
              <IconGavel className="h-3.5 w-3.5" stroke={1.75} />
              Decision Drawer
            </button>
          </div>
        }
      />

      {error && <AlertBanner variant="error" message={error} onDismiss={() => setError(null)} />}
      {notice && <AlertBanner variant="success" message={notice} onDismiss={() => setNotice(null)} />}

      {/* Guided Underwriting Readiness & Next-Action Strip */}
      <div className="rounded-2xl border border-stone-200 bg-white p-3.5 shadow-xs flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2 text-[11px]">
          <button
            type="button"
            onClick={() => setTab('docs')}
            className="inline-flex items-center gap-1.5 rounded-lg border border-stone-200 bg-stone-50 px-2.5 py-1.5 font-medium text-slate-700 hover:bg-stone-100 cursor-pointer"
          >
            <span className={`h-2 w-2 rounded-full ${data.documents.length > 0 ? 'bg-emerald-500' : 'bg-amber-400'}`} />
            1. Docs &amp; KYC ({data.documents.length} files · {videoSessions.length} video)
          </button>
          <button
            type="button"
            onClick={() => setTab('timeline')}
            className="inline-flex items-center gap-1.5 rounded-lg border border-stone-200 bg-stone-50 px-2.5 py-1.5 font-medium text-slate-700 hover:bg-stone-100 cursor-pointer"
          >
            <span className={`h-2 w-2 rounded-full ${cam ? 'bg-emerald-500' : 'bg-amber-400'}`} />
            2. AI Underwriting ({cam ? 'Completed' : 'Pending'})
          </button>
          <button
            type="button"
            onClick={() => setTab('policies')}
            className="inline-flex items-center gap-1.5 rounded-lg border border-stone-200 bg-stone-50 px-2.5 py-1.5 font-medium text-slate-700 hover:bg-stone-100 cursor-pointer"
          >
            <span className={`h-2 w-2 rounded-full ${failCount === 0 && passCount > 0 ? 'bg-emerald-500' : failCount > 0 ? 'bg-rose-500' : 'bg-slate-300'}`} />
            3. Policy Rules ({passCount} PASS / {failCount} FAIL)
          </button>
          <button
            type="button"
            onClick={() => setTab('cam')}
            className="inline-flex items-center gap-1.5 rounded-lg border border-stone-200 bg-stone-50 px-2.5 py-1.5 font-medium text-slate-700 hover:bg-stone-100 cursor-pointer"
          >
            <span className={`h-2 w-2 rounded-full ${data.approvals.length > 0 ? 'bg-emerald-500' : 'bg-amber-400'}`} />
            4. Human Decision ({data.approvals.length > 0 ? data.approvals[0].decision : 'Pending'})
          </button>
        </div>

        <div className="flex items-center gap-2">
          {!cam ? (
            <button
              type="button"
              disabled={busy}
              onClick={() => handleRunUnderwriting(null)}
              className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 text-white px-3 py-1.5 text-xs font-semibold hover:bg-indigo-700 disabled:opacity-50 cursor-pointer"
            >
              <IconPlayerPlay className="h-3.5 w-3.5" stroke={1.75} />
              Next: Run AI Underwriting
            </button>
          ) : data.approvals.length === 0 ? (
            <button
              type="button"
              onClick={() => setDrawerOpen(true)}
              className="inline-flex items-center gap-1.5 rounded-xl bg-amber-500 text-slate-950 px-3 py-1.5 text-xs font-semibold hover:bg-amber-400 cursor-pointer"
            >
              <IconGavel className="h-3.5 w-3.5" stroke={1.75} />
              Next: Record Final Decision
            </button>
          ) : null}
        </div>
      </div>

      {/* Polished Tab Bar */}
      <div className="flex flex-wrap gap-1.5 rounded-2xl border border-stone-200/90 bg-white p-1.5 shadow-xs">
        {(
          [
            ['overview', 'Financials & Metrics', IconCalculator],
            ['docs', `Docs & Video KYC (${data.documents.length})`, IconFiles],
            ['fraud', `Fraud & Txns (${findings.length})`, IconShieldExclamation],
            ['policies', `Policy Rules (${policy_evaluations.length})`, IconScale],
            ['graph', 'Evidence Graph', IconGitFork],
            ['simulator', 'EMI & Stress Simulator', IconCalculator],
            ['cam', 'CAM & Officer Decision', IconFileDescription],
            ['timeline', 'Agent Runs & Audit', IconClock],
          ] as const
        ).map(([key, label, Icon]) => (
          <button
            key={key}
            type="button"
            onClick={() => setTab(key)}
            className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-medium transition-all cursor-pointer ${
              tab === key
                ? 'bg-slate-900 text-white shadow-xs'
                : 'text-slate-600 hover:text-slate-900 hover:bg-stone-100'
            }`}
          >
            <Icon className="h-3.5 w-3.5" stroke={1.75} />
            {label}
          </button>
        ))}
      </div>

      {/* Overview Tab */}
      {tab === 'overview' && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
          <div className="lg:col-span-8">
            <SurfaceCard
              eyebrow="Deterministic Calculation"
              title="Financial &amp; Reconciliation Metrics"
              description="Triangulated from bank statements, GSTR-3B filings, ITR, and credit bureau reports."
            >
              <div className="space-y-5">
                {/* Clerio-inspired Visual Tick-Meter Cards */}
                <div className="grid grid-cols-[repeat(auto-fit,minmax(180px,1fr))] gap-3.5">
                  {[
                    {
                      label: 'DSCR (Bank Verified)',
                      valueText: fm.dscr_bank_verified !== null ? `${fm.dscr_bank_verified}x` : 'N/A',
                      ratio: fm.dscr_bank_verified !== null ? Math.min(1, Number(fm.dscr_bank_verified) / 2.5) : 0,
                      good: fm.dscr_bank_verified !== null && Number(fm.dscr_bank_verified) >= 1.25,
                      leftHint: 'Target ≥ 1.25x',
                    },
                    {
                      label: 'FOIR Utilization',
                      valueText: fm.foir !== null ? `${(fm.foir * 100).toFixed(1)}%` : 'N/A',
                      ratio: fm.foir !== null ? Math.min(1, Number(fm.foir)) : 0,
                      good: fm.foir !== null && Number(fm.foir) <= 0.65,
                      leftHint: 'Target ≤ 65%',
                    },
                    {
                      label: 'GST vs Bank Mismatch',
                      valueText:
                        fm.gst_vs_bank_mismatch_pct !== null
                          ? `${(fm.gst_vs_bank_mismatch_pct * 100).toFixed(1)}%`
                          : 'N/A',
                      ratio:
                        fm.gst_vs_bank_mismatch_pct !== null
                          ? Math.min(1, Math.abs(Number(fm.gst_vs_bank_mismatch_pct)) / 0.5)
                          : 0,
                      good:
                        fm.gst_vs_bank_mismatch_pct !== null &&
                        Math.abs(Number(fm.gst_vs_bank_mismatch_pct)) <= 0.15,
                      leftHint: 'Tolerance ≤ 15%',
                    },
                  ].map((meter) => {
                    const filledTicks = Math.round(meter.ratio * 24);
                    return (
                      <div
                        key={meter.label}
                        className="rounded-xl border border-slate-200 bg-slate-50/50 p-3.5 space-y-2.5"
                      >
                        <div className="flex items-center justify-between gap-2 text-[11px]">
                          <span className="font-medium text-slate-600 truncate">{meter.label}</span>
                          <span
                            className={`h-2 w-2 rounded-full shrink-0 ${
                              meter.good ? 'bg-emerald-500' : 'bg-rose-500'
                            }`}
                          />
                        </div>
                        <div className="text-xl font-bold text-slate-900 tabular-nums">
                          {meter.valueText}
                        </div>
                        <div className="flex items-center gap-[2px] h-5" aria-hidden="true">
                          {Array.from({ length: 24 }).map((_, i) => (
                            <span
                              key={i}
                              className={`flex-1 h-full rounded-[1px] ${
                                i < filledTicks
                                  ? meter.good
                                    ? 'bg-emerald-500'
                                    : 'bg-rose-500'
                                  : 'bg-slate-200'
                              }`}
                            />
                          ))}
                        </div>
                        <div className="text-[10px] text-slate-400">{meter.leftHint}</div>
                      </div>
                    );
                  })}
                </div>

                {/* Cash-Flow Triangulation Visual Bar Chart */}
                {(() => {
                  const bars = [
                    { label: 'Bank Credits (Ann.)', val: Number(fm.annualised_bank_credits_inr || 0), cls: 'bg-emerald-500' },
                    { label: 'GST Turnover (3B)', val: Number(fm.gst_turnover_inr || 0), cls: 'bg-indigo-600' },
                    { label: 'ITR Gross Receipts', val: Number(fm.itr_gross_receipts_inr || 0), cls: 'bg-sky-500' },
                    { label: 'Requested Loan', val: Number(application.requested_amount_inr || 0), cls: 'bg-amber-500' },
                  ];
                  const maxVal = Math.max(...bars.map((b) => b.val), 1);
                  return (
                    <div className="rounded-xl border border-slate-200 bg-white p-4 space-y-3">
                      <div className="flex items-center justify-between text-xs">
                        <span className="font-semibold text-slate-900">Cash-Flow Triangulation Comparison</span>
                        <span className="text-[11px] text-slate-500 tabular-nums">
                          Bureau: <strong className="text-slate-800">{bureau?.promoter_bureau_score ?? 'Thin'}</strong> · Bounces:{' '}
                          <strong className="text-slate-800">{fm.bounce_count_12m ?? 0}</strong>
                        </span>
                      </div>
                      <div className="space-y-2.5">
                        {bars.map((b) => {
                          const wPct = b.val > 0 ? Math.max(4, Math.round((b.val / maxVal) * 100)) : 0;
                          return (
                            <div key={b.label} className="space-y-1">
                              <div className="flex items-center justify-between text-[11px]">
                                <span className="text-slate-600 font-medium">{b.label}</span>
                                <span className="font-semibold text-slate-900 tabular-nums">{formatINR(b.val)}</span>
                              </div>
                              <div className="h-2 w-full rounded-full bg-slate-100 overflow-hidden">
                                <div className={`h-full rounded-full ${b.cls} transition-all duration-300`} style={{ width: `${wPct}%` }} />
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  );
                })()}

                <div className="grid grid-cols-[repeat(auto-fit,minmax(160px,1fr))] gap-3.5">
                  <KpiTile label="Avg Monthly Balance" value={formatINR(fm.avg_monthly_balance_inr)} accent="slate" />
                  <KpiTile
                    label="Cheque Bounces (12m)"
                    value={String(fm.bounce_count_12m ?? 0)}
                    accent={(fm.bounce_count_12m ?? 0) > 0 ? 'rose' : 'emerald'}
                  />
                  <KpiTile
                    label="Working Capital Cap (20%)"
                    value={formatINR(fm.nayak_mpbf_limit_inr)}
                    accent={
                      fm.nayak_mpbf_limit_inr && Number(application.requested_amount_inr) <= fm.nayak_mpbf_limit_inr
                        ? 'emerald'
                        : 'amber'
                    }
                  />
                </div>

                {/* Indian Banking KYB & Credit Bureau Snapshot (CIBIL, CMR, Udyam, KYC) */}
                <div className="rounded-xl border border-slate-200 bg-slate-50/60 p-4 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                    <span className="font-semibold text-slate-900">Bureau, Udyam &amp; KYB Snapshot</span>
                    <span className="text-[11px] text-slate-500">
                      Constitution: <strong className="text-slate-800">{borrower.constitution || 'Proprietorship'}</strong>
                    </span>
                  </div>
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
                    <div className="rounded-lg bg-white border border-slate-200/80 p-2.5">
                      <div className="text-[10px] text-slate-500">Promoter CIBIL</div>
                      <div className="font-bold text-slate-900 tabular-nums mt-0.5">
                        {bureau?.promoter_bureau_score ?? 'Thin / N/A'}
                      </div>
                    </div>
                    <div className="rounded-lg bg-white border border-slate-200/80 p-2.5">
                      <div className="text-[10px] text-slate-500">Commercial CMR</div>
                      <div className="font-bold text-slate-900 tabular-nums mt-0.5">
                        {bureau?.commercial_cmr_rank ? `CMR-${bureau.commercial_cmr_rank}` : 'N/A'}
                      </div>
                    </div>
                    <div className="rounded-lg bg-white border border-slate-200/80 p-2.5">
                      <div className="text-[10px] text-slate-500">Udyam MSME</div>
                      <div className="font-semibold text-slate-900 truncate mt-0.5">
                        {data.udyam ? `${data.udyam.category_declared} (${data.udyam.registration_status})` : 'Not Linked'}
                      </div>
                    </div>
                    <div className="rounded-lg bg-white border border-slate-200/80 p-2.5">
                      <div className="text-[10px] text-slate-500">KYC / Sanctions</div>
                      <div className="font-semibold text-slate-900 truncate mt-0.5">
                        {data.kyc ? `${data.kyc.kyc_overall_status} · ${data.kyc.sanctions_screen_result}` : 'Pending'}
                      </div>
                    </div>
                  </div>
                </div>

                {/* Cash-Flow Purity, Intra-Month Trough & Shadow Debt Radar */}
                <div className="rounded-xl border border-indigo-200/80 bg-indigo-50/40 p-4 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                    <span className="font-semibold text-slate-900">Cash-Flow Purity, Stress &amp; Shadow Debt Radar</span>
                    <span className="text-[11px] font-medium text-indigo-700">
                      {proposal?.assumptions?.routing_mode || 'ASSISTED_OFFICER_REVIEW'}
                    </span>
                  </div>
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
                    <div className="rounded-lg bg-white border border-slate-200/80 p-2.5">
                      <div className="text-[10px] text-slate-500">Inflow Purity</div>
                      <div className="font-bold text-slate-900 tabular-nums mt-0.5">
                        {fm.inflow_purity_ratio != null ? `${(fm.inflow_purity_ratio * 100).toFixed(1)}%` : 'N/A'}
                      </div>
                    </div>
                    <div className="rounded-lg bg-white border border-slate-200/80 p-2.5">
                      <div className="text-[10px] text-slate-500">20% Shock DSCR</div>
                      <div className="font-bold text-slate-900 tabular-nums mt-0.5">
                        {fm.stressed_dscr_20pct_shock != null ? `${fm.stressed_dscr_20pct_shock}x` : 'N/A'}
                      </div>
                    </div>
                    <div className="rounded-lg bg-white border border-slate-200/80 p-2.5">
                      <div className="text-[10px] text-slate-500">Cash Trough</div>
                      <div className={`font-bold tabular-nums mt-0.5 ${fm.trough_below_emi_flag ? 'text-rose-600' : 'text-emerald-700'}`}>
                        {formatINR(fm.intra_month_trough_inr)}
                      </div>
                    </div>
                    <div className="rounded-lg bg-white border border-slate-200/80 p-2.5">
                      <div className="text-[10px] text-slate-500">Shadow EMI / mo</div>
                      <div className={`font-bold tabular-nums mt-0.5 ${(fm.shadow_emi_detected_inr ?? 0) > 0 ? 'text-amber-700' : 'text-slate-900'}`}>
                        {formatINR(fm.shadow_emi_detected_inr ?? 0)}
                      </div>
                    </div>
                  </div>
                </div>

                {/* Safe Counter-Offers & Auto-Drafted Borrower Queries */}
                {(proposal?.assumptions?.counter_offers?.length > 0 || data.borrower_queries?.length > 0) && (
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                    {proposal?.assumptions?.counter_offers?.length > 0 && (
                      <div className="rounded-xl border border-emerald-200/80 bg-emerald-50/40 p-3.5 space-y-2">
                        <div className="text-xs font-semibold text-emerald-950">Counterfactual Safe Counter-Offers</div>
                        <div className="space-y-1.5">
                          {proposal.assumptions.counter_offers.map((offer: any) => (
                            <div key={offer.option_code} className="rounded-lg bg-white border border-emerald-200/70 p-2 text-[11px]">
                              <div className="flex items-center justify-between font-semibold text-slate-900">
                                <span>{offer.title}</span>
                                <span className="tabular-nums text-emerald-700">{formatINR(offer.amount_inr)}</span>
                              </div>
                              <div className="text-slate-600 mt-0.5">{offer.covenant}</div>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                    {data.borrower_queries?.length > 0 && (
                      <div className="rounded-xl border border-amber-200/80 bg-amber-50/40 p-3.5 space-y-2">
                        <div className="text-xs font-semibold text-amber-950">Auto-Drafted Query-to-Borrower ({data.borrower_queries.length})</div>
                        <div className="space-y-1.5 max-h-40 overflow-y-auto">
                          {data.borrower_queries.slice(0, 4).map((q: any) => (
                            <div key={q.query_id} className="rounded-lg bg-white border border-amber-200/70 p-2 text-[11px] flex items-start justify-between gap-2">
                              <span className="text-slate-700">{q.prompt}</span>
                              <button
                                type="button"
                                onClick={() => {
                                  setGapDesc(q.prompt);
                                  setGapEvidence(q.category);
                                }}
                                className="shrink-0 rounded-md bg-amber-100 px-2 py-0.5 text-[10px] font-semibold text-amber-900 hover:bg-amber-200 cursor-pointer"
                              >
                                Use
                              </button>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>
                )}
              </div>
            </SurfaceCard>
          </div>

          <div className="lg:col-span-4">
            <SurfaceCard
              eyebrow="Closed-Loop Evidence"
              title="Request Additional Evidence"
              description="Notify the borrower when statements are missing or mismatched."
            >
              <form onSubmit={handleRequestGap} className="space-y-3">
                <div className="flex flex-wrap gap-1.5">
                  {[
                    {
                      label: 'Bank Statement',
                      desc: 'Missing latest 6 months bank statement',
                      ev: 'Latest 6m Bank Statement (PDF/CSV)',
                    },
                    {
                      label: 'GSTR-3B',
                      desc: 'GSTR-3B vs Bank mismatch >15%',
                      ev: 'Sales Ledger & GSTR-3B Reconciliation',
                    },
                    {
                      label: 'KYC / Udyam',
                      desc: 'Promoter PAN or Udyam certificate unclear',
                      ev: 'Clear PAN & Udyam Certificate',
                    },
                  ].map((tpl) => (
                    <button
                      key={tpl.label}
                      type="button"
                      onClick={() => {
                        setGapDesc(tpl.desc);
                        setGapEvidence(tpl.ev);
                      }}
                      className="rounded-full border border-stone-200 bg-stone-50 px-2.5 py-1 text-[10px] font-medium text-slate-700 hover:bg-stone-100 cursor-pointer"
                    >
                      + {tpl.label}
                    </button>
                  ))}
                </div>
                <div>
                  <label className="block text-[11px] font-medium text-slate-600 mb-1">Gap Description</label>
                  <input
                    type="text"
                    placeholder="e.g. GSTR-3B vs Bank mismatch >15%"
                    value={gapDesc}
                    onChange={(e) => setGapDesc(e.target.value)}
                    className="w-full rounded-xl border border-stone-300 px-3 py-2 text-xs focus:outline-none focus:ring-2 focus:ring-slate-900/10"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-medium text-slate-600 mb-1">Required Document</label>
                  <input
                    type="text"
                    placeholder="e.g. Sales Ledger & E-Invoice CSV"
                    value={gapEvidence}
                    onChange={(e) => setGapEvidence(e.target.value)}
                    className="w-full rounded-xl border border-stone-300 px-3 py-2 text-xs focus:outline-none focus:ring-2 focus:ring-slate-900/10"
                  />
                </div>
                <button
                  type="submit"
                  disabled={busy || !gapDesc.trim() || !gapEvidence.trim()}
                  className="w-full rounded-xl bg-slate-900 text-white py-2.5 text-xs font-medium hover:bg-slate-800 disabled:opacity-50 transition-colors cursor-pointer"
                >
                  Raise Evidence Request
                </button>
              </form>

              {data.evidence_gaps.length > 0 && (
                <div className="mt-5 pt-4 border-t border-stone-100 space-y-2">
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                    Open Evidence Gaps ({data.evidence_gaps.length})
                  </div>
                  {data.evidence_gaps.map((g: any) => (
                    <div
                      key={g.gap_id}
                      className="p-3 rounded-xl border border-amber-200 bg-amber-50/70 text-[11px] space-y-1"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold text-amber-950">{g.gap_type}</span>
                        <StatusPill label={g.severity} />
                      </div>
                      <div className="text-amber-900">{g.required_evidence}</div>
                    </div>
                  ))}
                </div>
              )}
            </SurfaceCard>
          </div>
        </div>
      )}

      {/* Docs & Video KYC Tab */}
      {tab === 'docs' && (
        <>
          <SurfaceCard
            eyebrow="Borrower Profile"
            title={data.enterprise_name || 'Applicant Enterprise'}
          >
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs text-slate-700">
              <div><span className="text-slate-500">Sector:</span> <strong>{data.sector || 'N/A'}</strong></div>
              <div><span className="text-slate-500">State:</span> <strong>{data.state || 'N/A'}</strong></div>
              <div><span className="text-slate-500">Vintage:</span> <strong>{data.vintage_years != null ? `${data.vintage_years} yrs` : 'N/A'}</strong></div>
              <div><span className="text-slate-500">Requested:</span> <strong>{data.requested_amount ? `₹${Number(data.requested_amount).toLocaleString('en-IN')}` : 'N/A'}</strong></div>
            </div>
          </SurfaceCard>
          <SurfaceCard
            eyebrow="Document Verification Checklist"
            title="Required Borrower Documents"
          >
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
              {[
                { code: 'BANK_STATEMENT', label: 'Bank Statement (6–12 Months)', aliases: ['BANK_STATEMENT', 'BANK'] },
                { code: 'GST_RETURN', label: 'GST Filings (GSTR-1 / 3B)', aliases: ['GST_RETURN', 'GST', 'GSTR'] },
                { code: 'ITR', label: 'Income Tax & Financials', aliases: ['ITR', 'FINANCIAL_STATEMENT'] },
                { code: 'PAN_CARD', label: 'PAN & Identity Proof', aliases: ['PAN_CARD', 'PAN', 'KYC'] },
                { code: 'UDYAM_CERT', label: 'Udyam Registration', aliases: ['UDYAM_CERT', 'UDYAM'] },
              ].map((req) => {
                const uploaded = data.documents.some((d: any) => {
                  const dt = String(d.doc_type || d.document_type || d.file_name || '').toUpperCase();
                  return req.aliases.some((a) => dt.includes(a));
                });
                return (
                  <div
                    key={req.code}
                    className={`p-3 rounded-xl border text-xs flex flex-col justify-between gap-2 ${
                      uploaded
                        ? 'border-emerald-200 bg-emerald-50/60 text-emerald-950'
                        : 'border-rose-200 bg-rose-50/70 text-rose-950'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold">{req.label}</span>
                      <StatusPill label={uploaded ? 'Received' : 'Pending'} />
                    </div>
                    {!uploaded && (
                      <button
                        type="button"
                        disabled={busy}
                        onClick={async () => {
                          setBusy(true);
                          try {
                            await api.requestEvidenceGap(caseId, {
                              gap_type: `MISSING_${req.code}`,
                              description: `${req.label} is still pending.`,
                              required_evidence: `Please upload ${req.label} in your Borrower Portal.`,
                              severity: 'HIGH',
                            });
                            await loadWorkspace();
                          } finally {
                            setBusy(false);
                          }
                        }}
                        className="w-full rounded-lg bg-rose-700 text-white py-1.5 px-2 text-[11px] font-medium hover:bg-rose-800 disabled:opacity-50 cursor-pointer"
                      >
                        Ask Borrower to Upload
                      </button>
                    )}
                  </div>
                );
              })}
            </div>
          </SurfaceCard>
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
          <div className="lg:col-span-7">
            <SurfaceCard
              flush
              eyebrow="Borrower Submissions"
              title="Uploaded Documents & OCR Status"
              description="All files uploaded by the borrower or fetched via AA / DigiLocker."
            >
              <div className="overflow-x-auto">
                <table className="min-w-full text-xs">
                  <thead className="bg-stone-50 text-slate-500 border-b border-stone-200/80 uppercase text-[10px] tracking-wider">
                    <tr>
                      <th className="text-left py-2.5 px-4 font-semibold">File</th>
                      <th className="text-left py-2.5 px-4 font-semibold">Category</th>
                      <th className="text-right py-2.5 px-4 font-semibold">OCR Conf</th>
                      <th className="text-left py-2.5 px-4 font-semibold">Status</th>
                      <th className="text-right py-2.5 px-4 font-semibold">View</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-stone-100">
                    {data.documents.length === 0 ? (
                      <tr>
                        <td colSpan={5} className="p-6">
                          <EmptyState compact title="No documents uploaded yet" />
                        </td>
                      </tr>
                    ) : (
                      data.documents.map((d: any) => (
                        <tr key={d.document_id} className="hover:bg-stone-50/80">
                          <td className="py-2.5 px-4">
                            <div className="font-medium text-slate-900">{d.file_name}</div>
                            {d.is_duplicate && (
                              <span className="text-[10px] text-amber-700 font-medium">Duplicate SHA-256</span>
                            )}
                          </td>
                          <td className="py-2.5 px-4 font-mono text-[11px] text-slate-600">{d.doc_type}</td>
                          <td className="py-2.5 px-4 text-right tabular-nums text-slate-700">
                            {d.ocr_confidence !== null && d.ocr_confidence !== undefined
                              ? `${Math.round(Number(d.ocr_confidence) * 100)}%`
                              : '—'}
                          </td>
                          <td className="py-2.5 px-4">
                            <StatusPill label={d.processing_status} />
                          </td>
                          <td className="py-2.5 px-4 text-right">
                            <button
                              type="button"
                              onClick={() => handleViewDocument(d)}
                              className="rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-50 cursor-pointer"
                            >
                              {d.doc_type === 'VIDEO_KYC' ? 'Play Video' : 'View'}
                            </button>
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </SurfaceCard>
          </div>

          <div className="lg:col-span-5">
            <SurfaceCard
              eyebrow="Live Verification"
              title="Video KYC Sessions"
              description="Review consent-based borrower video sessions and record officer verification."
              icon={<IconVideo className="h-4.5 w-4.5" stroke={1.75} />}
            >
              {previewVideoUrl && (
                <div className="mb-3 rounded-xl border border-slate-200 bg-slate-950 p-2 space-y-1.5">
                  <div className="flex items-center justify-between text-[11px] text-slate-300 px-1">
                    <span className="truncate">{previewVideoName}</span>
                    <button
                      type="button"
                      onClick={() => setPreviewVideoUrl(null)}
                      className="text-slate-400 hover:text-white cursor-pointer"
                    >
                      Close
                    </button>
                  </div>
                  <video src={previewVideoUrl} controls autoPlay className="w-full rounded-lg max-h-56" />
                </div>
              )}
              {videoSessions.length === 0 ? (
                <EmptyState
                  compact
                  icon={<IconVideo className="h-4 w-4" stroke={1.75} />}
                  title="No Video KYC sessions yet"
                  description="Borrower has not started a Video KYC session for this case."
                />
              ) : (
                <div className="space-y-3">
                  <div>
                    <label className="block text-[11px] font-medium text-slate-600 mb-1">
                      Officer Review Notes
                    </label>
                    <input
                      value={videoReviewNotes}
                      onChange={(e) => setVideoReviewNotes(e.target.value)}
                      className="w-full rounded-xl border border-stone-300 px-3 py-2 text-xs"
                    />
                  </div>
                  {videoSessions.map((vs: any, idx: number) => {
                    const videoDocs = data.documents.filter(
                      (d: any) => d.doc_type === 'VIDEO_KYC' || String(d.mime_type || '').startsWith('video/')
                    );
                    const matchedDoc = videoDocs[idx] || videoDocs[0];
                    return (
                    <div
                      key={vs.video_session_id}
                      className="rounded-xl border border-stone-200 bg-stone-50/80 p-3.5 space-y-2.5 text-xs"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono font-semibold text-slate-800">{vs.video_session_id}</span>
                        <StatusPill label={vs.review_status} />
                      </div>
                      <div className="flex flex-wrap gap-1.5">
                        {matchedDoc && (
                          <button
                            type="button"
                            onClick={() => handleViewDocument(matchedDoc)}
                            className="rounded-lg bg-slate-900 text-white px-2.5 py-1.5 text-[11px] font-medium hover:bg-slate-800 cursor-pointer"
                          >
                            Play Video
                          </button>
                        )}
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => handleReviewVideo(vs.video_session_id, 'VERIFIED_BY_OFFICER')}
                          className="rounded-lg bg-emerald-700 text-white px-2.5 py-1.5 text-[11px] font-medium hover:bg-emerald-800 disabled:opacity-50 cursor-pointer"
                        >
                          Verify KYC
                        </button>
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => handleReviewVideo(vs.video_session_id, 'FLAGGED_FOR_FOLLOWUP')}
                          className="rounded-lg bg-amber-600 text-white px-2.5 py-1.5 text-[11px] font-medium hover:bg-amber-700 disabled:opacity-50 cursor-pointer"
                        >
                          Flag Follow-up
                        </button>
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => handleReviewVideo(vs.video_session_id, 'REJECTED')}
                          className="rounded-lg bg-rose-700 text-white px-2.5 py-1.5 text-[11px] font-medium hover:bg-rose-800 disabled:opacity-50 cursor-pointer"
                        >
                          Reject
                        </button>
                      </div>
                    </div>
                    );
                  })}
                </div>
              )}
            </SurfaceCard>
          </div>
        </div>
        </>
      )}

      {/* Fraud & Txns Tab */}
      {tab === 'fraud' && (
        <div className="space-y-5">
          <SurfaceCard
            eyebrow="Forensic Inspection"
            title="Evidence-Linked Fraud &amp; Anomaly Findings"
            description="Every flag cites specific transaction IDs or reconciliation mismatches."
          >
            {findings.length === 0 ? (
              <EmptyState
                compact
                icon={<IconShieldExclamation className="h-4 w-4" stroke={1.75} />}
                title="No fraud findings recorded yet"
                description="Run Multi-Agent Underwriting to inspect bank patterns and circular transactions."
              />
            ) : (
              <div className="space-y-3">
                {findings.map((f: any) => (
                  <div
                    key={f.finding_id}
                    className="p-4 rounded-xl border border-stone-200 bg-stone-50/70 space-y-2"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-slate-900">{f.title}</span>
                      <div className="flex items-center gap-2">
                        <span className="text-[11px] font-mono text-slate-500">{f.agent_name}</span>
                        <StatusPill label={f.severity} />
                      </div>
                    </div>
                    <p className="text-xs text-slate-700 leading-relaxed">{f.explanation}</p>
                    {f.related_transaction_ids?.length > 0 && (
                      <div className="flex flex-wrap items-center gap-1.5 pt-1">
                        <span className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                          Linked Txns:
                        </span>
                        {f.related_transaction_ids.slice(0, 6).map((tid: string) => (
                          <span
                            key={tid}
                            className="rounded-md bg-white border border-stone-200 px-2 py-0.5 font-mono text-[10px] text-slate-700"
                          >
                            {tid}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </SurfaceCard>

          <SurfaceCard
            flush
            title="Sample Bank Transactions"
            description="Recent ledger entries parsed from borrower bank statements."
          >
            <div className="overflow-x-auto">
              <table className="min-w-full text-xs">
                <thead className="bg-stone-50 text-slate-500 border-b border-stone-200/80 uppercase text-[10px] tracking-wider">
                  <tr>
                    <th className="text-left py-2.5 px-4 font-semibold">Txn ID</th>
                    <th className="text-left py-2.5 px-4 font-semibold">Date</th>
                    <th className="text-left py-2.5 px-4 font-semibold">Mode</th>
                    <th className="text-left py-2.5 px-4 font-semibold">Counterparty</th>
                    <th className="text-right py-2.5 px-4 font-semibold">Debit</th>
                    <th className="text-right py-2.5 px-4 font-semibold">Credit</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-stone-100">
                  {data.sample_transactions.length === 0 ? (
                    <tr>
                      <td colSpan={6} className="p-6">
                        <EmptyState compact title="No transactions parsed yet" />
                      </td>
                    </tr>
                  ) : (
                    data.sample_transactions.slice(0, 15).map((tx: any) => (
                      <tr key={tx.txn_id} className="hover:bg-stone-50/80">
                        <td className="py-2 px-4 font-mono text-[11px] text-slate-800">{tx.txn_id}</td>
                        <td className="py-2 px-4 text-slate-600 tabular-nums">{tx.txn_date}</td>
                        <td className="py-2 px-4 text-slate-600">{tx.mode}</td>
                        <td className="py-2 px-4 font-medium text-slate-800">{tx.counterparty}</td>
                        <td className="py-2 px-4 text-right tabular-nums text-rose-700">{formatINR(tx.debit)}</td>
                        <td className="py-2 px-4 text-right tabular-nums text-emerald-700 font-medium">{formatINR(tx.credit)}</td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </SurfaceCard>
        </div>
      )}

      {/* Policy Rules Tab */}
      {tab === 'policies' && (
        <SurfaceCard
          flush
          title="Deterministic Policy Evaluation Results"
          description="Auditable rule checks evaluated against verified borrower metrics."
          action={
            <div className="flex items-center gap-2">
              <StatusPill label={`${passCount} PASS`} tone="success" />
              <StatusPill label={`${failCount} FAIL`} tone="danger" />
            </div>
          }
        >
          <div className="overflow-x-auto">
            <table className="min-w-full text-xs">
              <thead className="bg-stone-50 text-slate-500 border-b border-stone-200/80 uppercase text-[10px] tracking-wider">
                <tr>
                  <th className="text-left py-2.5 px-4 font-semibold">Policy</th>
                  <th className="text-left py-2.5 px-4 font-semibold">Parameter</th>
                  <th className="text-left py-2.5 px-4 font-semibold">Observed</th>
                  <th className="text-left py-2.5 px-4 font-semibold">Rule</th>
                  <th className="text-left py-2.5 px-4 font-semibold">Severity</th>
                  <th className="text-left py-2.5 px-4 font-semibold">Result</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-stone-100">
                {policy_evaluations.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="p-6">
                      <EmptyState compact title="No policy evaluations yet" description="Run Multi-Agent Underwriting to evaluate lending rules." />
                    </td>
                  </tr>
                ) : (
                  policy_evaluations.map((p: any) => (
                    <tr key={p.evaluation_id} className="hover:bg-stone-50/80">
                      <td className="py-2.5 px-4 font-mono text-[11px] font-semibold text-slate-800">{p.policy_id}</td>
                      <td className="py-2.5 px-4 text-slate-700">{p.parameter}</td>
                      <td className="py-2.5 px-4 font-mono tabular-nums text-slate-900">{p.observed_value ?? 'MISSING'}</td>
                      <td className="py-2.5 px-4 font-mono tabular-nums text-slate-600">{p.operator} {p.threshold}</td>
                      <td className="py-2.5 px-4">
                        <StatusPill label={p.severity} />
                      </td>
                      <td className="py-2.5 px-4">
                        <StatusPill
                          label={p.result}
                          icon={
                            p.result === 'PASS' ? (
                              <IconCircleCheck className="h-3 w-3" stroke={1.75} />
                            ) : p.result === 'FAIL' ? (
                              <IconCircleX className="h-3 w-3" stroke={1.75} />
                            ) : undefined
                          }
                        />
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </SurfaceCard>
      )}

      {/* Evidence Graph Tab */}
      {tab === 'graph' && <EvidenceGraphView graph={data.evidence_graph} />}

      {/* EMI & Stress Simulator Tab */}
      {tab === 'simulator' && (
        <SurfaceCard
          eyebrow="Sensitivity Modeling"
          title="Financial &amp; EMI Stress Simulator"
          description="Test facility size, tenure, rate, and cash-flow stress before sanctioning."
          icon={<IconCalculator className="h-4.5 w-4.5" stroke={1.75} />}
        >
          <div className="space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1.5">Loan Amount (INR)</label>
                <input
                  type="number"
                  value={simAmount}
                  onChange={(e) => setSimAmount(Number(e.target.value))}
                  className="w-full border border-stone-300 rounded-xl px-3 py-2 text-xs tabular-nums focus:outline-none focus:ring-2 focus:ring-slate-900/10"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1.5">Tenure (Months)</label>
                <input
                  type="number"
                  value={simTenure}
                  onChange={(e) => setSimTenure(Number(e.target.value))}
                  className="w-full border border-stone-300 rounded-xl px-3 py-2 text-xs tabular-nums focus:outline-none focus:ring-2 focus:ring-slate-900/10"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1.5">Illustrative Rate (%)</label>
                <input
                  type="number"
                  step="0.25"
                  value={simRate}
                  onChange={(e) => setSimRate(Number(e.target.value))}
                  className="w-full border border-stone-300 rounded-xl px-3 py-2 text-xs tabular-nums focus:outline-none focus:ring-2 focus:ring-slate-900/10"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1.5">Cash-Flow Stress (%)</label>
                <input
                  type="number"
                  value={simStress}
                  onChange={(e) => setSimStress(Number(e.target.value))}
                  className="w-full border border-stone-300 rounded-xl px-3 py-2 text-xs tabular-nums focus:outline-none focus:ring-2 focus:ring-slate-900/10"
                />
              </div>
            </div>

            <button
              type="button"
              onClick={handleSimulate}
              disabled={busy}
              className="rounded-xl bg-slate-900 text-white px-5 py-2.5 text-xs font-medium hover:bg-slate-800 disabled:opacity-50 transition-colors cursor-pointer"
            >
              Simulate Scenario
            </button>

            {simResult && (
              <div className="grid grid-cols-[repeat(auto-fit,minmax(160px,1fr))] gap-3.5 pt-2">
                <KpiTile label="Proposed EMI" value={formatINR(simResult.proposed_emi_inr)} accent="indigo" />
                <KpiTile
                  label="Projected DSCR"
                  value={`${simResult.projected_dscr ?? 'N/A'}x`}
                  accent={simResult.projected_dscr >= 1.25 ? 'emerald' : 'amber'}
                />
                <KpiTile label="Total Interest" value={formatINR(simResult.total_interest_inr)} accent="slate" />
                <KpiTile label="Total Repayment" value={formatINR(simResult.total_repayment_inr)} accent="sky" />
              </div>
            )}
          </div>
        </SurfaceCard>
      )}

      {/* CAM & Officer Decision Tab */}
      {tab === 'cam' && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
          <div className="lg:col-span-7">
            <SurfaceCard
              eyebrow="Appraisal Memo"
              title="Credit Appraisal Memo (CAM)"
              icon={<IconFileDescription className="h-4.5 w-4.5" stroke={1.75} />}
              action={
                <button
                  type="button"
                  onClick={handleDownloadCamPdf}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-stone-300 bg-white px-3.5 py-2 text-xs font-medium text-slate-800 hover:bg-stone-50 transition-colors cursor-pointer"
                >
                  <IconDownload className="h-3.5 w-3.5" stroke={1.75} />
                  {t.downloadCam}
                </button>
              }
            >
              {cam ? (
                <div className="space-y-4 text-xs">
                  <div className="p-4 rounded-xl bg-stone-50 border border-stone-200 space-y-1.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-slate-900">
                        AI Recommendation: {cam.cam_payload?.ai_recommendation}
                      </span>
                      <StatusPill label={cam.cam_payload?.ai_recommendation || 'REVIEW'} />
                    </div>
                    <div className="space-y-2.5 text-xs text-slate-700 leading-relaxed">
                      {String(cam.executive_summary || '')
                        .replace(/\|[-:\s|]+\|/g, '\n')
                        .replace(/\*\*/g, '')
                        .split(/\s*---\s*|\s*###\s*/)
                        .map((block) => block.trim())
                        .filter(Boolean)
                        .map((block, bIdx) => {
                          const lines = block
                            .split(/\s*\|\|\s*|\n/)
                            .map((l) => l.replace(/^\|\s*|\s*\|$/g, '').replace(/\s*\|\s*/g, ' — ').trim())
                            .filter(Boolean);
                          if (lines.length === 0) return null;
                          const heading = lines[0];
                          const rest = lines.slice(1);
                          return (
                            <div key={bIdx} className="rounded-lg bg-white/90 border border-stone-200/80 p-3 space-y-1">
                              <div className="font-semibold text-slate-900">{heading}</div>
                              {rest.map((line, lIdx) => (
                                <p key={lIdx} className="text-slate-700">
                                  {line}
                                </p>
                              ))}
                            </div>
                          );
                        })}
                    </div>
                  </div>
                  {proposal && (
                    <div className="p-4 rounded-xl bg-emerald-50/70 border border-emerald-200 space-y-1">
                      <div className="font-semibold text-emerald-950">Proposed Structure (Illustrative)</div>
                      <div className="text-emerald-900 tabular-nums">
                        Amount: <strong>{formatINR(proposal.recommended_amount_inr)}</strong> · Tenure:{' '}
                        <strong>{proposal.recommended_tenure_months}m</strong> · Rate:{' '}
                        <strong>{proposal.illustrative_rate_pct}%</strong> · EMI:{' '}
                        <strong>{formatINR(proposal.estimated_emi_inr)}</strong>
                      </div>
                    </div>
                  )}
                </div>
              ) : (
                <EmptyState
                  compact
                  icon={<IconFileDescription className="h-4 w-4" stroke={1.75} />}
                  title="CAM not generated yet"
                  description={`Click "${t.runUnderwriting}" above to synthesize the appraisal memo.`}
                />
              )}
            </SurfaceCard>
          </div>

          <div className="lg:col-span-5">
            <SurfaceCard
              eyebrow="Mandatory Human Gate"
              title="Human Credit Officer Decision"
              icon={<IconGavel className="h-4.5 w-4.5" stroke={1.75} />}
            >
              {renderDecisionControls()}

              {data.ledger_entries.length > 0 && (
                <div className="mt-5 pt-4 border-t border-stone-100 text-xs space-y-2">
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                    Mock Core-Banking Ledger
                  </div>
                  {data.ledger_entries.map((l: any) => (
                    <div
                      key={l.ledger_id}
                      className="p-2.5 bg-stone-50 rounded-xl border border-stone-200 font-mono text-[11px] flex items-center justify-between gap-2"
                    >
                      <span className="truncate">
                        {l.ledger_id} · {l.entry_type} · {formatINR(l.amount_inr)}
                      </span>
                      <StatusPill label={l.status} />
                    </div>
                  ))}
                </div>
              )}
            </SurfaceCard>
          </div>
        </div>
      )}

      {/* Timeline Tab */}
      {tab === 'timeline' && (
        <div className="space-y-5">
          {testReport && (() => {
            const stageById: Record<string, any> = {};
            for (const s of testReport.stages || []) stageById[s.id] = s;
            const stageTone = (status: string) =>
              status === 'PASS'
                ? 'border-emerald-200 bg-emerald-50 text-emerald-900'
                : status === 'FAIL'
                  ? 'border-rose-200 bg-rose-50 text-rose-900'
                  : status === 'WARN'
                    ? 'border-amber-200 bg-amber-50 text-amber-900'
                    : 'border-slate-200 bg-slate-50 text-slate-700';
            const copyLogs = async () => {
              const text = (testReport.logs || [])
                .map((l: any) => `${l.ts} | ${l.level} | ${l.logger} | ${l.message}`)
                .join('\n');
              try {
                await navigator.clipboard.writeText(text);
                setCopiedLogs(true);
                setTimeout(() => setCopiedLogs(false), 1800);
              } catch {
                // clipboard unavailable
              }
            };
            const agent1 = testReport.agents?.doc_verify_agent || {};
            const agent2 = testReport.agents?.cashflow_agent || {};
            return (
              <SurfaceCard
                title="Pipeline Execution & Final Test Report"
                description={`Correlation ${testReport.correlation_id} · ${testReport.latency?.parallel_mode ? 'Parallel dual-agent mode' : 'Sequential mode'} · Total latency ${testReport.latency?.total_ms ?? 0} ms`}
                action={
                  <span
                    className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-bold border ${
                      testReport.overall_status === 'PASS'
                        ? 'bg-emerald-100 text-emerald-800 border-emerald-300'
                        : 'bg-rose-100 text-rose-800 border-rose-300'
                    }`}
                  >
                    {testReport.overall_status === 'PASS' ? 'FINAL REPORT: PASS' : 'FINAL REPORT: FAIL'}
                  </span>
                }
              >
                <div className="space-y-4">
                  {/* Visual Pipeline Diagram matching Intake -> OCR -> Supabase -> Agent 1 & 2 -> Output Validation -> Report */}
                  <div className="flex flex-col items-center gap-2 rounded-xl border border-stone-200 bg-stone-50/70 p-4 text-xs">
                    {(['intake', 'ocr', 'supabase'] as const).map((id) => {
                      const s = stageById[id];
                      if (!s) return null;
                      return (
                        <React.Fragment key={id}>
                          <div className={`w-full max-w-md rounded-xl border px-3.5 py-2 text-center ${stageTone(s.status)}`}>
                            <div className="font-semibold flex items-center justify-center gap-2">
                              <span>{s.label}</span>
                              <span className="text-[10px] font-bold uppercase opacity-80">{s.status}</span>
                            </div>
                            <div className="text-[11px] opacity-80 mt-0.5 break-words">{s.detail}</div>
                          </div>
                          <span className="text-slate-400 text-sm leading-none">↓</span>
                        </React.Fragment>
                      );
                    })}

                    <div className="grid grid-cols-1 md:grid-cols-2 gap-3 w-full max-w-2xl">
                      <div className={`rounded-xl border px-3.5 py-2.5 ${stageTone(stageById.agent_1?.status || 'SKIPPED')}`}>
                        <div className="font-semibold flex items-center justify-between gap-2">
                          <span>Agent 1 · doc_verify</span>
                          <span className="text-[10px] font-bold uppercase">{agent1.status}</span>
                        </div>
                        <div className="text-[11px] opacity-85 mt-1 space-y-0.5">
                          <div>Decision: <strong>{agent1.decision ?? '—'}</strong> · Ready: <strong>{String(agent1.financial_analysis_ready ?? '—')}</strong></div>
                          <div>Completeness: {agent1.completeness_pct ?? '—'}% · Findings: {agent1.findings_count ?? 0}</div>
                          <div className="font-mono text-[10px] opacity-75">{agent1.model || '—'} · {agent1.duration_ms ?? 0} ms</div>
                        </div>
                      </div>

                      <div className={`rounded-xl border px-3.5 py-2.5 ${stageTone(stageById.agent_2?.status || 'SKIPPED')}`}>
                        <div className="font-semibold flex items-center justify-between gap-2">
                          <span>Agent 2 · cashflow</span>
                          <span className="text-[10px] font-bold uppercase">{agent2.status}</span>
                        </div>
                        <div className="text-[11px] opacity-85 mt-1 space-y-0.5">
                          <div>Data Quality: <strong>{agent2.data_quality ?? '—'}</strong> · DSCR: <strong>{agent2.dscr_after_proposed_loan ?? '—'}</strong></div>
                          <div>Flags: {(agent2.flags || []).length} · Findings: {agent2.findings_count ?? 0}</div>
                          <div className="font-mono text-[10px] opacity-75">{agent2.model || '—'} · {agent2.duration_ms ?? 0} ms</div>
                        </div>
                      </div>
                    </div>

                    <span className="text-slate-400 text-sm leading-none">↓</span>

                    {stageById.validation && (
                      <div className={`w-full max-w-md rounded-xl border px-3.5 py-2 text-center ${stageTone(stageById.validation.status)}`}>
                        <div className="font-semibold flex items-center justify-center gap-2">
                          <span>{stageById.validation.label}</span>
                          <span className="text-[10px] font-bold uppercase">{stageById.validation.status}</span>
                        </div>
                        <div className="text-[11px] opacity-80 mt-0.5">{stageById.validation.detail}</div>
                      </div>
                    )}

                    <span className="text-slate-400 text-sm leading-none">↓</span>

                    <div className={`w-full max-w-md rounded-xl border px-3.5 py-2.5 text-center ${stageTone(testReport.overall_status)}`}>
                      <div className="font-bold">Final Test Report · {testReport.overall_status}</div>
                      <div className="text-[11px] opacity-85 mt-0.5 tabular-nums">
                        Errors: {(testReport.errors || []).length} · Logs: {(testReport.logs || []).length} · Total Latency: {testReport.latency?.total_ms ?? 0} ms
                      </div>
                    </div>
                  </div>

                  {/* Output Validation Checks */}
                  {Array.isArray(testReport.output_validation) && testReport.output_validation.length > 0 && (
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                      {testReport.output_validation.map((c: any) => (
                        <div key={c.check} className="rounded-lg border border-stone-200 bg-white px-3 py-2 text-[11px] flex items-center justify-between gap-2">
                          <div className="min-w-0">
                            <div className="font-mono font-semibold text-slate-800 truncate">{c.check}</div>
                            <div className="text-slate-500 truncate">{c.detail}</div>
                          </div>
                          <StatusPill label={c.status} />
                        </div>
                      ))}
                    </div>
                  )}

                  {/* Errors */}
                  {(testReport.errors || []).length > 0 && (
                    <div className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs text-rose-900 space-y-1">
                      <div className="font-semibold">Errors ({testReport.errors.length})</div>
                      <ul className="list-disc pl-4 space-y-0.5 font-mono text-[11px]">
                        {testReport.errors.map((errMsg: string, idx: number) => (
                          <li key={idx}>{errMsg}</li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {/* Live Captured Agent Logs */}
                  <div className="rounded-xl border border-slate-800 bg-slate-950 text-slate-100 overflow-hidden">
                    <div className="flex items-center justify-between px-3 py-2 border-b border-slate-800 text-[11px]">
                      <span className="font-semibold text-slate-200">
                        Captured Agent Execution Logs ({(testReport.logs || []).length} lines)
                      </span>
                      <button
                        type="button"
                        onClick={copyLogs}
                        className="rounded-md border border-slate-700 bg-slate-900 px-2.5 py-1 text-[10px] font-medium text-slate-200 hover:bg-slate-800 cursor-pointer"
                      >
                        {copiedLogs ? 'Copied' : 'Copy Logs'}
                      </button>
                    </div>
                    <div className="max-h-64 overflow-y-auto p-3 font-mono text-[11px] space-y-1">
                      {(testReport.logs || []).length === 0 ? (
                        <div className="text-slate-400">No logs captured for this run.</div>
                      ) : (
                        testReport.logs.map((entry: any, idx: number) => (
                          <div key={idx} className="leading-snug break-all">
                            <span className="text-slate-500">{String(entry.ts || '').slice(11, 19)}</span>{' '}
                            <span
                              className={
                                entry.level === 'ERROR'
                                  ? 'text-rose-400 font-semibold'
                                  : entry.level === 'WARNING'
                                    ? 'text-amber-400 font-semibold'
                                    : 'text-emerald-400'
                              }
                            >
                              {entry.level}
                            </span>{' '}
                            <span className="text-sky-300">{entry.logger}</span>{' '}
                            <span className="text-slate-100">{entry.message}</span>
                          </div>
                        ))
                      )}
                    </div>
                  </div>
                </div>
              </SurfaceCard>
            );
          })()}

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <SurfaceCard
            title="Agent Execution History"
            description="Latency, loop count, and model fallback trace."
          >
            {data.agent_runs.length === 0 ? (
              <EmptyState compact title="No agent runs recorded yet" />
            ) : (
              <div className="space-y-2.5 max-h-96 overflow-y-auto pr-1">
                {data.agent_runs.map((r: any) => (
                  <div
                    key={r.run_id}
                    className="p-3 rounded-xl border border-stone-200 bg-stone-50/70 text-xs flex items-center justify-between gap-3"
                  >
                    <div className="min-w-0">
                      <div className="font-semibold text-slate-900">
                        {r.agent} <span className="text-slate-500 font-normal">(Loop #{r.loop_no})</span>
                      </div>
                      <div className="text-[11px] text-slate-500 font-mono truncate">
                        {r.model} · {r.fallback_level}
                      </div>
                    </div>
                    <div className="text-right shrink-0 space-y-1">
                      <StatusPill label={r.status} />
                      <div className="text-[11px] text-slate-500 tabular-nums">{r.duration_ms} ms</div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </SurfaceCard>

          <SurfaceCard
            title="SHA-256 Hash-Chained Audit Trail"
            description="Tamper-evident event log for every state transition."
          >
            {data.audit_trail.length === 0 ? (
              <EmptyState compact title="No audit events recorded yet" />
            ) : (
              <div className="space-y-2.5 max-h-96 overflow-y-auto pr-1">
                {data.audit_trail.map((a: any) => (
                  <div
                    key={a.event_id}
                    className="p-3 rounded-xl border border-stone-200 bg-stone-50/70 text-xs space-y-1"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-slate-900">{a.action}</span>
                      <span className="text-[11px] text-slate-500">
                        {a.actor_type}: {a.actor_id}
                      </span>
                    </div>
                    <div className="text-[10px] font-mono text-slate-400 truncate">
                      hash: {a.event_hash}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </SurfaceCard>
          </div>
        </div>
      )}

      {/* Slide-Over Human Decision Drawer */}
      {drawerOpen && (
        <div className="fixed inset-0 z-50 flex justify-end bg-slate-950/40 backdrop-blur-[1px]">
          <div className="w-full max-w-md h-[100dvh] max-h-[100dvh] bg-white shadow-2xl border-l border-stone-200 flex flex-col">
            <div className="flex items-center justify-between px-4 sm:px-5 py-3.5 sm:py-4 border-b border-stone-200 bg-stone-50 shrink-0">
              <div>
                <div className="text-[10px] font-semibold uppercase tracking-wider text-amber-700">
                  Mandatory Human Gate
                </div>
                <h3 className="text-sm font-semibold text-slate-900">
                  Credit Decision — {borrower.business_name}
                </h3>
              </div>
              <button
                type="button"
                onClick={() => setDrawerOpen(false)}
                aria-label="Close decision drawer"
                className="rounded-lg p-1.5 text-slate-500 hover:bg-stone-200/70 hover:text-slate-900 cursor-pointer"
              >
                <IconX className="h-4 w-4" stroke={1.75} />
              </button>
            </div>
            <div className="flex-1 overflow-y-auto p-5">{renderDecisionControls()}</div>
          </div>
        </div>
      )}
    </div>
  );
};
