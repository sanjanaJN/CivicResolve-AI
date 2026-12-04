import React, { useEffect, useState } from 'react';
import { Flame, Layers, Shield, Users } from 'lucide-react';
import { CivicMap } from '../components/CivicMap';
import { IssueDetailModal } from '../components/IssueDetailModal';
import {
  MetricCard,
  PriorityBadge,
  SourceTierBadge,
  StatusBadge,
} from '../components/StatusBadges';
import { apiRequest, resolveMediaUrl } from '../services/api';
import { AmenityItem, CivicIssueDetail, CivicIssueSummary } from '../types';

export const PublicTransparencyPage: React.FC = () => {
  const [issues, setIssues] = useState<CivicIssueSummary[]>([]);
  const [amenities, setAmenities] = useState<AmenityItem[]>([]);
  const [selectedDetail, setSelectedDetail] = useState<CivicIssueDetail | null>(null);
  const [showHeatmap, setShowHeatmap] = useState(true);
  const [showAmenities, setShowAmenities] = useState(true);
  const [categoryFilter, setCategoryFilter] = useState('');

  const loadData = async () => {
    const qs = categoryFilter ? `?category=${encodeURIComponent(categoryFilter)}` : '';
    const [pubRes, amRes] = await Promise.all([
      apiRequest<{ items: CivicIssueSummary[] }>(`/api/issues/public${qs}`),
      apiRequest<{ items: AmenityItem[] }>('/api/geo/amenities'),
    ]);
    setIssues(pubRes.items);
    setAmenities(amRes.items);
  };

  useEffect(() => {
    loadData();
  }, [categoryFilter]);

  const openDetail = async (id: string) => {
    const detail = await apiRequest<CivicIssueDetail>(`/api/issues/${id}`);
    setSelectedDetail(detail);
  };

  const resolved = issues.filter((i) => i.status === 'Resolved');
  const totalConfirmations = issues.reduce((acc, i) => acc + (i.supporting_count || 1), 0);

  return (
    <div className="min-h-screen bg-sand-ivory py-8 px-4 sm:px-6">
      <div className="max-w-7xl mx-auto space-y-6">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <div className="inline-flex items-center gap-1.5 text-xs font-semibold text-teal-primary bg-teal-mist px-3 py-1 rounded-full mb-2">
              <Shield className="w-3.5 h-3.5" /> Citizen Privacy Protected · No Personal Reporter Data Exposed
            </div>
            <h1 className="font-display text-3xl sm:text-4xl text-teal-deep">
              Bengaluru Public Civic Transparency Ledger
            </h1>
            <p className="text-sm text-civic-muted mt-1">
              Track public infrastructure complaints, community confirmations, risk hotspots, and before/after repairs.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value)}
              className="rounded-xl border border-sand-base bg-white px-3 py-2 text-xs font-medium"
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
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
            <button
              onClick={() => setShowHeatmap(!showHeatmap)}
              className={`px-3 py-2 rounded-xl text-xs font-semibold border inline-flex items-center gap-1.5 ${
                showHeatmap
                  ? 'bg-civic-terracotta text-white border-civic-terracotta'
                  : 'bg-white text-civic-text border-sand-base'
              }`}
            >
              <Flame className="w-3.5 h-3.5" /> Risk Heatmap
            </button>
            <button
              onClick={() => setShowAmenities(!showAmenities)}
              className={`px-3 py-2 rounded-xl text-xs font-semibold border inline-flex items-center gap-1.5 ${
                showAmenities
                  ? 'bg-teal-deep text-sand-ivory border-teal-deep'
                  : 'bg-white text-civic-text border-sand-base'
              }`}
            >
              <Layers className="w-3.5 h-3.5" /> Schools &amp; Hospitals
            </button>
          </div>
        </div>

        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          <MetricCard label="Public Tracked Issues" value={issues.length} accent="teal" />
          <MetricCard label="Community Confirmations" value={totalConfirmations} sublabel="Merged citizen evidence" accent="sand" />
          <MetricCard label="Active / Unresolved" value={issues.length - resolved.length} accent="terracotta" />
          <MetricCard label="Verified Resolved" value={resolved.length} accent="deep" />
        </div>

        <CivicMap
          issues={issues}
          amenities={amenities}
          showAmenities={showAmenities}
          showHeatmap={showHeatmap}
          height="430px"
          onSelectIssue={openDetail}
        />

        {/* Issues Grid */}
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
          {issues.map((iss) => (
            <div
              key={iss.id}
              onClick={() => openDetail(iss.id)}
              className="bg-white rounded-2xl border border-sand-light shadow-card hover:shadow-civic transition cursor-pointer overflow-hidden flex flex-col"
            >
              <div className="grid grid-cols-2 h-36 bg-sand-warm">
                {iss.thumbnail_url ? (
                  <img
                    src={resolveMediaUrl(iss.thumbnail_url)}
                    alt={iss.title}
                    className={`w-full h-full object-cover ${iss.after_thumbnail_url ? '' : 'col-span-2'}`}
                  />
                ) : (
                  <div className="col-span-2 flex items-center justify-center text-xs text-civic-muted">
                    No photo
                  </div>
                )}
                {iss.after_thumbnail_url && (
                  <img
                    src={resolveMediaUrl(iss.after_thumbnail_url)}
                    alt="After repair"
                    className="w-full h-full object-cover border-l-2 border-emerald-400"
                  />
                )}
              </div>
              <div className="p-4 flex-1 flex flex-col justify-between space-y-3">
                <div>
                  <div className="flex items-center justify-between gap-2 text-[11px]">
                    <span className="font-mono text-civic-muted">{iss.complaint_code}</span>
                    <SourceTierBadge tier={iss.data_source_tier} sourceName={iss.data_source_name} />
                  </div>
                  <h3 className="font-bold text-teal-deep text-sm mt-1 line-clamp-2">{iss.title}</h3>
                  <p className="text-xs text-civic-muted mt-1">{iss.ward} · {iss.category}</p>
                </div>
                <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-sand-light">
                  <StatusBadge status={iss.status} />
                  <div className="flex items-center gap-2">
                    <span className="inline-flex items-center gap-1 text-xs text-civic-muted">
                      <Users className="w-3.5 h-3.5" /> {iss.supporting_count}
                    </span>
                    <PriorityBadge level={iss.priority?.priority_level} score={iss.priority?.total_score} />
                  </div>
                </div>
              </div>
            </div>
          ))}
        </div>
      </div>

      {selectedDetail && (
        <IssueDetailModal
          issue={selectedDetail}
          role="public"
          onClose={() => setSelectedDetail(null)}
        />
      )}
    </div>
  );
};
