import React from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Cpu,
  Database,
  ShieldAlert,
  Sparkles,
} from 'lucide-react';

export const PriorityBadge: React.FC<{ level?: string | null; score?: number | null }> = ({
  level,
  score,
}) => {
  const styles: Record<string, string> = {
    Critical: 'bg-civic-terracotta/15 text-civic-terracottaDark border-civic-terracotta/40',
    High: 'bg-amber-100 text-amber-900 border-amber-300',
    Medium: 'bg-sand-light text-teal-deep border-sand-dark/40',
    Low: 'bg-teal-mist text-teal-primary border-teal-primary/30',
  };
  const cls = styles[level || 'Medium'] || styles.Medium;
  return (
    <span className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-semibold border ${cls}`}>
      <span
        className={`w-1.5 h-1.5 rounded-full ${
          level === 'Critical'
            ? 'bg-civic-terracottaDark'
            : level === 'High'
            ? 'bg-amber-600'
            : level === 'Medium'
            ? 'bg-sand-dark'
            : 'bg-teal-primary'
        }`}
      />
      {level || 'Medium'}
      {typeof score === 'number' ? ` · ${score.toFixed(0)}` : ''}
    </span>
  );
};

export const StatusBadge: React.FC<{ status: string }> = ({ status }) => {
  const styles: Record<string, string> = {
    Resolved: 'bg-emerald-100 text-emerald-900 border-emerald-300',
    'Completion Evidence Submitted': 'bg-teal-mist text-teal-deep border-teal-primary/40',
    'In Progress': 'bg-amber-100 text-amber-900 border-amber-300',
    'Worker Assigned': 'bg-sand-light text-civic-text border-sand-dark/50',
    'Government Verified': 'bg-teal-primary/10 text-teal-deep border-teal-primary/30',
    Reopened: 'bg-civic-terracotta/20 text-civic-terracottaDark border-civic-terracotta/50',
    Rejected: 'bg-stone-200 text-stone-700 border-stone-300',
  };
  const cls = styles[status] || 'bg-sand-warm text-civic-text border-sand-base';
  return (
    <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium border ${cls}`}>
      {status}
    </span>
  );
};

export const SourceTierBadge: React.FC<{ tier: string; sourceName?: string }> = ({
  tier,
  sourceName,
}) => {
  const map: Record<string, { label: string; cls: string }> = {
    official_verified: {
      label: 'Official Verified',
      cls: 'bg-teal-deep text-sand-ivory border-teal-deep',
    },
    public_sourced: {
      label: 'Publicly Sourced',
      cls: 'bg-teal-mist text-teal-deep border-teal-primary/30',
    },
    citizen_live: {
      label: 'Live Citizen Report',
      cls: 'bg-sand-light text-civic-text border-sand-dark/40',
    },
    demonstration: {
      label: 'Demo Dataset',
      cls: 'bg-amber-50 text-amber-900 border-amber-300',
    },
  };
  const meta = map[tier] || map.demonstration;
  return (
    <span
      title={sourceName || meta.label}
      className={`inline-flex items-center gap-1 px-2 py-0.5 rounded text-[11px] font-medium border ${meta.cls}`}
    >
      <Database className="w-3 h-3" />
      {meta.label}
    </span>
  );
};

export const FreshnessBadge: React.FC<{ status: string }> = ({ status }) => {
  if (status === 'Fresh') {
    return (
      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[11px] font-medium bg-emerald-50 text-emerald-800 border border-emerald-200">
        <CheckCircle2 className="w-3 h-3" /> Fresh Evidence
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[11px] font-medium bg-amber-50 text-amber-900 border border-amber-300">
      <Clock className="w-3 h-3" /> {status}
    </span>
  );
};

export const AIAdapterBadge: React.FC<{ isSimulated: boolean; adapterName: string }> = ({
  isSimulated,
  adapterName,
}) => {
  if (isSimulated) {
    return (
      <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-sand-light text-civic-text border border-sand-dark/40">
        <Cpu className="w-3 h-3 text-teal-primary" />
        Simulated / CV Heuristic ({adapterName})
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-teal-mist text-teal-deep border border-teal-primary/30">
      <Sparkles className="w-3 h-3 text-teal-primary" />
      Live Vision Model ({adapterName})
    </span>
  );
};

export const FlagAlertBadge: React.FC<{ count: number }> = ({ count }) => {
  if (count <= 0) return null;
  return (
    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[11px] font-semibold bg-civic-terracotta/15 text-civic-terracottaDark border border-civic-terracotta/40">
      <ShieldAlert className="w-3 h-3" /> {count} Review Flag{count > 1 ? 's' : ''}
    </span>
  );
};

export const MetricCard: React.FC<{
  label: string;
  value: string | number;
  sublabel?: string;
  icon?: React.ReactNode;
  accent?: 'teal' | 'sand' | 'terracotta' | 'deep';
}> = ({ label, value, sublabel, icon, accent = 'teal' }) => {
  const accentMap = {
    teal: 'border-l-4 border-l-teal-primary bg-white',
    sand: 'border-l-4 border-l-sand-dark bg-white',
    terracotta: 'border-l-4 border-l-civic-terracotta bg-white',
    deep: 'bg-teal-deep text-sand-ivory border-teal-deep',
  };
  return (
    <div
      className={`rounded-2xl p-4 shadow-card border border-sand-light/80 transition-all hover:shadow-civic ${accentMap[accent]}`}
    >
      <div className="flex items-start justify-between gap-2">
        <div>
          <p
            className={`text-xs font-semibold uppercase tracking-wider ${
              accent === 'deep' ? 'text-sand-light/80' : 'text-civic-muted'
            }`}
          >
            {label}
          </p>
          <p className="text-2xl font-bold mt-1 font-sans">{value}</p>
          {sublabel && (
            <p
              className={`text-xs mt-1 ${
                accent === 'deep' ? 'text-sand-base' : 'text-civic-muted'
              }`}
            >
              {sublabel}
            </p>
          )}
        </div>
        {icon && (
          <div
            className={`p-2.5 rounded-xl ${
              accent === 'deep' ? 'bg-white/10 text-sand-base' : 'bg-sand-ivory text-teal-deep'
            }`}
          >
            {icon}
          </div>
        )}
      </div>
    </div>
  );
};

export const EmptyState: React.FC<{
  title: string;
  description: string;
  action?: React.ReactNode;
}> = ({ title, description, action }) => (
  <div className="rounded-2xl border border-dashed border-sand-base bg-sand-warm/50 p-10 text-center">
    <AlertTriangle className="w-8 h-8 text-sand-dark mx-auto mb-3" />
    <h3 className="text-base font-semibold text-teal-deep">{title}</h3>
    <p className="text-sm text-civic-muted max-w-md mx-auto mt-1">{description}</p>
    {action && <div className="mt-4">{action}</div>}
  </div>
);
