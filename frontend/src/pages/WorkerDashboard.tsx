import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertTriangle,
  Camera,
  CheckCircle2,
  Clock,
  ExternalLink,
  MapPin,
  Navigation,
  Play,
  Wrench,
} from 'lucide-react';
import { DeadlineBadge } from '../components/DeadlineBadge';
import { EmptyState, PriorityBadge, StatusBadge } from '../components/StatusBadges';
import { useAuth } from '../context/AuthContext';
import { apiRequest, resolveMediaUrl } from '../services/api';
import { WorkerWorkOrder } from '../types';

export const WorkerDashboard: React.FC = () => {
  const { user, refreshUser } = useAuth();
  const [orders, setOrders] = useState<WorkerWorkOrder[]>([]);
  const [tab, setTab] = useState<'active' | 'history'>('active');
  const [activeCompleteId, setActiveCompleteId] = useState<string | null>(null);
  const [completionNotes, setCompletionNotes] = useState('');
  const [completionFile, setCompletionFile] = useState<File | null>(null);
  const [obstacleId, setObstacleId] = useState<string | null>(null);
  const [obstacleText, setObstacleText] = useState('');
  const [msg, setMsg] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  const loadOrders = async () => {
    if (!user || (user.role !== 'worker' && user.role !== 'admin')) return;
    const res = await apiRequest<{ items: WorkerWorkOrder[] }>('/api/worker/work-orders');
    setOrders(res.items);
  };

  useEffect(() => {
    loadOrders();
  }, [user]);

  if (!user || (user.role !== 'worker' && user.role !== 'admin')) {
    return (
      <div className="max-w-md mx-auto my-16 bg-white rounded-3xl p-8 border border-sand-base text-center shadow-civic space-y-4">
        <h2 className="font-display text-3xl text-teal-deep">Field Worker Sign-In Required</h2>
        <p className="text-sm text-civic-muted">
          Log in with a Field Worker account to view assigned work orders, navigate to sites, and upload repair completion evidence.
        </p>
        <Link
          to="/auth"
          className="inline-block px-6 py-3 rounded-xl bg-sand-dark text-white text-sm font-semibold"
        >
          Sign In as Field Worker
        </Link>
      </div>
    );
  }

  const activeOrders = orders.filter(
    (o) => !['Completed', 'Verified'].includes(o.status)
  );
  const completedOrders = orders.filter((o) =>
    ['Completed', 'Verified'].includes(o.status)
  );

  const handleStatusChange = async (woId: string, status: 'Accepted' | 'In Progress') => {
    setBusyId(woId);
    setMsg(null);
    try {
      await apiRequest(`/api/worker/work-orders/${woId}/status`, {
        method: 'POST',
        body: JSON.stringify({ status }),
      });
      setMsg({ type: 'ok', text: `Work order updated to ${status}.` });
      await loadOrders();
    } catch (e: any) {
      setMsg({ type: 'err', text: e.message || 'Status update failed.' });
    } finally {
      setBusyId(null);
    }
  };

  const handleReportObstacle = async (e: React.FormEvent, woId: string) => {
    e.preventDefault();
    setBusyId(woId);
    setMsg(null);
    try {
      await apiRequest(`/api/worker/work-orders/${woId}/status`, {
        method: 'POST',
        body: JSON.stringify({
          status: 'Unable to Complete',
          obstacle_notes: obstacleText,
        }),
      });
      setObstacleId(null);
      setObstacleText('');
      setMsg({ type: 'ok', text: 'Obstacle / resource shortage logged for official review.' });
      await loadOrders();
    } catch (e: any) {
      setMsg({ type: 'err', text: e.message });
    } finally {
      setBusyId(null);
    }
  };

  const handleSubmitCompletion = async (e: React.FormEvent, woId: string) => {
    e.preventDefault();
    if (!completionFile) {
      setMsg({
        type: 'err',
        text: 'Completion photograph is mandatory! Workers cannot close a task without visual proof.',
      });
      return;
    }
    setBusyId(woId);
    setMsg(null);
    try {
      const fd = new FormData();
      fd.append('image', completionFile);
      fd.append('completion_notes', completionNotes);
      const res = await apiRequest<{ message: string; authenticity_check: any }>(
        `/api/worker/work-orders/${woId}/complete`,
        {
          method: 'POST',
          body: fd,
        }
      );
      setActiveCompleteId(null);
      setCompletionFile(null);
      setCompletionNotes('');
      setMsg({
        type: 'ok',
        text: `${res.message} ${res.authenticity_check?.summary || ''}`,
      });
      await loadOrders();
    } catch (e: any) {
      setMsg({ type: 'err', text: e.message || 'Completion upload failed.' });
    } finally {
      setBusyId(null);
    }
  };

  const handleAvailability = async (val: string) => {
    await apiRequest('/api/worker/availability', {
      method: 'PATCH',
      body: JSON.stringify({ availability_status: val }),
    });
    await refreshUser();
  };

  const listToShow = tab === 'active' ? activeOrders : completedOrders;

  return (
    <div className="min-h-screen bg-sand-warm/40 py-6 px-4 sm:px-6">
      <div className="max-w-3xl mx-auto space-y-5">
        {/* Mobile-friendly Field Header */}
        <div className="rounded-3xl bg-sand-light border border-sand-dark/30 p-5 shadow-card flex flex-wrap items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2 text-xs font-bold uppercase text-teal-deep">
              <Wrench className="w-4 h-4 text-sand-dark" /> Field Operations · {user.employee_code || 'STAFF'}
            </div>
            <h1 className="font-display text-2xl sm:text-3xl text-teal-deep mt-0.5">
              {user.full_name}
            </h1>
            <p className="text-xs text-civic-muted">{user.zone || 'Bengaluru Zone'}</p>
          </div>
          {user.role === 'worker' && (
            <div className="text-xs">
              <label className="block text-[11px] font-semibold text-civic-muted mb-1">
                Duty Status
              </label>
              <select
                value={user.availability_status || 'available'}
                onChange={(e) => handleAvailability(e.target.value)}
                className="rounded-xl border border-sand-dark/40 bg-white px-3 py-2 font-semibold text-teal-deep"
              >
                <option value="available">Available</option>
                <option value="busy">Busy On Site</option>
                <option value="off_duty">Off Duty</option>
              </select>
            </div>
          )}
        </div>

        {msg && (
          <div
            className={`p-3.5 rounded-2xl text-xs font-semibold border ${
              msg.type === 'ok'
                ? 'bg-emerald-50 border-emerald-300 text-emerald-900'
                : 'bg-civic-terracotta/15 border-civic-terracotta text-civic-terracottaDark'
            }`}
          >
            {msg.text}
          </div>
        )}

        {/* Tabs */}
        <div className="flex rounded-2xl bg-white p-1 border border-sand-base">
          <button
            onClick={() => setTab('active')}
            className={`flex-1 py-2.5 rounded-xl text-xs font-bold transition ${
              tab === 'active' ? 'bg-teal-deep text-sand-ivory' : 'text-civic-muted'
            }`}
          >
            Assigned Work Orders ({activeOrders.length})
          </button>
          <button
            onClick={() => setTab('history')}
            className={`flex-1 py-2.5 rounded-xl text-xs font-bold transition ${
              tab === 'history' ? 'bg-teal-deep text-sand-ivory' : 'text-civic-muted'
            }`}
          >
            Completed Work History ({completedOrders.length})
          </button>
        </div>

        {/* Work Order Cards */}
        {listToShow.length === 0 ? (
          <EmptyState
            title={tab === 'active' ? 'No active work orders' : 'No completed tasks yet'}
            description={
              tab === 'active'
                ? 'New assignments from Government Command will appear here with GPS navigation.'
                : 'Tasks with submitted completion evidence will appear in your history.'
            }
          />
        ) : (
          <div className="space-y-4">
            {listToShow.map((wo) => (
              <div
                key={wo.id}
                className="bg-white rounded-3xl border border-sand-base/80 shadow-card overflow-hidden"
              >
                <div className="bg-sand-ivory px-5 py-3 border-b border-sand-light flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-xs font-bold text-teal-deep">
                      {wo.work_order_code}
                    </span>
                    <PriorityBadge level={wo.urgency} score={wo.issue.priority_score} />
                  </div>
                  <StatusBadge status={wo.status} />
                </div>

                <div className="p-5 space-y-4">
                  <div className="flex gap-4">
                    {wo.issue.before_images[0] && (
                      <img
                        src={resolveMediaUrl(wo.issue.before_images[0])}
                        alt={wo.issue.title}
                        className="w-24 h-24 rounded-2xl object-cover border border-sand-light shrink-0"
                      />
                    )}
                    <div className="space-y-1">
                      <span className="text-[11px] font-mono text-civic-muted">
                        {wo.issue.complaint_code} · {wo.issue.category}
                      </span>
                      <h2 className="font-bold text-teal-deep text-base leading-snug">
                        {wo.issue.title}
                      </h2>
                      <p className="text-xs text-civic-muted flex items-center gap-1">
                        <MapPin className="w-3.5 h-3.5 text-teal-primary shrink-0" />
                        {wo.issue.address} ({wo.issue.latitude.toFixed(5)}, {wo.issue.longitude.toFixed(5)})
                      </p>
                      {wo.deadline && (
                        <div className="flex flex-wrap items-center gap-2 pt-0.5">
                          <DeadlineBadge deadline={wo.deadline} workOrderStatus={wo.status} />
                          <span className="text-[11px] text-civic-muted inline-flex items-center gap-1">
                            <Clock className="w-3 h-3" /> Due: {new Date(wo.deadline).toLocaleString()}
                          </span>
                        </div>
                      )}
                    </div>
                  </div>

                  <div className="p-3.5 rounded-2xl bg-sand-ivory text-xs space-y-1">
                    <span className="font-bold text-teal-deep block">Required Action:</span>
                    <p className="text-civic-text">{wo.required_action}</p>
                  </div>

                  {wo.obstacle_notes && (
                    <div className="p-3 rounded-xl bg-amber-50 border border-amber-200 text-xs text-amber-950">
                      <strong>Logged Obstacle:</strong> {wo.obstacle_notes}
                    </div>
                  )}

                  {wo.issue.after_images.length > 0 && (
                    <div className="grid grid-cols-2 gap-3">
                      <div>
                        <span className="text-[11px] text-civic-muted block mb-1">Before Photo</span>
                        {wo.issue.before_images[0] && (
                          <img
                            src={resolveMediaUrl(wo.issue.before_images[0])}
                            alt="Before"
                            className="w-full h-28 object-cover rounded-xl"
                          />
                        )}
                      </div>
                      <div>
                        <span className="text-[11px] text-emerald-800 font-semibold block mb-1">
                          Submitted After Photo
                        </span>
                        <img
                          src={resolveMediaUrl(wo.issue.after_images[wo.issue.after_images.length - 1])}
                          alt="After"
                          className="w-full h-28 object-cover rounded-xl border-2 border-emerald-400"
                        />
                      </div>
                    </div>
                  )}

                  {tab === 'active' && (
                    <div className="flex flex-wrap gap-2 pt-1">
                      <a
                        href={wo.issue.navigation_url}
                        target="_blank"
                        rel="noreferrer"
                        className="px-4 py-2.5 rounded-xl bg-teal-mist text-teal-deep border border-teal-primary/30 text-xs font-bold inline-flex items-center gap-1.5"
                      >
                        <Navigation className="w-3.5 h-3.5" /> Navigate
                        <ExternalLink className="w-3 h-3" />
                      </a>

                      {wo.status === 'Assigned' && (
                        <button
                          disabled={busyId === wo.id}
                          onClick={() => handleStatusChange(wo.id, 'Accepted')}
                          className="px-4 py-2.5 rounded-xl bg-teal-deep text-sand-ivory text-xs font-bold inline-flex items-center gap-1.5"
                        >
                          <CheckCircle2 className="w-3.5 h-3.5" /> Accept Task
                        </button>
                      )}

                      {(wo.status === 'Assigned' || wo.status === 'Accepted' || wo.status === 'Unable to Complete') && (
                        <button
                          disabled={busyId === wo.id}
                          onClick={() => handleStatusChange(wo.id, 'In Progress')}
                          className="px-4 py-2.5 rounded-xl bg-teal-primary text-white text-xs font-bold inline-flex items-center gap-1.5"
                        >
                          <Play className="w-3.5 h-3.5" /> Start Work
                        </button>
                      )}

                      <button
                        type="button"
                        onClick={() =>
                          setActiveCompleteId(activeCompleteId === wo.id ? null : wo.id)
                        }
                        className="px-4 py-2.5 rounded-xl bg-emerald-700 text-white text-xs font-bold inline-flex items-center gap-1.5"
                      >
                        <Camera className="w-3.5 h-3.5" /> Upload Completion Evidence
                      </button>

                      <button
                        type="button"
                        onClick={() => setObstacleId(obstacleId === wo.id ? null : wo.id)}
                        className="px-4 py-2.5 rounded-xl bg-amber-100 text-amber-950 border border-amber-300 text-xs font-bold inline-flex items-center gap-1.5"
                      >
                        <AlertTriangle className="w-3.5 h-3.5" /> Report Obstacle
                      </button>
                    </div>
                  )}

                  {/* Obstacle Form */}
                  {obstacleId === wo.id && (
                    <form
                      onSubmit={(e) => handleReportObstacle(e, wo.id)}
                      className="p-4 rounded-2xl bg-amber-50 border border-amber-300 space-y-2.5"
                    >
                      <label className="text-xs font-bold text-amber-950 block">
                        Describe Obstacle or Missing Resources
                      </label>
                      <textarea
                        required
                        rows={2}
                        value={obstacleText}
                        onChange={(e) => setObstacleText(e.target.value)}
                        placeholder="e.g. Live underground cable exposed; need BESCOM isolation team..."
                        className="w-full rounded-xl border border-amber-300 bg-white p-2.5 text-xs"
                      />
                      <button
                        type="submit"
                        disabled={busyId === wo.id}
                        className="px-4 py-2 rounded-xl bg-amber-700 text-white text-xs font-semibold"
                      >
                        Submit Obstacle Report
                      </button>
                    </form>
                  )}

                  {/* Completion Evidence Form (Mandatory After-Photo + Notes) */}
                  {activeCompleteId === wo.id && (
                    <form
                      onSubmit={(e) => handleSubmitCompletion(e, wo.id)}
                      className="p-4 rounded-2xl bg-emerald-50 border border-emerald-300 space-y-3"
                    >
                      <div className="text-xs font-bold text-emerald-950">
                        Mandatory Completion Evidence (Cannot close without After Photo &amp; Notes)
                      </div>
                      <input
                        type="file"
                        required
                        accept="image/jpeg,image/png,image/webp"
                        onChange={(e) => setCompletionFile(e.target.files?.[0] || null)}
                        className="text-xs block w-full"
                      />
                      <textarea
                        required
                        minLength={5}
                        rows={2}
                        value={completionNotes}
                        onChange={(e) => setCompletionNotes(e.target.value)}
                        placeholder="Describe repair work completed and materials used..."
                        className="w-full rounded-xl border border-emerald-300 bg-white p-2.5 text-xs"
                      />
                      <button
                        type="submit"
                        disabled={busyId === wo.id || !completionFile}
                        className="w-full py-2.5 rounded-xl bg-emerald-700 text-white text-xs font-bold disabled:opacity-50"
                      >
                        {busyId === wo.id ? 'Uploading & Running Authenticity Check...' : 'Submit Completion Evidence for Verification'}
                      </button>
                    </form>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
