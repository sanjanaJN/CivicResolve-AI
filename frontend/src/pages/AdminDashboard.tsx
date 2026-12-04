import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Activity,
  AlertOctagon,
  AlertTriangle,
  BarChart3,
  Bot,
  CalendarDays,
  CheckCircle2,
  Clock,
  Database,
  Download,
  Flame,
  Layers,
  RefreshCw,
  Send,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Upload,
  UserCheck,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { CivicMap } from '../components/CivicMap';
import { DeadlineBadge } from '../components/DeadlineBadge';
import { IssueDetailModal } from '../components/IssueDetailModal';
import {
  EmptyState,
  FlagAlertBadge,
  FreshnessBadge,
  MetricCard,
  PriorityBadge,
  SourceTierBadge,
  StatusBadge,
} from '../components/StatusBadges';
import { useAuth } from '../context/AuthContext';
import { apiRequest } from '../services/api';
import {
  AmenityItem,
  AskCivicAIResponse,
  CivicIssueDetail,
  CivicIssueSummary,
  DailyPulseData,
  DeadlineAlertItem,
  WorkerRecommendation,
} from '../types';

export const AdminDashboard: React.FC = () => {
  const { user } = useAuth();
  const [tab, setTab] = useState<'triage' | 'pulse' | 'duplicates' | 'analytics' | 'datasets'>('triage');
  const [overview, setOverview] = useState<any>(null);
  const [issues, setIssues] = useState<CivicIssueSummary[]>([]);
  const [amenities, setAmenities] = useState<AmenityItem[]>([]);
  const [analytics, setAnalytics] = useState<any>(null);
  const [recurring, setRecurring] = useState<any[]>([]);
  const [datasets, setDatasets] = useState<any[]>([]);

  // Feature 5: Deadline Alerts
  const [deadlineAlerts, setDeadlineAlerts] = useState<{
    overdue_count: number;
    approaching_count: number;
    items: DeadlineAlertItem[];
  }>({ overdue_count: 0, approaching_count: 0, items: [] });

  // Feature 6: Ask Civic AI
  const [aiOpen, setAiOpen] = useState(false);
  const [aiQuestion, setAiQuestion] = useState('');
  const [aiLoading, setAiLoading] = useState(false);
  const [aiReply, setAiReply] = useState<AskCivicAIResponse | null>(null);
  const [aiError, setAiError] = useState<string | null>(null);

  // Feature 8: Daily Civic Pulse
  const [pulseDate, setPulseDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [pulseWard, setPulseWard] = useState('');
  const [pulseData, setPulseData] = useState<DailyPulseData | null>(null);

  // Filters
  const [catFilter, setCatFilter] = useState('');
  const [wardFilter, setWardFilter] = useState('');
  const [sevFilter, setSevFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [tierFilter, setTierFilter] = useState('');
  const [flaggedOnly, setFlaggedOnly] = useState(false);
  const [showHeatmap, setShowHeatmap] = useState(true);
  const [showAmenities, setShowAmenities] = useState(true);

  // Selected issue & action states
  const [selectedDetail, setSelectedDetail] = useState<CivicIssueDetail | null>(null);
  const [workerRecs, setWorkerRecs] = useState<WorkerRecommendation[]>([]);
  const [assignWorkerId, setAssignWorkerId] = useState('');
  const [assignUrgency, setAssignUrgency] = useState('High');
  const [assignHours, setAssignHours] = useState(24);
  const [assignAction, setAssignAction] = useState('');

  const [overrideLevel, setOverrideLevel] = useState('Critical');
  const [overrideScore, setOverrideScore] = useState(88);
  const [overrideReason, setOverrideReason] = useState('');
  const [adminNote, setAdminNote] = useState('');
  const [actionMsg, setActionMsg] = useState<string | null>(null);

  // Dataset import state
  const [dsName, setDsName] = useState('');
  const [dsTier, setDsTier] = useState<'official_verified' | 'public_sourced' | 'demonstration'>('public_sourced');
  const [dsFormat, setDsFormat] = useState<'csv' | 'geojson'>('csv');
  const [dsTarget, setDsTarget] = useState<'amenities' | 'issues'>('amenities');
  const [dsUrl, setDsUrl] = useState('');
  const [dsContent, setDsContent] = useState(
    'name,amenity_type,latitude,longitude,ward\nBBMP Primary Health Centre,hospital,12.9395,77.6212,Koramangala'
  );
  const [importing, setImporting] = useState(false);

  const loadAll = async () => {
    if (!user || user.role !== 'admin') return;
    const params = new URLSearchParams();
    if (catFilter) params.set('category', catFilter);
    if (wardFilter) params.set('ward', wardFilter);
    if (sevFilter) params.set('severity', sevFilter);
    if (statusFilter) params.set('status', statusFilter);
    if (tierFilter) params.set('data_source_tier', tierFilter);
    if (flaggedOnly) params.set('flagged_only', 'true');

    const pulseParams = new URLSearchParams();
    if (pulseDate) pulseParams.set('date', pulseDate);
    if (pulseWard) pulseParams.set('ward', pulseWard);

    const [ov, iss, am, an, rec, ds, dl, pulse] = await Promise.all([
      apiRequest('/api/admin/overview'),
      apiRequest<{ items: CivicIssueSummary[] }>(`/api/issues?${params.toString()}`),
      apiRequest<{ items: AmenityItem[] }>('/api/geo/amenities'),
      apiRequest('/api/admin/analytics'),
      apiRequest<{ items: any[] }>('/api/admin/recurring-hotspots'),
      apiRequest<{ items: any[] }>('/api/admin/datasets'),
      apiRequest<{ overdue_count: number; approaching_count: number; items: DeadlineAlertItem[] }>(
        '/api/admin/deadline-alerts'
      ),
      apiRequest<DailyPulseData>(`/api/admin/daily-pulse?${pulseParams.toString()}`),
    ]);
    setOverview(ov);
    setIssues(iss.items);
    setAmenities(am.items);
    setAnalytics(an);
    setRecurring(rec.items);
    setDatasets(ds.items);
    setDeadlineAlerts(dl);
    setPulseData(pulse);
  };

  useEffect(() => {
    loadAll();
  }, [user, catFilter, wardFilter, sevFilter, statusFilter, tierFilter, flaggedOnly, pulseDate, pulseWard]);

  const handleAskCivicAi = async (questionText?: string) => {
    const q = (questionText ?? aiQuestion).trim();
    if (!q) return;
    setAiQuestion(q);
    setAiLoading(true);
    setAiError(null);
    try {
      const res = await apiRequest<AskCivicAIResponse>('/api/admin/ask-ai', {
        method: 'POST',
        body: JSON.stringify({ question: q }),
      });
      setAiReply(res);
    } catch (err: any) {
      setAiError(err.message || 'Could not query Civic AI assistant.');
    } finally {
      setAiLoading(false);
    }
  };

  if (!user || user.role !== 'admin') {
    return (
      <div className="max-w-xl mx-auto my-16 bg-white rounded-3xl p-8 border border-sand-base text-center shadow-civic space-y-4">
        <h2 className="font-display text-3xl text-teal-deep">Government Admin Access Only</h2>
        <p className="text-sm text-civic-muted">
          Sign in with an official BBMP Administrator account to triage reports, inspect priority scores, and assign field crews.
        </p>
        <Link
          to="/auth"
          className="inline-block px-6 py-3 rounded-xl bg-teal-deep text-sand-ivory text-sm font-semibold"
        >
          Sign In as Admin
        </Link>
      </div>
    );
  }

  const openIssueDetail = async (id: string) => {
    setActionMsg(null);
    const [detail, recs] = await Promise.all([
      apiRequest<CivicIssueDetail>(`/api/issues/${id}`),
      apiRequest<{ workers: WorkerRecommendation[] }>(`/api/admin/issues/${id}/recommended-workers`),
    ]);
    setSelectedDetail(detail);
    setWorkerRecs(recs.workers);
    if (recs.workers[0]) {
      setAssignWorkerId(recs.workers[0].worker_id);
    }
    setAssignAction(
      detail.ai_analysis?.recommended_action || `Inspect and resolve ${detail.category} issue.`
    );
    setOverrideLevel(detail.priority_detail?.priority_level || 'High');
    setOverrideScore(Math.round(detail.priority_detail?.total_score || 75));
  };

  const handleVerify = async (decision: 'verify' | 'reject') => {
    if (!selectedDetail) return;
    await apiRequest(`/api/admin/issues/${selectedDetail.id}/verify`, {
      method: 'POST',
      body: JSON.stringify({ decision, note: adminNote || undefined }),
    });
    setActionMsg(`Issue ${decision === 'verify' ? 'verified' : 'rejected'}.`);
    await openIssueDetail(selectedDetail.id);
    await loadAll();
  };

  const handleOverridePriority = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedDetail) return;
    await apiRequest(`/api/admin/issues/${selectedDetail.id}/override-priority`, {
      method: 'POST',
      body: JSON.stringify({
        priority_level: overrideLevel,
        total_score: Number(overrideScore),
        reason: overrideReason,
      }),
    });
    setOverrideReason('');
    setActionMsg('Priority score overridden with audit explanation.');
    await openIssueDetail(selectedDetail.id);
    await loadAll();
  };

  const handleAssignWorker = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedDetail || !assignWorkerId) return;
    await apiRequest(`/api/admin/issues/${selectedDetail.id}/assign`, {
      method: 'POST',
      body: JSON.stringify({
        worker_id: assignWorkerId,
        urgency: assignUrgency,
        required_action: assignAction,
        deadline_hours: Number(assignHours),
      }),
    });
    setActionMsg('Work order created & assigned to field worker.');
    await openIssueDetail(selectedDetail.id);
    await loadAll();
  };

  const handleReviewCompletion = async (decision: 'approve' | 'reopen') => {
    if (!selectedDetail) return;
    await apiRequest(`/api/admin/issues/${selectedDetail.id}/review-completion`, {
      method: 'POST',
      body: JSON.stringify({ decision, note: adminNote || undefined }),
    });
    setActionMsg(decision === 'approve' ? 'Marked Resolved!' : 'Complaint Reopened.');
    await openIssueDetail(selectedDetail.id);
    await loadAll();
  };

  const handleRequestFresh = async () => {
    if (!selectedDetail) return;
    await apiRequest(`/api/admin/issues/${selectedDetail.id}/request-verification`, {
      method: 'POST',
    });
    setActionMsg('Fresh verification photo requested from citizen.');
    await openIssueDetail(selectedDetail.id);
    await loadAll();
  };

  const handleResolveDup = async (dupId: string, action: 'merge' | 'distinct') => {
    await apiRequest(`/api/admin/duplicates/${dupId}/resolve`, {
      method: 'POST',
      body: JSON.stringify({ action }),
    });
    setActionMsg(`Duplicate candidate marked: ${action}`);
    if (selectedDetail) await openIssueDetail(selectedDetail.id);
    await loadAll();
  };

  const handleExportCsv = async () => {
    const params = new URLSearchParams();
    if (catFilter) params.set('category', catFilter);
    if (wardFilter) params.set('ward', wardFilter);
    if (statusFilter) params.set('status', statusFilter);
    const csvText = await apiRequest<string>(`/api/admin/export-csv?${params.toString()}`);
    const blob = new Blob([csvText], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'civicresolve_bengaluru_reports.csv';
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleImportDataset = async (e: React.FormEvent) => {
    e.preventDefault();
    setImporting(true);
    setActionMsg(null);
    try {
      const res = await apiRequest<any>('/api/admin/datasets/import', {
        method: 'POST',
        body: JSON.stringify({
          dataset_name: dsName || 'Custom Civic Dataset',
          source_tier: dsTier,
          format_type: dsFormat,
          target_kind: dsTarget,
          source_url: dsUrl || null,
          content: dsContent,
        }),
      });
      setActionMsg(`Imported ${res.records_imported} record(s) under tier '${res.source_tier}'.`);
      await loadAll();
    } catch (err: any) {
      setActionMsg(`Import error: ${err.message}`);
    } finally {
      setImporting(false);
    }
  };

  const handleFetchOverpass = async (amenityType: 'hospital' | 'school') => {
    setImporting(true);
    setActionMsg(null);
    try {
      const res = await apiRequest<any>('/api/admin/datasets/fetch-overpass', {
        method: 'POST',
        body: JSON.stringify({ amenity_type: amenityType, limit: 20 }),
      });
      setActionMsg(`Fetched ${res.records_imported} ${amenityType}(s) from OpenStreetMap Overpass.`);
      await loadAll();
    } catch (err: any) {
      setActionMsg(err.message);
    } finally {
      setImporting(false);
    }
  };

  const wards = Array.from(new Set(issues.map((i) => i.ward))).sort();

  return (
    <div className="min-h-screen bg-sand-ivory">
      {/* Deep Teal Command Strip */}
      <div className="bg-teal-deep text-sand-ivory border-b border-teal-primary/40 py-6 px-4 sm:px-6">
        <div className="max-w-7xl mx-auto flex flex-wrap items-center justify-between gap-4">
          <div>
            <span className="text-[11px] font-bold uppercase tracking-widest text-sand-base">
              Government Intelligence Command · BBMP Bengaluru
            </span>
            <h1 className="font-display text-3xl sm:text-4xl mt-0.5">
              Civic Operations &amp; Triage Center
            </h1>
          </div>
          <div className="flex flex-wrap gap-2">
            {[
              ['triage', 'Map & Triage'],
              ['pulse', 'Daily Civic Pulse'],
              ['duplicates', 'Clusters, Stale & Recurring'],
              ['analytics', 'Analytics & Departments'],
              ['datasets', 'Dataset Ingestion'],
            ].map(([key, label]) => (
              <button
                key={key}
                onClick={() => setTab(key as any)}
                className={`px-4 py-2 rounded-xl text-xs font-semibold transition ${
                  tab === key
                    ? 'bg-sand-base text-teal-deep'
                    : 'bg-white/10 text-sand-ivory hover:bg-white/20'
                }`}
              >
                {label}
              </button>
            ))}
            <button
              onClick={() => setAiOpen(!aiOpen)}
              className={`px-4 py-2 rounded-xl text-xs font-semibold inline-flex items-center gap-1.5 transition border ${
                aiOpen
                  ? 'bg-sand-ivory text-teal-deep border-sand-ivory'
                  : 'bg-white/15 text-sand-ivory border-white/25 hover:bg-white/25'
              }`}
            >
              <Bot className="w-3.5 h-3.5" /> Ask Civic AI
            </button>
            <button
              onClick={handleExportCsv}
              className="px-4 py-2 rounded-xl text-xs font-semibold bg-teal-primary text-white hover:bg-teal-soft inline-flex items-center gap-1.5"
            >
              <Download className="w-3.5 h-3.5" /> Export CSV
            </button>
          </div>
        </div>
      </div>

      <div className="max-w-7xl mx-auto px-4 sm:px-6 py-6 space-y-6">
        {actionMsg && (
          <div className="p-3.5 rounded-2xl bg-teal-mist border border-teal-primary/40 text-teal-deep text-xs font-semibold">
            {actionMsg}
          </div>
        )}

        {/* 6 Admin Overview Cards */}
        {overview && (
          <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3.5">
            <MetricCard label="Total Civic Issues" value={overview.total_issues} accent="teal" />
            <MetricCard label="Critical Issues" value={overview.critical_issues} accent="terracotta" />
            <MetricCard label="Pending Verification" value={overview.pending_verification} accent="sand" />
            <MetricCard label="High-Priority" value={overview.high_priority_issues} accent="terracotta" />
            <MetricCard label="Assigned Tasks" value={overview.assigned_tasks} accent="teal" />
            <MetricCard label="Resolved Issues" value={overview.resolved_issues} accent="deep" />
          </div>
        )}

        {/* Feature 6: Compact Ask Civic AI Assistant */}
        {aiOpen && (
          <div className="bg-white rounded-3xl border-2 border-teal-primary/30 shadow-civic p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <div className="w-8 h-8 rounded-xl bg-teal-deep text-sand-ivory flex items-center justify-center">
                  <Bot className="w-4 h-4" />
                </div>
                <div>
                  <h2 className="font-bold text-teal-deep text-sm">Ask Civic AI — Operations Assistant</h2>
                  <p className="text-[11px] text-civic-muted">
                    Answers grounded strictly in live CivicResolve database records
                  </p>
                </div>
              </div>
              {aiReply && (
                <span
                  className={`px-2.5 py-1 rounded-full text-[11px] font-semibold border ${
                    aiReply.is_ai_generated
                      ? 'bg-teal-mist text-teal-deep border-teal-primary/30'
                      : 'bg-sand-warm text-civic-text border-sand-base'
                  }`}
                >
                  {aiReply.is_ai_generated ? 'Gemini Civic AI' : 'Data-Driven Query Fallback'}
                </span>
              )}
            </div>

            <div className="flex flex-wrap gap-2">
              {[
                'Which area has the most pending complaints?',
                'How many critical issues are unresolved?',
                'Which department has the highest workload?',
                'Which issues are overdue?',
              ].map((preset) => (
                <button
                  key={preset}
                  type="button"
                  onClick={() => handleAskCivicAi(preset)}
                  className="px-3 py-1.5 rounded-xl bg-sand-ivory hover:bg-sand-light border border-sand-base text-xs font-medium text-teal-deep transition"
                >
                  {preset}
                </button>
              ))}
            </div>

            <form
              onSubmit={(e) => {
                e.preventDefault();
                handleAskCivicAi();
              }}
              className="flex gap-2"
            >
              <input
                value={aiQuestion}
                onChange={(e) => setAiQuestion(e.target.value)}
                placeholder="Ask about pending wards, critical backlog, department load, or overdue work orders..."
                className="flex-1 rounded-xl border border-sand-base bg-sand-ivory/50 px-3.5 py-2 text-xs"
              />
              <button
                type="submit"
                disabled={aiLoading || !aiQuestion.trim()}
                className="px-4 py-2 rounded-xl bg-teal-deep text-sand-ivory text-xs font-semibold inline-flex items-center gap-1.5 hover:bg-teal-primary disabled:opacity-50"
              >
                <Send className="w-3.5 h-3.5" /> {aiLoading ? 'Querying...' : 'Ask'}
              </button>
            </form>

            {aiError && (
              <p className="text-xs text-civic-terracottaDark bg-civic-terracotta/10 p-2.5 rounded-xl">
                {aiError}
              </p>
            )}

            {aiReply && (
              <div className="rounded-2xl bg-sand-ivory border border-sand-base/70 p-4 space-y-2">
                <p className="text-sm text-teal-deep font-medium leading-relaxed">{aiReply.answer}</p>
                <div className="flex flex-wrap items-center justify-between gap-2 pt-1 border-t border-sand-light text-[11px] text-civic-muted">
                  <span>{aiReply.disclosure}</span>
                  <span className="font-mono">
                    Snapshot: {aiReply.metrics_snapshot.unresolved_total} unresolved ·{' '}
                    {aiReply.metrics_snapshot.unresolved_critical_count} critical ·{' '}
                    {aiReply.metrics_snapshot.overdue_count} overdue
                  </span>
                </div>
              </div>
            )}
          </div>
        )}

        {/* Feature 5: Prominent Overdue & Approaching Deadlines Alert Panel */}
        {(deadlineAlerts.overdue_count > 0 || deadlineAlerts.approaching_count > 0) && (
          <div className="rounded-3xl border-2 border-civic-terracotta/40 bg-white shadow-card p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <AlertTriangle className="w-5 h-5 text-civic-terracottaDark" />
                <h2 className="font-bold text-teal-deep text-sm">
                  Work Order Deadline Alerts
                </h2>
              </div>
              <div className="flex items-center gap-2 text-xs">
                <span className="px-2.5 py-0.5 rounded-full font-bold bg-civic-terracotta/15 text-civic-terracottaDark">
                  {deadlineAlerts.overdue_count} Overdue
                </span>
                <span className="px-2.5 py-0.5 rounded-full font-bold bg-amber-100 text-amber-950">
                  {deadlineAlerts.approaching_count} Approaching (&lt;12h)
                </span>
              </div>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
              {deadlineAlerts.items
                .filter((a) => a.is_overdue || a.is_approaching)
                .slice(0, 6)
                .map((item) => (
                  <div
                    key={item.work_order_id}
                    onClick={() => openIssueDetail(item.issue_id)}
                    className={`p-3 rounded-2xl border cursor-pointer transition hover:shadow-card space-y-1.5 ${
                      item.is_overdue
                        ? 'bg-civic-terracotta/10 border-civic-terracotta/40'
                        : 'bg-amber-50 border-amber-200'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2 text-[11px]">
                      <span className="font-mono font-bold text-teal-deep">
                        {item.work_order_code} · {item.complaint_code}
                      </span>
                      <DeadlineBadge
                        compact
                        deadline={item.deadline}
                        workOrderStatus={item.work_order_status}
                      />
                    </div>
                    <p className="font-bold text-xs text-civic-text truncate">{item.title}</p>
                    <p className="text-[11px] text-civic-muted">
                      {item.ward} · Crew: {item.assigned_worker_name || 'Unassigned'}
                    </p>
                  </div>
                ))}
            </div>
          </div>
        )}

        {tab === 'triage' && (
          <>
            {/* Filters */}
            <div className="bg-white rounded-2xl p-4 border border-sand-light shadow-card flex flex-wrap items-center gap-3">
              <select
                value={catFilter}
                onChange={(e) => setCatFilter(e.target.value)}
                className="rounded-xl border border-sand-base px-3 py-1.5 text-xs"
              >
                <option value="">All Categories</option>
                {[
                  'Road Damage',
                  'Garbage Accumulation',
                  'Waterlogging & Flooding',
                  'Broken Streetlights',
                  'Damaged Drainage',
                  'Water Leakage',
                  'Broken Footpaths',
                  'Fallen Trees',
                  'Public Sanitation',
                ].map((c) => (
                  <option key={c} value={c}>{c}</option>
                ))}
              </select>

              <select
                value={wardFilter}
                onChange={(e) => setWardFilter(e.target.value)}
                className="rounded-xl border border-sand-base px-3 py-1.5 text-xs"
              >
                <option value="">All Wards</option>
                {wards.map((w) => (
                  <option key={w} value={w}>{w}</option>
                ))}
              </select>

              <select
                value={sevFilter}
                onChange={(e) => setSevFilter(e.target.value)}
                className="rounded-xl border border-sand-base px-3 py-1.5 text-xs"
              >
                <option value="">All Severities</option>
                {['Critical', 'High', 'Medium', 'Low'].map((s) => (
                  <option key={s} value={s}>{s}</option>
                ))}
              </select>

              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="rounded-xl border border-sand-base px-3 py-1.5 text-xs"
              >
                <option value="">All Statuses</option>
                {[
                  'Priority Assigned',
                  'Government Verified',
                  'Worker Assigned',
                  'In Progress',
                  'Completion Evidence Submitted',
                  'Resolved',
                  'Reopened',
                  'Rejected',
                ].map((s) => (
                  <option key={s} value={s}>{s}</option>
                ))}
              </select>

              <select
                value={tierFilter}
                onChange={(e) => setTierFilter(e.target.value)}
                className="rounded-xl border border-sand-base px-3 py-1.5 text-xs"
              >
                <option value="">All Data Tiers</option>
                <option value="citizen_live">Live Citizen</option>
                <option value="official_verified">Official Verified</option>
                <option value="public_sourced">Publicly Sourced</option>
                <option value="demonstration">Demo Dataset</option>
              </select>

              <label className="inline-flex items-center gap-1.5 text-xs font-medium cursor-pointer ml-1">
                <input
                  type="checkbox"
                  checked={flaggedOnly}
                  onChange={(e) => setFlaggedOnly(e.target.checked)}
                />
                Flagged / Suspicious Only
              </label>

              <div className="ml-auto flex gap-2">
                <button
                  onClick={() => setShowHeatmap(!showHeatmap)}
                  className={`px-3 py-1.5 rounded-xl text-xs font-semibold border inline-flex items-center gap-1 ${
                    showHeatmap
                      ? 'bg-civic-terracotta text-white border-civic-terracotta'
                      : 'bg-sand-ivory text-civic-text border-sand-base'
                  }`}
                >
                  <Flame className="w-3.5 h-3.5" /> Heatmap
                </button>
                <button
                  onClick={() => setShowAmenities(!showAmenities)}
                  className={`px-3 py-1.5 rounded-xl text-xs font-semibold border inline-flex items-center gap-1 ${
                    showAmenities
                      ? 'bg-teal-deep text-sand-ivory border-teal-deep'
                      : 'bg-sand-ivory text-civic-text border-sand-base'
                  }`}
                >
                  <Layers className="w-3.5 h-3.5" /> Schools/Hospitals
                </button>
              </div>
            </div>

            <CivicMap
              issues={issues}
              amenities={amenities}
              showHeatmap={showHeatmap}
              showAmenities={showAmenities}
              height="380px"
              onSelectIssue={openIssueDetail}
            />

            {/* Triage Table */}
            <div className="bg-white rounded-3xl border border-sand-light shadow-card overflow-hidden">
              <div className="px-5 py-3.5 border-b border-sand-light flex items-center justify-between">
                <h2 className="font-bold text-teal-deep text-sm">
                  Prioritized Issue Queue ({issues.length})
                </h2>
                <span className="text-xs text-civic-muted">
                  Click any row to verify, inspect priority math, resolve duplicates, or assign workers
                </span>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="bg-sand-ivory text-civic-muted uppercase text-[11px]">
                    <tr>
                      <th className="px-4 py-3">Issue</th>
                      <th className="px-4 py-3">Ward &amp; Category</th>
                      <th className="px-4 py-3">Priority</th>
                      <th className="px-4 py-3">Status &amp; Evidence</th>
                      <th className="px-4 py-3">Confirmations</th>
                      <th className="px-4 py-3">Worker / ETA</th>
                      <th className="px-4 py-3 text-right">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-sand-light">
                    {issues.map((iss) => (
                      <tr
                        key={iss.id}
                        onClick={() => openIssueDetail(iss.id)}
                        className="hover:bg-sand-ivory/60 cursor-pointer transition"
                      >
                        <td className="px-4 py-3">
                          <div className="font-mono text-[11px] text-teal-primary font-semibold">
                            {iss.complaint_code}
                          </div>
                          <div className="font-bold text-teal-deep max-w-xs truncate">
                            {iss.title}
                          </div>
                          <div className="flex gap-1 mt-1">
                            <SourceTierBadge tier={iss.data_source_tier} />
                            <FlagAlertBadge count={iss.abuse_flags.length} />
                          </div>
                        </td>
                        <td className="px-4 py-3">
                          <div className="font-semibold">{iss.ward}</div>
                          <div className="text-civic-muted">{iss.category}</div>
                        </td>
                        <td className="px-4 py-3">
                          <PriorityBadge
                            level={iss.priority?.priority_level}
                            score={iss.priority?.total_score}
                          />
                        </td>
                        <td className="px-4 py-3 space-y-1">
                          <div><StatusBadge status={iss.status} /></div>
                          <div><FreshnessBadge status={iss.evidence_freshness_status} /></div>
                        </td>
                        <td className="px-4 py-3 font-semibold">{iss.supporting_count}</td>
                        <td className="px-4 py-3">
                          {iss.work_order ? (
                            <div className="space-y-1">
                              <span className="font-semibold text-teal-deep block">
                                {iss.work_order.assigned_worker_name || iss.work_order.work_order_code}
                              </span>
                              <div className="text-[11px] text-civic-muted">{iss.work_order.status}</div>
                              {iss.work_order.deadline && (
                                <DeadlineBadge
                                  compact
                                  deadline={iss.work_order.deadline}
                                  workOrderStatus={iss.work_order.status}
                                />
                              )}
                            </div>
                          ) : (
                            <span className="text-civic-muted italic">Unassigned</span>
                          )}
                        </td>
                        <td className="px-4 py-3 text-right">
                          <button className="px-3 py-1.5 rounded-lg bg-teal-deep text-sand-ivory font-semibold">
                            Inspect
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </>
        )}

        {tab === 'pulse' && pulseData && (
          <div className="space-y-6">
            {/* Daily Pulse Filter Bar */}
            <div className="bg-white rounded-2xl p-4 border border-sand-light shadow-card flex flex-wrap items-center justify-between gap-4">
              <div className="flex items-center gap-2.5">
                <div className="w-9 h-9 rounded-xl bg-teal-mist text-teal-deep flex items-center justify-center">
                  <Activity className="w-5 h-5 text-teal-primary" />
                </div>
                <div>
                  <h2 className="font-bold text-teal-deep text-base">Daily Civic Pulse</h2>
                  <p className="text-xs text-civic-muted">
                    Daily operational summary computed from live database records
                  </p>
                </div>
              </div>
              <div className="flex flex-wrap items-center gap-3 text-xs">
                <label className="inline-flex items-center gap-1.5 font-semibold text-civic-text">
                  <CalendarDays className="w-4 h-4 text-teal-primary" />
                  <input
                    type="date"
                    value={pulseDate}
                    onChange={(e) => setPulseDate(e.target.value)}
                    className="rounded-xl border border-sand-base bg-sand-ivory px-3 py-1.5 text-xs font-mono"
                  />
                </label>
                <select
                  value={pulseWard}
                  onChange={(e) => setPulseWard(e.target.value)}
                  className="rounded-xl border border-sand-base bg-sand-ivory px-3 py-1.5 text-xs font-medium"
                >
                  <option value="">All Bengaluru Wards</option>
                  {pulseData.available_wards.map((w) => (
                    <option key={w} value={w}>
                      {w}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {/* 4 Daily Pulse KPI Cards */}
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
              <MetricCard
                label={`New Reports (${pulseData.selected_date})`}
                value={pulseData.summary.new_reports}
                sublabel={pulseData.ward}
                accent="teal"
              />
              <MetricCard
                label={`Resolved Reports (${pulseData.selected_date})`}
                value={pulseData.summary.resolved_reports}
                sublabel="Verified closures on date"
                accent="deep"
              />
              <MetricCard
                label="Active Critical Issues"
                value={pulseData.summary.critical_issues}
                sublabel="Unresolved critical backlog"
                accent="terracotta"
              />
              <MetricCard
                label="Pending Complaints"
                value={pulseData.summary.pending_complaints}
                sublabel={`Of ${pulseData.summary.total_matching_issues} total in scope`}
                accent="sand"
              />
            </div>

            {/* Charts Row */}
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <div className="bg-white rounded-3xl p-5 border border-sand-light shadow-card">
                <h3 className="font-bold text-teal-deep text-sm mb-4 flex items-center gap-2">
                  <Sparkles className="w-4 h-4 text-teal-primary" /> 7-Day Civic Pulse (New vs Resolved)
                </h3>
                <ResponsiveContainer width="100%" height={260}>
                  <BarChart data={pulseData.daily_trend}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E9DDC9" />
                    <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Legend />
                    <Bar dataKey="new_reports" fill="#C77B60" name="New Reports" radius={[6, 6, 0, 0]} />
                    <Bar dataKey="resolved_reports" fill="#247A70" name="Resolved Reports" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>

              <div className="bg-white rounded-3xl p-5 border border-sand-light shadow-card space-y-4">
                <h3 className="font-bold text-teal-deep text-sm">
                  Category Breakdown on {pulseData.selected_date}
                </h3>
                {pulseData.by_category_on_date.length === 0 ? (
                  <EmptyState
                    title="No new complaints on this date"
                    description="Adjust the date or ward filter above to inspect another day's intake."
                  />
                ) : (
                  <ResponsiveContainer width="100%" height={240}>
                    <BarChart data={pulseData.by_category_on_date}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E9DDC9" />
                      <XAxis dataKey="category" tick={{ fontSize: 10 }} interval={0} angle={-15} textAnchor="end" height={55} />
                      <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Bar dataKey="count" fill="#174F4B" name="Reports" radius={[6, 6, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                )}
              </div>
            </div>
          </div>
        )}

        {tab === 'duplicates' && (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="bg-white rounded-3xl p-5 border border-sand-light shadow-card space-y-4">
              <h2 className="font-bold text-teal-deep text-base flex items-center gap-2">
                <Clock className="w-4 h-4 text-amber-600" /> Stale Evidence &amp; Re-Verification Queue
              </h2>
              {issues.filter((i) => i.evidence_freshness_status !== 'Fresh').length === 0 ? (
                <p className="text-xs text-civic-muted">All active evidence is fresh.</p>
              ) : (
                issues
                  .filter((i) => i.evidence_freshness_status !== 'Fresh')
                  .map((iss) => (
                    <div key={iss.id} className="p-4 rounded-2xl bg-amber-50 border border-amber-200 space-y-2">
                      <div className="flex justify-between items-center text-xs">
                        <span className="font-mono font-bold text-teal-deep">{iss.complaint_code}</span>
                        <FreshnessBadge status={iss.evidence_freshness_status} />
                      </div>
                      <p className="font-bold text-sm text-teal-deep">{iss.title}</p>
                      <p className="text-xs text-civic-muted">
                        Reported {new Date(iss.created_at).toLocaleDateString()} · Historical photos preserved.
                      </p>
                      <button
                        onClick={() => openIssueDetail(iss.id)}
                        className="px-3 py-1.5 rounded-lg bg-teal-deep text-sand-ivory text-xs font-semibold"
                      >
                        Inspect &amp; Request Fresh Verification
                      </button>
                    </div>
                  ))
              )}
            </div>

            <div className="bg-white rounded-3xl p-5 border border-sand-light shadow-card space-y-4">
              <h2 className="font-bold text-teal-deep text-base flex items-center gap-2">
                <RefreshCw className="w-4 h-4 text-civic-terracotta" /> Recurring Issue Hotspots
              </h2>
              {recurring.length === 0 ? (
                <p className="text-xs text-civic-muted">No recurring reopened incidents detected.</p>
              ) : (
                recurring.map((r) => (
                  <div
                    key={r.id}
                    onClick={() => openIssueDetail(r.id)}
                    className="p-4 rounded-2xl bg-civic-terracotta/10 border border-civic-terracotta/30 cursor-pointer space-y-1"
                  >
                    <div className="flex justify-between text-xs">
                      <span className="font-mono font-bold text-civic-terracottaDark">
                        {r.complaint_code}
                      </span>
                      <span className="font-semibold text-civic-terracottaDark">
                        Reopened {r.reopened_count}x
                      </span>
                    </div>
                    <p className="font-bold text-sm text-teal-deep">{r.title}</p>
                    <p className="text-xs text-civic-muted">{r.ward} · {r.category} · {r.status}</p>
                  </div>
                ))
              )}
            </div>
          </div>
        )}

        {tab === 'analytics' && analytics && (
          <div className="space-y-6">
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <div className="bg-white rounded-3xl p-5 border border-sand-light shadow-card">
                <h3 className="font-bold text-teal-deep text-sm mb-4 flex items-center gap-2">
                  <BarChart3 className="w-4 h-4 text-teal-primary" /> Category-Wise Distribution
                </h3>
                <ResponsiveContainer width="100%" height={280}>
                  <BarChart data={analytics.by_category}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E9DDC9" />
                    <XAxis dataKey="category" tick={{ fontSize: 10 }} interval={0} angle={-18} textAnchor="end" height={60} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Bar dataKey="count" fill="#247A70" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>

              <div className="bg-white rounded-3xl p-5 border border-sand-light shadow-card">
                <h3 className="font-bold text-teal-deep text-sm mb-4">
                  Ward-Wise Unresolved vs Resolved
                </h3>
                <ResponsiveContainer width="100%" height={280}>
                  <BarChart data={analytics.by_ward}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E9DDC9" />
                    <XAxis dataKey="ward" tick={{ fontSize: 10 }} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Legend />
                    <Bar dataKey="unresolved" stackId="a" fill="#C77B60" name="Unresolved" />
                    <Bar dataKey="resolved" stackId="a" fill="#247A70" name="Resolved" />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="bg-white rounded-3xl border border-sand-light shadow-card overflow-hidden">
              <div className="px-5 py-4 border-b border-sand-light">
                <h3 className="font-bold text-teal-deep text-sm">
                  Department Workload &amp; Resolution Performance
                </h3>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="bg-sand-ivory text-civic-muted uppercase text-[11px]">
                    <tr>
                      <th className="px-4 py-3">Department</th>
                      <th className="px-4 py-3">Total</th>
                      <th className="px-4 py-3">Pending Workload</th>
                      <th className="px-4 py-3">Resolved</th>
                      <th className="px-4 py-3">Reopened</th>
                      <th className="px-4 py-3">Completion Rate</th>
                      <th className="px-4 py-3">Avg Resolution</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-sand-light">
                    {analytics.department_performance.map((d: any) => (
                      <tr key={d.department_code}>
                        <td className="px-4 py-3 font-semibold text-teal-deep">{d.department_name}</td>
                        <td className="px-4 py-3">{d.total_issues}</td>
                        <td className="px-4 py-3">{d.pending_workload}</td>
                        <td className="px-4 py-3 text-emerald-800 font-semibold">{d.resolved_count}</td>
                        <td className="px-4 py-3 text-civic-terracottaDark">{d.reopened_count}</td>
                        <td className="px-4 py-3 font-mono">{d.completion_rate_pct}%</td>
                        <td className="px-4 py-3">
                          {d.avg_resolution_hours !== null ? `${d.avg_resolution_hours}h` : 'Insufficient closed data'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        )}

        {tab === 'datasets' && (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
            <form
              onSubmit={handleImportDataset}
              className="lg:col-span-6 bg-white rounded-3xl p-6 border border-sand-light shadow-card space-y-4"
            >
              <h2 className="font-bold text-teal-deep text-base flex items-center gap-2">
                <Upload className="w-4 h-4 text-teal-primary" /> Ingest CSV or GeoJSON Dataset
              </h2>
              <p className="text-xs text-civic-muted">
                Explicitly separates Official Verified, Publicly Sourced, and Demonstration datasets with retrieval provenance.
              </p>

              <div className="grid grid-cols-2 gap-3 text-xs">
                <div>
                  <label className="font-semibold block mb-1">Dataset Name</label>
                  <input
                    required
                    value={dsName}
                    onChange={(e) => setDsName(e.target.value)}
                    placeholder="e.g. BBMP Ward Schools GeoJSON"
                    className="w-full rounded-xl border border-sand-base px-3 py-2"
                  />
                </div>
                <div>
                  <label className="font-semibold block mb-1">Source Provenance Tier</label>
                  <select
                    value={dsTier}
                    onChange={(e) => setDsTier(e.target.value as any)}
                    className="w-full rounded-xl border border-sand-base px-3 py-2"
                  >
                    <option value="official_verified">1. Official Verified Data</option>
                    <option value="public_sourced">2. Publicly Sourced Data</option>
                    <option value="demonstration">3. Demonstration / Synthetic Data</option>
                  </select>
                </div>
                <div>
                  <label className="font-semibold block mb-1">Format</label>
                  <select
                    value={dsFormat}
                    onChange={(e) => setDsFormat(e.target.value as any)}
                    className="w-full rounded-xl border border-sand-base px-3 py-2"
                  >
                    <option value="csv">CSV</option>
                    <option value="geojson">GeoJSON</option>
                  </select>
                </div>
                <div>
                  <label className="font-semibold block mb-1">Target Table</label>
                  <select
                    value={dsTarget}
                    onChange={(e) => setDsTarget(e.target.value as any)}
                    className="w-full rounded-xl border border-sand-base px-3 py-2"
                  >
                    <option value="amenities">Reference Landmarks (Schools/Hospitals)</option>
                    <option value="issues">Civic Issue Records</option>
                  </select>
                </div>
              </div>

              <input
                value={dsUrl}
                onChange={(e) => setDsUrl(e.target.value)}
                placeholder="Optional Source URL (e.g. https://data.opencity.in/...)"
                className="w-full rounded-xl border border-sand-base px-3 py-2 text-xs"
              />

              <textarea
                rows={5}
                value={dsContent}
                onChange={(e) => setDsContent(e.target.value)}
                className="w-full rounded-xl border border-sand-base p-3 text-xs font-mono"
              />

              <button
                type="submit"
                disabled={importing}
                className="px-5 py-2.5 rounded-xl bg-teal-deep text-sand-ivory text-xs font-semibold hover:bg-teal-primary"
              >
                {importing ? 'Ingesting...' : 'Import Dataset'}
              </button>
            </form>

            <div className="lg:col-span-6 space-y-5">
              <div className="bg-white rounded-3xl p-6 border border-sand-light shadow-card space-y-3">
                <h3 className="font-bold text-teal-deep text-sm flex items-center gap-2">
                  <Database className="w-4 h-4 text-teal-primary" /> OpenStreetMap Overpass Live Enrichment (Bengaluru)
                </h3>
                <p className="text-xs text-civic-muted">
                  Queries live OpenStreetMap nodes inside Bengaluru boundary for real schools and hospitals. Gracefully degrades if offline.
                </p>
                <div className="flex gap-3">
                  <button
                    type="button"
                    disabled={importing}
                    onClick={() => handleFetchOverpass('hospital')}
                    className="px-4 py-2 rounded-xl bg-teal-mist text-teal-deep border border-teal-primary/30 text-xs font-semibold"
                  >
                    Fetch Bengaluru Hospitals (OSM)
                  </button>
                  <button
                    type="button"
                    disabled={importing}
                    onClick={() => handleFetchOverpass('school')}
                    className="px-4 py-2 rounded-xl bg-teal-mist text-teal-deep border border-teal-primary/30 text-xs font-semibold"
                  >
                    Fetch Bengaluru Schools (OSM)
                  </button>
                </div>
              </div>

              <div className="bg-white rounded-3xl p-6 border border-sand-light shadow-card space-y-3">
                <h3 className="font-bold text-teal-deep text-sm">Registered Dataset Sources</h3>
                <div className="space-y-2.5 max-h-72 overflow-y-auto">
                  {datasets.map((d) => (
                    <div key={d.id} className="p-3 rounded-xl bg-sand-ivory border border-sand-light text-xs">
                      <div className="flex justify-between items-center">
                        <span className="font-bold text-teal-deep">{d.name}</span>
                        <SourceTierBadge tier={d.source_tier} />
                      </div>
                      <p className="text-civic-muted mt-1">
                        {d.record_count} records · {d.format_type.toUpperCase()} · Retrieved{' '}
                        {new Date(d.retrieved_at).toLocaleString()}
                      </p>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>
        )}
      </div>

      {/* Admin Controls inside Issue Detail Modal */}
      {selectedDetail && (
        <IssueDetailModal
          issue={selectedDetail}
          role="admin"
          onClose={() => setSelectedDetail(null)}
          onUpdated={() => {
            openIssueDetail(selectedDetail.id);
            loadAll();
          }}
          adminSlot={
            <div className="bg-teal-deep/5 border-2 border-teal-deep/20 rounded-3xl p-5 space-y-5">
              <h3 className="font-bold text-teal-deep text-base flex items-center gap-2">
                <ShieldCheck className="w-5 h-5 text-teal-primary" /> Government Official Actions
              </h3>

              {/* Verify / Reject / Stale Request / Completion Review */}
              <div className="flex flex-wrap items-center gap-2.5">
                <input
                  value={adminNote}
                  onChange={(e) => setAdminNote(e.target.value)}
                  placeholder="Official verification or audit note..."
                  className="flex-1 min-w-[200px] rounded-xl border border-sand-base bg-white px-3 py-2 text-xs"
                />
                <button
                  onClick={() => handleVerify('verify')}
                  className="px-4 py-2 rounded-xl bg-teal-primary text-white text-xs font-semibold inline-flex items-center gap-1"
                >
                  <CheckCircle2 className="w-3.5 h-3.5" /> Verify Report
                </button>
                <button
                  onClick={() => handleVerify('reject')}
                  className="px-4 py-2 rounded-xl bg-civic-terracotta text-white text-xs font-semibold inline-flex items-center gap-1"
                >
                  <ShieldAlert className="w-3.5 h-3.5" /> Reject Report
                </button>
                <button
                  onClick={handleRequestFresh}
                  className="px-4 py-2 rounded-xl bg-amber-100 text-amber-950 border border-amber-300 text-xs font-semibold"
                >
                  Request Fresh Photo
                </button>
              </div>

              {selectedDetail.status === 'Completion Evidence Submitted' && (
                <div className="p-4 rounded-2xl bg-emerald-50 border border-emerald-300 flex flex-wrap items-center justify-between gap-3">
                  <div className="text-xs text-emerald-950">
                    <strong>Completion Evidence Ready:</strong> Review before/after photographs above and approve or reopen.
                  </div>
                  <div className="flex gap-2">
                    <button
                      onClick={() => handleReviewCompletion('approve')}
                      className="px-4 py-2 rounded-xl bg-emerald-700 text-white text-xs font-semibold"
                    >
                      Approve &amp; Mark Resolved
                    </button>
                    <button
                      onClick={() => handleReviewCompletion('reopen')}
                      className="px-4 py-2 rounded-xl bg-civic-terracotta text-white text-xs font-semibold"
                    >
                      Reopen Complaint
                    </button>
                  </div>
                </div>
              )}

              {/* Duplicate Resolution Buttons */}
              {selectedDetail.duplicate_cluster.some((d) => d.decision_status === 'uncertain') && (
                <div className="p-4 rounded-2xl bg-amber-50 border border-amber-200 space-y-2">
                  <p className="text-xs font-bold text-amber-950">Review Uncertain Duplicate Candidates:</p>
                  {selectedDetail.duplicate_cluster
                    .filter((d) => d.decision_status === 'uncertain')
                    .map((d) => (
                      <div key={d.id} className="flex flex-wrap items-center justify-between gap-2 text-xs bg-white p-2.5 rounded-xl border border-amber-200">
                        <span>
                          <strong>{d.other_complaint_code}</strong> ({d.distance_meters}m · {(d.visual_similarity * 100).toFixed(0)}% visual match)
                        </span>
                        <div className="flex gap-2">
                          <button
                            onClick={() => handleResolveDup(d.id, 'merge')}
                            className="px-3 py-1 rounded-lg bg-teal-deep text-white font-semibold"
                          >
                            Merge into Master
                          </button>
                          <button
                            onClick={() => handleResolveDup(d.id, 'distinct')}
                            className="px-3 py-1 rounded-lg bg-sand-light text-civic-text font-semibold"
                          >
                            Keep Distinct
                          </button>
                        </div>
                      </div>
                    ))}
                </div>
              )}

              {/* Smart Resource Allocation & Worker Assignment */}
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                <form
                  onSubmit={handleAssignWorker}
                  className="bg-white rounded-2xl p-4 border border-sand-light space-y-3"
                >
                  <h4 className="font-bold text-teal-deep text-xs uppercase tracking-wider flex items-center gap-1.5">
                    <UserCheck className="w-4 h-4 text-teal-primary" /> Smart Resource Allocation &amp; Work Order
                  </h4>
                  <select
                    value={assignWorkerId}
                    onChange={(e) => setAssignWorkerId(e.target.value)}
                    className="w-full rounded-xl border border-sand-base px-3 py-2 text-xs"
                  >
                    {workerRecs.map((w) => (
                      <option key={w.worker_id} value={w.worker_id}>
                        {w.worker_name} ({w.employee_code}) — Score {w.recommendation_score} · {w.reason}
                      </option>
                    ))}
                  </select>
                  <div className="grid grid-cols-2 gap-2 text-xs">
                    <select
                      value={assignUrgency}
                      onChange={(e) => setAssignUrgency(e.target.value)}
                      className="rounded-xl border border-sand-base px-3 py-2"
                    >
                      <option value="Critical">Critical Urgency</option>
                      <option value="High">High Urgency</option>
                      <option value="Medium">Medium Urgency</option>
                      <option value="Low">Low Urgency</option>
                    </select>
                    <input
                      type="number"
                      min={1}
                      max={720}
                      value={assignHours}
                      onChange={(e) => setAssignHours(Number(e.target.value))}
                      placeholder="Deadline hours"
                      className="rounded-xl border border-sand-base px-3 py-2"
                    />
                  </div>
                  <textarea
                    rows={2}
                    required
                    value={assignAction}
                    onChange={(e) => setAssignAction(e.target.value)}
                    placeholder="Required repair action for field crew..."
                    className="w-full rounded-xl border border-sand-base p-2.5 text-xs"
                  />
                  <button
                    type="submit"
                    className="w-full py-2 rounded-xl bg-teal-deep text-sand-ivory text-xs font-semibold hover:bg-teal-primary"
                  >
                    Assign Work Order &amp; Notify Worker
                  </button>
                </form>

                {/* Priority Override */}
                <form
                  onSubmit={handleOverridePriority}
                  className="bg-white rounded-2xl p-4 border border-sand-light space-y-3"
                >
                  <h4 className="font-bold text-teal-deep text-xs uppercase tracking-wider flex items-center gap-1.5">
                    <AlertOctagon className="w-4 h-4 text-civic-terracotta" /> Priority Score Override (Audited)
                  </h4>
                  <div className="grid grid-cols-2 gap-2 text-xs">
                    <select
                      value={overrideLevel}
                      onChange={(e) => setOverrideLevel(e.target.value)}
                      className="rounded-xl border border-sand-base px-3 py-2"
                    >
                      {['Critical', 'High', 'Medium', 'Low'].map((l) => (
                        <option key={l} value={l}>{l}</option>
                      ))}
                    </select>
                    <input
                      type="number"
                      min={0}
                      max={100}
                      value={overrideScore}
                      onChange={(e) => setOverrideScore(Number(e.target.value))}
                      className="rounded-xl border border-sand-base px-3 py-2 font-mono"
                    />
                  </div>
                  <textarea
                    rows={2}
                    required
                    minLength={5}
                    value={overrideReason}
                    onChange={(e) => setOverrideReason(e.target.value)}
                    placeholder="Mandatory justification for overriding AI priority..."
                    className="w-full rounded-xl border border-sand-base p-2.5 text-xs"
                  />
                  <button
                    type="submit"
                    className="w-full py-2 rounded-xl bg-sand-dark text-white text-xs font-semibold hover:opacity-90"
                  >
                    Save Audited Priority Override
                  </button>
                </form>
              </div>
            </div>
          }
        />
      )}
    </div>
  );
};
