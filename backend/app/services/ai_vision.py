from abc import ABC, abstractmethod
import base64
from dataclasses import dataclass
import hashlib
import io
import json
from pathlib import Path
from typing import Optional
import uuid

import cv2
import httpx
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from app.config import settings

CIVIC_CATEGORIES = [
    "Road Damage",
    "Garbage Accumulation",
    "Waterlogging & Flooding",
    "Broken Streetlights",
    "Damaged Drainage",
    "Water Leakage",
    "Broken Footpaths",
    "Fallen Trees",
    "Public Sanitation",
    "Other Civic Infrastructure",
]

CATEGORY_DEFAULTS = {
    "Road Damage": {
        "subcategory": "Pothole",
        "visible_problem": "Damaged asphalt pavement with surface cavity",
        "description": "Visible road surface deterioration and pothole cavity posing hazard to two-wheelers and vehicular traffic.",
        "recommended_action": "Barricade damaged patch, clear loose aggregate, and perform hot-mix asphalt resurfacing.",
        "department_code": "ROADS",
    },
    "Garbage Accumulation": {
        "subcategory": "Uncollected Municipal Waste",
        "visible_problem": "Accumulated solid waste on public street margin",
        "description": "Unattended municipal solid waste pile causing sanitation risk and potential drain blockage.",
        "recommended_action": "Dispatch solid-waste collection crew, sanitize perimeter, and inspect bin capacity.",
        "department_code": "SWM",
    },
    "Waterlogging & Flooding": {
        "subcategory": "Stormwater Stagnation",
        "visible_problem": "Standing water pooling across roadway",
        "description": "Significant surface water stagnation impeding pedestrian and vehicular movement.",
        "recommended_action": "Deploy dewatering pump, clear nearby storm-water inlets, and inspect road camber.",
        "department_code": "STORMWATER",
    },
    "Broken Streetlights": {
        "subcategory": "Non-functional Luminaire",
        "visible_problem": "Darkened street lighting pole / damaged fixture",
        "description": "Public street lighting failure reducing nighttime visibility and pedestrian safety.",
        "recommended_action": "Inspect feeder circuit, replace LED luminaire or pole fuse, and verify dusk-to-dawn relay.",
        "department_code": "ELECTRICAL",
    },
    "Damaged Drainage": {
        "subcategory": "Open or Collapsed Drain",
        "visible_problem": "Exposed or damaged roadside drainage channel",
        "description": "Structural damage to roadside storm drain or missing slab cover creating fall and overflow hazards.",
        "recommended_action": "Install temporary safety barrier, desilt channel, and replace precast RCC drain slab.",
        "department_code": "STORMWATER",
    },
    "Water Leakage": {
        "subcategory": "Potable Pipe Leak",
        "visible_problem": "Pressurized water seepage along road or pavement",
        "description": "Continuous clean-water leakage indicating underground distribution pipe or joint failure.",
        "recommended_action": "Isolate distribution valve, excavate leak point, and seal or replace damaged pipe coupling.",
        "department_code": "WATER",
    },
    "Broken Footpaths": {
        "subcategory": "Uneven / Missing Pavers",
        "visible_problem": "Dislodged pedestrian footpath slabs",
        "description": "Broken or missing sidewalk paving stones forcing pedestrians onto active vehicle lanes.",
        "recommended_action": "Re-level sub-base sand bed and relay interlocking concrete footpath tiles.",
        "department_code": "ROADS",
    },
    "Fallen Trees": {
        "subcategory": "Obstructing Tree / Branch",
        "visible_problem": "Downed tree trunk or heavy branch across corridor",
        "description": "Fallen tree mass obstructing public right-of-way and potentially endangering overhead lines.",
        "recommended_action": "Coordinate forest/horticulture crew with chainsaw clearance and verify utility cable safety.",
        "department_code": "FOREST",
    },
    "Public Sanitation": {
        "subcategory": "Sanitation / Overflow Hazard",
        "visible_problem": "Unsanitary public facility or sewage overflow",
        "description": "Public hygiene hazard requiring immediate desludging, disinfectant wash, and inspection.",
        "recommended_action": "Dispatch sanitation jetting unit, disinfect area, and restore facility maintenance.",
        "department_code": "SWM",
    },
    "Other Civic Infrastructure": {
        "subcategory": "Damaged Public Asset",
        "visible_problem": "Damaged street furniture, signage, or barrier",
        "description": "General civic infrastructure wear or damage requiring field inspection.",
        "recommended_action": "Conduct on-site engineering inspection and schedule repair crew.",
        "department_code": "ROADS",
    },
}

ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}


