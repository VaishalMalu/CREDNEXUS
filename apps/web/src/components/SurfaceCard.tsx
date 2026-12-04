import React from 'react';

export interface SurfaceCardProps {
  title?: React.ReactNode;
  description?: React.ReactNode;
  eyebrow?: React.ReactNode;
  icon?: React.ReactNode;
  action?: React.ReactNode;
  footer?: React.ReactNode;
  children: React.ReactNode;
  flush?: boolean;
  loading?: boolean;
  className?: string;
  bodyClassName?: string;
}

export const SurfaceCard: React.FC<SurfaceCardProps> = ({
  title,
  description,
  eyebrow,
  icon,
  action,
  footer,
  children,
  flush = false,
  loading = false,
  className = '',
  bodyClassName = '',
}) => {
  const hasHeader = Boolean(title || description || eyebrow || action || icon);

  return (
    <section
      className={`flex flex-col rounded-2xl border border-stone-200/90 bg-white shadow-xs overflow-hidden transition-shadow duration-200 hover:shadow-sm ${className}`}
    >
      {hasHeader && (
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-stone-100 px-5 py-4 bg-gradient-to-b from-stone-50/60 to-white">
          <div className="flex items-start gap-3 min-w-0">
            {icon && (
              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-stone-100 border border-stone-200/80 text-slate-700 mt-0.5">
                {icon}
              </div>
            )}
            <div className="min-w-0">
              {eyebrow && (
                <div className="text-[10px] font-semibold uppercase tracking-wider text-amber-700 mb-0.5">
                  {eyebrow}
                </div>
              )}
              {title && (
                <h2 className="text-sm font-semibold text-slate-900 tracking-tight">
                  {title}
                </h2>
              )}
              {description && (
                <p className="text-xs text-slate-500 mt-0.5 leading-relaxed">
                  {description}
                </p>
              )}
            </div>
          </div>
          {action && <div className="flex shrink-0 items-center gap-2">{action}</div>}
        </div>
      )}

      <div className={`flex-1 ${flush ? '' : 'p-5'} ${bodyClassName}`}>
        {loading ? (
          <div className="space-y-3 animate-pulse py-2">
            <div className="h-4 w-1/3 rounded bg-stone-200" />
            <div className="h-24 w-full rounded-xl bg-stone-100" />
            <div className="h-3 w-1/2 rounded bg-stone-100" />
          </div>
        ) : (
          children
        )}
      </div>

      {footer && (
        <div className="border-t border-stone-100 bg-stone-50/60 px-5 py-3 text-xs text-slate-600">
          {footer}
        </div>
      )}
    </section>
  );
};
