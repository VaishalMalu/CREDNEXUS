import React from 'react';

type BadgeTone = 'slate' | 'indigo' | 'emerald' | 'amber' | 'rose' | 'blue';

const TONE_CLASSES: Record<BadgeTone, string> = {
  slate: 'bg-slate-100 text-slate-700 border-slate-200',
  indigo: 'bg-indigo-50 text-indigo-700 border-indigo-200',
  emerald: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  amber: 'bg-amber-50 text-amber-800 border-amber-200',
  rose: 'bg-rose-50 text-rose-700 border-rose-200',
  blue: 'bg-blue-50 text-blue-700 border-blue-200',
};

const DOT_CLASSES: Record<BadgeTone, string> = {
  slate: 'bg-slate-400',
  indigo: 'bg-indigo-500',
  emerald: 'bg-emerald-500',
  amber: 'bg-amber-500',
  rose: 'bg-rose-500',
  blue: 'bg-blue-500',
};

export const IconBadge: React.FC<{
  children: React.ReactNode;
  tone?: BadgeTone;
  size?: 'sm' | 'md';
}> = ({ children, tone = 'slate', size = 'md' }) => (
  <span
    className={`inline-flex items-center justify-center border shrink-0 ${
      size === 'sm' ? 'h-7 w-7 rounded-lg' : 'h-9 w-9 rounded-xl'
    } ${TONE_CLASSES[tone]}`}
  >
    {children}
  </span>
);

export const StatusPill: React.FC<{
  label: string;
  tone?: BadgeTone;
}> = ({ label, tone }) => {
  const resolved: BadgeTone =
    tone ||
    (label.includes('APPROV') || label === 'PASS' || label.includes('VERIFIED')
      ? 'emerald'
      : label.includes('REJECT') || label === 'FAIL'
      ? 'rose'
      : label.includes('EVIDENCE') || label.includes('RETURN') || label.includes('PENDING')
      ? 'amber'
      : label.includes('READY') || label.includes('SUBMIT')
      ? 'blue'
      : 'slate');

  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-medium border ${TONE_CLASSES[resolved]}`}
    >
      <span className={`h-1.5 w-1.5 rounded-full ${DOT_CLASSES[resolved]}`} />
      {label}
    </span>
  );
};

export const KpiTile: React.FC<{
  label: string;
  value: string | number;
  hint?: string;
  icon: React.ReactNode;
  tone?: BadgeTone;
}> = ({ label, value, hint, icon, tone = 'slate' }) => (
  <div className="bg-white border border-slate-200/90 rounded-xl p-4 shadow-[0_1px_2px_rgba(15,23,42,0.04)] flex items-start justify-between gap-3">
    <div className="min-w-0">
      <div className="text-xs font-medium text-slate-500 truncate">{label}</div>
      <div className="text-xl font-semibold text-slate-900 tabular-nums mt-1 tracking-tight">
        {value}
      </div>
      {hint && <div className="text-[11px] text-slate-400 mt-1 truncate">{hint}</div>}
    </div>
    <IconBadge tone={tone}>{icon}</IconBadge>
  </div>
);