@dataclass
class ImageFingerprint:
    sha256: str
    phash: str
    embedding: list[float]
    width: int
    height: int
    format_name: str
    mean_brightness: float
    color_std: float
    edge_density: float
    raw_signals: dict


@dataclass
class VisionAnalysisOutput:
    detected_category: str
    detected_subcategory: str
    visible_problem: str
    estimated_severity: str
    confidence_score: float
    generated_description: str
    recommended_action: str
    adapter_name: str
    is_simulated: bool
    model_disclosure: str
    raw_signals: dict


def validate_and_save_image(
    file_bytes: bytes,
    original_filename: str,
    upload_subdir: str = "issues",
) -> tuple[str, ImageFingerprint]:
    max_bytes = settings.MAX_UPLOAD_MB * 1024 * 1024
    if not file_bytes:
        raise ValueError("Uploaded image is empty.")
    if len(file_bytes) > max_bytes:
        raise ValueError(f"Image exceeds maximum allowed size of {settings.MAX_UPLOAD_MB} MB.")

    try:
        img = Image.open(io.BytesIO(file_bytes))
        img.verify()
        img = Image.open(io.BytesIO(file_bytes))
        img = ImageOps.exif_transpose(img)
    except (UnidentifiedImageError, Exception) as exc:
        raise ValueError("Invalid or corrupted image file. Supported formats: JPEG, PNG, WEBP.") from exc

    fmt = (img.format or "PNG").upper()
    if fmt not in ALLOWED_IMAGE_FORMATS:
        raise ValueError(f"Unsupported image format '{fmt}'. Use JPEG, PNG, or WEBP.")

    rgb_img = img.convert("RGB")
    width, height = rgb_img.size
    if width < 48 or height < 48:
        raise ValueError("Image resolution too small (minimum 48x48 pixels).")

    sha256 = hashlib.sha256(file_bytes).hexdigest()
    fingerprint = compute_image_fingerprint(rgb_img, sha256, fmt)

    ext = ".jpg" if fmt == "JPEG" else f".{fmt.lower()}"
    target_dir = settings.UPLOAD_DIR / upload_subdir
    target_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid.uuid4().hex[:14]}{ext}"
    out_path = target_dir / filename
    out_path.write_bytes(file_bytes)

    relative_url = f"/uploads/{upload_subdir}/{filename}"
    return relative_url, fingerprint


