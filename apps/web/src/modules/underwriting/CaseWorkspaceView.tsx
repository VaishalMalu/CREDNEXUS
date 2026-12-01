import React, { useEffect, useState } from 'react';
import {
  IconPlayerPlay,
  IconRefresh,
  IconFileDescription,
  IconAlertTriangle,
  IconCircleCheck,
  IconCircleX,
  IconCalculator,
  IconGitFork,
  IconShieldExclamation,
  IconClock,
} from '@tabler/icons-react';
import { api } from '../../services/api';
import { formatINR, Language, TRANSLATIONS } from '../../i18n/translations';
import { EvidenceGraphView } from './EvidenceGraphView';

interface Props {
  caseId: string;
  language: Language;
  onBack: () => void;
}

type TabKey = 'overview' | 'fraud' | 'policies' | 'graph' | 'simulator' | 'cam' | 'timeline';

export const CaseWorkspaceView: React.FC<Props> = ({ caseId, language, onBack }) => {
  const t = TRANSLATIONS[language];
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [tab, setTab] = useState<TabKey>('overview');

  // Delta recalculation selector
  const [deltaModule, setDeltaModule] = useState('gst_reconciliation');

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

  const loadWorkspace = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.getCaseWorkspace(caseId);
      setData(res);
      setSimAmount(Number(res.application?.requested_amount_inr || 1000000));
      setSimTenure(Number(res.application?.requested_tenure_months || 36));
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadWorkspace();
  }, [caseId]);

  const handleRunUnderwriting = async (changedModules: string[] | null = null) => {
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      const res = await api.runUnderwriting(caseId, changedModules);
      setNotice(
        changedModules
          ? `Delta recalculation completed (Loop #${res.loop_no}, Correlation ${res.correlation_id}).`
          : `Multi-agent underwriting pipeline completed (${res.executions.length} agents).`
      );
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
        approved_amount_inr: data.proposal?.recommended_amount_inr || data.application?.requested_amount_inr,
        approved_tenure_months: data.proposal?.recommended_tenure_months || data.application?.requested_tenure_months,
        approved_rate_pct: data.proposal?.illustrative_rate_pct || 10.75,
      });
      setNotice(
        res.ledger_id
          ? `Sanction APPROVED & posted to Mock Ledger (${res.ledger_id}).`
          : `Decision recorded: ${res.decision}.`
      );
      setDecisionReason('');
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

  if (loading) return <div className="p-8 text-sm text-slate-500">{t.loading}</div>;
  if (!data) return <div className="p-8 text-sm text-red-600">{error || 'Unable to load case.'}</div>;

  const { application, borrower, bureau, financial_metrics: fm, findings, policy_evaluations, proposal, cam } = data;

  return (
    <div className="space-y-5">
      {/* Header Bar */}
      <div
        className="bg-slate-900 text-white border border-slate-800 rounded-lg p-4 flex flex-wrap items-center justify-between gap-4 bg-cover bg-center"
        style={{ backgroundImage: "linear-gradient(90deg, rgba(15,23,42,0.94), rgba(15,23,42,0.82)), url('/assets/dark-dots.jpg')" }}
      >
        <div>
          <button onClick={onBack} className="text-xs text-slate-300 hover:text-white mb-1">
            ← Back to Queue
          </button>
          <div className="flex items-center gap-3">
            <h2 className="text-lg font-semibold text-white">{borrower.business_name}</h2>
            <span className="text-xs font-mono px-2 py-0.5 rounded bg-white/10 text-slate-200 border border-white/20">
              {caseId}
            </span>
            <span className="text-xs font-medium px-2 py-0.5 rounded bg-blue-500/20 text-blue-200 border border-blue-400/30">
              {application.status}
            </span>
          </div>
          <p className="text-xs text-slate-300 mt-1">
            {borrower.sector} · {borrower.state} · Vintage: {borrower.vintage_years} yrs · Requested:{' '}
            <span className="font-semibold text-white tabular-nums">
              {formatINR(application.requested_amount_inr)}
            </span>{' '}
            ({application.requested_tenure_months}m)
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            disabled={busy}
            onClick={() => handleRunUnderwriting(null)}
            className="inline-flex items-center gap-1.5 rounded bg-white text-slate-900 px-3.5 py-2 text-xs font-medium hover:bg-slate-100 disabled:opacity-50"
          >
            <IconPlayerPlay className="h-3.5 w-3.5" stroke={1.75} />
            {t.runUnderwriting}
          </button>

          <div className="flex items-center border border-slate-300 rounded overflow-hidden bg-white">
            <select
              value={deltaModule}
              onChange={(e) => setDeltaModule(e.target.value)}
              className="text-xs px-2 py-2 bg-white text-slate-700 border-r border-slate-200 focus:outline-none"
            >
              <option value="gst_reconciliation">GST Reconciliation</option>
              <option value="bank_statement_analysis">Bank Statement</option>
              <option value="financial_spreading">Financial Statements</option>
              <option value="credit_bureau_analysis">Bureau Debt</option>
              <option value="kyc_verification">KYC Verification</option>
            </select>
            <button
              disabled={busy}
              onClick={() => handleRunUnderwriting([deltaModule])}
              className="inline-flex items-center gap-1 px-3 py-2 text-xs font-medium text-slate-800 hover:bg-slate-50 disabled:opacity-50"
            >
              <IconRefresh className="h-3.5 w-3.5" stroke={1.75} />
              {t.deltaRecalc}
            </button>
          </div>
        </div>
      </div>

      {error && <div className="p-3 rounded border border-red-200 bg-red-50 text-xs text-red-700">{error}</div>}
      {notice && <div className="p-3 rounded border border-emerald-200 bg-emerald-50 text-xs text-emerald-800">{notice}</div>}

      {/* Tabs */}
      <div className="flex flex-wrap gap-1 border-b border-slate-200">
        {(
          [
            ['overview', 'Financials & Metrics', IconCalculator],
            ['fraud', `Fraud & Txns (${findings.length})`, IconShieldExclamation],
            ['policies', `Policy Rules (${policy_evaluations.length})`, IconAlertTriangle],
            ['graph', 'Evidence Graph', IconGitFork],
            ['simulator', 'EMI & Stress Simulator', IconCalculator],
            ['cam', 'CAM & Officer Decision', IconFileDescription],
            ['timeline', 'Agent Runs & Audit', IconClock],
          ] as const
        ).map(([key, label, Icon]) => (
          <button
            key={key}
            onClick={() => setTab(key)}
            className={`inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-medium border-b-2 transition-colors ${
              tab === key
                ? 'border-slate-900 text-slate-900'
                : 'border-transparent text-slate-500 hover:text-slate-800'
            }`}
          >
            <Icon className="h-3.5 w-3.5" />
            {label}
          </button>
        ))}
      </div>

      {/* Tab Content */}
      {tab === 'overview' && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          <div className="lg:col-span-2 bg-white border border-slate-200 rounded-lg p-4">
            <h3 className="text-sm font-semibold text-slate-900 mb-3">
              Deterministic Financial & Reconciliation Metrics
            </h3>
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
              {[
                ['Annualised Bank Credits', formatINR(fm.annualised_bank_credits_inr)],
                ['GST Turnover (GSTR-3B)', formatINR(fm.gst_turnover_inr)],
                ['ITR Gross Receipts', formatINR(fm.itr_gross_receipts_inr)],
                ['DSCR (Bank Verified)', fm.dscr_bank_verified !== null ? `${fm.dscr_bank_verified}x` : 'N/A'],
                ['FOIR', fm.foir !== null ? `${(fm.foir * 100).toFixed(1)}%` : 'N/A'],
                ['GST vs Bank Mismatch', fm.gst_vs_bank_mismatch_pct !== null ? `${(fm.gst_vs_bank_mismatch_pct * 100).toFixed(1)}%` : 'N/A'],
                ['Avg Monthly Balance', formatINR(fm.avg_monthly_balance_inr)],
                ['Cheque Bounces (12m)', String(fm.bounce_count_12m ?? 0)],
                ['Bureau Score', bureau?.promoter_bureau_score ?? 'Thin/Missing'],
              ].map(([k, v]) => (
                <div key={k} className="p-3 rounded border border-slate-100 bg-slate-50">
                  <div className="text-[11px] text-slate-500">{k}</div>
                  <div className="text-sm font-semibold text-slate-900 tabular-nums mt-0.5">{v}</div>
                </div>
              ))}
            </div>
          </div>

          <div className="bg-white border border-slate-200 rounded-lg p-4">
            <h3 className="text-sm font-semibold text-slate-900 mb-3">Request Additional Evidence</h3>
            <form onSubmit={handleRequestGap} className="space-y-2.5">
              <input
                type="text"
                placeholder="Gap description (e.g. GSTR-3B vs Bank mismatch >15%)"
                value={gapDesc}
                onChange={(e) => setGapDesc(e.target.value)}
                className="w-full rounded border border-slate-300 px-2.5 py-1.5 text-xs"
              />
              <input
                type="text"
                placeholder="Required document (e.g. Sales Ledger & E-Invoice CSV)"
                value={gapEvidence}
                onChange={(e) => setGapEvidence(e.target.value)}
                className="w-full rounded border border-slate-300 px-2.5 py-1.5 text-xs"
              />
              <button
                type="submit"
                disabled={busy}
                className="w-full rounded bg-slate-800 text-white py-1.5 text-xs font-medium hover:bg-slate-700"
              >
                Raise Evidence Request
              </button>
            </form>
            {data.evidence_gaps.length > 0 && (
              <div className="mt-4 space-y-2">
                <div className="text-xs font-medium text-slate-700">Open Evidence Gaps</div>
                {data.evidence_gaps.map((g: any) => (
                  <div key={g.gap_id} className="p-2 rounded border border-amber-200 bg-amber-50 text-[11px]">
                    <div className="font-semibold text-amber-900">[{g.severity}] {g.gap_type}</div>
                    <div className="text-amber-800">{g.required_evidence}</div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {tab === 'fraud' && (
        <div className="space-y-4">
          <div className="bg-white border border-slate-200 rounded-lg p-4">
            <h3 className="text-sm font-semibold text-slate-900 mb-3">Evidence-Linked Fraud & Anomaly Findings</h3>
            {findings.length === 0 ? (
              <p className="text-xs text-slate-500">No fraud findings recorded yet. Run underwriting to inspect.</p>
            ) : (
              <div className="space-y-2.5">
                {findings.map((f: any) => (
                  <div key={f.finding_id} className="p-3 rounded border border-slate-200 bg-slate-50">
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-semibold text-slate-900">{f.title}</span>
                      <span className="text-[11px] font-medium px-2 py-0.5 rounded bg-amber-100 text-amber-900">
                        {f.severity} · {f.agent_name}
                      </span>
                    </div>
                    <p className="text-xs text-slate-700 mt-1">{f.explanation}</p>
                    {f.related_transaction_ids?.length > 0 && (
                      <p className="text-[11px] font-mono text-slate-500 mt-1">
                        Linked Txns: {f.related_transaction_ids.slice(0, 6).join(', ')}
                      </p>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="bg-white border border-slate-200 rounded-lg p-4 overflow-x-auto">
            <h3 className="text-sm font-semibold text-slate-900 mb-2">Sample Bank Transactions</h3>
            <table className="min-w-full text-xs">
              <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
                <tr>
                  <th className="text-left py-2 px-2">Txn ID</th>
                  <th className="text-left py-2 px-2">Date</th>
                  <th className="text-left py-2 px-2">Mode</th>
                  <th className="text-left py-2 px-2">Counterparty</th>
                  <th className="text-right py-2 px-2">Debit</th>
                  <th className="text-right py-2 px-2">Credit</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.sample_transactions.slice(0, 15).map((tx: any) => (
                  <tr key={tx.txn_id}>
                    <td className="py-1.5 px-2 font-mono">{tx.txn_id}</td>
                    <td className="py-1.5 px-2">{tx.txn_date}</td>
                    <td className="py-1.5 px-2">{tx.mode}</td>
                    <td className="py-1.5 px-2">{tx.counterparty}</td>
                    <td className="py-1.5 px-2 text-right tabular-nums">{formatINR(tx.debit)}</td>
                    <td className="py-1.5 px-2 text-right tabular-nums">{formatINR(tx.credit)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {tab === 'policies' && (
        <div className="bg-white border border-slate-200 rounded-lg p-4 overflow-x-auto">
          <h3 className="text-sm font-semibold text-slate-900 mb-3">Deterministic Policy Evaluation Results</h3>
          <table className="min-w-full text-xs">
            <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
              <tr>
                <th className="text-left py-2 px-2">Policy</th>
                <th className="text-left py-2 px-2">Parameter</th>
                <th className="text-left py-2 px-2">Observed</th>
                <th className="text-left py-2 px-2">Rule</th>
                <th className="text-left py-2 px-2">Severity</th>
                <th className="text-left py-2 px-2">Result</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {policy_evaluations.map((p: any) => (
                <tr key={p.evaluation_id}>
                  <td className="py-1.5 px-2 font-mono">{p.policy_id}</td>
                  <td className="py-1.5 px-2">{p.parameter}</td>
                  <td className="py-1.5 px-2 font-mono">{p.observed_value ?? 'MISSING'}</td>
                  <td className="py-1.5 px-2 font-mono">{p.operator} {p.threshold}</td>
                  <td className="py-1.5 px-2">{p.severity}</td>
                  <td className="py-1.5 px-2">
                    <span
                      className={`inline-flex items-center gap-1 px-2 py-0.5 rounded text-[11px] font-medium ${
                        p.result === 'PASS'
                          ? 'bg-emerald-50 text-emerald-700'
                          : p.result === 'FAIL'
                          ? 'bg-rose-50 text-rose-700'
                          : 'bg-slate-100 text-slate-600'
                      }`}
                    >
                      {p.result === 'PASS' && <IconCircleCheck className="h-3 w-3" stroke={1.75} />}
                      {p.result === 'FAIL' && <IconCircleX className="h-3 w-3" stroke={1.75} />}
                      {p.result}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === 'graph' && <EvidenceGraphView graph={data.evidence_graph} />}

      {tab === 'simulator' && (
        <div className="bg-white border border-slate-200 rounded-lg p-4 space-y-4">
          <h3 className="text-sm font-semibold text-slate-900">Financial & EMI Stress Simulator</h3>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div>
              <label className="block text-xs text-slate-600 mb-1">Loan Amount (INR)</label>
              <input type="number" value={simAmount} onChange={(e) => setSimAmount(Number(e.target.value))} className="w-full border border-slate-300 rounded px-2.5 py-1.5 text-xs" />
            </div>
            <div>
              <label className="block text-xs text-slate-600 mb-1">Tenure (Months)</label>
              <input type="number" value={simTenure} onChange={(e) => setSimTenure(Number(e.target.value))} className="w-full border border-slate-300 rounded px-2.5 py-1.5 text-xs" />
            </div>
            <div>
              <label className="block text-xs text-slate-600 mb-1">Illustrative Rate (%)</label>
              <input type="number" step="0.25" value={simRate} onChange={(e) => setSimRate(Number(e.target.value))} className="w-full border border-slate-300 rounded px-2.5 py-1.5 text-xs" />
            </div>
            <div>
              <label className="block text-xs text-slate-600 mb-1">Cash-Flow Stress (%)</label>
              <input type="number" value={simStress} onChange={(e) => setSimStress(Number(e.target.value))} className="w-full border border-slate-300 rounded px-2.5 py-1.5 text-xs" />
            </div>
          </div>
          <button onClick={handleSimulate} disabled={busy} className="rounded bg-slate-900 text-white px-4 py-2 text-xs font-medium">
            Simulate Scenario
          </button>

          {simResult && (
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-2">
              <div className="p-3 bg-slate-50 rounded border border-slate-200">
                <div className="text-[11px] text-slate-500">Proposed EMI</div>
                <div className="text-sm font-semibold tabular-nums">{formatINR(simResult.proposed_emi_inr)}</div>
              </div>
              <div className="p-3 bg-slate-50 rounded border border-slate-200">
                <div className="text-[11px] text-slate-500">Projected DSCR</div>
                <div className="text-sm font-semibold tabular-nums">{simResult.projected_dscr ?? 'N/A'}x</div>
              </div>
              <div className="p-3 bg-slate-50 rounded border border-slate-200">
                <div className="text-[11px] text-slate-500">Total Interest</div>
                <div className="text-sm font-semibold tabular-nums">{formatINR(simResult.total_interest_inr)}</div>
              </div>
              <div className="p-3 bg-slate-50 rounded border border-slate-200">
                <div className="text-[11px] text-slate-500">Total Repayment</div>
                <div className="text-sm font-semibold tabular-nums">{formatINR(simResult.total_repayment_inr)}</div>
              </div>
            </div>
          )}
        </div>
      )}

      {tab === 'cam' && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          <div className="lg:col-span-2 bg-white border border-slate-200 rounded-lg p-4 space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold text-slate-900">Credit Appraisal Memo (CAM)</h3>
              <button onClick={handleDownloadCamPdf} className="rounded border border-slate-300 px-3 py-1.5 text-xs font-medium hover:bg-slate-50">
                {t.downloadCam}
              </button>
            </div>
            {cam ? (
              <div className="space-y-3 text-xs">
                <div className="p-3 rounded bg-slate-50 border border-slate-200">
                  <div className="font-semibold text-slate-900">AI Recommendation: {cam.cam_payload?.ai_recommendation}</div>
                  <p className="text-slate-700 mt-1">{cam.executive_summary}</p>
                </div>
                {proposal && (
                  <div className="p-3 rounded bg-emerald-50 border border-emerald-200">
                    <div className="font-semibold text-emerald-950">Proposed Structure (Illustrative)</div>
                    <div className="text-emerald-900 mt-1 tabular-nums">
                      Amount: {formatINR(proposal.recommended_amount_inr)} · Tenure: {proposal.recommended_tenure_months}m · Rate: {proposal.illustrative_rate_pct}% · EMI: {formatINR(proposal.estimated_emi_inr)}
                    </div>
                  </div>
                )}
              </div>
            ) : (
              <p className="text-xs text-slate-500">CAM not generated yet. Click "{t.runUnderwriting}" above.</p>
            )}
          </div>

          <div className="bg-white border border-slate-200 rounded-lg p-4 space-y-3">
            <h3 className="text-sm font-semibold text-slate-900">Human Credit Officer Decision</h3>
            <p className="text-[11px] text-slate-500">{t.humanGateNote}</p>
            <textarea
              rows={3}
              placeholder="Mandatory decision rationale and evidence notes..."
              value={decisionReason}
              onChange={(e) => setDecisionReason(e.target.value)}
              className="w-full rounded border border-slate-300 p-2 text-xs"
            />
            <div className="space-y-2">
              <button disabled={busy} onClick={() => handleDecision('APPROVE')} className="w-full rounded bg-emerald-700 text-white py-2 text-xs font-medium hover:bg-emerald-800">
                {t.approve} & Post Mock Ledger
              </button>
              <button disabled={busy} onClick={() => handleDecision('RETURN_FOR_REWORK')} className="w-full rounded bg-amber-600 text-white py-2 text-xs font-medium hover:bg-amber-700">
                {t.returnRework}
              </button>
              <button disabled={busy} onClick={() => handleDecision('REJECT')} className="w-full rounded bg-rose-700 text-white py-2 text-xs font-medium hover:bg-rose-800">
                {t.reject}
              </button>
            </div>
            {data.ledger_entries.length > 0 && (
              <div className="pt-3 border-t border-slate-100 text-xs">
                <div className="font-semibold text-slate-800 mb-1">Mock Core-Banking Ledger</div>
                {data.ledger_entries.map((l: any) => (
                  <div key={l.ledger_id} className="p-2 bg-slate-50 rounded border border-slate-200 font-mono text-[11px]">
                    {l.ledger_id} · {l.entry_type} · {formatINR(l.amount_inr)} ({l.status})
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {tab === 'timeline' && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <div className="bg-white border border-slate-200 rounded-lg p-4">
            <h3 className="text-sm font-semibold text-slate-900 mb-2">Agent Execution History</h3>
            <div className="space-y-2 max-h-96 overflow-y-auto">
              {data.agent_runs.map((r: any) => (
                <div key={r.run_id} className="p-2 rounded border border-slate-100 bg-slate-50 text-xs flex justify-between">
                  <div>
                    <span className="font-semibold">{r.agent}</span> (Loop #{r.loop_no})
                    <div className="text-[11px] text-slate-500">{r.model} · {r.fallback_level}</div>
                  </div>
                  <div className="text-right">
                    <span className="font-mono text-[11px]">{r.status}</span>
                    <div className="text-[11px] text-slate-500">{r.duration_ms} ms</div>
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="bg-white border border-slate-200 rounded-lg p-4">
            <h3 className="text-sm font-semibold text-slate-900 mb-2">SHA-256 Hash-Chained Audit Trail</h3>
            <div className="space-y-2 max-h-96 overflow-y-auto">
              {data.audit_trail.map((a: any) => (
                <div key={a.event_id} className="p-2 rounded border border-slate-100 bg-slate-50 text-xs">
                  <div className="font-semibold text-slate-800">{a.action}</div>
                  <div className="text-[11px] text-slate-500">{a.actor_type}: {a.actor_id}</div>
                  <div className="text-[10px] font-mono text-slate-400 truncate">hash: {a.event_hash}</div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
