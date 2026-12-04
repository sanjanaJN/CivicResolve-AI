import React, { useEffect, useState } from 'react';
import { AlertTriangle, CheckCircle2, Clock } from 'lucide-react';

interface DeadlineBadgeProps {
  deadline?: string | null;
  workOrderStatus?: string | null;
  compact?: boolean;
}

function formatRemaining(seconds: number): string {
  const abs = Math.abs(seconds);
  const days = Math.floor(abs / 86400);
  const hours = Math.floor((abs % 86400) / 3600);
  const mins = Math.floor((abs % 3600) / 60);
  if (days > 0) return `${days}d ${hours}h`;
  if (hours > 0) return `${hours}h ${mins}m`;
  return `${Math.max(1, mins)}m`;
}

export const DeadlineBadge: React.FC<DeadlineBadgeProps> = ({
  deadline,
  workOrderStatus,
  compact = false,
}) => {
  const [nowMs, setNowMs] = useState(() => Date.now());

  useEffect(() => {
    const id = window.setInterval(() => setNowMs(Date.now()), 30000);
    return () => window.clearInterval(id);
  }, []);

  if (!deadline) {
    return null;
  }

  if (workOrderStatus === 'Completed' || workOrderStatus === 'Verified') {
    return (
      <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-emerald-50 text-emerald-800 border border-emerald-200">
        <CheckCircle2 className="w-3 h-3" /> Completed within SLA
      </span>
    );
  }

  const targetMs = new Date(deadline).getTime();
  if (Number.isNaN(targetMs)) return null;
  const remainingSeconds = Math.floor((targetMs - nowMs) / 1000);

  if (remainingSeconds < 0) {
    return (
      <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-civic-terracotta/15 text-civic-terracottaDark border border-civic-terracotta/50">
        <AlertTriangle className="w-3 h-3 animate-pulse" />
        Overdue by {formatRemaining(remainingSeconds)}
      </span>
    );
  }

  const isApproaching = remainingSeconds <= 12 * 3600;
  if (isApproaching) {
    return (
      <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-amber-100 text-amber-950 border border-amber-300">
        <Clock className="w-3 h-3" />
        {compact ? `Due ${formatRemaining(remainingSeconds)}` : `Approaching: ${formatRemaining(remainingSeconds)} left`}
      </span>
    );
  }

  return (
    <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-teal-mist text-teal-deep border border-teal-primary/25">
      <Clock className="w-3 h-3 text-teal-primary" />
      {compact ? `${formatRemaining(remainingSeconds)} left` : `${formatRemaining(remainingSeconds)} remaining`}
    </span>
  );
};