def compute_image_fingerprint(rgb_img: Image.Image, sha256: str, fmt: str) -> ImageFingerprint:
    width, height = rgb_img.size
    arr = np.asarray(rgb_img.resize((128, 128)), dtype=np.uint8)
    bgr = cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)

    # 1. Perceptual dHash (64-bit)
    small_gray = cv2.resize(gray, (9, 8), interpolation=cv2.INTER_AREA)
    diff = small_gray[:, 1:] > small_gray[:, :-1]
    bits = "".join("1" if b else "0" for b in diff.flatten())
    phash = f"{int(bits, 2):016x}"

    # 2. 64-dim visual embedding:
    # 2x2 spatial grid of 8-bin hue/saturation/value stats + edge gradient orientation histogram
    vec_parts: list[np.ndarray] = []
    for gy in range(2):
        for gx in range(2):
            cell_hsv = hsv[gy * 64 : (gy + 1) * 64, gx * 64 : (gx + 1) * 64]
            h_hist = cv2.calcHist([cell_hsv], [0], None, [8], [0, 180]).flatten()
            v_hist = cv2.calcHist([cell_hsv], [2], None, [4], [0, 256]).flatten()
            vec_parts.append(h_hist)
            vec_parts.append(v_hist)

    # Global edge orientation & magnitude features (16 dims)
    gx_grad = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
    gy_grad = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
    mag, ang = cv2.cartToPolar(gx_grad, gy_grad, angleInDegrees=True)
    ang_hist, _ = np.histogram(ang, bins=16, range=(0, 360), weights=mag)
    vec_parts.append(ang_hist.astype(np.float32))

    embedding_vec = np.concatenate(vec_parts).astype(np.float32)
    norm = float(np.linalg.norm(embedding_vec))
    if norm > 1e-6:
        embedding_vec = embedding_vec / norm

    # 3. CV signal extraction for heuristic analysis & quality checks
    laplacian_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    edges = cv2.Canny(gray, 80, 180)
    edge_density = float(np.mean(edges > 0))
    mean_brightness = float(np.mean(gray))
    color_std = float(np.mean(np.std(arr, axis=(0, 1))))

    # Color region ratios
    h_ch = hsv[:, :, 0]
    s_ch = hsv[:, :, 1]
    v_ch = hsv[:, :, 2]
    dark_ratio = float(np.mean(v_ch < 65))
    asphalt_ratio = float(np.mean((s_ch < 55) & (v_ch >= 40) & (v_ch <= 150)))
    blue_water_ratio = float(np.mean((h_ch >= 85) & (h_ch <= 130) & (s_ch > 40)))
    muddy_water_ratio = float(np.mean((h_ch >= 10) & (h_ch <= 30) & (s_ch > 45) & (v_ch < 160)))
    green_foliage_ratio = float(np.mean((h_ch >= 35) & (h_ch <= 85) & (s_ch > 50)))
    high_sat_clutter = float(np.mean(s_ch > 120))

    raw_signals = {
        "mean_brightness": round(mean_brightness, 2),
        "color_std": round(color_std, 2),
        "edge_density": round(edge_density, 4),
        "laplacian_var": round(laplacian_var, 2),
        "dark_ratio": round(dark_ratio, 4),
        "asphalt_ratio": round(asphalt_ratio, 4),
        "blue_water_ratio": round(blue_water_ratio, 4),
        "muddy_water_ratio": round(muddy_water_ratio, 4),
        "green_foliage_ratio": round(green_foliage_ratio, 4),
        "high_sat_clutter": round(high_sat_clutter, 4),
    }

    return ImageFingerprint(
        sha256=sha256,
        phash=phash,
        embedding=[round(float(x), 5) for x in embedding_vec.tolist()],
        width=width,
        height=height,
        format_name=fmt,
        mean_brightness=mean_brightness,
        color_std=color_std,
        edge_density=edge_density,
        raw_signals=raw_signals,
    )


class VisionAnalyzer(ABC):
    @abstractmethod
    def analyze(
        self,
        image_bytes: bytes,
        fingerprint: ImageFingerprint,
        user_hint_category: Optional[str] = None,
        user_notes: Optional[str] = None,
    ) -> VisionAnalysisOutput:
        raise NotImplementedError


