import React from 'react';

export interface EmptyStateProps {
  icon?: React.ReactNode;
  title: string;
  description?: string;
  action?: React.ReactNode;
  compact?: boolean;
}

export const EmptyState: React.FC<EmptyStateProps> = ({
  icon,
  title,
  description,
  action,
  compact = false,
}) => {
  return (
    <div
      className={`flex flex-col items-center justify-center text-center rounded-xl border border-dashed border-stone-200 bg-stone-50/50 ${
        compact ? 'px-4 py-6' : 'px-6 py-10'
      }`}
    >
      {icon && (
        <div className="mb-3 flex h-10 w-10 items-center justify-center rounded-full bg-white border border-stone-200 text-slate-500 shadow-xs">
          {icon}
        </div>
      )}
      <p className="text-xs font-semibold text-slate-800">{title}</p>
      {description && (
        <p className="mt-1 max-w-md text-xs text-slate-500 leading-relaxed">{description}</p>
      )}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
};

export const LoadingSkeleton: React.FC<{ rows?: number; label?: string }> = ({
  rows = 3,
  label = 'Loading...',
}) => (
  <div className="rounded-2xl border border-stone-200 bg-white p-5 space-y-3 animate-pulse" aria-busy="true" aria-label={label}>
    <div className="h-4 w-44 rounded bg-stone-200" />
    {Array.from({ length: rows }).map((_, idx) => (
      <div key={idx} className="h-10 w-full rounded-xl bg-stone-100" />
    ))}
  </div>
);
