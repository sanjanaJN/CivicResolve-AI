import React, { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertTriangle,
  BellPlus,
  BellRing,
  Camera,
  CheckCircle2,
  ClipboardCheck,
  Clock,
  Crosshair,
  FilePlus2,
  Languages,
  Layers,
  MapPin,
  Mic,
  MicOff,
  Sparkles,
  Users,
} from 'lucide-react';
import { CivicMap } from '../components/CivicMap';
import { IssueDetailModal } from '../components/IssueDetailModal';
import {
  AIAdapterBadge,
  EmptyState,
  MetricCard,
  PriorityBadge,
  StatusBadge,
} from '../components/StatusBadges';
import { useAuth } from '../context/AuthContext';
import { apiRequest, resolveMediaUrl } from '../services/api';
import {
  AmenityItem,
  CivicIssueDetail,
  CivicIssueSummary,
  DuplicateCandidate,
} from '../types';
import {
  LANGUAGE_OPTIONS,
  LanguageCode,
  tCategory,
  tCitizen,
} from '../utils/i18n';

interface PreviewResult {
  preview_image_url: string;
  ward_inferred: string;
  analysis: {
    detected_category: string;
    detected_subcategory: string;
    visible_problem: string;
    estimated_severity: string;
    confidence_score: number;
    generated_description: string;
    recommended_action: string;
    adapter_name: string;
    is_simulated: boolean;
    model_disclosure: string;
  };
  duplicate_candidates: DuplicateCandidate[];
  nearby_amenities: AmenityItem[];
}

const CATEGORIES = [
  'AUTO',
  'Road Damage',
  'Garbage Accumulation',
  'Waterlogging & Flooding',
  'Broken Streetlights',
  'Damaged Drainage',
  'Water Leakage',
  'Broken Footpaths',
  'Fallen Trees',
  'Public Sanitation',
  'Other Civic Infrastructure',
];

