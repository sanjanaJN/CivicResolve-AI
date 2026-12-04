import React, { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import {
  ArrowLeft,
  Calendar,
  CheckCircle2,
  Clock,
  MapPin,
  QrCode,
  Shield,
  Users,
} from 'lucide-react';
import { DeadlineBadge } from '../components/DeadlineBadge';
import { QRCodeSVG } from '../components/QRCodeSVG';
import { PriorityBadge, StatusBadge } from '../components/StatusBadges';
import { apiRequest, resolveMediaUrl } from '../services/api';
import { PublicTrackIssue } from '../types';

export const PublicTrackPage: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const [issue, setIssue] = useState<PublicTrackIssue | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!id) return;
    setLoading(true);
    setError(null);
    apiRequest<PublicTrackIssue>(`/api/issues/track/${encodeURIComponent(id)}`)
      .then((res) => setIssue(res))
      .catch((err: any) => setError(err.message || 'Civic issue not found.'))
      .finally(() => setLoading(false));
  }, [id]);

  if (loading) {
    return (
      <div className="max-w-3xl mx-auto my-16 px-4 text-center text-sm text-civic-muted">
        Loading verified civic issue progress...
      </div>
    );
  }

  if (error || !issue) {
    return (
      <div className="max-w-xl mx-auto my-16 px-4">
        <div className="bg-white rounded-3xl p-8 border border-sand-base shadow-civic text-center space-y-4">
          <QrCode className="w-10 h-10 text-civic-terracotta mx-auto" />
          <h1 className="font-display text-3xl text-teal-deep">Tracking Record Unavailable</h1>
          <p className="text-sm text-civic-muted">
            {error || 'Only verified civic issues have public QR tracking pages.'}
          </p>
          <Link
            to="/transparency"
            className="inline-flex items-center gap-1.5 px-5 py-2.5 rounded-xl bg-teal-deep text-sand-ivory text-xs font-semibold"
          >
            <ArrowLeft className="w-4 h-4" /> Browse Public Transparency Portal
          </Link>
        </div>
      </div>
    );
  }

  const shareUrl =
    typeof window !== 'undefined'
      ? `${window.location.origin}/track/${issue.complaint_code}`
      : `/track/${issue.complaint_code}`;

  return (
    <div className="min-h-screen bg-sand-ivory py-8 px-4 sm:px-6">
      <div className="max-w-4xl mx-auto space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Link
            to="/transparency"
            className="inline-flex items-center gap-1.5 text-xs font-semibold text-teal-primary hover:text-teal-deep"
          >
            <ArrowLeft className="w-4 h-4" /> Back to Public Transparency Ledger
          </Link>
          <div className="inline-flex items-center gap-1.5 text-xs font-semibold text-teal-deep bg-teal-mist px-3 py-1 rounded-full">
            <Shield className="w-3.5 h-3.5 text-teal-primary" /> Privacy-Safe Public QR Tracker
          </div>
        </div>

        {/* Header Card */}
        <div className="bg-white rounded-3xl border border-sand-base/80 shadow-civic overflow-hidden">
          <div className="bg-teal-deep text-sand-ivory p-6 flex flex-wrap items-center justify-between gap-5">
            <div className="space-y-2 flex-1 min-w-[240px]">
              <div className="flex flex-wrap items-center gap-2 text-xs text-sand-light">
                <span className="font-mono font-bold bg-white/15 px-2.5 py-0.5 rounded-lg">
                  {issue.complaint_code}
                </span>
                <span>{issue.category}</span>
                {issue.subcategory && <span>· {issue.subcategory}</span>}
              </div>
              <h1 className="font-display text-2xl sm:text-3xl leading-snug">{issue.title}</h1>
              <div className="flex flex-wrap items-center gap-3 text-xs text-sand-light/90">
                <span className="inline-flex items-center gap-1">
                  <MapPin className="w-3.5 h-3.5" /> {issue.area_summary}
                </span>
                {issue.department && <span>Dept: {issue.department.name}</span>}
                <span className="inline-flex items-center gap-1">
                  <Users className="w-3.5 h-3.5" /> {issue.supporting_count} confirmations
                </span>
              </div>
            </div>
            <div className="bg-white p-2 rounded-2xl shrink-0">
              <QRCodeSVG value={shareUrl} size={92} />
            </div>
          </div>

          <div className="p-6 space-y-6">
            {/* Status & Progress Bar */}
            <div className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <StatusBadge status={issue.status} />
                  <PriorityBadge
                    level={issue.priority?.priority_level}
                    score={issue.priority?.total_score}
                  />
                  {issue.work_order?.deadline && (
                    <DeadlineBadge
                      deadline={issue.work_order.deadline}
                      workOrderStatus={issue.work_order.status}
                    />
                  )}
                </div>
                <span className="font-mono text-xs font-bold text-teal-deep">
                  {issue.progress_percent}% Complete
                </span>
              </div>

              <div className="h-2.5 rounded-full bg-sand-light overflow-hidden">
                <div
                  className="h-full rounded-full bg-teal-primary transition-all duration-500"
                  style={{ width: `${issue.progress_percent}%` }}
                />
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-6 gap-2 pt-1">
                {issue.lifecycle_steps.map((step) => (
                  <div
                    key={step.label}
                    className={`p-2 rounded-xl border text-[11px] flex items-center gap-1.5 ${
                      step.completed
                        ? 'bg-teal-mist/70 border-teal-primary/30 text-teal-deep font-semibold'
                        : 'bg-sand-ivory border-sand-light text-civic-muted'
                    }`}
                  >
                    <CheckCircle2
                      className={`w-3.5 h-3.5 shrink-0 ${
                        step.completed ? 'text-teal-primary' : 'text-sand-dark'
                      }`}
                    />
                    <span className="leading-tight">{step.label}</span>
                  </div>
                ))}
              </div>
            </div>

            {/* Description & Meta */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
              <div className="bg-sand-ivory rounded-2xl p-4 border border-sand-light space-y-3">
                <h2 className="text-xs font-bold uppercase tracking-wider text-teal-deep">
                  Issue Summary &amp; Schedule
                </h2>
                <p className="text-sm text-civic-text leading-relaxed">{issue.description}</p>
                <div className="grid grid-cols-2 gap-2 text-xs pt-1">
                  <div>
                    <span className="text-civic-muted block">Reported On</span>
                    <span className="font-medium">
                      {new Date(issue.created_at).toLocaleDateString()}
                    </span>
                  </div>
                  <div>
                    <span className="text-civic-muted block">Target ETA</span>
                    {issue.estimated_resolution_at ? (
                      <span className="font-semibold text-teal-deep inline-flex items-center gap-1">
                        <Calendar className="w-3 h-3" />
                        {new Date(issue.estimated_resolution_at).toLocaleDateString()}
                      </span>
                    ) : (
                      <span className="text-civic-muted italic">Pending assignment</span>
                    )}
                  </div>
                </div>
              </div>

              <div className="bg-sand-ivory rounded-2xl p-4 border border-sand-light space-y-3">
                <h2 className="text-xs font-bold uppercase tracking-wider text-teal-deep">
                  Visual Verification
                </h2>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <span className="text-[11px] text-civic-muted block mb-1">Reported Photo</span>
                    {issue.before_thumbnail_url ? (
                      <img
                        src={resolveMediaUrl(issue.before_thumbnail_url)}
                        alt="Reported issue"
                        className="w-full h-32 object-cover rounded-xl border border-sand-base"
                      />
                    ) : (
                      <div className="h-32 rounded-xl bg-white border border-sand-light flex items-center justify-center text-xs text-civic-muted">
                        No photo
                      </div>
                    )}
                  </div>
                  <div>
                    <span className="text-[11px] text-civic-muted block mb-1">After Repair</span>
                    {issue.after_thumbnail_url ? (
                      <img
                        src={resolveMediaUrl(issue.after_thumbnail_url)}
                        alt="Completed repair"
                        className="w-full h-32 object-cover rounded-xl border-2 border-emerald-400"
                      />
                    ) : (
                      <div className="h-32 rounded-xl bg-white border border-dashed border-sand-base flex items-center justify-center text-[11px] text-civic-muted text-center p-2">
                        Awaiting repair photo
                      </div>
                    )}
                  </div>
                </div>
              </div>
            </div>

            {/* Sanitized Timeline */}
            <div className="bg-white rounded-2xl p-4 border border-sand-light space-y-3">
              <h2 className="text-xs font-bold uppercase tracking-wider text-teal-deep inline-flex items-center gap-1.5">
                <Clock className="w-4 h-4 text-teal-primary" /> Public Resolution Timeline
              </h2>
              <ol className="space-y-2.5 border-l-2 border-sand-base pl-4 ml-1">
                {issue.status_history.map((h) => (
                  <li key={h.id} className="relative text-xs">
                    <span className="absolute -left-[21px] top-1 w-2.5 h-2.5 rounded-full bg-teal-primary border-2 border-sand-ivory" />
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold text-teal-deep">{h.to_status}</span>
                      <span className="text-[11px] text-civic-muted">
                        {new Date(h.changed_at).toLocaleString()}
                      </span>
                    </div>
                    {h.note && <p className="text-civic-muted mt-0.5">{h.note}</p>}
                  </li>
                ))}
              </ol>
            </div>

            <p className="text-[11px] text-civic-muted bg-sand-warm/70 px-3.5 py-2 rounded-xl">
              {issue.privacy_notice}
            </p>
          </div>
        </div>
      </div>
    </div>
  );
};
