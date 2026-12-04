import React, { useEffect, useRef } from 'react';
import L from 'leaflet';
import { AmenityItem, CivicIssueSummary } from '../types';

interface CivicMapProps {
  issues: CivicIssueSummary[];
  amenities?: AmenityItem[];
  showAmenities?: boolean;
  showHeatmap?: boolean;
  height?: string;
  selectableLocation?: { lat: number; lng: number } | null;
  onSelectLocation?: (lat: number, lng: number) => void;
  onSelectIssue?: (issueId: string) => void;
  center?: [number, number];
  zoom?: number;
}

const PRIORITY_COLORS: Record<string, string> = {
  Critical: '#C77B60',
  High: '#D97706',
  Medium: '#247A70',
  Low: '#64748B',
};

const CATEGORY_SHORT: Record<string, string> = {
  'Road Damage': 'RD',
  'Garbage Accumulation': 'GB',
  'Waterlogging & Flooding': 'WL',
  'Broken Streetlights': 'SL',
  'Damaged Drainage': 'DR',
  'Water Leakage': 'WT',
  'Broken Footpaths': 'FP',
  'Fallen Trees': 'TR',
  'Public Sanitation': 'SN',
  'Other Civic Infrastructure': 'OT',
};

export const CivicMap: React.FC<CivicMapProps> = ({
  issues,
  amenities = [],
  showAmenities = true,
  showHeatmap = false,
  height = '440px',
  selectableLocation = null,
  onSelectLocation,
  onSelectIssue,
  center = [12.953, 77.628],
  zoom = 12,
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const layerGroupRef = useRef<L.LayerGroup | null>(null);
  const pickerMarkerRef = useRef<L.Marker | null>(null);

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const map = L.map(containerRef.current, {
      center,
      zoom,
      zoomControl: true,
    });

    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '&copy; OpenStreetMap contributors',
      maxZoom: 19,
    }).addTo(map);

    layerGroupRef.current = L.layerGroup().addTo(map);
    mapRef.current = map;

    return () => {
      map.remove();
      mapRef.current = null;
      layerGroupRef.current = null;
      pickerMarkerRef.current = null;
    };
  }, []);

  // Handle click-to-select GPS coordinates when enabled
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !onSelectLocation) return;

    const handler = (e: L.LeafletMouseEvent) => {
      onSelectLocation(Number(e.latlng.lat.toFixed(6)), Number(e.latlng.lng.toFixed(6)));
    };
    map.on('click', handler);
    return () => {
      map.off('click', handler);
    };
  }, [onSelectLocation]);

  // Update picker pin marker
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    if (pickerMarkerRef.current) {
      pickerMarkerRef.current.remove();
      pickerMarkerRef.current = null;
    }
    if (selectableLocation) {
      const pinIcon = L.divIcon({
        className: 'custom-picker-pin',
        html: `<div style="width:24px;height:24px;border-radius:50%;background:#174F4B;border:3px solid #F8F6F0;box-shadow:0 3px 10px rgba(0,0,0,0.35);"></div>`,
        iconSize: [24, 24],
        iconAnchor: [12, 12],
      });
      pickerMarkerRef.current = L.marker([selectableLocation.lat, selectableLocation.lng], {
        icon: pinIcon,
      })
        .addTo(map)
        .bindPopup('Selected Report Location');
    }
  }, [selectableLocation]);

  // Render issues, heatmap circles, and amenities
  useEffect(() => {
    const group = layerGroupRef.current;
    if (!group) return;
    group.clearLayers();

    // 1. Optional Civic Risk Heatmap (density circles for unresolved issues)
    if (showHeatmap) {
      issues
        .filter((iss) => iss.status !== 'Resolved' && iss.status !== 'Rejected')
        .forEach((iss) => {
          const score = iss.priority?.total_score ?? 50;
          const radius = 320 + score * 5;
          const color = score >= 75 ? '#C77B60' : score >= 55 ? '#D97706' : '#247A70';
          L.circle([iss.latitude, iss.longitude], {
            radius,
            color: 'transparent',
            fillColor: color,
            fillOpacity: 0.22,
          }).addTo(group);
        });
    }

    // 2. Schools, Hospitals, Transit reference layer
    if (showAmenities) {
      amenities.forEach((am) => {
        const badgeColor =
          am.amenity_type === 'hospital'
            ? '#B91C1C'
            : am.amenity_type === 'school'
            ? '#1D4ED8'
            : am.amenity_type === 'transit'
            ? '#7C3AED'
            : '#174F4B';
        const short =
          am.amenity_type === 'hospital'
            ? 'H'
            : am.amenity_type === 'school'
            ? 'S'
            : am.amenity_type === 'transit'
            ? 'T'
            : 'R';

        const icon = L.divIcon({
          className: 'amenity-marker',
          html: `<div style="width:22px;height:22px;border-radius:6px;background:#F8F6F0;border:2px solid ${badgeColor};color:${badgeColor};font-size:11px;font-weight:700;display:flex;align-items:center;justify-content:center;box-shadow:0 2px 6px rgba(0,0,0,0.18);">${short}</div>`,
          iconSize: [22, 22],
          iconAnchor: [11, 11],
        });

        L.marker([am.latitude, am.longitude], { icon })
          .bindPopup(
            `<div style="min-width:170px">
              <div style="font-size:11px;font-weight:700;text-transform:uppercase;color:${badgeColor}">${am.amenity_type}</div>
              <div style="font-weight:600;color:#263A38;margin-top:2px">${am.name}</div>
              <div style="font-size:11px;color:#5A6E6B;margin-top:4px">Source: ${am.source_name}</div>
            </div>`
          )
          .addTo(group);
      });
    }

    // 3. Civic Issues markers
    issues.forEach((iss) => {
      const pLevel = iss.priority?.priority_level || iss.severity || 'Medium';
      const color = iss.status === 'Resolved' ? '#2A7B62' : PRIORITY_COLORS[pLevel] || '#247A70';
      const code = CATEGORY_SHORT[iss.category] || 'CR';
      const ring = iss.supporting_count > 1 ? 'box-shadow:0 0 0 4px rgba(214,193,161,0.75), 0 3px 10px rgba(0,0,0,0.25);' : 'box-shadow:0 3px 10px rgba(0,0,0,0.25);';

      const icon = L.divIcon({
        className: 'issue-marker',
        html: `<div style="width:30px;height:30px;border-radius:50%;background:${color};border:2.5px solid #F8F6F0;color:#F8F6F0;font-size:10px;font-weight:800;display:flex;align-items:center;justify-content:center;${ring}">${code}</div>`,
        iconSize: [30, 30],
        iconAnchor: [15, 15],
      });

      const marker = L.marker([iss.latitude, iss.longitude], { icon }).addTo(group);

      const popupEl = document.createElement('div');
      popupEl.style.minWidth = '210px';
      popupEl.innerHTML = `
        <div style="font-size:11px;font-family:monospace;color:#5A6E6B">${iss.complaint_code} · ${iss.ward}</div>
        <div style="font-weight:700;color:#174F4B;margin:2px 0;font-size:13px">${iss.title}</div>
        <div style="font-size:11px;color:#263A38">${iss.category} · <b>${pLevel}</b> (${iss.priority?.total_score?.toFixed(0) ?? '-'})</div>
        <div style="font-size:11px;color:#5A6E6B;margin-top:2px">Status: ${iss.status} · Confirmations: ${iss.supporting_count}</div>
      `;

      if (onSelectIssue) {
        const btn = document.createElement('button');
        btn.textContent = 'Inspect Intelligence →';
        btn.style.cssText =
          'margin-top:8px;width:100%;padding:6px 10px;border-radius:8px;background:#174F4B;color:#F8F6F0;font-size:11px;font-weight:600;border:none;cursor:pointer;';
        btn.onclick = () => onSelectIssue(iss.id);
        popupEl.appendChild(btn);
      }
      marker.bindPopup(popupEl);
    });
  }, [issues, amenities, showAmenities, showHeatmap, onSelectIssue]);

  return (
    <div className="relative rounded-2xl overflow-hidden border border-sand-base/60 shadow-card bg-sand-warm">
      <div ref={containerRef} style={{ height, width: '100%' }} />
      <div className="absolute bottom-3 left-3 z-[400] bg-sand-ivory/95 backdrop-blur-sm border border-sand-base/70 rounded-xl px-3 py-2 text-[11px] flex flex-wrap items-center gap-3 shadow-sm">
        <span className="inline-flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-civic-terracotta inline-block" /> Critical</span>
        <span className="inline-flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-amber-600 inline-block" /> High</span>
        <span className="inline-flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-teal-primary inline-block" /> Medium</span>
        <span className="inline-flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-civic-emerald inline-block" /> Resolved</span>
        {showAmenities && (
          <>
            <span className="text-sand-dark">|</span>
            <span className="font-semibold text-red-700">H Hospital</span>
            <span className="font-semibold text-blue-700">S School</span>
            <span className="font-semibold text-violet-700">T Transit</span>
          </>
        )}
      </div>
    </div>
  );
};