export const CitizenDashboard: React.FC = () => {
  const { user } = useAuth();
  const [myIssues, setMyIssues] = useState<CivicIssueSummary[]>([]);
  const [followedIssues, setFollowedIssues] = useState<CivicIssueSummary[]>([]);
  const [nearbyIssues, setNearbyIssues] = useState<CivicIssueSummary[]>([]);
  const [amenities, setAmenities] = useState<AmenityItem[]>([]);
  const [selectedDetail, setSelectedDetail] = useState<CivicIssueDetail | null>(null);
  const [activeTab, setActiveTab] = useState<'overview' | 'followed' | 'report' | 'nearby'>('overview');

  // Multilingual state (Feature 3)
  const [lang, setLang] = useState<LanguageCode>(() => {
    const saved = localStorage.getItem('civicresolve_lang');
    return saved === 'kn' || saved === 'hi' ? saved : 'en';
  });
  const [translatedMap, setTranslatedMap] = useState<Record<string, { text: string; disclosure: string }>>({});
  const [translatingId, setTranslatingId] = useState<string | null>(null);

  // Voice recognition state (Feature 1)
  const [listening, setListening] = useState(false);
  const [voiceNote, setVoiceNote] = useState<string | null>(null);
  const recognitionRef = useRef<any>(null);
  const [followBusyId, setFollowBusyId] = useState<string | null>(null);

  // Report Form State
  const [file, setFile] = useState<File | null>(null);
  const [localPreview, setLocalPreview] = useState<string | null>(null);
  const [lat, setLat] = useState<number>(12.9341);
  const [lng, setLng] = useState<number>(77.6246);
  const [manualCorrected, setManualCorrected] = useState(false);
  const [ward, setWard] = useState('Koramangala');
  const [address, setAddress] = useState('');
  const [category, setCategory] = useState('AUTO');
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [reportTimestamp] = useState(() => new Date().toLocaleString());

  const [previewResult, setPreviewResult] = useState<PreviewResult | null>(null);
  const [analyzing, setAnalyzing] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [banner, setBanner] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);

  const loadDashboard = async () => {
    if (!user) return;
    const [mine, followed, nearby, am] = await Promise.all([
      apiRequest<{ items: CivicIssueSummary[] }>('/api/issues?my_reports=true'),
      apiRequest<{ items: CivicIssueSummary[] }>('/api/issues/followed'),
      apiRequest<{ items: CivicIssueSummary[] }>(
        `/api/issues/nearby?latitude=${lat}&longitude=${lng}&radius_meters=5000`
      ),
      apiRequest<{ items: AmenityItem[] }>('/api/geo/amenities'),
    ]);
    setMyIssues(mine.items);
    setFollowedIssues(followed.items);
    setNearbyIssues(nearby.items);
    setAmenities(am.items);
  };

  useEffect(() => {
    loadDashboard();
  }, [user]);

  useEffect(() => {
    localStorage.setItem('civicresolve_lang', lang);
    setTranslatedMap({});
  }, [lang]);

  useEffect(() => {
    return () => {
      try {
        recognitionRef.current?.stop?.();
      } catch {
        // ignore cleanup
      }
    };
  }, []);

  if (!user) {
    return (
      <div className="max-w-xl mx-auto my-16 bg-white rounded-3xl p-8 border border-sand-base text-center shadow-civic space-y-4">
        <h2 className="font-display text-3xl text-teal-deep">Citizen Portal Sign-In Required</h2>
        <p className="text-sm text-civic-muted">
          Register as a citizen or use a demo citizen account to report civic issues, track repair ETAs, and confirm resolutions.
        </p>
        <Link
          to="/auth"
          className="inline-block px-6 py-3 rounded-xl bg-teal-deep text-sand-ivory text-sm font-semibold"
        >
          Go to Sign In / Register
        </Link>
      </div>
    );
  }

  const total = myIssues.length;
  const resolved = myIssues.filter((i) => i.status === 'Resolved').length;
  const inProgress = myIssues.filter((i) =>
    ['Worker Assigned', 'In Progress', 'Completion Evidence Submitted'].includes(i.status)
  ).length;
  const pending = total - resolved - inProgress;

  const openDetail = async (id: string) => {
    const d = await apiRequest<CivicIssueDetail>(`/api/issues/${id}`);
    setSelectedDetail(d);
  };

  const handleUseBrowserGPS = () => {
    if (!navigator.geolocation) {
      setBanner({ type: 'err', text: 'Browser geolocation not supported; click the map or enter coordinates manually.' });
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setLat(Number(pos.coords.latitude.toFixed(6)));
        setLng(Number(pos.coords.longitude.toFixed(6)));
        setManualCorrected(false);
        setBanner({ type: 'ok', text: 'Captured live browser GPS coordinates.' });
      },
      () => {
        setBanner({ type: 'err', text: 'Location permission denied. Click directly on the Bengaluru map to pin location.' });
      }
    );
  };

  const handleFileChange = (f: File | null) => {
    setFile(f);
    setPreviewResult(null);
    if (f) {
      const reader = new FileReader();
      reader.onload = () => setLocalPreview(String(reader.result));
      reader.readAsDataURL(f);
    } else {
      setLocalPreview(null);
    }
  };

  const handleAnalyzePreview = async () => {
    if (!file) {
      setBanner({ type: 'err', text: 'Please upload a civic issue photograph first.' });
      return;
    }
    setAnalyzing(true);
    setBanner(null);
    try {
      const fd = new FormData();
      fd.append('image', file);
      fd.append('latitude', String(lat));
      fd.append('longitude', String(lng));
      fd.append('category_hint', category);
      fd.append('notes', `${title} ${description}`.trim());
      const res = await apiRequest<PreviewResult>('/api/issues/analyze-preview', {
        method: 'POST',
        body: fd,
      });
      setPreviewResult(res);
      if (!ward || ward === 'Koramangala') {
        setWard(res.ward_inferred);
      }
      if (!description) {
        setDescription(res.analysis.generated_description);
      }
      if (!title) {
        setTitle(`${res.analysis.detected_category}: ${res.analysis.detected_subcategory}`);
      }
    } catch (e: any) {
      setBanner({ type: 'err', text: e.message || 'Analysis failed.' });
    } finally {
      setAnalyzing(false);
    }
  };

  const handleVoiceToggle = () => {
    if (listening) {
      recognitionRef.current?.stop?.();
      setListening(false);
      return;
    }
    const SpeechRec =
      (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!SpeechRec) {
      setVoiceNote(tCitizen(lang, 'voiceUnsupported'));
      return;
    }
    setVoiceNote(null);
    const recognition = new SpeechRec();
    const locale = LANGUAGE_OPTIONS.find((l) => l.code === lang)?.speechLocale || 'en-IN';
    recognition.lang = locale;
    recognition.continuous = true;
    recognition.interimResults = false;
    recognition.onresult = (event: any) => {
      let transcript = '';
      for (let i = event.resultIndex; i < event.results.length; i++) {
        if (event.results[i].isFinal) {
          transcript += event.results[i][0].transcript + ' ';
        }
      }
      const clean = transcript.trim();
      if (clean) {
        setDescription((prev) => (prev.trim() ? `${prev.trim()} ${clean}` : clean));
      }
    };
    recognition.onerror = () => {
      setListening(false);
      setVoiceNote(tCitizen(lang, 'voiceUnsupported'));
    };
    recognition.onend = () => {
      setListening(false);
    };
    recognitionRef.current = recognition;
    try {
      recognition.start();
      setListening(true);
    } catch {
      setListening(false);
      setVoiceNote(tCitizen(lang, 'voiceUnsupported'));
    }
  };

  const handleFollowToggle = async (iss: CivicIssueSummary, e: React.MouseEvent) => {
    e.stopPropagation();
    setFollowBusyId(iss.id);
    setBanner(null);
    try {
      if (iss.is_following) {
        const res = await apiRequest<{ message: string }>(`/api/issues/${iss.id}/follow`, {
          method: 'DELETE',
        });
        setBanner({ type: 'ok', text: res.message });
      } else {
        const res = await apiRequest<{ message: string }>(`/api/issues/${iss.id}/follow`, {
          method: 'POST',
        });
        setBanner({ type: 'ok', text: res.message });
      }
      await loadDashboard();
    } catch (err: any) {
      setBanner({ type: 'err', text: err.message || 'Could not update follow status.' });
    } finally {
      setFollowBusyId(null);
    }
  };

  const handleTranslateIssueCard = async (iss: CivicIssueSummary, e: React.MouseEvent) => {
    e.stopPropagation();
    if (lang === 'en') return;
    setTranslatingId(iss.id);
    try {
      const res = await apiRequest<{ translated_text: string; disclosure: string }>('/api/translate', {
        method: 'POST',
        body: JSON.stringify({ text: iss.description, target_language: lang }),
      });
      setTranslatedMap((prev) => ({
        ...prev,
        [iss.id]: { text: res.translated_text, disclosure: res.disclosure },
      }));
    } catch {
      setTranslatedMap((prev) => ({
        ...prev,
        [iss.id]: {
          text: iss.description,
          disclosure: 'Translation service unavailable; showing original description.',
        },
      }));
    } finally {
      setTranslatingId(null);
    }
  };

  // Smart Report Completeness Checker (Feature 2)
  const hasPhoto = Boolean(file);
  const hasCoords = Number.isFinite(lat) && Number.isFinite(lng) && !(lat === 0 && lng === 0);
  const hasAddressDetails = Boolean(ward.trim() && address.trim());
  const hasStrongLocation = hasCoords && hasAddressDetails;
  const hasDetailedDescription = description.trim().length >= 20;
  const completenessScore = [hasPhoto, hasStrongLocation, hasDetailedDescription].filter(Boolean).length;

  const handleSubmitReport = async (linkToMasterId?: string) => {
    if (!file) {
      setBanner({ type: 'err', text: 'Photograph is required to submit a civic report.' });
      return;
    }
    setSubmitting(true);
    setBanner(null);
    try {
      const fd = new FormData();
      fd.append('image', file);
      fd.append('latitude', String(lat));
      fd.append('longitude', String(lng));
      fd.append('title', title);
      fd.append('description', description);
      fd.append('category', category);
      fd.append('address', address);
      fd.append('ward', ward);
      fd.append('location_corrected_manually', String(manualCorrected));
      if (linkToMasterId) {
        fd.append('link_to_master_id', linkToMasterId);
      }
      const res = await apiRequest<{ message: string; issue: CivicIssueDetail }>('/api/issues', {
        method: 'POST',
        body: fd,
      });
      setBanner({ type: 'ok', text: res.message });
      setFile(null);
      setLocalPreview(null);
      setPreviewResult(null);
      setTitle('');
      setDescription('');
      setActiveTab('overview');
      await loadDashboard();
    } catch (e: any) {
      setBanner({ type: 'err', text: e.message || 'Submission failed.' });
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-sand-ivory py-8 px-4 sm:px-6">
      <div className="max-w-7xl mx-auto space-y-6">
        {/* Top Greeting, Language Switcher & Action Bar */}
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <span className="text-xs font-bold uppercase tracking-wider text-teal-primary">
              {tCitizen(lang, 'portalTag')} · {user.ward || 'Bengaluru'}
            </span>
            <h1 className="font-display text-3xl sm:text-4xl text-teal-deep">
              {tCitizen(lang, 'welcome')}, {user.full_name}
            </h1>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {/* Accessible Multilingual Selector */}
            <div className="inline-flex items-center gap-1 bg-white border border-sand-base rounded-xl p-1 shadow-sm">
              <Languages className="w-3.5 h-3.5 text-teal-primary ml-1.5 mr-0.5" />
              {LANGUAGE_OPTIONS.map((opt) => (
                <button
                  key={opt.code}
                  type="button"
                  onClick={() => setLang(opt.code)}
                  className={`px-2.5 py-1 rounded-lg text-[11px] font-semibold transition ${
                    lang === opt.code
                      ? 'bg-teal-deep text-sand-ivory'
                      : 'text-civic-text hover:bg-sand-warm'
                  }`}
                >
                  {opt.code === 'en' ? 'EN' : opt.code === 'kn' ? 'ಕನ್ನಡ' : 'हिन्दी'}
                </button>
              ))}
            </div>

            <button
              onClick={() => setActiveTab('overview')}
              className={`px-4 py-2 rounded-xl text-xs font-semibold border transition ${
                activeTab === 'overview'
                  ? 'bg-teal-deep text-sand-ivory border-teal-deep'
                  : 'bg-white text-civic-text border-sand-base'
              }`}
            >
              {tCitizen(lang, 'tabOverview')}
            </button>
            <button
              onClick={() => setActiveTab('followed')}
              className={`px-4 py-2 rounded-xl text-xs font-semibold border transition inline-flex items-center gap-1.5 ${
                activeTab === 'followed'
                  ? 'bg-teal-deep text-sand-ivory border-teal-deep'
                  : 'bg-white text-civic-text border-sand-base'
              }`}
            >
              <BellRing className="w-3.5 h-3.5" />
              {tCitizen(lang, 'tabFollowed')} ({followedIssues.length})
            </button>
            <button
              onClick={() => setActiveTab('nearby')}
              className={`px-4 py-2 rounded-xl text-xs font-semibold border transition ${
                activeTab === 'nearby'
                  ? 'bg-teal-deep text-sand-ivory border-teal-deep'
                  : 'bg-white text-civic-text border-sand-base'
              }`}
            >
              {tCitizen(lang, 'tabNearby')} ({nearbyIssues.length})
            </button>
            <button
              onClick={() => setActiveTab('report')}
              className="px-4 py-2.5 rounded-xl text-xs font-semibold bg-civic-terracotta text-white hover:bg-civic-terracottaDark transition inline-flex items-center gap-1.5 shadow-sm"
            >
              <FilePlus2 className="w-4 h-4" /> {tCitizen(lang, 'tabReport')}
            </button>
          </div>
        </div>

        {banner && (
          <div
            className={`p-3.5 rounded-2xl text-sm font-medium border ${
              banner.type === 'ok'
                ? 'bg-emerald-50 border-emerald-300 text-emerald-900'
                : 'bg-civic-terracotta/15 border-civic-terracotta text-civic-terracottaDark'
            }`}
          >
            {banner.text}
          </div>
        )}

        {/* Overview KPIs */}
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          <MetricCard label={tCitizen(lang, 'kpiTotal')} value={total} icon={<FilePlus2 className="w-5 h-5" />} accent="teal" />
          <MetricCard label={tCitizen(lang, 'kpiPending')} value={pending} icon={<Clock className="w-5 h-5" />} accent="sand" />
          <MetricCard label={tCitizen(lang, 'kpiProgress')} value={inProgress} icon={<AlertTriangle className="w-5 h-5" />} accent="terracotta" />
          <MetricCard label={tCitizen(lang, 'kpiResolved')} value={resolved} icon={<CheckCircle2 className="w-5 h-5" />} accent="deep" />
        </div>

        {activeTab === 'report' && (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
            {/* Left: Form */}
            <div className="lg:col-span-6 bg-white rounded-3xl p-6 border border-sand-base/70 shadow-card space-y-5">
              <div className="flex items-center justify-between">
                <h2 className="text-lg font-bold text-teal-deep">{tCitizen(lang, 'formTitle')}</h2>
                <span className="text-[11px] font-mono text-civic-muted bg-sand-ivory px-2.5 py-1 rounded-lg">
                  Timestamp: {reportTimestamp}
                </span>
              </div>

              {/* Photo Upload */}
              <div>
                <label className="block text-xs font-semibold text-civic-text mb-1.5">
                  {tCitizen(lang, 'stepPhoto')}
                </label>
                <label className="flex flex-col items-center justify-center border-2 border-dashed border-sand-base rounded-2xl p-5 bg-sand-ivory/50 cursor-pointer hover:border-teal-primary transition">
                  {localPreview ? (
                    <img
                      src={localPreview}
                      alt="Upload preview"
                      className="max-h-48 rounded-xl object-contain"
                    />
                  ) : (
                    <>
                      <Camera className="w-8 h-8 text-teal-primary mb-2" />
                      <span className="text-xs font-semibold text-teal-deep">
                        {tCitizen(lang, 'photoHintTitle')}
                      </span>
                      <span className="text-[11px] text-civic-muted mt-0.5">
                        {tCitizen(lang, 'photoHintSub')}
                      </span>
                    </>
                  )}
                  <input
                    type="file"
                    accept="image/jpeg,image/png,image/webp"
                    onChange={(e) => handleFileChange(e.target.files?.[0] || null)}
                    className="hidden"
                  />
                </label>
              </div>

              {/* GPS & Manual Location */}
              <div className="space-y-3 bg-sand-ivory p-4 rounded-2xl border border-sand-light">
                <div className="flex items-center justify-between">
                  <label className="text-xs font-semibold text-teal-deep inline-flex items-center gap-1.5">
                    <MapPin className="w-3.5 h-3.5" /> {tCitizen(lang, 'stepLocation')}
                  </label>
                  <button
                    type="button"
                    onClick={handleUseBrowserGPS}
                    className="px-3 py-1 rounded-lg bg-teal-deep text-sand-ivory text-[11px] font-semibold inline-flex items-center gap-1"
                  >
                    <Crosshair className="w-3 h-3" /> {tCitizen(lang, 'captureGps')}
                  </button>
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <span className="text-[11px] text-civic-muted">{tCitizen(lang, 'latitude')}</span>
                    <input
                      type="number"
                      step="0.000001"
                      value={lat}
                      onChange={(e) => {
                        setLat(Number(e.target.value));
                        setManualCorrected(true);
                      }}
                      className="w-full rounded-xl border border-sand-base bg-white px-3 py-1.5 text-xs font-mono"
                    />
                  </div>
                  <div>
                    <span className="text-[11px] text-civic-muted">{tCitizen(lang, 'longitude')}</span>
                    <input
                      type="number"
                      step="0.000001"
                      value={lng}
                      onChange={(e) => {
                        setLng(Number(e.target.value));
                        setManualCorrected(true);
                      }}
                      className="w-full rounded-xl border border-sand-base bg-white px-3 py-1.5 text-xs font-mono"
                    />
                  </div>
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <input
                    placeholder={tCitizen(lang, 'wardPlaceholder')}
                    value={ward}
                    onChange={(e) => {
                      setWard(e.target.value);
                      setManualCorrected(true);
                    }}
                    className="rounded-xl border border-sand-base bg-white px-3 py-1.5 text-xs"
                  />
                  <input
                    placeholder={tCitizen(lang, 'addressPlaceholder')}
                    value={address}
                    onChange={(e) => {
                      setAddress(e.target.value);
                      setManualCorrected(true);
                    }}
                    className="rounded-xl border border-sand-base bg-white px-3 py-1.5 text-xs"
                  />
                </div>
              </div>

              {/* Category & Details */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold text-civic-text mb-1">
                    {tCitizen(lang, 'stepCategory')}
                  </label>
                  <select
                    value={category}
                    onChange={(e) => setCategory(e.target.value)}
                    className="w-full rounded-xl border border-sand-base bg-white px-3 py-2 text-xs font-medium"
                  >
                    <option value="AUTO">{tCategory(lang, 'AUTO')}</option>
                    {CATEGORIES.filter((c) => c !== 'AUTO').map((c) => (
                      <option key={c} value={c}>
                        {tCategory(lang, c)}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-semibold text-civic-text mb-1">
                    {tCitizen(lang, 'shortTitle')}
                  </label>
                  <input
                    value={title}
                    onChange={(e) => setTitle(e.target.value)}
                    placeholder={tCitizen(lang, 'shortTitlePlaceholder')}
                    className="w-full rounded-xl border border-sand-base bg-white px-3 py-2 text-xs"
                  />
                </div>
              </div>

              <div>
                <div className="flex flex-wrap items-center justify-between gap-2 mb-1">
                  <label className="block text-xs font-semibold text-civic-text">
                    {tCitizen(lang, 'descriptionLabel')}
                  </label>
                  <button
                    type="button"
                    onClick={handleVoiceToggle}
                    className={`px-3 py-1 rounded-xl text-[11px] font-bold inline-flex items-center gap-1.5 border transition ${
                      listening
                        ? 'bg-civic-terracotta text-white border-civic-terracotta animate-pulse'
                        : 'bg-teal-mist text-teal-deep border-teal-primary/30 hover:bg-teal-primary hover:text-white'
                    }`}
                  >
                    {listening ? (
                      <>
                        <MicOff className="w-3.5 h-3.5" /> {tCitizen(lang, 'voiceStop')}
                      </>
                    ) : (
                      <>
                        <Mic className="w-3.5 h-3.5" /> {tCitizen(lang, 'voiceStart')}
                      </>
                    )}
                  </button>
                </div>
                {listening && (
                  <p className="text-[11px] font-semibold text-civic-terracottaDark mb-1.5">
                    {tCitizen(lang, 'voiceListening')}
                  </p>
                )}
                {voiceNote && (
                  <p className="text-[11px] text-amber-900 bg-amber-50 border border-amber-200 rounded-lg px-2.5 py-1.5 mb-1.5">
                    {voiceNote}
                  </p>
                )}
                <textarea
                  rows={3}
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  placeholder={tCitizen(lang, 'descriptionPlaceholder')}
                  className="w-full rounded-xl border border-sand-base bg-white px-3 py-2 text-xs"
                />
              </div>

              {/* Smart Report Completeness Checker (Feature 2) */}
              <div className="rounded-2xl bg-sand-ivory border border-sand-base/80 p-3.5 space-y-2">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-bold text-teal-deep inline-flex items-center gap-1.5">
                    <ClipboardCheck className="w-4 h-4 text-teal-primary" />
                    {tCitizen(lang, 'completenessTitle')}
                  </span>
                  <span
                    className={`px-2 py-0.5 rounded-full text-[11px] font-bold ${
                      completenessScore === 3
                        ? 'bg-emerald-100 text-emerald-900'
                        : 'bg-amber-100 text-amber-900'
                    }`}
                  >
                    {completenessScore}/3 ·{' '}
                    {completenessScore === 3
                      ? tCitizen(lang, 'completenessReady')
                      : tCitizen(lang, 'completenessIncomplete')}
                  </span>
                </div>
                <div className="h-1.5 rounded-full bg-sand-light overflow-hidden">
                  <div
                    className={`h-full rounded-full transition-all duration-300 ${
                      completenessScore === 3 ? 'bg-civic-emerald' : 'bg-civic-amber'
                    }`}
                    style={{ width: `${(completenessScore / 3) * 100}%` }}
                  />
                </div>
                <ul className="space-y-1 text-[11px] text-civic-text">
                  <li className="flex items-start gap-1.5">
                    <span className={hasPhoto ? 'text-civic-emerald font-bold' : 'text-civic-terracottaDark font-bold'}>
                      {hasPhoto ? '✓' : '○'}
                    </span>
                    <span>{hasPhoto ? tCitizen(lang, 'checkPhotoOk') : tCitizen(lang, 'checkPhotoMissing')}</span>
                  </li>
                  <li className="flex items-start gap-1.5">
                    <span className={hasStrongLocation ? 'text-civic-emerald font-bold' : 'text-amber-700 font-bold'}>
                      {hasStrongLocation ? '✓' : '○'}
                    </span>
                    <span>{hasStrongLocation ? tCitizen(lang, 'checkLocationOk') : tCitizen(lang, 'checkLocationWeak')}</span>
                  </li>
                  <li className="flex items-start gap-1.5">
                    <span className={hasDetailedDescription ? 'text-civic-emerald font-bold' : 'text-amber-700 font-bold'}>
                      {hasDetailedDescription ? '✓' : '○'}
                    </span>
                    <span>{hasDetailedDescription ? tCitizen(lang, 'checkDescOk') : tCitizen(lang, 'checkDescMissing')}</span>
                  </li>
                </ul>
              </div>

              <div className="flex flex-wrap gap-3 pt-1">
                <button
                  type="button"
                  onClick={handleAnalyzePreview}
                  disabled={analyzing || !file}
                  className="px-4 py-2.5 rounded-xl bg-sand-light text-teal-deep border border-sand-dark/40 text-xs font-bold inline-flex items-center gap-1.5 hover:bg-sand-base/60 disabled:opacity-50"
                >
                  <Sparkles className="w-4 h-4 text-teal-primary" />
                  {analyzing ? tCitizen(lang, 'analyzingBtn') : tCitizen(lang, 'analyzeBtn')}
                </button>
                <button
                  type="button"
                  onClick={() => handleSubmitReport()}
                  disabled={submitting || !file}
                  className="flex-1 px-5 py-2.5 rounded-xl bg-teal-deep text-sand-ivory text-xs font-bold hover:bg-teal-primary transition disabled:opacity-50"
                >
                  {submitting ? tCitizen(lang, 'submittingBtn') : tCitizen(lang, 'submitBtn')}
                </button>
              </div>
            </div>

            {/* Right: Map Pin + Live AI & Duplicate Preview */}
            <div className="lg:col-span-6 space-y-5">
              <div className="bg-white rounded-3xl p-4 border border-sand-base/70 shadow-card space-y-2">
                <p className="text-xs font-semibold text-teal-deep">
                  {tCitizen(lang, 'mapHelp')}
                </p>
                <CivicMap
                  issues={nearbyIssues}
                  amenities={amenities}
                  selectableLocation={{ lat, lng }}
                  onSelectLocation={(newLat, newLng) => {
                    setLat(newLat);
                    setLng(newLng);
                    setManualCorrected(true);
                  }}
                  height="280px"
                />
              </div>

              {previewResult && (
                <div className="bg-white rounded-3xl p-5 border border-teal-primary/30 shadow-civic space-y-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="font-bold text-teal-deep text-sm inline-flex items-center gap-1.5">
                      <Sparkles className="w-4 h-4 text-teal-primary" /> AI Image Analysis Preview
                    </h3>
                    <AIAdapterBadge
                      isSimulated={previewResult.analysis.is_simulated}
                      adapterName={previewResult.analysis.adapter_name}
                    />
                  </div>
                  <div className="grid grid-cols-3 gap-2 text-xs">
                    <div className="bg-sand-ivory p-2.5 rounded-xl">
                      <span className="text-civic-muted block">Category</span>
                      <span className="font-bold text-teal-deep">
                        {previewResult.analysis.detected_category}
                      </span>
                    </div>
                    <div className="bg-sand-ivory p-2.5 rounded-xl">
                      <span className="text-civic-muted block">Severity</span>
                      <span className="font-bold text-civic-terracottaDark">
                        {previewResult.analysis.estimated_severity}
                      </span>
                    </div>
                    <div className="bg-sand-ivory p-2.5 rounded-xl">
                      <span className="text-civic-muted block">Confidence</span>
                      <span className="font-bold">
                        {(previewResult.analysis.confidence_score * 100).toFixed(1)}%
                      </span>
                    </div>
                  </div>
                  <p className="text-xs text-civic-text">
                    {previewResult.analysis.generated_description}
                  </p>
                  <p className="text-[11px] text-civic-muted bg-sand-warm/70 p-2 rounded-lg">
                    {previewResult.analysis.model_disclosure}
                  </p>

                  {/* Duplicate Detection Results */}
                  <div className="pt-2 border-t border-sand-light space-y-2.5">
                    <h4 className="font-bold text-teal-deep text-xs uppercase tracking-wider inline-flex items-center gap-1.5">
                      <Layers className="w-3.5 h-3.5 text-teal-primary" /> Nearby Duplicate Detection ({previewResult.duplicate_candidates.length})
                    </h4>
                    {previewResult.duplicate_candidates.length === 0 ? (
                      <p className="text-xs text-emerald-800 bg-emerald-50 p-2.5 rounded-xl">
                        No existing master issues within 120m. Safe to submit as a new complaint.
                      </p>
                    ) : (
                      previewResult.duplicate_candidates.map((cand) => (
                        <div
                          key={cand.master_issue_id}
                          className={`p-3 rounded-2xl border text-xs space-y-2 ${
                            cand.classification === 'likely_duplicate'
                              ? 'bg-amber-50 border-amber-300'
                              : 'bg-sand-ivory border-sand-base'
                          }`}
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-mono font-bold text-teal-deep">
                              {cand.complaint_code} · {cand.distance_meters}m away
                            </span>
                            <span className="px-2 py-0.5 rounded bg-white border border-sand-base font-semibold">
                              {cand.classification === 'likely_duplicate'
                                ? 'Likely Same Issue'
                                : cand.classification === 'uncertain_review'
                                ? 'Possible Match'
                                : 'Nearby Distinct Issue'}
                            </span>
                          </div>
                          <p className="font-semibold text-civic-text">{cand.title}</p>
                          <p className="text-civic-muted">{cand.rationale}</p>
                          <div className="flex items-center justify-between text-[11px]">
                            <span>
                              Confirmations: <strong>{cand.supporting_count}</strong> · Visual Similarity:{' '}
                              <strong>{(cand.visual_similarity * 100).toFixed(0)}%</strong>
                            </span>
                            {cand.classification !== 'nearby_distinct' && (
                              <button
                                type="button"
                                onClick={() => handleSubmitReport(cand.master_issue_id)}
                                className="px-3 py-1.5 rounded-lg bg-teal-deep text-sand-ivory font-semibold hover:bg-teal-primary"
                              >
                                Link as Confirmation (+1)
                              </button>
                            )}
                          </div>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              )}
            </div>
          </div>
        )}

        {activeTab === 'overview' && (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
            <div className="lg:col-span-6 space-y-4">
              <h2 className="font-bold text-teal-deep text-base">
                {tCitizen(lang, 'myReportsHeading')}
              </h2>
              {myIssues.length === 0 ? (
                <EmptyState
                  title="No complaints submitted yet"
                  description="Photograph a pothole, broken streetlight, or garbage dump to get started."
                  action={
                    <button
                      onClick={() => setActiveTab('report')}
                      className="px-4 py-2 rounded-xl bg-teal-deep text-sand-ivory text-xs font-semibold"
                    >
                      {tCitizen(lang, 'tabReport')}
                    </button>
                  }
                />
              ) : (
                <div className="space-y-3">
                  {myIssues.map((iss) => (
                    <div
                      key={iss.id}
                      onClick={() => openDetail(iss.id)}
                      className="bg-white rounded-2xl p-4 border border-sand-light shadow-card hover:shadow-civic cursor-pointer transition flex gap-4"
                    >
                      {iss.thumbnail_url && (
                        <img
                          src={resolveMediaUrl(iss.thumbnail_url)}
                          alt={iss.title}
                          className="w-24 h-24 rounded-xl object-cover shrink-0 border border-sand-light"
                        />
                      )}
                      <div className="flex-1 min-w-0 space-y-1.5">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-mono text-xs font-semibold text-teal-primary">
                            {iss.complaint_code}
                          </span>
                          <StatusBadge status={iss.status} />
                        </div>
                        <h3 className="font-bold text-teal-deep text-sm truncate">{iss.title}</h3>
                        <p className="text-xs text-civic-muted">
                          {iss.ward} · {tCategory(lang, iss.category)} · {new Date(iss.created_at).toLocaleDateString()}
                        </p>
                        {lang !== 'en' && (
                          <div className="pt-0.5">
                            {translatedMap[iss.id] ? (
                              <div className="text-[11px] bg-teal-mist/50 border border-teal-primary/20 rounded-lg p-2 space-y-0.5">
                                <p className="text-teal-deep">{translatedMap[iss.id].text}</p>
                                <p className="text-[10px] text-civic-muted">{translatedMap[iss.id].disclosure}</p>
                              </div>
                            ) : (
                              <button
                                type="button"
                                disabled={translatingId === iss.id}
                                onClick={(e) => handleTranslateIssueCard(iss, e)}
                                className="text-[11px] font-semibold text-teal-primary hover:underline inline-flex items-center gap-1"
                              >
                                <Languages className="w-3 h-3" />
                                {translatingId === iss.id ? tCitizen(lang, 'translating') : tCitizen(lang, 'translateLabel')}
                              </button>
                            )}
                          </div>
                        )}
                        <div className="flex flex-wrap items-center gap-2 pt-1">
                          <PriorityBadge
                            level={iss.priority?.priority_level}
                            score={iss.priority?.total_score}
                          />
                          {iss.estimated_resolution_at && (
                            <span className="text-[11px] text-teal-deep font-medium">
                              ETA: {new Date(iss.estimated_resolution_at).toLocaleDateString()}
                            </span>
                          )}
                          {iss.status === 'Completion Evidence Submitted' && (
                            <span className="text-[11px] font-bold text-civic-terracottaDark underline">
                              Action: Verify Repair →
                            </span>
                          )}
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="lg:col-span-6 space-y-3">
              <h2 className="font-bold text-teal-deep text-base">{tCitizen(lang, 'mapHeading')}</h2>
              <CivicMap
                issues={[...myIssues, ...nearbyIssues.filter((n) => !myIssues.some((m) => m.id === n.id))]}
                amenities={amenities}
                height="480px"
                onSelectIssue={openDetail}
              />
            </div>
          </div>
        )}

        {activeTab === 'followed' && (
          <div className="space-y-4">
            <h2 className="font-bold text-teal-deep text-base flex items-center gap-2">
              <BellRing className="w-4 h-4 text-teal-primary" />
              {tCitizen(lang, 'followedHeading')}
            </h2>
            {followedIssues.length === 0 ? (
              <EmptyState
                title={tCitizen(lang, 'followedEmptyTitle')}
                description={tCitizen(lang, 'followedEmptyDesc')}
                action={
                  <button
                    onClick={() => setActiveTab('nearby')}
                    className="px-4 py-2 rounded-xl bg-teal-deep text-sand-ivory text-xs font-semibold"
                  >
                    {tCitizen(lang, 'tabNearby')}
                  </button>
                }
              />
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
                {followedIssues.map((iss) => (
                  <div
                    key={iss.id}
                    onClick={() => openDetail(iss.id)}
                    className="bg-white rounded-2xl p-4 border border-teal-primary/30 shadow-card hover:shadow-civic cursor-pointer space-y-2.5 flex flex-col justify-between"
                  >
                    <div className="space-y-2">
                      <div className="flex items-center justify-between text-xs">
                        <span className="font-mono font-semibold text-teal-primary">{iss.complaint_code}</span>
                        <StatusBadge status={iss.status} />
                      </div>
                      <h3 className="font-bold text-teal-deep text-sm">{iss.title}</h3>
                      <p className="text-xs text-civic-muted">
                        {iss.ward} · {tCategory(lang, iss.category)}
                      </p>
                      {lang !== 'en' && (
                        translatedMap[iss.id] ? (
                          <p className="text-[11px] bg-teal-mist/50 p-2 rounded-lg text-teal-deep">
                            {translatedMap[iss.id].text}
                          </p>
                        ) : (
                          <button
                            type="button"
                            onClick={(e) => handleTranslateIssueCard(iss, e)}
                            className="text-[11px] text-teal-primary font-semibold hover:underline inline-flex items-center gap-1"
                          >
                            <Languages className="w-3 h-3" /> {tCitizen(lang, 'translateLabel')}
                          </button>
                        )
                      )}
                    </div>
                    <div className="flex items-center justify-between pt-2 border-t border-sand-light">
                      <PriorityBadge level={iss.priority?.priority_level} score={iss.priority?.total_score} />
                      <button
                        type="button"
                        disabled={followBusyId === iss.id}
                        onClick={(e) => handleFollowToggle(iss, e)}
                        className="px-3 py-1 rounded-lg bg-teal-deep text-sand-ivory text-[11px] font-semibold inline-flex items-center gap-1"
                      >
                        <BellRing className="w-3 h-3" /> {tCitizen(lang, 'followingBtn')} ({iss.follower_count ?? 1})
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {activeTab === 'nearby' && (
          <div className="space-y-4">
            <h2 className="font-bold text-teal-deep text-base">
              {tCitizen(lang, 'nearbyHeading')}
            </h2>
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
              {nearbyIssues.map((iss) => (
                <div
                  key={iss.id}
                  onClick={() => openDetail(iss.id)}
                  className="bg-white rounded-2xl p-4 border border-sand-light shadow-card hover:shadow-civic cursor-pointer space-y-2.5 flex flex-col justify-between"
                >
                  <div className="space-y-2">
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-mono font-semibold text-teal-primary">{iss.complaint_code}</span>
                      {typeof iss.distance_meters === 'number' && (
                        <span className="text-civic-muted">{iss.distance_meters.toFixed(0)}m away</span>
                      )}
                    </div>
                    <h3 className="font-bold text-teal-deep text-sm">{iss.title}</h3>
                    <p className="text-xs text-civic-muted">
                      {iss.ward} · {tCategory(lang, iss.category)}
                    </p>
                  </div>
                  <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-sand-light">
                    <StatusBadge status={iss.status} />
                    <div className="flex items-center gap-2">
                      <span className="inline-flex items-center gap-1 text-xs font-semibold text-civic-text">
                        <Users className="w-3.5 h-3.5 text-teal-primary" /> {iss.supporting_count}
                      </span>
                      {iss.verification_status === 'Verified' && (
                        <button
                          type="button"
                          disabled={followBusyId === iss.id}
                          onClick={(e) => handleFollowToggle(iss, e)}
                          className={`px-2.5 py-1 rounded-lg text-[11px] font-bold border inline-flex items-center gap-1 transition ${
                            iss.is_following
                              ? 'bg-teal-deep text-sand-ivory border-teal-deep'
                              : 'bg-teal-mist text-teal-deep border-teal-primary/30 hover:bg-teal-primary hover:text-white'
                          }`}
                        >
                          {iss.is_following ? (
                            <>
                              <BellRing className="w-3 h-3" /> {tCitizen(lang, 'followingBtn')}
                            </>
                          ) : (
                            <>
                              <BellPlus className="w-3 h-3" /> {tCitizen(lang, 'followBtn')}
                            </>
                          )}
                        </button>
                      )}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      {selectedDetail && (
        <IssueDetailModal
          issue={selectedDetail}
          role="citizen"
          language={lang}
          onClose={() => setSelectedDetail(null)}
          onUpdated={() => {
            openDetail(selectedDetail.id);
            loadDashboard();
          }}
        />
      )}
    </div>
  );
};
