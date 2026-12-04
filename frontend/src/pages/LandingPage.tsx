import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  ArrowRight,
  CheckCircle2,
  Cpu,
  Eye,
  Layers,
  MapPin,
  Scale,
  ShieldCheck,
  Sparkles,
  Wrench,
} from 'lucide-react';
import { CivicMap } from '../components/CivicMap';
import { apiRequest } from '../services/api';
import { AmenityItem, CivicIssueSummary } from '../types';

export const LandingPage: React.FC = () => {
  const [issues, setIssues] = useState<CivicIssueSummary[]>([]);
  const [amenities, setAmenities] = useState<AmenityItem[]>([]);

  useEffect(() => {
    apiRequest<{ items: CivicIssueSummary[] }>('/api/issues/public')
      .then((r) => setIssues(r.items))
      .catch(() => {});
    apiRequest<{ items: AmenityItem[] }>('/api/geo/amenities')
      .then((r) => setAmenities(r.items))
      .catch(() => {});
  }, []);

  const resolvedCount = issues.filter((i) => i.status === 'Resolved').length;
  const activeCount = issues.filter((i) => i.status !== 'Resolved').length;

  return (
    <div className="min-h-screen bg-sand-ivory text-civic-text">
      {/* Hero Section */}
      <section className="relative overflow-hidden border-b border-sand-base/60 bg-gradient-to-br from-sand-ivory via-sand-warm to-sand-light">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 py-14 lg:py-20 grid grid-cols-1 lg:grid-cols-12 gap-10 items-center">
          <div className="lg:col-span-6 space-y-6">
            <div className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-teal-deep/10 border border-teal-deep/20 text-teal-deep text-xs font-semibold">
              <Sparkles className="w-3.5 h-3.5 text-teal-primary" />
              Bengaluru Civic Intelligence & Field Resolution System
            </div>

            <h1 className="font-display text-4xl sm:text-5xl lg:text-6xl text-teal-deep leading-[1.06] tracking-tight">
              Turn citizen reports into{' '}
              <span className="italic text-teal-primary">verified civic action.</span>
            </h1>

            <p className="text-base sm:text-lg text-civic-muted leading-relaxed max-w-xl">
              CivicResolve AI combines photographic analysis, visual duplicate clustering,
              explainable priority scoring near schools &amp; hospitals, and verified field work
              orders to resolve urban infrastructure failures transparently.
            </p>

            <div className="flex flex-wrap gap-3 pt-1">
              <Link
                to="/citizen"
                className="px-5 py-3 rounded-xl bg-teal-deep text-sand-ivory font-semibold text-sm inline-flex items-center gap-2 hover:bg-teal-primary transition shadow-civic"
              >
                Report an Issue <ArrowRight className="w-4 h-4" />
              </Link>
              <Link
                to="/transparency"
                className="px-5 py-3 rounded-xl bg-white text-teal-deep border border-sand-base font-semibold text-sm inline-flex items-center gap-2 hover:bg-sand-warm transition"
              >
                <Eye className="w-4 h-4 text-teal-primary" /> Public Transparency Portal
              </Link>
              <Link
                to="/auth"
                className="px-5 py-3 rounded-xl bg-sand-light text-civic-text border border-sand-dark/30 font-semibold text-sm hover:bg-sand-base/50 transition"
              >
                Role Demo Sign-In
              </Link>
            </div>

            <div className="grid grid-cols-3 gap-4 pt-4 border-t border-sand-base/60">
              <div>
                <div className="text-2xl font-bold text-teal-deep">{issues.length}</div>
                <div className="text-xs text-civic-muted">Master Civic Issues</div>
              </div>
              <div>
                <div className="text-2xl font-bold text-civic-terracottaDark">{activeCount}</div>
                <div className="text-xs text-civic-muted">Active Investigations</div>
              </div>
              <div>
                <div className="text-2xl font-bold text-civic-emerald">{resolvedCount}</div>
                <div className="text-xs text-civic-muted">Verified Resolutions</div>
              </div>
            </div>
          </div>

          <div className="lg:col-span-6">
            <div className="bg-white p-3 rounded-3xl shadow-civic border border-sand-base/70">
              <div className="flex items-center justify-between px-2 pb-2 text-xs">
                <span className="font-semibold text-teal-deep">
                  Live Bengaluru Geospatial Monitor (Demonstration + Public Landmarks)
                </span>
                <Link to="/transparency" className="text-teal-primary font-semibold hover:underline">
                  Full Map →
                </Link>
              </div>
              <CivicMap
                issues={issues}
                amenities={amenities}
                showAmenities={true}
                showHeatmap={true}
                height="370px"
              />
            </div>
          </div>
        </div>
      </section>

      {/* Three Role Portals */}
      <section className="max-w-7xl mx-auto px-4 sm:px-6 py-16">
        <div className="max-w-2xl mb-10">
          <p className="text-xs font-bold uppercase tracking-widest text-teal-primary">
            Three Coordinated Dashboards
          </p>
          <h2 className="font-display text-3xl sm:text-4xl text-teal-deep mt-1">
            Designed for every stakeholder in urban governance
          </h2>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
          <div className="rounded-3xl bg-white p-6 border border-sand-light shadow-card flex flex-col justify-between">
            <div>
              <div className="w-11 h-11 rounded-2xl bg-teal-mist text-teal-deep flex items-center justify-center mb-4">
                <MapPin className="w-5 h-5" />
              </div>
              <h3 className="text-lg font-bold text-teal-deep">Citizen Dashboard</h3>
              <p className="text-sm text-civic-muted mt-2 leading-relaxed">
                Upload issue photos with GPS capture, see instant AI categorization &amp; nearby
                duplicate matches, track complaint ETAs, and confirm repair completion.
              </p>
            </div>
            <Link
              to="/citizen"
              className="mt-6 inline-flex items-center gap-1.5 text-sm font-semibold text-teal-primary hover:text-teal-deep"
            >
              Open Citizen Portal <ArrowRight className="w-4 h-4" />
            </Link>
          </div>

          <div className="rounded-3xl bg-teal-deep text-sand-ivory p-6 border border-teal-deep shadow-civic flex flex-col justify-between">
            <div>
              <div className="w-11 h-11 rounded-2xl bg-white/10 text-sand-base flex items-center justify-center mb-4">
                <ShieldCheck className="w-5 h-5" />
              </div>
              <h3 className="text-lg font-bold">Government / Admin Command</h3>
              <p className="text-sm text-sand-light/90 mt-2 leading-relaxed">
                Inspect explainable priority scores, resolve duplicate clusters, detect suspicious
                or stale evidence, allocate nearby field teams, and export CSV analytics.
              </p>
            </div>
            <Link
              to="/admin"
              className="mt-6 inline-flex items-center gap-1.5 text-sm font-semibold text-sand-base hover:underline"
            >
              Open Admin Command <ArrowRight className="w-4 h-4" />
            </Link>
          </div>

          <div className="rounded-3xl bg-sand-light/70 p-6 border border-sand-base shadow-card flex flex-col justify-between">
            <div>
              <div className="w-11 h-11 rounded-2xl bg-sand-dark text-white flex items-center justify-center mb-4">
                <Wrench className="w-5 h-5" />
              </div>
              <h3 className="text-lg font-bold text-teal-deep">Field Worker / Labourer Ops</h3>
              <p className="text-sm text-civic-muted mt-2 leading-relaxed">
                Mobile-first work order queue with turn-by-turn OpenStreetMap navigation, obstacle
                reporting, and mandatory before-and-after completion evidence.
              </p>
            </div>
            <Link
              to="/worker"
              className="mt-6 inline-flex items-center gap-1.5 text-sm font-semibold text-teal-deep hover:text-teal-primary"
            >
              Open Field Ops <ArrowRight className="w-4 h-4" />
            </Link>
          </div>
        </div>
      </section>

      {/* Core Intelligence Engines */}
      <section className="bg-white border-y border-sand-base/60 py-16">
        <div className="max-w-7xl mx-auto px-4 sm:px-6">
          <div className="text-center max-w-2xl mx-auto mb-12">
            <p className="text-xs font-bold uppercase tracking-widest text-teal-primary">
              Differentiating Intelligence
            </p>
            <h2 className="font-display text-3xl sm:text-4xl text-teal-deep mt-1">
              Honest AI, Visual Deduplication &amp; Transparent Scoring
            </h2>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
            {[
              {
                icon: <Cpu className="w-5 h-5" />,
                title: 'Pluggable Vision Engine',
                desc: 'Supports live multimodal Vision APIs when configured and clearly labels local OpenCV heuristic mode without faking AI.',
              },
              {
                icon: <Layers className="w-5 h-5" />,
                title: 'Visual + Spatial Dedup',
                desc: 'Combines Haversine distance with 64-dim visual embeddings & dHash so nearby distinct potholes are never wrongly merged.',
              },
              {
                icon: <Scale className="w-5 h-5" />,
                title: 'Explainable Priority',
                desc: 'Weighted 0–100 scoring across severity, school/hospital proximity, traffic, confirmations, age, and safety—with unknown factors disclosed.',
              },
              {
                icon: <CheckCircle2 className="w-5 h-5" />,
                title: 'Evidence Freshness & Audit',
                desc: 'Tracks stale photos without deletion, verifies before/after repair authenticity, and flags anomalies for human review.',
              },
            ].map((item, idx) => (
              <div
                key={idx}
                className="rounded-2xl bg-sand-ivory p-5 border border-sand-light space-y-2.5"
              >
                <div className="w-9 h-9 rounded-xl bg-teal-deep text-sand-ivory flex items-center justify-center">
                  {item.icon}
                </div>
                <h3 className="font-bold text-teal-deep text-sm">{item.title}</h3>
                <p className="text-xs text-civic-muted leading-relaxed">{item.desc}</p>
              </div>
            ))}
          </div>
        </div>
      </section>
    </div>
  );
};
