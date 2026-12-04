import React from 'react';
import { IconAlertCircle, IconCircleCheck, IconInfoCircle, IconX } from '@tabler/icons-react';

export interface AlertBannerProps {
  variant: 'error' | 'success' | 'info';
  message: React.ReactNode;
  onDismiss?: () => void;
}

export const AlertBanner: React.FC<AlertBannerProps> = ({ variant, message, onDismiss }) => {
  const styles = {
    error: 'bg-rose-50/90 border-rose-200 text-rose-900',
    success: 'bg-emerald-50/90 border-emerald-200 text-emerald-900',
    info: 'bg-sky-50/90 border-sky-200 text-sky-900',
  }[variant];

  const Icon =
    variant === 'error' ? IconAlertCircle : variant === 'success' ? IconCircleCheck : IconInfoCircle;

  return (
    <div
      role={variant === 'error' ? 'alert' : 'status'}
      className={`flex items-start justify-between gap-3 rounded-xl border px-4 py-3 text-xs leading-relaxed shadow-xs ${styles}`}
    >
      <div className="flex items-start gap-2.5 min-w-0">
        <Icon className="h-4 w-4 shrink-0 mt-0.5" stroke={1.75} />
        <div className="min-w-0">{message}</div>
      </div>
      {onDismiss && (
        <button
          type="button"
          onClick={onDismiss}
          aria-label="Dismiss message"
          className="rounded-md p-0.5 opacity-70 hover:opacity-100 transition-opacity shrink-0"
        >
          <IconX className="h-3.5 w-3.5" stroke={1.75} />
        </button>
      )}
    </div>
  );
};