class LocalCVHeuristicAdapter(VisionAnalyzer):
    """
    Transparent, clearly-labeled demonstration CV adapter.
    Uses OpenCV edge roughness, luminance, and HSV surface distributions.
    Does NOT claim to be a trained civic deep-learning classifier.
    """

    def analyze(
        self,
        image_bytes: bytes,
        fingerprint: ImageFingerprint,
        user_hint_category: Optional[str] = None,
        user_notes: Optional[str] = None,
    ) -> VisionAnalysisOutput:
        sig = fingerprint.raw_signals
        scores: dict[str, float] = {cat: 0.15 for cat in CIVIC_CATEGORIES}

        # Visual signal scoring
        if sig["dark_ratio"] > 0.58 and sig["mean_brightness"] < 75:
            scores["Broken Streetlights"] += 0.48
        if sig["asphalt_ratio"] > 0.35 and sig["edge_density"] > 0.10:
            scores["Road Damage"] += 0.44
        if sig["laplacian_var"] > 350 and sig["asphalt_ratio"] > 0.25:
            scores["Road Damage"] += 0.14
            scores["Broken Footpaths"] += 0.18
        if sig["blue_water_ratio"] > 0.15 or sig["muddy_water_ratio"] > 0.20:
            scores["Waterlogging & Flooding"] += 0.42
            scores["Water Leakage"] += 0.26
        if sig["high_sat_clutter"] > 0.22 and sig["edge_density"] > 0.12:
            scores["Garbage Accumulation"] += 0.44
        if sig["green_foliage_ratio"] > 0.28 and sig["edge_density"] > 0.11:
            scores["Fallen Trees"] += 0.42
        if sig["dark_ratio"] > 0.25 and sig["muddy_water_ratio"] > 0.15 and sig["edge_density"] > 0.12:
            scores["Damaged Drainage"] += 0.34

        # Text/hint grounding if citizen selected or described symptoms
        notes_lower = (user_notes or "").lower()
        keyword_map = {
            "pothole": "Road Damage",
            "asphalt": "Road Damage",
            "crater": "Road Damage",
            "road": "Road Damage",
            "garbage": "Garbage Accumulation",
            "trash": "Garbage Accumulation",
            "waste": "Garbage Accumulation",
            "dump": "Garbage Accumulation",
            "flood": "Waterlogging & Flooding",
            "waterlog": "Waterlogging & Flooding",
            "stagnant": "Waterlogging & Flooding",
            "streetlight": "Broken Streetlights",
            "lamp": "Broken Streetlights",
            "dark": "Broken Streetlights",
            "drain": "Damaged Drainage",
            "culvert": "Damaged Drainage",
            "manhole": "Damaged Drainage",
            "leak": "Water Leakage",
            "pipe": "Water Leakage",
            "footpath": "Broken Footpaths",
            "sidewalk": "Broken Footpaths",
            "paver": "Broken Footpaths",
            "tree": "Fallen Trees",
            "branch": "Fallen Trees",
            "toilet": "Public Sanitation",
            "sewage": "Public Sanitation",
        }
        for kw, cat in keyword_map.items():
            if kw in notes_lower:
                scores[cat] += 0.28

        if user_hint_category and user_hint_category in scores:
            scores[user_hint_category] += 0.35

        best_cat = max(scores, key=lambda k: scores[k])
        raw_top = scores[best_cat]
        sorted_vals = sorted(scores.values(), reverse=True)
        margin = raw_top - (sorted_vals[1] if len(sorted_vals) > 1 else 0.0)
        # Honest conservative confidence reflecting heuristic nature
        confidence = round(min(0.84, max(0.38, 0.46 + margin * 0.65)), 3)

        # Severity estimate from visual roughness & contrast
        roughness_index = (sig["edge_density"] * 2.5) + min(1.0, sig["laplacian_var"] / 900.0) * 0.5
        if roughness_index > 0.85 or best_cat in ("Fallen Trees", "Damaged Drainage", "Waterlogging & Flooding") and sig["dark_ratio"] > 0.35:
            severity = "High"
        elif roughness_index > 0.48:
            severity = "Medium"
        else:
            severity = "Low"
        if any(w in notes_lower for w in ("deep", "accident", "school", "hospital", "collapsed", "flooded", "live wire")):
            severity = "Critical"

        defaults = CATEGORY_DEFAULTS.get(best_cat, CATEGORY_DEFAULTS["Other Civic Infrastructure"])
        return VisionAnalysisOutput(
            detected_category=best_cat,
            detected_subcategory=defaults["subcategory"],
            visible_problem=defaults["visible_problem"],
            estimated_severity=severity,
            confidence_score=confidence,
            generated_description=defaults["description"],
            recommended_action=defaults["recommended_action"],
            adapter_name="demonstration_cv_heuristic",
            is_simulated=True,
            model_disclosure=(
                "Simulated / Heuristic CV Adapter: Computed from local OpenCV edge roughness, "
                "luminance, and HSV color distributions. Configure GEMINI_API_KEY or OPENAI_API_KEY "
                "in .env to enable live multimodal Vision AI."
            ),
            raw_signals={**sig, "adapter_scores": {k: round(v, 3) for k, v in scores.items()}},
        )


