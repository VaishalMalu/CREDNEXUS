import React from 'react';
import {
  IconArrowRight,
  IconCircleCheck,
  IconClockHour4,
  IconCurrencyRupee,
  IconLayoutGrid,
  IconSearch,
} from '@tabler/icons-react';
import { formatINR, Language, TRANSLATIONS } from '../../i18n/translations';
import { KpiTile, StatusPill } from '../../components/ui';
import type { LoanApplicationSummary } from '../../@types';

interface Props {
  language: Language;
  cases: LoanApplicationSummary[];
  totalCases: number;
  search: string;
  onSearchChange: (value: string) => void;
  statusFilter: string;
  onStatusFilterChange: (value: string) => void;
  onSelectCase: (caseId: string) => void;
}

export const UnderwritingQueueView: React.FC<Props> = ({
  language,
  cases,
  totalCases,
  search,
  onSearchChange,
  statusFilter,
  onStatusFilterChange,
  onSelectCase,
}) => {
  const t = TRANSLATIONS[language];
  const readyCount = cases.filter(
    (c) => c.status === 'READY_FOR_REVIEW' || c.status === 'SUBMITTED'
  ).length;
  const approvedCount = cases.filter((c) => c.status === 'APPROVED').length;
  const totalRequestedVolume = cases.reduce(
    (acc, c) => acc + Number(c.requested_amount_inr || 0),
    0
  );

  return (
    <div className="space-y-5">
      {/* Branded Underwriting Queue Hero with credit-officer-desk.jpg */}
      <div
        className="rounded-2xl border border-indigo-950/15 px-5 sm:px-6 py-5 text-white bg-cover bg-center shadow-sm flex flex-wrap items-center justify-between gap-4"
        style={{
          backgroundImage:
            "linear-gradient(135deg, rgba(39,26,92,0.93) 0%, rgba(59,40,120,0.86) 58%, rgba(76,29,149,0.78) 100%), url('/assets/credit-officer-desk.jpg')",
        }}
      >
        <div className="flex items-center gap-3.5 min-w-0">
          <img
            src="/assets/credit-officer-desk.jpg"
            alt="Credit Officer Underwriting Desk"
            className="h-12 w-12 rounded-full object-cover border-2 border-white/25 shrink-0"
          />
          <div className="min-w-0">
            <div className="text-[11px] font-medium text-indigo-200 uppercase tracking-wider">
              Credit Officer Underwriting Desk
            </div>
            <h1 className="text-fluid-title font-semibold text-white tracking-tight mt-0.5">
              MSME Application Queue ({totalCases.toLocaleString('en-IN')})
            </h1>
            <p className="text-xs text-indigo-100/85 mt-0.5">
              Inspect borrower cash flows, run underwriting checks, and record officer-signed decisions.
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs shrink-0">
          <span className="rounded-full bg-white/15 border border-white/20 px-3.5 py-1.5 text-white font-medium tabular-nums">
            Pending Review: <strong>{readyCount}</strong>
          </span>
          <span className="rounded-full bg-white text-[#3b2878] px-3.5 py-1.5 font-semibold tabular-nums">
            Page Vol: {formatINR(totalRequestedVolume)}
          </span>
        </div>
      </div>

      {/* Live KPI Summary Strip */}
      <div className="grid grid-cols-[repeat(auto-fit,minmax(200px,1fr))] gap-3.5">
        <KpiTile
          label="Total Applications"
          value={totalCases}
          hint="Active & historical MSME cases"
          tone="indigo"
          icon={<IconLayoutGrid className="h-4 w-4" stroke={2} />}
        />
        <KpiTile
          label="Pending Officer Review"
          value={readyCount}
          hint="Submitted or ready for decision"
          tone="amber"
          icon={<IconClockHour4 className="h-4 w-4" stroke={2} />}
        />
        <KpiTile
          label="Approved Sanctions"
          value={approvedCount}
          hint="Human-approved cases in view"
          tone="emerald"
          icon={<IconCircleCheck className="h-4 w-4" stroke={2} />}
        />
        <KpiTile
          label="Requested Volume (Page)"
          value={formatINR(totalRequestedVolume)}
          hint="Sum of visible loan requests"
          tone="blue"
          icon={<IconCurrencyRupee className="h-4 w-4" stroke={2} />}
        />
      </div>

      {/* Search & Quick Filter Pills */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="relative flex-1 min-w-[220px] max-w-sm">
          <IconSearch className="h-4 w-4 text-slate-400 absolute left-3 top-2.5" stroke={2} />
          <input
            type="text"
            placeholder="Search business name, case ID, or borrower ID..."
            value={search}
            onChange={(e) => onSearchChange(e.target.value)}
            className="w-full pl-9 pr-3 py-2 text-xs bg-white border border-slate-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-[#3b2878]/15 focus:border-[#3b2878]"
          />
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          {[
            { value: '', label: 'All' },
            { value: 'SUBMITTED', label: 'Submitted' },
            { value: 'READY_FOR_REVIEW', label: 'Ready' },
            { value: 'EVIDENCE_REQUESTED', label: 'Evidence Needed' },
            { value: 'APPROVED', label: 'Approved' },
            { value: 'REJECTED', label: 'Rejected' },
          ].map((opt) => (
            <button
              key={opt.value || 'ALL'}
              type="button"
              onClick={() => onStatusFilterChange(opt.value)}
              className={`compact-chip rounded-full px-3.5 py-1.5 text-[11px] font-medium border transition-all duration-150 cursor-pointer ${
                statusFilter === opt.value
                  ? 'bg-[#3b2878] text-white border-[#3b2878]'
                  : 'bg-white text-slate-600 border-slate-200 hover:bg-slate-50'
              }`}
            >
              {opt.label}
            </button>
          ))}
        </div>
      </div>

      {/* Queue Table */}
      <div className="bg-white border border-slate-200 rounded-xl overflow-hidden shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
        <div className="overflow-x-auto">
          <table className="min-w-full text-xs">
          <thead className="bg-slate-50/80 text-slate-500 border-b border-slate-200 uppercase tracking-wider text-[10px]">
            <tr>
              <th className="text-left py-3 px-4 font-semibold">Case ID</th>
              <th className="text-left py-3 px-4 font-semibold">MSME Business</th>
              <th className="text-left py-3 px-4 font-semibold">Sector</th>
              <th className="text-left py-3 px-4 font-semibold">Stage</th>
              <th className="text-right py-3 px-4 font-semibold">Requested</th>
              <th className="text-left py-3 px-4 font-semibold">Status</th>
              <th className="text-right py-3 px-4 font-semibold">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {cases.length === 0 ? (
              <tr>
                <td colSpan={7} className="py-10 text-center text-slate-500">
                  {t.noRecords}
                </td>
              </tr>
            ) : (
              cases.map((c) => (
                <tr
                  key={c.case_id}
                  onClick={() => onSelectCase(c.case_id)}
                  className="hover:bg-slate-50/90 transition-colors cursor-pointer"
                >
                  <td className="py-3 px-4 font-mono font-medium text-slate-700">
                    <div>{c.case_id}</div>
                    {(c.rework_loop_count ?? 0) > 0 && (
                      <span className="inline-block mt-0.5 rounded bg-amber-50 border border-amber-200 px-1.5 py-0.5 text-[10px] font-sans text-amber-800">
                        Loop #{c.rework_loop_count}
                      </span>
                    )}
                  </td>
                  <td className="py-3 px-4">
                    <div className="font-semibold text-slate-900">{c.business_name}</div>
                    <div className="text-[11px] text-slate-500">{c.state}</div>
                  </td>
                  <td className="py-3 px-4 text-slate-600">{c.sector}</td>
                  <td className="py-3 px-4 text-slate-600 font-mono text-[11px]">
                    {c.current_stage || '—'}
                  </td>
                  <td className="py-3 px-4 text-right tabular-nums font-semibold text-slate-900">
                    {formatINR(c.requested_amount_inr)}
                  </td>
                  <td className="py-3 px-4">
                    <StatusPill label={c.status} />
                  </td>
                  <td className="py-3 px-4 text-right">
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        onSelectCase(c.case_id);
                      }}
                      className="inline-flex items-center gap-1 rounded-full bg-[#3b2878] text-white px-3.5 py-1.5 text-[11px] font-semibold hover:bg-[#4c1d95] active:scale-[0.98] transition-all duration-150 cursor-pointer"
                    >
                      Open Desk
                      <IconArrowRight className="h-3 w-3" stroke={2} />
                    </button>
                  </td>
                </tr>
              ))
            )}
          </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
