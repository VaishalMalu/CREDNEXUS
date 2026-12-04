import React from 'react';

export interface BannerHeroProps {
  badge?: React.ReactNode;
  title: React.ReactNode;
  subtitle?: React.ReactNode;
  imageSrc: string;
  variant?: 'light' | 'dark' | 'brand';
  rightSlot?: React.ReactNode;
  topSlot?: React.ReactNode;
  className?: string;
}

export const BannerHero: React.FC<BannerHeroProps> = ({
  badge,
  title,
  subtitle,
  imageSrc,
  variant = 'light',
  rightSlot,
  topSlot,
  className = '',
}) => {
  const isDark = variant === 'dark' || variant === 'brand';
  const overlay =
    variant === 'brand'
      ? 'linear-gradient(135deg, rgba(39,26,92,0.92) 0%, rgba(59,40,120,0.84) 55%, rgba(76,29,149,0.78) 100%)'
      : variant === 'dark'
        ? 'linear-gradient(100deg, rgba(15,23,42,0.95) 45%, rgba(15,23,42,0.82) 78%, rgba(15,23,42,0.68) 100%)'
        : 'linear-gradient(100deg, rgba(255,255,255,0.97) 44%, rgba(250,250,249,0.88) 74%, rgba(245,245,244,0.58) 100%)';

  return (
    <div
      className={`relative overflow-hidden rounded-2xl border px-4 sm:px-6 py-4 sm:py-5 bg-cover bg-center shadow-xs ${
        variant === 'brand'
          ? 'border-indigo-950/20 bg-[#3b2878] text-white'
          : isDark
            ? 'border-slate-800 bg-slate-950 text-white'
            : 'border-stone-200/90 bg-white text-slate-900'
      } ${className}`}
      style={{
        backgroundImage: `${overlay}, url('${imageSrc}')`,
      }}
    >
      {topSlot && <div className="mb-2.5">{topSlot}</div>}
      <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
        <div className="min-w-0 space-y-1.5">
          {badge && (
            <div
              className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${
                isDark
                  ? 'border-white/15 bg-white/10 text-slate-200'
                  : 'border-stone-200 bg-white/90 text-slate-700'
              }`}
            >
              {badge}
            </div>
          )}
          <h1
            className={`text-fluid-title font-semibold tracking-tight ${
              isDark ? 'text-white' : 'text-slate-900'
            }`}
          >
            {title}
          </h1>
          {subtitle && (
            <p
              className={`text-xs leading-relaxed max-w-2xl ${
                isDark ? 'text-slate-300' : 'text-slate-600'
              }`}
            >
              {subtitle}
            </p>
          )}
        </div>
        {rightSlot && <div className="flex flex-wrap items-center gap-2.5 shrink-0">{rightSlot}</div>}
      </div>
    </div>
  );
};