class GeminiVisionAdapter(VisionAnalyzer):
    def analyze(
        self,
        image_bytes: bytes,
        fingerprint: ImageFingerprint,
        user_hint_category: Optional[str] = None,
        user_notes: Optional[str] = None,
    ) -> VisionAnalysisOutput:
        b64 = base64.b64encode(image_bytes).decode("utf-8")
        mime = "image/jpeg" if fingerprint.format_name == "JPEG" else f"image/{fingerprint.format_name.lower()}"
        prompt = (
            "You are a municipal civic infrastructure inspection AI for Bengaluru. "
            f"Analyze this photo and return strict JSON with keys: detected_category (one of {CIVIC_CATEGORIES}), "
            "detected_subcategory, visible_problem, estimated_severity (Critical|High|Medium|Low), "
            "confidence_score (0.0-1.0), generated_description, recommended_action. "
            f"Citizen hint category: {user_hint_category or 'None'}. Citizen notes: {user_notes or 'None'}."
        )
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{settings.AI_VISION_MODEL}:generateContent?key={settings.GEMINI_API_KEY}"
        )
        payload = {
            "contents": [
                {
                    "parts": [
                        {"text": prompt},
                        {"inline_data": {"mime_type": mime, "data": b64}},
                    ]
                }
            ],
            "generationConfig": {"responseMimeType": "application/json"},
        }
        try:
            resp = httpx.post(url, json=payload, timeout=20.0)
            resp.raise_for_status()
            data = resp.json()
            text = data["candidates"][0]["content"]["parts"][0]["text"]
            parsed = json.loads(text)
            cat = parsed.get("detected_category", "Other Civic Infrastructure")
            if cat not in CIVIC_CATEGORIES:
                cat = "Other Civic Infrastructure"
            defaults = CATEGORY_DEFAULTS[cat]
            return VisionAnalysisOutput(
                detected_category=cat,
                detected_subcategory=parsed.get("detected_subcategory", defaults["subcategory"]),
                visible_problem=parsed.get("visible_problem", defaults["visible_problem"]),
                estimated_severity=parsed.get("estimated_severity", "Medium"),
                confidence_score=float(parsed.get("confidence_score", 0.8)),
                generated_description=parsed.get("generated_description", defaults["description"]),
                recommended_action=parsed.get("recommended_action", defaults["recommended_action"]),
                adapter_name=f"gemini:{settings.AI_VISION_MODEL}",
                is_simulated=False,
                model_disclosure=f"Live multimodal vision classification via {settings.AI_VISION_MODEL}.",
                raw_signals=fingerprint.raw_signals,
            )
        except Exception as exc:
            fallback = LocalCVHeuristicAdapter().analyze(
                image_bytes, fingerprint, user_hint_category, user_notes
            )
            fallback.model_disclosure = (
                f"Fallback to Demonstration CV Heuristic (Gemini API call failed: {type(exc).__name__})."
            )
            return fallback


def get_vision_analyzer() -> VisionAnalyzer:
    provider = settings.AI_VISION_PROVIDER.lower()
    if provider in ("auto", "gemini") and settings.GEMINI_API_KEY:
        return GeminiVisionAdapter()
    return LocalCVHeuristicAdapter()
