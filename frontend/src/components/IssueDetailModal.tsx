import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertCircle,
  BellPlus,
  BellRing,
  Calendar,
  Camera,
  CheckCircle2,
  Clock,
  Copy,
  Download,
  ExternalLink,
  Languages,
  Layers,
  MapPin,
  QrCode,
  RefreshCw,
  ShieldAlert,
  Sparkles,
  Star,
  Upload,
  Users,
  X,
} from 'lucide-react';
import { apiRequest, resolveMediaUrl } from '../services/api';
import { CivicIssueDetail } from '../types';
import { LanguageCode } from '../utils/i18n';
import { DeadlineBadge } from './DeadlineBadge';
import { QRCodeSVG } from './QRCodeSVG';
import {
  AIAdapterBadge,
  FreshnessBadge,
  PriorityBadge,
  SourceTierBadge,
  StatusBadge,
} from './StatusBadges';

interface IssueDetailModalProps {
  issue: CivicIssueDetail;
  role?: 'citizen' | 'admin' | 'worker' | 'public';
  language?: LanguageCode;
  onClose: () => void;
  onUpdated?: () => void;
  adminSlot?: React.ReactNode;
}

export const IssueDetailModal: React.FC<IssueDetailModalProps> = ({
  issue,
  role = 'public',
  language = 'en',
  onClose,
  onUpdated,
  adminSlot,
}) => {
  const [rating, setRating] = useState(5);
  const [confirmedResolved, setConfirmedResolved] = useState(true);
  const [comment, setComment] = useState('');
  const [submittingFeedback, setSubmittingFeedback] = useState(false);
  const [refreshFile, setRefreshFile] = useState<File | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [extraFile, setExtraFile] = useState<File | null>(null);
  const [extraPreview, setExtraPreview] = useState<string | null>(null);
  const [extraCaption, setExtraCaption] = useState('');
  const [uploadingPhoto, setUploadingPhoto] = useState(false);
  const [followBusy, setFollowBusy] = useState(false);
  const [translatedDesc, setTranslatedDesc] = useState<{ text: string; disclosure: string } | null>(null);
  const [translating, setTranslating] = useState(false);
  const [copiedQrLink, setCopiedQrLink] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const trackUrl =
    typeof window !== 'undefined'
      ? `${window.location.origin}/track/${issue.complaint_code}`
      : `/track/${issue.complaint_code}`;

  const handleToggleFollow = async () => {
    setFollowBusy(true);
    setErr(null);
    try {
      if (issue.is_following) {
        const res = await apiRequest<{ message: string }>(`/api/issues/${issue.id}/follow`, {
          method: 'DELETE',
        });
        setMsg(res.message);
      } else {
        const res = await apiRequest<{ message: string }>(`/api/issues/${issue.id}/follow`, {
          method: 'POST',
        });
        setMsg(res.message);
      }
      onUpdated?.();
    } catch (e: any) {
      setErr(e.message || 'Could not update follow status.');
    } finally {
      setFollowBusy(false);
    }
  };

  const handleTranslateDesc = async (targetLang: LanguageCode) => {
    if (targetLang === 'en') {
      setTranslatedDesc(null);
      return;
    }
    setTranslating(true);
    try {
      const res = await apiRequest<{ translated_text: string; disclosure: string }>('/api/translate', {
        method: 'POST',
        body: JSON.stringify({ text: issue.description, target_language: targetLang }),
      });
      setTranslatedDesc({ text: res.translated_text, disclosure: res.disclosure });
    } catch {
      setTranslatedDesc({
        text: issue.description,
        disclosure: 'Translation service unavailable; showing original text.',
      });
    } finally {
      setTranslating(false);
    }
  };

  const handleDownloadQr = () => {
    const svgEl = document.getElementById(`qr-svg-${issue.id}`);
    if (!svgEl) return;
    const blob = new Blob([svgEl.outerHTML], { type: 'image/svg+xml;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${issue.complaint_code}-tracking-qr.svg`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const beforeEvidence = issue.evidence_items.filter(
    (e) => e.evidence_type === 'before' || e.evidence_type === 'supporting' || e.evidence_type === 'verification'
  );
  const afterEvidence = issue.evidence_items.filter((e) => e.evidence_type === 'after');
  const latestWo = issue.work_orders[0];

  const handleFeedback = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmittingFeedback(true);
    setErr(null);
    try {
      await apiRequest(`/api/issues/${issue.id}/feedback`, {
        method: 'POST',
        body: JSON.stringify({
          confirmed_resolved: confirmedResolved,
          rating,
          comment,
        }),
      });
      setMsg(confirmedResolved ? 'Thank you! Resolution confirmed.' : 'Issue reopened for inspection.');
      onUpdated?.();
    } catch (e: any) {
      setErr(e.message || 'Could not submit feedback.');
    } finally {
      setSubmittingFeedback(false);
    }
  };

  const handleRefreshEvidence = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!refreshFile) return;
    setRefreshing(true);
    setErr(null);
    try {
      const fd = new FormData();
      fd.append('image', refreshFile);
      fd.append('latitude', String(issue.latitude));
      fd.append('longitude', String(issue.longitude));
      fd.append('caption', 'Fresh citizen verification photograph');
      await apiRequest(`/api/issues/${issue.id}/refresh-evidence`, {
        method: 'POST',
        body: fd,
      });
      setMsg('Fresh verification photo uploaded!');
      setRefreshFile(null);
      onUpdated?.();
    } catch (e: any) {
      setErr(e.message || 'Upload failed.');
    } finally {
      setRefreshing(false);
    }
  };

  const handleExtraFileSelect = (fileObj: File | null) => {
    setExtraFile(fileObj);
    if (!fileObj) {
      setExtraPreview(null);
      return;
    }
    const reader = new FileReader();
    reader.onload = () => setExtraPreview(String(reader.result));
    reader.readAsDataURL(fileObj);
  };

  const handleUploadAnalysisPhoto = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!extraFile) return;
    setUploadingPhoto(true);
    setErr(null);
    setMsg(null);
    try {
      const fd = new FormData();
      fd.append('image', extraFile);
      fd.append('latitude', String(issue.latitude));
      fd.append('longitude', String(issue.longitude));
      fd.append('caption', extraCaption.trim() || 'Additional evidence for AI analysis');
      fd.append('evidence_type', 'supporting');
      fd.append('run_ai_analysis', 'true');
      await apiRequest(`/api/issues/${issue.id}/refresh-evidence`, {
        method: 'POST',
        body: fd,
      });
      setMsg('Photo added to evidence and AI Image Analysis updated.');
      setExtraFile(null);
      setExtraPreview(null);
      setExtraCaption('');
      onUpdated?.();
    } catch (e: any) {
      setErr(e.message || 'Could not upload photo.');
    } finally {
      setUploadingPhoto(false);
    }
  };

  return (
    <div className="fixed inset-0 z-[1000] bg-teal-deep/55 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="bg-sand-ivory rounded-3xl max-w-5xl w-full max-h-[92vh] overflow-y-auto custom-scrollbar shadow-2xl border border-sand-base">
        {/* Header */}
        <div className="sticky top-0 z-10 bg-teal-deep text-sand-ivory px-6 py-4 rounded-t-3xl flex items-start justify-between gap-4">
          <div>
            <div className="flex flex-wrap items-center gap-2 text-xs text-sand-light">
              <span className="font-mono font-semibold bg-white/10 px-2 py-0.5 rounded">
                {issue.complaint_code}
              </span>
              <span>{issue.ward}, Bengaluru</span>
              <SourceTierBadge tier={issue.data_source_tier} sourceName={issue.data_source_name} />
            </div>
            <h2 className="text-xl font-bold mt-1.5">{issue.title}</h2>
          </div>
          <button
            onClick={onClose}
            className="p-2 rounded-full bg-white/10 hover:bg-white/20 transition"
            aria-label="Close modal"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="p-6 space-y-6">
          {msg && (
            <div className="p-3 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-900 text-sm">
              {msg}
            </div>
          )}
          {err && (
            <div className="p-3 rounded-xl bg-civic-terracotta/15 border border-civic-terracotta text-civic-terracottaDark text-sm">
              {err}
            </div>
          )}

          {/* Top Status Strip */}
          <div className="flex flex-wrap items-center gap-2.5">
            <StatusBadge status={issue.status} />
            <PriorityBadge
              level={issue.priority_detail?.priority_level}
              score={issue.priority_detail?.total_score}
            />
            <FreshnessBadge status={issue.evidence_freshness_status} />
            <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-medium bg-sand-light text-civic-text">
              <Users className="w-3.5 h-3.5 text-teal-primary" />
              {issue.supporting_count} Citizen Confirmation{issue.supporting_count > 1 ? 's' : ''}
            </span>
            {issue.reopened_count > 0 && (
              <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-civic-terracotta/15 text-civic-terracottaDark">
                <RefreshCw className="w-3 h-3" /> Recurring ({issue.reopened_count}x reopened)
              </span>
            )}
            {latestWo?.deadline && (
              <DeadlineBadge deadline={latestWo.deadline} workOrderStatus={latestWo.status} />
            )}
            {role === 'citizen' && issue.verification_status === 'Verified' && (
              <button
                type="button"
                disabled={followBusy}
                onClick={handleToggleFollow}
                className={`ml-auto inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-bold border transition ${
                  issue.is_following
                    ? 'bg-teal-deep text-sand-ivory border-teal-deep'
                    : 'bg-white text-teal-deep border-teal-primary/40 hover:bg-teal-mist'
                }`}
              >
                {issue.is_following ? (
                  <>
                    <BellRing className="w-3.5 h-3.5" /> Following ({issue.follower_count ?? 1})
                  </>
                ) : (
                  <>
                    <BellPlus className="w-3.5 h-3.5" /> Follow Issue ({issue.follower_count ?? 0})
                  </>
                )}
              </button>
            )}
          </div>

          {/* Abuse / Suspicious Flags */}
          {issue.is_flagged_suspicious && issue.abuse_flags.length > 0 && (
            <div className="rounded-2xl bg-civic-terracotta/10 border border-civic-terracotta/40 p-4">
              <div className="flex items-center gap-2 font-semibold text-civic-terracottaDark text-sm">
                <ShieldAlert className="w-4 h-4" /> Integrity Check Flags (Pending Human Review)
              </div>
              <ul className="mt-2 space-y-1 text-xs text-civic-text">
                {issue.abuse_flags.map((f, idx) => (
                  <li key={idx}>• <strong>{f.code}</strong>: {f.message}</li>
                ))}
              </ul>
            </div>
          )}

          {/* Main Grid: Description & Before/After Photos */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="bg-white rounded-2xl p-5 border border-sand-light shadow-card space-y-4">
              <h3 className="font-bold text-teal-deep text-sm uppercase tracking-wider">
                Issue Overview & Location
              </h3>
              <p className="text-sm text-civic-text leading-relaxed">{issue.description}</p>

              <div className="flex flex-wrap items-center gap-2">
                <span className="inline-flex items-center gap-1 text-[11px] text-civic-muted">
                  <Languages className="w-3.5 h-3.5 text-teal-primary" /> Translate:
                </span>
                {(['kn', 'hi'] as LanguageCode[]).map((lc) => (
                  <button
                    key={lc}
                    type="button"
                    disabled={translating}
                    onClick={() => handleTranslateDesc(lc)}
                    className={`px-2.5 py-0.5 rounded-lg text-[11px] font-semibold border transition ${
                      language === lc
                        ? 'bg-teal-mist border-teal-primary/40 text-teal-deep'
                        : 'bg-sand-ivory border-sand-base text-civic-text hover:bg-sand-light'
                    }`}
                  >
                    {lc === 'kn' ? 'ಕನ್ನಡ' : 'हिन्दी'}
                  </button>
                ))}
                {translatedDesc && (
                  <button
                    type="button"
                    onClick={() => setTranslatedDesc(null)}
                    className="text-[11px] text-teal-primary underline"
                  >
                    Original
                  </button>
                )}
              </div>

              {translatedDesc && (
                <div className="p-3 rounded-xl bg-teal-mist/50 border border-teal-primary/20 text-xs space-y-1">
                  <p className="text-teal-deep font-medium">{translatedDesc.text}</p>
                  <p className="text-[10px] text-civic-muted">{translatedDesc.disclosure}</p>
                </div>
              )}

              <div className="grid grid-cols-2 gap-3 text-xs bg-sand-ivory p-3.5 rounded-xl">
                <div>
                  <span className="text-civic-muted block">Category</span>
                  <span className="font-semibold">{issue.category}</span>
                </div>
                <div>
                  <span className="text-civic-muted block">Department</span>
                  <span className="font-semibold">{issue.department?.name || 'Unassigned'}</span>
                </div>
                <div>
                  <span className="text-civic-muted block">Coordinates</span>
                  <span className="font-mono">
                    {issue.latitude.toFixed(5)}, {issue.longitude.toFixed(5)}
                  </span>
                </div>
                <div>
                  <span className="text-civic-muted block">Reported On</span>
                  <span className="font-medium">{new Date(issue.created_at).toLocaleString()}</span>
                </div>
                <div className="col-span-2">
                  <span className="text-civic-muted block">Estimated Resolution Time</span>
                  {issue.estimated_resolution_at ? (
                    <span className="font-semibold text-teal-primary inline-flex items-center gap-1">
                      <Calendar className="w-3.5 h-3.5" />
                      Target: {new Date(issue.estimated_resolution_at).toLocaleString()}
                    </span>
                  ) : (
                    <span className="text-civic-muted italic">
                      Pending official work order assessment — no verified ETA available yet.
                    </span>
                  )}
                </div>
              </div>

              <a
                href={issue.navigation_url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1.5 text-xs font-semibold text-teal-primary hover:text-teal-deep"
              >
                <MapPin className="w-3.5 h-3.5" /> Open Coordinates in OpenStreetMap
                <ExternalLink className="w-3 h-3" />
              </a>

              {issue.nearby_amenities.length > 0 && (
                <div>
                  <p className="text-xs font-semibold text-civic-muted uppercase mb-2">
                    Nearby Reference Landmarks
                  </p>
                  <div className="flex flex-wrap gap-1.5">
                    {issue.nearby_amenities.slice(0, 4).map((am) => (
                      <span
                        key={am.id}
                        className="text-[11px] bg-teal-mist text-teal-deep px-2.5 py-1 rounded-lg border border-teal-primary/20"
                      >
                        {am.name} ({am.distance_meters}m · {am.amenity_type})
                      </span>
                    ))}
                  </div>
                </div>
              )}

              {issue.verification_status === 'Verified' && (
                <div className="p-3.5 rounded-2xl bg-sand-ivory border border-sand-base/80 flex flex-wrap items-center gap-4">
                  <QRCodeSVG id={`qr-svg-${issue.id}`} value={trackUrl} size={96} />
                  <div className="flex-1 min-w-[160px] space-y-1.5">
                    <div className="flex items-center gap-1.5 text-xs font-bold text-teal-deep">
                      <QrCode className="w-4 h-4 text-teal-primary" /> Public QR Issue Tracker
                    </div>
                    <p className="text-[11px] text-civic-muted">
                      Scan to view sanitized public progress for {issue.complaint_code} (no personal info or exact GPS exposed).
                    </p>
                    <div className="flex flex-wrap gap-2 pt-0.5">
                      <Link
                        to={`/track/${issue.complaint_code}`}
                        onClick={onClose}
                        className="px-2.5 py-1 rounded-lg bg-teal-deep text-sand-ivory text-[11px] font-semibold inline-flex items-center gap-1"
                      >
                        Open Tracking Page <ExternalLink className="w-3 h-3" />
                      </Link>
                      <button
                        type="button"
                        onClick={() => {
                          navigator.clipboard?.writeText(trackUrl);
                          setCopiedQrLink(true);
                          window.setTimeout(() => setCopiedQrLink(false), 2000);
                        }}
                        className="px-2.5 py-1 rounded-lg bg-white border border-sand-base text-civic-text text-[11px] font-semibold inline-flex items-center gap-1"
                      >
                        <Copy className="w-3 h-3" /> {copiedQrLink ? 'Copied!' : 'Copy Link'}
                      </button>
                      <button
                        type="button"
                        onClick={handleDownloadQr}
                        className="px-2.5 py-1 rounded-lg bg-white border border-sand-base text-civic-text text-[11px] font-semibold inline-flex items-center gap-1"
                      >
                        <Download className="w-3 h-3" /> SVG
                      </button>
                    </div>
                  </div>
                </div>
              )}
            </div>

            {/* Before & After Comparison */}
            <div className="bg-white rounded-2xl p-5 border border-sand-light shadow-card space-y-4">
              <div className="flex items-center justify-between">
                <h3 className="font-bold text-teal-deep text-sm uppercase tracking-wider">
                  Photographic Evidence ({issue.evidence_items.length})
                </h3>
                {latestWo?.authenticity_check && (
                  <span
                    className={`text-[11px] px-2 py-0.5 rounded font-medium ${
                      latestWo.authenticity_check.requires_manual_audit
                        ? 'bg-amber-100 text-amber-900'
                        : 'bg-emerald-100 text-emerald-900'
                    }`}
                  >
                    {latestWo.authenticity_check.requires_manual_audit
                      ? 'Audit Recommended'
                      : 'Repair Change Verified'}
                  </span>
                )}
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <p className="text-xs font-semibold text-civic-muted mb-1.5">Before / Reported</p>
                  {beforeEvidence[0] ? (
                    <img
                      src={resolveMediaUrl(beforeEvidence[0].image_url)}
                      alt="Reported civic issue"
                      className="w-full h-40 object-cover rounded-xl border border-sand-light"
                    />
                  ) : (
                    <div className="w-full h-40 rounded-xl bg-sand-warm flex items-center justify-center text-xs text-civic-muted">
                      No before image
                    </div>
                  )}
                </div>
                <div>
                  <p className="text-xs font-semibold text-civic-muted mb-1.5">After / Resolution</p>
                  {afterEvidence[0] ? (
                    <img
                      src={resolveMediaUrl(afterEvidence[afterEvidence.length - 1].image_url)}
                      alt="Completed repair"
                      className="w-full h-40 object-cover rounded-xl border border-emerald-300"
                    />
                  ) : (
                    <div className="w-full h-40 rounded-xl bg-sand-warm/60 border border-dashed border-sand-base flex items-center justify-center text-xs text-civic-muted text-center p-3">
                      Awaiting field completion evidence
                    </div>
                  )}
                </div>
              </div>

              {latestWo?.authenticity_check && (
                <p className="text-xs bg-sand-ivory p-3 rounded-xl text-civic-text border border-sand-light">
                  <strong>Resolution Authenticity Check:</strong> {latestWo.authenticity_check.summary}
                </p>
              )}

              {beforeEvidence.length > 1 && (
                <div>
                  <p className="text-xs font-semibold text-civic-muted mb-1.5">
                    Additional Citizen Confirmations & Verification Photos ({beforeEvidence.length - 1})
                  </p>
                  <div className="flex gap-2 overflow-x-auto pb-1">
                    {beforeEvidence.slice(1).map((ev) => (
                      <img
                        key={ev.id}
                        src={resolveMediaUrl(ev.image_url)}
                        alt={ev.caption || 'Supporting evidence'}
                        title={`${ev.evidence_type} · ${new Date(ev.uploaded_at).toLocaleDateString()}${ev.caption ? ` · ${ev.caption}` : ''}`}
                        className="w-20 h-16 object-cover rounded-lg border border-sand-base shrink-0"
                      />
                    ))}
                  </div>
                </div>
              )}

              {(role === 'citizen' || role === 'admin') && (
                <form
                  onSubmit={handleUploadAnalysisPhoto}
                  className="p-3.5 rounded-2xl bg-sand-ivory border border-dashed border-teal-primary/40 space-y-2.5"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-bold text-teal-deep inline-flex items-center gap-1.5">
                      <Camera className="w-4 h-4 text-teal-primary" /> Add Photo for Evidence &amp; AI Analysis
                    </span>
                    <span className="text-[10px] text-civic-muted">JPEG / PNG / WEBP</span>
                  </div>
                  <div className="flex flex-wrap items-center gap-2.5">
                    <label className="px-3 py-1.5 rounded-xl bg-white border border-sand-base text-xs font-semibold text-teal-deep cursor-pointer hover:bg-sand-warm inline-flex items-center gap-1.5">
                      <Upload className="w-3.5 h-3.5 text-teal-primary" />
                      {extraFile ? extraFile.name : 'Choose Photo'}
                      <input
                        type="file"
                        accept="image/jpeg,image/png,image/webp"
                        onChange={(e) => handleExtraFileSelect(e.target.files?.[0] || null)}
                        className="hidden"
                      />
                    </label>
                    <input
                      type="text"
                      value={extraCaption}
                      onChange={(e) => setExtraCaption(e.target.value)}
                      placeholder="Optional note / observation..."
                      className="flex-1 min-w-[160px] rounded-xl border border-sand-base bg-white px-3 py-1.5 text-xs"
                    />
                    <button
                      type="submit"
                      disabled={!extraFile || uploadingPhoto}
                      className="px-3.5 py-1.5 rounded-xl bg-teal-deep text-sand-ivory text-xs font-semibold hover:bg-teal-primary disabled:opacity-50 inline-flex items-center gap-1"
                    >
                      <Sparkles className="w-3.5 h-3.5" />
                      {uploadingPhoto ? 'Uploading...' : 'Add & Analyze'}
                    </button>
                  </div>
                  {extraPreview && (
                    <div className="flex items-center gap-3 pt-1">
                      <img
                        src={extraPreview}
                        alt="Selected upload preview"
                        className="w-16 h-12 object-cover rounded-lg border border-sand-base"
                      />
                      <span className="text-[11px] text-civic-muted">
                        Ready to attach and run AI Vision inspection.
                      </span>
                    </div>
                  )}
                </form>
              )}
            </div>
          </div>

          {/* AI Vision Analysis & Explainable Priority */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            {issue.ai_analysis ? (
              <div className="bg-white rounded-2xl p-5 border border-sand-light shadow-card space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="font-bold text-teal-deep text-sm uppercase tracking-wider inline-flex items-center gap-1.5">
                    <Sparkles className="w-4 h-4 text-teal-primary" /> AI Image Analysis
                  </h3>
                  <AIAdapterBadge
                    isSimulated={issue.ai_analysis.is_simulated}
                    adapterName={issue.ai_analysis.adapter_name}
                  />
                </div>
                <div className="grid grid-cols-2 gap-2 text-xs">
                  <div className="bg-sand-ivory p-2.5 rounded-xl">
                    <span className="text-civic-muted block">Detected Problem</span>
                    <span className="font-semibold">{issue.ai_analysis.detected_subcategory}</span>
                  </div>
                  <div className="bg-sand-ivory p-2.5 rounded-xl">
                    <span className="text-civic-muted block">Model Confidence</span>
                    <span className="font-semibold">
                      {(issue.ai_analysis.confidence_score * 100).toFixed(1)}%
                    </span>
                  </div>
                </div>
                <p className="text-xs text-civic-text">
                  <strong>Recommended Action:</strong> {issue.ai_analysis.recommended_action}
                </p>
                <p className="text-[11px] text-civic-muted bg-sand-warm/60 p-2.5 rounded-lg">
                  {issue.ai_analysis.model_disclosure}
                </p>
              </div>
            ) : (
              <div className="bg-white rounded-2xl p-5 border border-sand-light shadow-card flex flex-col justify-center space-y-2">
                <h3 className="font-bold text-teal-deep text-sm uppercase tracking-wider inline-flex items-center gap-1.5">
                  <Sparkles className="w-4 h-4 text-teal-primary" /> AI Image Analysis
                </h3>
                <p className="text-xs text-civic-muted">
                  No AI photo analysis has been recorded for this issue yet.{' '}
                  {role === 'citizen' || role === 'admin'
                    ? 'Use "Add Photo for Evidence & AI Analysis" above to upload a photo and generate an inspection.'
                    : 'Sign in as a Citizen or Admin to upload a photo and run AI Image Analysis.'}
                </p>
              </div>
            )}

            {issue.priority_detail && (
              <div className="bg-white rounded-2xl p-5 border border-sand-light shadow-card space-y-3">
                <div className="flex items-center justify-between">
                  <h3 className="font-bold text-teal-deep text-sm uppercase tracking-wider">
                    Explainable Priority Score ({issue.priority_detail.total_score}/100)
                  </h3>
                  {issue.priority_detail.is_override && (
                    <span className="text-[11px] font-semibold bg-amber-100 text-amber-900 px-2 py-0.5 rounded">
                      Official Override
                    </span>
                  )}
                </div>

                <div className="space-y-2 text-xs">
                  {[
                    ['Severity (30%)', issue.priority_detail.severity_score],
                    ['Sensitive Location Proximity (20%)', issue.priority_detail.sensitive_proximity_score],
                    ['Traffic & Pedestrian Exposure (15%)', issue.priority_detail.traffic_exposure_score],
                    ['Citizen Confirmations (15%)', issue.priority_detail.confirmation_count_score],
                    ['Issue Age (10%)', issue.priority_detail.issue_age_score],
                    ['Public Safety Risk (10%)', issue.priority_detail.public_safety_score],
                  ].map(([label, val]) => (
                    <div key={String(label)}>
                      <div className="flex justify-between mb-0.5">
                        <span className="text-civic-text">{label}</span>
                        <span className="font-mono font-semibold">
                          {val === null || val === undefined ? 'Unknown' : `${Number(val).toFixed(0)}/100`}
                        </span>
                      </div>
                      <div className="h-1.5 rounded-full bg-sand-light overflow-hidden">
                        <div
                          className="h-full rounded-full bg-teal-primary"
                          style={{ width: `${val === null || val === undefined ? 0 : Number(val)}%` }}
                        />
                      </div>
                    </div>
                  ))}
                </div>

                {issue.priority_detail.unknown_factors.length > 0 && (
                  <div className="p-2.5 rounded-xl bg-amber-50 border border-amber-200 text-[11px] text-amber-950">
                    {issue.priority_detail.unknown_factors.map((u, i) => (
                      <div key={i}>
                        <strong>{u.factor}:</strong> {u.reason}
                      </div>
                    ))}
                  </div>
                )}

                <ul className="text-[11px] text-civic-muted space-y-1 pt-1">
                  {issue.priority_detail.explanations.map((line, i) => (
                    <li key={i}>• {line}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>

          {/* Duplicate Cluster & Evidence Timeline */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="bg-white rounded-2xl p-5 border border-sand-light shadow-card space-y-3">
              <h3 className="font-bold text-teal-deep text-sm uppercase tracking-wider inline-flex items-center gap-1.5">
                <Layers className="w-4 h-4 text-teal-primary" /> Duplicate & Spatial Cluster Intelligence
              </h3>
              {issue.duplicate_cluster.length === 0 ? (
                <p className="text-xs text-civic-muted">
                  No overlapping or ambiguous duplicate candidates linked to this report.
                </p>
              ) : (
                <div className="space-y-2.5">
                  {issue.duplicate_cluster.map((d) => (
                    <div key={d.id} className="p-3 rounded-xl bg-sand-ivory border border-sand-light text-xs space-y-1">
                      <div className="flex items-center justify-between">
                        <span className="font-mono font-semibold text-teal-deep">
                          {d.other_complaint_code}
                        </span>
                        <span className="px-2 py-0.5 rounded bg-white border border-sand-base font-medium">
                          {d.decision_status} · {(d.duplicate_confidence * 100).toFixed(0)}% conf
                        </span>
                      </div>
                      <p className="font-medium text-civic-text">{d.other_title}</p>
                      <p className="text-civic-muted">
                        Distance: {d.distance_meters}m · Visual similarity: {(d.visual_similarity * 100).toFixed(0)}%
                      </p>
                      <p className="text-[11px] text-civic-muted">{d.rationale}</p>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="bg-white rounded-2xl p-5 border border-sand-light shadow-card space-y-3">
              <h3 className="font-bold text-teal-deep text-sm uppercase tracking-wider inline-flex items-center gap-1.5">
                <Clock className="w-4 h-4 text-teal-primary" /> Chronological Status & Evidence Timeline
              </h3>
              <ol className="space-y-2.5 border-l-2 border-sand-base pl-4 ml-1">
                {issue.status_history.map((h) => (
                  <li key={h.id} className="relative text-xs">
                    <span className="absolute -left-[21px] top-1 w-2.5 h-2.5 rounded-full bg-teal-primary border-2 border-sand-ivory" />
                    <div className="flex items-center justify-between gap-2">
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
          </div>

          {/* Citizen Fresh Verification / Feedback */}
          {role === 'citizen' &&
            (issue.evidence_freshness_status === 'Potentially Stale' ||
              issue.evidence_freshness_status === 'Re-verification Requested') && (
              <form
                onSubmit={handleRefreshEvidence}
                className="bg-amber-50 border border-amber-300 rounded-2xl p-4 space-y-3"
              >
                <div className="flex items-center gap-2 text-amber-950 font-semibold text-sm">
                  <AlertCircle className="w-4 h-4" /> Fresh Verification Evidence Needed
                </div>
                <p className="text-xs text-amber-900">
                  Existing photographs are flagged as stale. Upload a current photo to confirm this problem still requires action.
                </p>
                <div className="flex flex-wrap items-center gap-3">
                  <input
                    type="file"
                    accept="image/jpeg,image/png,image/webp"
                    onChange={(e) => setRefreshFile(e.target.files?.[0] || null)}
                    className="text-xs"
                  />
                  <button
                    type="submit"
                    disabled={!refreshFile || refreshing}
                    className="px-4 py-2 rounded-xl bg-teal-deep text-sand-ivory text-xs font-semibold disabled:opacity-50"
                  >
                    {refreshing ? 'Uploading...' : 'Submit Fresh Photo'}
                  </button>
                </div>
              </form>
            )}

          {role === 'citizen' &&
            (issue.status === 'Completion Evidence Submitted' ||
              issue.status === 'Resolved') &&
            issue.feedback.length === 0 && (
              <form
                onSubmit={handleFeedback}
                className="bg-teal-mist/60 border border-teal-primary/30 rounded-2xl p-5 space-y-3"
              >
                <h3 className="font-bold text-teal-deep text-sm flex items-center gap-2">
                  <CheckCircle2 className="w-4 h-4 text-teal-primary" /> Confirm Resolution & Rate Service
                </h3>
                <div className="flex flex-wrap gap-3 text-xs">
                  <button
                    type="button"
                    onClick={() => setConfirmedResolved(true)}
                    className={`px-3.5 py-2 rounded-xl font-semibold border ${
                      confirmedResolved
                        ? 'bg-teal-deep text-sand-ivory border-teal-deep'
                        : 'bg-white text-civic-text border-sand-base'
                    }`}
                  >
                    Yes, Issue Is Resolved
                  </button>
                  <button
                    type="button"
                    onClick={() => setConfirmedResolved(false)}
                    className={`px-3.5 py-2 rounded-xl font-semibold border ${
                      !confirmedResolved
                        ? 'bg-civic-terracotta text-white border-civic-terracotta'
                        : 'bg-white text-civic-text border-sand-base'
                    }`}
                  >
                    No, Problem Persists (Reopen)
                  </button>
                </div>
                <div className="flex items-center gap-2">
                  <span className="text-xs font-medium text-civic-text">Satisfaction Rating:</span>
                  {[1, 2, 3, 4, 5].map((s) => (
                    <button
                      type="button"
                      key={s}
                      onClick={() => setRating(s)}
                      className="p-1"
                    >
                      <Star
                        className={`w-5 h-5 ${
                          s <= rating ? 'fill-amber-400 text-amber-500' : 'text-sand-dark'
                        }`}
                      />
                    </button>
                  ))}
                </div>
                <textarea
                  value={comment}
                  onChange={(e) => setComment(e.target.value)}
                  placeholder="Share feedback on repair quality or remaining hazards..."
                  className="w-full rounded-xl border border-sand-base bg-white p-3 text-xs"
                  rows={2}
                />
                <button
                  type="submit"
                  disabled={submittingFeedback}
                  className="px-5 py-2.5 rounded-xl bg-teal-deep text-sand-ivory text-xs font-semibold hover:bg-teal-primary transition"
                >
                  {submittingFeedback ? 'Submitting...' : 'Submit Verification & Rating'}
                </button>
              </form>
            )}

          {adminSlot}
        </div>
      </div>
    </div>
  );
};
