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
      <div
        className="rounded-xl border border-slate-200 bg-white px-4 sm:px-6 py-3.5 sm:py-4 bg-cover bg-right shadow-[0_1px_2px_rgba(15,23,42,0.04)] flex flex-wrap items-center justify-between gap-4"
        style={{
          backgroundImage:
            "linear-gradient(90deg, rgba(255,255,255,0.97) 55%, rgba(255,255,255,0.72) 100%), url('/assets/light-folds.jpg')",
        }}
      >
        <div className="min-w-0">
          <h1 className="text-fluid-title font-semibold text-slate-900">
            MSME Underwriting Application Queue
          </h1>
          <p className="text-xs text-slate-600 mt-0.5">
            Inspect borrower financials, run multi-agent investigations, and issue evidence-backed credit decisions.
          </p>
        </div>
        <img
          src="/assets/credit-officer-desk.jpg"
          alt="Credit Officer Underwriting Desk"
          className="hidden sm:block h-14 w-24 rounded-lg object-cover border border-slate-200 shadow-xs shrink-0"
        />
      </div>

      {/* Live KPI Summary Strip */}
      <div className="grid grid-cols-[repeat(auto-fit,minmax(200px,1fr))] gap-3.5">
        <KpiTile
          label="Total Applications"
          value={totalCases}
          hint="Active & historical MSME cases"
          tone="indigo"
          icon={<IconLayoutGrid className="h-4 w-4" stroke={1.75} />}
        />
        <KpiTile
          label="Pending Officer Review"
          value={readyCount}
          hint="Submitted or ready for decision"
          tone="amber"
          icon={<IconClockHour4 className="h-4 w-4" stroke={1.75} />}
        />
        <KpiTile
          label="Approved Sanctions"
          value={approvedCount}
          hint="Human-approved cases in view"
          tone="emerald"
          icon={<IconCircleCheck className="h-4 w-4" stroke={1.75} />}
        />
        <KpiTile
          label="Requested Volume (Page)"
          value={formatINR(totalRequestedVolume)}
          hint="Sum of visible loan requests"
          tone="blue"
          icon={<IconCurrencyRupee className="h-4 w-4" stroke={1.75} />}
        />
      </div>

      {/* Search & Quick Filter Pills */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="relative flex-1 min-w-[220px] max-w-sm">
          <IconSearch className="h-4 w-4 text-slate-400 absolute left-3 top-2.5" stroke={1.75} />
          <input
            type="text"
            placeholder="Search business name, case ID, or borrower ID..."
            value={search}
            onChange={(e) => onSearchChange(e.target.value)}
            className="w-full pl-9 pr-3 py-2 text-xs bg-white border border-slate-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-slate-900/15"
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
              className={`rounded-full px-3 py-1.5 text-[11px] font-medium border transition-colors cursor-pointer ${
                statusFilter === opt.value
                  ? 'bg-slate-900 text-white border-slate-900'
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
                      className="inline-flex items-center gap-1 rounded-lg bg-slate-900 text-white px-3 py-1.5 text-[11px] font-medium hover:bg-slate-800 transition-colors cursor-pointer"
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
