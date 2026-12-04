import React from 'react';

export type StatusTone = 'success' | 'warning' | 'danger' | 'info' | 'neutral' | 'indigo';

const TONE_CLASSES: Record<StatusTone, string> = {
  success: 'bg-emerald-50 text-emerald-800 border-emerald-200/80',
  warning: 'bg-amber-50 text-amber-800 border-amber-200/80',
  danger: 'bg-rose-50 text-rose-800 border-rose-200/80',
  info: 'bg-sky-50 text-sky-800 border-sky-200/80',
  indigo: 'bg-indigo-50 text-indigo-800 border-indigo-200/80',
  neutral: 'bg-stone-100 text-stone-700 border-stone-200/80',
};

const DOT_CLASSES: Record<StatusTone, string> = {
  success: 'bg-emerald-500',
  warning: 'bg-amber-500',
  danger: 'bg-rose-500',
  info: 'bg-sky-500',
  indigo: 'bg-indigo-500',
  neutral: 'bg-stone-400',
};

export function inferStatusTone(status: string | null | undefined): StatusTone {
  const s = (status || '').toUpperCase();
  if (
    s === 'APPROVED' ||
    s === 'PASS' ||
    s === 'PASSED' ||
    s === 'ACTIVE' ||
    s === 'COMPLETED' ||
    s === 'VERIFIED' ||
    s === 'ONLINE' ||
    s === 'LOW'
  ) {
    return 'success';
  }
  if (
    s === 'REJECTED' ||
    s === 'FAIL' ||
    s === 'FAILED' ||
    s === 'CRITICAL' ||
    s === 'HIGH' ||
    s === 'BLOCKED'
  ) {
    return 'danger';
  }
  if (
    s === 'EVIDENCE_REQUESTED' ||
    s === 'RETURN_FOR_REWORK' ||
    s === 'PENDING' ||
    s === 'MEDIUM' ||
    s === 'MANUAL_REVIEW' ||
    s === 'FALLBACK'
  ) {
    return 'warning';
  }
  if (s === 'READY_FOR_REVIEW' || s === 'SUBMITTED' || s === 'IN_PROGRESS') {
    return 'indigo';
  }
  if (s === 'DRAFT' || s === 'DISABLED' || s === 'SKIPPED') {
    return 'neutral';
  }
  return 'info';
}

export interface StatusPillProps {
  label: React.ReactNode;
  tone?: StatusTone;
  dot?: boolean;
  icon?: React.ReactNode;
  className?: string;
}

export const StatusPill: React.FC<StatusPillProps> = ({
  label,
  tone,
  dot = true,
  icon,
  className = '',
}) => {
  const resolvedTone = tone || inferStatusTone(typeof label === 'string' ? label : '');
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-medium tracking-tight whitespace-nowrap ${TONE_CLASSES[resolvedTone]} ${className}`}
    >
      {icon ? (
        <span className="shrink-0">{icon}</span>
      ) : (
        dot && <span className={`h-1.5 w-1.5 rounded-full shrink-0 ${DOT_CLASSES[resolvedTone]}`} aria-hidden="true" />
      )}
      <span>{label}</span>
    </span>
  );
};
