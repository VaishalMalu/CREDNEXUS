import React, { useMemo, useState } from 'react';
import {
  IconArrowDownRight,
  IconArrowRight,
  IconArrowUpRight,
  IconCalendarEvent,
  IconCheck,
  IconChevronDown,
  IconChevronLeft,
  IconChevronRight,
  IconDownload,
  IconEdit,
  IconEye,
  IconMenu2,
  IconRefresh,
  IconSearch,
  IconX,
} from '@tabler/icons-react';
import { formatINR, Language, TRANSLATIONS } from '../../i18n/translations';
import { StatusPill } from '../../components/ui';
import type { LoanApplicationSummary } from '../../@types';

interface Props {
  language: Language;
  userName?: string;
  cases: LoanApplicationSummary[];
  totalCases: number;
  page?: number;
  onPageChange?: (page: number) => void;
  search: string;
  onSearchChange: (value: string) => void;
  statusFilter: string;
  onStatusFilterChange: (value: string) => void;
  onSelectCase: (caseId: string) => void;
  onOpenTelemetry?: () => void;
}

const MONTH_NAMES = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

export const UnderwritingQueueView: React.FC<Props> = ({
  language,
  userName = 'Credit Officer',
  cases,
  totalCases,
  page = 1,
  onPageChange,
  search,
  onSearchChange,
  statusFilter,
  onStatusFilterChange,
  onSelectCase,
  onOpenTelemetry,
}) => {
  const t = TRANSLATIONS[language];
  const [hoveredMonthIdx, setHoveredMonthIdx] = useState<number | null>(null);
  const [quickViewCase, setQuickViewCase] = useState<LoanApplicationSummary | null>(null);
  const totalPages = Math.max(1, Math.ceil(totalCases / 20));

  const readyCount = cases.filter(
    (c) => c.status === 'READY_FOR_REVIEW' || c.status === 'SUBMITTED'
  ).length;
  const approvedCount = cases.filter((c) => c.status === 'APPROVED').length;
  const rejectedCount = cases.filter((c) => c.status === 'REJECTED').length;
  const totalRequestedVolume = cases.reduce(
    (acc, c) => acc + Number(c.requested_amount_inr || 0),
    0
  );

  // Group visible cases by application month & top sectors for real stacked bar chart
  const monthlySeries = useMemo(() => {
    const buckets = Array.from({ length: 12 }, (_, mIdx) => ({
      month: MONTH_NAMES[mIdx],
      total: 0,
      count: 0,
      bySector: {} as Record<string, number>,
    }));
    cases.forEach((c) => {
      const d = c.application_date ? new Date(c.application_date) : null;
      const mIdx = d && !Number.isNaN(d.getTime()) ? d.getMonth() : 0;
      const amt = Number(c.requested_amount_inr || 0);
      const sec = c.sector || 'Manufacturing';
      buckets[mIdx].total += amt;
      buckets[mIdx].count += 1;
      buckets[mIdx].bySector[sec] = (buckets[mIdx].bySector[sec] || 0) + amt;
    });
    const nonEmpty = buckets.filter((b) => b.total > 0);
    return nonEmpty.length > 0 ? buckets.slice(0, 9) : buckets.slice(0, 9);
  }, [cases]);

  const maxMonthTotal = Math.max(...monthlySeries.map((b) => b.total), 1);
  const defaultActiveIdx = useMemo(() => {
    let best = 0;
    monthlySeries.forEach((b, i) => {
      if (b.total > monthlySeries[best].total) best = i;
    });
    return best;
  }, [monthlySeries]);
  const activeIdx = hoveredMonthIdx ?? defaultActiveIdx;
  const activeBar = monthlySeries[activeIdx];

  const handleExportCsv = () => {
    const headers = ['case_id', 'business_name', 'sector', 'state', 'requested_amount_inr', 'status', 'application_date'];
    const rows = cases.map((c) =>
      [
        c.case_id,
        `"${(c.business_name || '').replace(/"/g, '""')}"`,
        `"${(c.sector || '').replace(/"/g, '""')}"`,
        `"${(c.state || '').replace(/"/g, '""')}"`,
        c.requested_amount_inr,
        c.status,
        c.application_date || '',
      ].join(',')
    );
    const csv = [headers.join(','), ...rows].join('\n');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'crednexus_applications.csv';
    a.click();
    URL.revokeObjectURL(url);
  };

  const featuredCases = cases.slice(0, 3);
  const activityFeed = cases.slice(0, 5);

  return (
    <div className="space-y-5">
      {/* Clean Light Overview Top Bar */}
      <div className="bg-white border border-slate-200/90 rounded-2xl px-4 sm:px-6 py-3.5 shadow-[0_1px_2px_rgba(15,23,42,0.03)] flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-3 min-w-0">
          <button
            type="button"
            onClick={() => {
              onSearchChange('');
              onStatusFilterChange('');
              onPageChange?.(1);
            }}
            title="Reset filters & refresh queue"
            className="h-8 w-8 rounded-lg bg-slate-100 border border-slate-200/80 flex items-center justify-center text-slate-600 hover:bg-slate-200/70 shrink-0 cursor-pointer"
          >
            <IconMenu2 className="h-4 w-4" stroke={2} />
          </button>
          <h1 className="text-base sm:text-lg font-semibold text-slate-900 tracking-tight">
            Overview
          </h1>
          <button
            type="button"
            onClick={() => {
              onStatusFilterChange(statusFilter === 'READY_FOR_REVIEW' ? '' : 'READY_FOR_REVIEW');
              onPageChange?.(1);
            }}
            title="Toggle Ready for Review queue"
            className="inline-flex items-center gap-1.5 rounded-xl bg-amber-50 border border-amber-200/80 px-3 py-1 text-xs font-medium text-amber-950 hover:bg-amber-100/70 truncate max-w-[220px] cursor-pointer"
          >
            <span className="truncate">{userName}</span>
            <IconChevronDown className="h-3.5 w-3.5 text-amber-700 shrink-0" stroke={2} />
          </button>
        </div>

        <button
          type="button"
          onClick={handleExportCsv}
          className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 hover:bg-emerald-700 active:scale-[0.98] text-white px-4 py-2 text-xs font-semibold transition-all duration-150 shadow-xs cursor-pointer"
        >
          <IconDownload className="h-3.5 w-3.5" stroke={2} />
          Export
        </button>
      </div>

      {/* Main Grid: Performance + In-Process Cards (Left 8 cols) & Activity Feed (Right 4 cols) */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
        <div className="xl:col-span-8 space-y-5">
          {/* Performance Card */}
          <div className="bg-white border border-slate-200/90 rounded-2xl p-4 sm:p-5 shadow-[0_1px_2px_rgba(15,23,42,0.03)] space-y-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="text-sm font-semibold text-slate-900">Performance</h2>
              <select
                aria-label="Filter dataset by status"
                value={statusFilter}
                onChange={(e) => {
                  onStatusFilterChange(e.target.value);
                  onPageChange?.(1);
                }}
                className="rounded-xl bg-emerald-50 border border-emerald-200/80 px-3 py-1 text-[11px] font-medium text-emerald-800 cursor-pointer focus:outline-none focus:ring-2 focus:ring-emerald-500/20"
              >
                <option value="">Dataset ({totalCases.toLocaleString('en-IN')})</option>
                <option value="READY_FOR_REVIEW">Ready for Review</option>
                <option value="EVIDENCE_REQUESTED">Evidence Requested</option>
                <option value="APPROVED">Approved</option>
                <option value="REJECTED">Rejected</option>
              </select>
            </div>

            {/* 4 KPI Metric Cards */}
            <div className="grid grid-cols-[repeat(auto-fit,minmax(160px,1fr))] gap-3">
              <div className="rounded-xl border border-emerald-200/90 bg-emerald-50/35 p-3.5 space-y-2">
                <div className="flex items-center justify-between text-[11px]">
                  <span className="text-slate-500 font-medium">Requested (Page)</span>
                  <span className="text-emerald-700 font-semibold">Live</span>
                </div>
                <div className="flex items-end justify-between gap-2">
                  <span className="text-lg font-bold text-slate-900 tabular-nums">
                    {formatINR(totalRequestedVolume)}
                  </span>
                  <IconArrowUpRight className="h-4 w-4 text-emerald-600 shrink-0" stroke={2} />
                </div>
              </div>

              <div className="rounded-xl border border-slate-200/90 bg-white p-3.5 space-y-2">
                <div className="flex items-center justify-between text-[11px]">
                  <span className="text-slate-500 font-medium">Applications (#)</span>
                  <span className="text-emerald-700 font-semibold">100%</span>
                </div>
                <div className="flex items-end justify-between gap-2">
                  <span className="text-lg font-bold text-slate-900 tabular-nums">
                    {totalCases.toLocaleString('en-IN')}
                  </span>
                  <IconArrowUpRight className="h-4 w-4 text-emerald-600 shrink-0" stroke={2} />
                </div>
              </div>

              <div className="rounded-xl border border-slate-200/90 bg-white p-3.5 space-y-2">
                <div className="flex items-center justify-between text-[11px]">
                  <span className="text-slate-500 font-medium">Pending Review (#)</span>
                  <span className="text-amber-700 font-semibold">Queue</span>
                </div>
                <div className="flex items-end justify-between gap-2">
                  <span className="text-lg font-bold text-slate-900 tabular-nums">{readyCount}</span>
                  <IconArrowUpRight className="h-4 w-4 text-emerald-600 shrink-0" stroke={2} />
                </div>
              </div>

              <div className="rounded-xl border border-slate-200/90 bg-white p-3.5 space-y-2">
                <div className="flex items-center justify-between text-[11px]">
                  <span className="text-slate-500 font-medium">Approved / Rejected</span>
                  <span className="text-rose-600 font-semibold tabular-nums">-{rejectedCount}</span>
                </div>
                <div className="flex items-end justify-between gap-2">
                  <span className="text-lg font-bold text-slate-900 tabular-nums">{approvedCount}</span>
                  <IconArrowDownRight className="h-4 w-4 text-rose-500 shrink-0" stroke={2} />
                </div>
              </div>
            </div>

            {/* Monthly Stacked Bar Chart */}
            <div className="relative pt-8 pb-1">
              {/* Floating Active Bar Breakdown Tooltip */}
              {activeBar && activeBar.total > 0 && (
                <div className="mb-4 rounded-xl border border-slate-200 bg-white/95 shadow-sm px-3.5 py-2.5 flex flex-wrap items-center justify-between gap-3 text-[11px]">
                  <div className="font-semibold text-slate-900">
                    {activeBar.month} Volume:{' '}
                    <span className="text-emerald-700 tabular-nums">{formatINR(activeBar.total)}</span>{' '}
                    <span className="text-slate-400 font-normal">({activeBar.count} cases)</span>
                  </div>
                  <div className="flex flex-wrap items-center gap-3">
                    {Object.entries(activeBar.bySector)
                      .sort((a, b) => b[1] - a[1])
                      .slice(0, 3)
                      .map(([sec, val], sIdx) => (
                        <span key={sec} className="inline-flex items-center gap-1.5 text-slate-600 tabular-nums">
                          <span
                            className={`h-2 w-2 rounded-full ${
                              sIdx === 0 ? 'bg-emerald-600' : sIdx === 1 ? 'bg-emerald-400' : 'bg-emerald-200'
                            }`}
                          />
                          <span className="truncate max-w-[110px]">{sec}:</span>
                          <strong className="text-slate-900">{formatINR(val)}</strong>
                        </span>
                      ))}
                  </div>
                </div>
              )}

              <div className="grid grid-cols-9 gap-2 sm:gap-3 items-end h-44 border-b border-slate-100 pb-2">
                {monthlySeries.map((b, idx) => {
                  const pct = b.total > 0 ? Math.max(14, Math.round((b.total / maxMonthTotal) * 100)) : 8;
                  const isActive = idx === activeIdx;
                  return (
                    <button
                      key={b.month}
                      type="button"
                      onMouseEnter={() => setHoveredMonthIdx(idx)}
                      onClick={() => setHoveredMonthIdx(idx)}
                      className="compact-chip flex flex-col items-center justify-end h-full group cursor-pointer focus:outline-none"
                    >
                      {isActive && b.total > 0 && (
                        <span className="text-[10px] font-semibold text-emerald-700 tabular-nums mb-1 hidden sm:inline">
                          {formatINR(b.total)}
                        </span>
                      )}
                      <div
                        style={{ height: `${pct}%` }}
                        className={`w-full max-w-[34px] rounded-t-lg overflow-hidden flex flex-col justify-end transition-all duration-200 ${
                          isActive ? 'ring-2 ring-emerald-500/30' : 'opacity-85 group-hover:opacity-100'
                        }`}
                      >
                        <div className={`h-1/4 ${isActive ? 'bg-emerald-600' : 'bg-slate-400/70'}`} />
                        <div className={`h-1/4 ${isActive ? 'bg-emerald-500' : 'bg-slate-300'}`} />
                        <div className={`h-1/4 ${isActive ? 'bg-emerald-400' : 'bg-slate-200'}`} />
                        <div className={`h-1/4 ${isActive ? 'bg-emerald-200' : 'bg-slate-100'}`} />
                      </div>
                    </button>
                  );
                })}
              </div>
              <div className="grid grid-cols-9 gap-2 sm:gap-3 pt-2 text-center text-[11px] text-slate-400 font-medium">
                {monthlySeries.map((b, idx) => (
                  <span key={b.month} className={idx === activeIdx ? 'text-emerald-700 font-semibold' : ''}>
                    {b.month}
                  </span>
                ))}
              </div>
            </div>
          </div>

          {/* In-Process Applications Row */}
          <div className="space-y-3">
            <div className="flex items-center gap-2.5">
              <h2 className="text-sm font-semibold text-slate-900">In-Process Applications</h2>
              <span className="rounded-full bg-slate-100 border border-slate-200 px-2.5 py-0.5 text-[11px] font-semibold text-slate-700 tabular-nums">
                {readyCount} Active
              </span>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3.5">
              {featuredCases.map((c) => {
                const isApproved = c.status === 'APPROVED';
                const isRejected = c.status === 'REJECTED';
                return (
                  <button
                    key={c.case_id}
                    type="button"
                    onClick={() => onSelectCase(c.case_id)}
                    className={`text-left rounded-2xl border bg-white p-4 space-y-3 transition-all duration-150 hover:shadow-sm active:scale-[0.99] cursor-pointer ${
                      isApproved || c.status === 'READY_FOR_REVIEW'
                        ? 'border-emerald-200/90 hover:border-emerald-400'
                        : isRejected
                          ? 'border-rose-200/90 hover:border-rose-300'
                          : 'border-slate-200 hover:border-slate-300'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      {/* 3-segment mini progress bars */}
                      <div className="flex items-center gap-1">
                        <span className={`h-1 w-4 rounded-full ${isRejected ? 'bg-rose-500' : 'bg-emerald-500'}`} />
                        <span className={`h-1 w-4 rounded-full ${isRejected ? 'bg-slate-200' : 'bg-amber-400'}`} />
                        <span className={`h-1 w-4 rounded-full ${isApproved ? 'bg-emerald-500' : 'bg-sky-400'}`} />
                      </div>
                      <StatusPill label={c.status} />
                    </div>

                    <div>
                      <div className="text-sm font-semibold text-slate-900 truncate">{c.business_name}</div>
                      <div className="text-[11px] text-slate-400 mt-0.5 truncate">
                        #{c.case_id} · {c.application_date || c.sector}
                      </div>
                    </div>

                    <div className="text-base font-bold text-slate-900 tabular-nums">
                      {formatINR(c.requested_amount_inr)}
                    </div>
                  </button>
                );
              })}
            </div>
          </div>
        </div>

        {/* Right Activity / Notes Panel */}
        <div className="xl:col-span-4 bg-white border border-slate-200/90 rounded-2xl p-4 sm:p-5 shadow-[0_1px_2px_rgba(15,23,42,0.03)] space-y-4">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <span className="text-sm font-semibold text-slate-900">Recent Cases</span>
              <span className="rounded-lg bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-600 tabular-nums">
                {cases.length} Shown
              </span>
            </div>
            {onOpenTelemetry && (
              <button
                type="button"
                onClick={onOpenTelemetry}
                className="compact-chip inline-flex items-center gap-1 rounded-lg bg-emerald-50 border border-emerald-200/70 px-2.5 py-1 text-[11px] font-semibold text-emerald-700 hover:bg-emerald-100 transition-colors cursor-pointer"
              >
                <span>All</span>
                <IconArrowUpRight className="h-3 w-3" stroke={2} />
              </button>
            )}
          </div>

          <div className="divide-y divide-slate-100">
            {activityFeed.length === 0 ? (
              <p className="py-6 text-center text-xs text-slate-400">{t.noRecords}</p>
            ) : (
              activityFeed.map((c, idx) => {
                const iconConfig =
                  c.status === 'APPROVED'
                    ? { Icon: IconCheck, cls: 'bg-emerald-100 text-emerald-700' }
                    : c.status === 'REJECTED'
                      ? { Icon: IconX, cls: 'bg-rose-100 text-rose-600' }
                      : idx % 3 === 0
                        ? { Icon: IconCalendarEvent, cls: 'bg-sky-100 text-sky-700' }
                        : idx % 3 === 1
                          ? { Icon: IconRefresh, cls: 'bg-amber-100 text-amber-700' }
                          : { Icon: IconEdit, cls: 'bg-yellow-100 text-yellow-700' };
                const RowIcon = iconConfig.Icon;
                return (
                  <button
                    key={c.case_id}
                    type="button"
                    onClick={() => onSelectCase(c.case_id)}
                    className="w-full py-3 flex items-start gap-3 text-left hover:bg-slate-50/80 rounded-xl px-1.5 transition-colors cursor-pointer"
                  >
                    <span
                      className={`h-8 w-8 rounded-full flex items-center justify-center shrink-0 mt-0.5 ${iconConfig.cls}`}
                    >
                      <RowIcon className="h-4 w-4" stroke={2} />
                    </span>
                    <div className="min-w-0 text-xs leading-relaxed">
                      <div className="text-[11px] text-slate-400 tabular-nums">
                        {c.application_date || 'Active'} · {c.case_id}
                      </div>
                      <div className="text-slate-700">
                        <strong className="text-slate-900">{c.business_name}</strong> ({formatINR(c.requested_amount_inr)}) is{' '}
                        <span className="lowercase">{c.status.replace(/_/g, ' ')}</span>.
                      </div>
                    </div>
                  </button>
                );
              })
            )}
          </div>
        </div>
      </div>

      {/* Search & Quick Filter Pills + Full Queue Table */}
      <div className="space-y-3 pt-1">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="relative flex-1 min-w-[220px] max-w-sm">
            <IconSearch className="h-4 w-4 text-slate-400 absolute left-3 top-2.5" stroke={2} />
            <input
              type="text"
              placeholder="Search business name, case ID, or borrower ID..."
              value={search}
              onChange={(e) => onSearchChange(e.target.value)}
              className="w-full pl-9 pr-3 py-2 text-xs bg-white border border-slate-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-emerald-600/20 focus:border-emerald-600"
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
                    ? 'bg-emerald-600 text-white border-emerald-600'
                    : 'bg-white text-slate-600 border-slate-200 hover:bg-slate-50'
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </div>

        <div className="bg-white border border-slate-200/90 rounded-2xl overflow-hidden shadow-[0_1px_2px_rgba(15,23,42,0.03)]">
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
                      className="hover:bg-emerald-50/30 transition-colors cursor-pointer"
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
                        <div className="inline-flex items-center justify-end gap-1.5">
                          <button
                            type="button"
                            onClick={(e) => {
                              e.stopPropagation();
                              setQuickViewCase(c);
                            }}
                            className="compact-chip inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white text-slate-700 px-2.5 py-1.5 text-[11px] font-medium hover:bg-slate-50 transition-colors cursor-pointer"
                          >
                            <IconEye className="h-3.5 w-3.5" stroke={1.75} />
                            Quick View
                          </button>
                          <button
                            type="button"
                            onClick={(e) => {
                              e.stopPropagation();
                              onSelectCase(c.case_id);
                            }}
                            className="compact-chip inline-flex items-center gap-1 rounded-full bg-emerald-600 text-white px-3.5 py-1.5 text-[11px] font-semibold hover:bg-emerald-700 active:scale-[0.98] transition-all duration-150 cursor-pointer"
                          >
                            Open Desk
                            <IconArrowRight className="h-3 w-3" stroke={2} />
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>

          {/* Clean Pagination Bar (Reference-inspired) */}
          {totalPages > 1 && onPageChange && (
            <div className="border-t border-slate-100 px-4 py-3 flex flex-wrap items-center justify-between gap-3 text-xs bg-slate-50/40">
              <span className="text-[11px] text-slate-500 tabular-nums">
                Page <strong className="text-slate-800">{page}</strong> of{' '}
                <strong className="text-slate-800">{totalPages}</strong> ({totalCases.toLocaleString('en-IN')} cases)
              </span>
              <div className="flex items-center gap-1">
                <button
                  type="button"
                  disabled={page <= 1}
                  onClick={() => onPageChange(Math.max(1, page - 1))}
                  aria-label="Previous page"
                  className="compact-chip h-8 w-8 rounded-lg border border-slate-200 bg-white flex items-center justify-center text-slate-600 hover:bg-slate-50 disabled:opacity-40 cursor-pointer"
                >
                  <IconChevronLeft className="h-4 w-4" stroke={2} />
                </button>
                {[1, page > 2 ? page - 1 : null, page !== 1 && page !== totalPages ? page : null, page < totalPages - 1 ? page + 1 : null, totalPages]
                  .filter((p, i, arr): p is number => p !== null && p >= 1 && p <= totalPages && arr.indexOf(p) === i)
                  .map((p) => (
                    <button
                      key={p}
                      type="button"
                      onClick={() => onPageChange(p)}
                      className={`compact-chip h-8 min-w-[32px] px-2 rounded-lg text-xs font-semibold tabular-nums transition-colors cursor-pointer ${
                        p === page
                          ? 'bg-emerald-600 text-white'
                          : 'border border-slate-200 bg-white text-slate-600 hover:bg-slate-50'
                      }`}
                    >
                      {p}
                    </button>
                  ))}
                <button
                  type="button"
                  disabled={page >= totalPages}
                  onClick={() => onPageChange(Math.min(totalPages, page + 1))}
                  aria-label="Next page"
                  className="compact-chip h-8 w-8 rounded-lg border border-slate-200 bg-white flex items-center justify-center text-slate-600 hover:bg-slate-50 disabled:opacity-40 cursor-pointer"
                >
                  <IconChevronRight className="h-4 w-4" stroke={2} />
                </button>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Quick View Modal (Reference Image 2 pattern) */}
      {quickViewCase && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/45 backdrop-blur-[1px] p-4"
          onClick={() => setQuickViewCase(null)}
        >
          <div
            onClick={(e) => e.stopPropagation()}
            className="w-full max-w-md rounded-2xl bg-white border border-slate-200 shadow-2xl p-5 space-y-4 animate-cn-scale-in"
          >
            <div className="flex items-center justify-between gap-3">
              <h3 className="text-sm font-semibold text-slate-900">Quick Case Overview</h3>
              <button
                type="button"
                onClick={() => setQuickViewCase(null)}
                aria-label="Close quick view"
                className="compact-chip rounded-lg p-1 text-slate-400 hover:text-slate-800 hover:bg-slate-100 cursor-pointer"
              >
                <IconX className="h-4 w-4" stroke={2} />
              </button>
            </div>

            <div className="flex items-start justify-between gap-3 rounded-xl bg-slate-50 border border-slate-200/80 p-3.5">
              <div className="flex items-center gap-3 min-w-0">
                <div className="h-10 w-10 rounded-full bg-emerald-100 text-emerald-800 font-bold text-xs flex items-center justify-center shrink-0">
                  {quickViewCase.business_name.slice(0, 2).toUpperCase()}
                </div>
                <div className="min-w-0">
                  <div className="text-sm font-semibold text-slate-900 truncate">{quickViewCase.business_name}</div>
                  <div className="text-[11px] text-slate-500">
                    #{quickViewCase.case_id} · {quickViewCase.state} · {quickViewCase.application_date || 'Active'}
                  </div>
                </div>
              </div>
              <StatusPill label={quickViewCase.status} />
            </div>

            <div className="grid grid-cols-2 gap-2.5 text-xs">
              <div className="rounded-xl border border-slate-200 p-3">
                <div className="text-[10px] text-slate-500 uppercase">Requested Loan</div>
                <div className="text-base font-bold text-slate-900 tabular-nums mt-0.5">
                  {formatINR(quickViewCase.requested_amount_inr)}
                </div>
              </div>
              <div className="rounded-xl border border-slate-200 p-3">
                <div className="text-[10px] text-slate-500 uppercase">Tenure &amp; Vintage</div>
                <div className="text-sm font-semibold text-slate-900 tabular-nums mt-0.5">
                  {quickViewCase.requested_tenure_months}m · {quickViewCase.vintage_years} yrs
                </div>
              </div>
            </div>

            <div className="flex flex-wrap gap-1.5 text-[11px]">
              <span className="rounded-lg bg-slate-100 px-2.5 py-1 text-slate-700 font-medium">
                {quickViewCase.sector}
              </span>
              <span className="rounded-lg bg-slate-100 px-2.5 py-1 text-slate-700 font-mono">
                {quickViewCase.current_stage || 'OFFICER_REVIEW'}
              </span>
            </div>

            <div className="pt-2 border-t border-slate-100 flex items-center justify-end gap-2">
              <button
                type="button"
                onClick={() => setQuickViewCase(null)}
                className="compact-chip rounded-xl px-4 py-2 text-xs font-medium text-slate-600 hover:bg-slate-100 cursor-pointer"
              >
                Close
              </button>
              <button
                type="button"
                onClick={() => {
                  const cid = quickViewCase.case_id;
                  setQuickViewCase(null);
                  onSelectCase(cid);
                }}
                className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 text-white px-4 py-2 text-xs font-semibold hover:bg-emerald-700 cursor-pointer"
              >
                Open Full Desk
                <IconArrowRight className="h-3.5 w-3.5" stroke={2} />
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
