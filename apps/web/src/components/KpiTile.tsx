import React from 'react';

export type KpiAccent = 'slate' | 'emerald' | 'amber' | 'rose' | 'indigo' | 'sky';

const ACCENT_MAP: Record<
  KpiAccent,
  { stripe: string; iconBg: string; iconText: string }
> = {
  slate: {
    stripe: 'from-slate-700/60 via-slate-400/20 to-transparent',
    iconBg: 'bg-stone-100 border-stone-200/80',
    iconText: 'text-slate-700',
  },
  emerald: {
    stripe: 'from-emerald-500/70 via-emerald-300/20 to-transparent',
    iconBg: 'bg-emerald-50 border-emerald-200/80',
    iconText: 'text-emerald-700',
  },
  amber: {
    stripe: 'from-amber-500/70 via-amber-300/20 to-transparent',
    iconBg: 'bg-amber-50 border-amber-200/80',
    iconText: 'text-amber-700',
  },
  rose: {
    stripe: 'from-rose-500/70 via-rose-300/20 to-transparent',
    iconBg: 'bg-rose-50 border-rose-200/80',
    iconText: 'text-rose-700',
  },
  indigo: {
    stripe: 'from-indigo-500/70 via-indigo-300/20 to-transparent',
    iconBg: 'bg-indigo-50 border-indigo-200/80',
    iconText: 'text-indigo-700',
  },
  sky: {
    stripe: 'from-sky-500/70 via-sky-300/20 to-transparent',
    iconBg: 'bg-sky-50 border-sky-200/80',
    iconText: 'text-sky-700',
  },
};

export interface KpiTileProps {
  label: string;
  value: React.ReactNode;
  hint?: string;
  icon?: React.ReactNode;
  accent?: KpiAccent;
  loading?: boolean;
  onClick?: () => void;
  className?: string;
}

export const KpiTile: React.FC<KpiTileProps> = ({
  label,
  value,
  hint,
  icon,
  accent = 'slate',
  loading = false,
  onClick,
  className = '',
}) => {
  const styles = ACCENT_MAP[accent];

  return (
    <div
      onClick={onClick}
      role={onClick ? 'button' : undefined}
      tabIndex={onClick ? 0 : undefined}
      onKeyDown={
        onClick
          ? (e) => {
              if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault();
                onClick();
              }
            }
          : undefined
      }
      className={`group relative flex flex-col justify-between overflow-hidden rounded-2xl border border-stone-200/90 bg-white p-4 shadow-xs transition-all duration-200 ${
        onClick
          ? 'cursor-pointer hover:-translate-y-0.5 hover:shadow-md focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-900/20'
          : 'hover:border-stone-300/90'
      } ${className}`}
    >
      <span
        aria-hidden="true"
        className={`pointer-events-none absolute inset-x-0 top-0 h-[2px] bg-gradient-to-r ${styles.stripe}`}
      />
      {loading ? (
        <div className="space-y-2.5 animate-pulse">
          <div className="flex items-center justify-between">
            <div className="h-3 w-20 rounded bg-stone-200" />
            <div className="h-8 w-8 rounded-lg bg-stone-200" />
          </div>
          <div className="h-6 w-24 rounded bg-stone-200" />
          <div className="h-3 w-28 rounded bg-stone-100" />
        </div>
      ) : (
        <>
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0">
              <div className="text-[11px] font-medium uppercase tracking-wider text-slate-500">
                {label}
              </div>
              <div className="mt-1.5 text-xl font-semibold tracking-tight text-slate-900 tabular-nums">
                {value}
              </div>
            </div>
            {icon && (
              <div
                className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border ${styles.iconBg} ${styles.iconText}`}
              >
                {icon}
              </div>
            )}
          </div>
          {hint && (
            <div className="mt-2.5 text-[11px] text-slate-500 leading-snug truncate">
              {hint}
            </div>
          )}
        </>
      )}
    </div>
  );
};
