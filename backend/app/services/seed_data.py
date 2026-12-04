from datetime import datetime, timedelta, timezone
import hashlib
from pathlib import Path
import random

from PIL import Image, ImageDraw
from sqlalchemy.orm import Session

from app.config import settings
from app.models import (
    AIAnalysisResult,
    CitizenProfile,
    CivicIssue,
    DatasetSource,
    Department,
    DuplicateRelationship,
    Feedback,
    GeographicReferenceData,
    IssueEvidence,
    IssueFollower,
    Notification,
    StatusHistory,
    User,
    WorkOrder,
    WorkerAssignment,
    WorkerProfile,
)
from app.services.ai_vision import CATEGORY_DEFAULTS, compute_image_fingerprint
from app.services.auth import hash_password
from app.services.priority_engine import calculate_priority


def _create_demo_image(filename: str, kind: str) -> tuple[str, dict]:
    """
    Creates clean illustrative demonstration images for seeded Bengaluru demo issues.
    Explicitly stored in uploads/demo/ with real computed SHA-256, dHash, and 64-dim embeddings.
    """
    demo_dir = settings.UPLOAD_DIR / "demo"
    demo_dir.mkdir(parents=True, exist_ok=True)
    out_path = demo_dir / filename

    rng = random.Random(filename)
    img = Image.new("RGB", (640, 420), (195, 190, 178))
    draw = ImageDraw.Draw(img)

    if kind == "pothole":
        # Asphalt backdrop + textured dark pothole cavity
        draw.rectangle([0, 0, 640, 420], fill=(78, 82, 86))
        for _ in range(180):
            x, y = rng.randint(0, 640), rng.randint(0, 420)
            c = rng.randint(60, 105)
            draw.point((x, y), fill=(c, c, c + 2))
        draw.ellipse([170, 130, 470, 310], fill=(42, 40, 38), outline=(128, 122, 110), width=6)
        draw.ellipse([215, 165, 425, 275], fill=(28, 27, 25))
        draw.line([(120, 210), (175, 218)], fill=(45, 45, 45), width=3)
        draw.line([(465, 225), (540, 240)], fill=(45, 45, 45), width=3)
    elif kind == "pothole_2":
        # Distinct pothole (different lighting/curb/shape) so visual similarity stays distinct
        draw.rectangle([0, 0, 640, 140], fill=(215, 200, 175))
        draw.rectangle([0, 140, 640, 420], fill=(95, 98, 102))
        draw.polygon([(260, 220), (390, 195), (430, 310), (240, 325)], fill=(35, 32, 30), outline=(145, 135, 120))
        draw.rectangle([0, 125, 640, 145], fill=(175, 145, 95))
    elif kind == "repaired_road":
        draw.rectangle([0, 0, 640, 420], fill=(82, 86, 90))
        draw.rectangle([140, 110, 500, 330], fill=(54, 58, 62), outline=(95, 100, 104), width=3)
        for y in range(120, 325, 18):
            draw.line([(150, y), (490, y)], fill=(62, 66, 70), width=1)
    elif kind == "waterlogging":
        draw.rectangle([0, 0, 640, 160], fill=(158, 175, 185))
        draw.rectangle([0, 160, 640, 420], fill=(96, 118, 132))
        for _ in range(14):
            y = rng.randint(180, 390)
            x1 = rng.randint(20, 360)
            draw.arc([x1, y, x1 + 180, y + 26], 0, 180, fill=(185, 212, 225), width=2)
    elif kind == "garbage":
        draw.rectangle([0, 0, 640, 210], fill=(195, 188, 170))
        draw.rectangle([0, 210, 640, 420], fill=(120, 116, 108))
        palette = [(185, 68, 52), (48, 122, 168), (212, 172, 58), (64, 132, 74), (225, 220, 210)]
        for _ in range(42):
            cx, cy = rng.randint(140, 500), rng.randint(200, 360)
            r = rng.randint(16, 42)
            draw.ellipse([cx - r, cy - r // 2, cx + r, cy + r // 2], fill=rng.choice(palette))
    elif kind == "clean_street":
        draw.rectangle([0, 0, 640, 210], fill=(212, 205, 188))
        draw.rectangle([0, 210, 640, 420], fill=(135, 132, 126))
        draw.rectangle([480, 215, 560, 315], fill=(36, 122, 112), outline=(23, 79, 75), width=3)
    elif kind == "streetlight_dark":
        draw.rectangle([0, 0, 640, 420], fill=(18, 24, 34))
        draw.rectangle([295, 70, 315, 420], fill=(48, 52, 58))
        draw.line([(305, 85), (410, 85)], fill=(58, 62, 68), width=8)
        draw.ellipse([390, 82, 435, 102], fill=(40, 42, 46))
    elif kind == "streetlight_fixed":
        draw.rectangle([0, 0, 640, 420], fill=(24, 34, 48))
        draw.rectangle([295, 70, 315, 420], fill=(64, 68, 74))
        draw.line([(305, 85), (410, 85)], fill=(74, 78, 84), width=8)
        draw.ellipse([340, 60, 485, 160], fill=(245, 222, 145))
        draw.ellipse([390, 82, 435, 102], fill=(255, 248, 210))
    elif kind == "drainage":
        draw.rectangle([0, 0, 640, 420], fill=(142, 138, 128))
        draw.rectangle([90, 140, 550, 320], fill=(52, 50, 44), outline=(175, 168, 152), width=6)
        draw.rectangle([120, 165, 520, 295], fill=(78, 68, 48))
        draw.line([(120, 220), (520, 220)], fill=(120, 112, 95), width=4)
    elif kind == "water_leak":
        draw.rectangle([0, 0, 640, 420], fill=(102, 106, 110))
        draw.ellipse([210, 190, 440, 285], fill=(55, 132, 178))
        draw.polygon([(270, 180), (315, 120), (355, 195)], fill=(155, 215, 242))
    else:
        # Fallen tree branch
        draw.rectangle([0, 0, 640, 220], fill=(198, 206, 195))
        draw.rectangle([0, 220, 640, 420], fill=(92, 95, 96))
        draw.line([(60, 320), (520, 210)], fill=(96, 68, 42), width=26)
        for bx, by in [(220, 260), (320, 240), (410, 220), (470, 210)]:
            draw.ellipse([bx - 55, by - 45, bx + 55, by + 35], fill=(52, 108, 62))

    img.save(out_path, format="PNG")
    raw_bytes = out_path.read_bytes()
    sha256 = hashlib.sha256(raw_bytes).hexdigest()
    fp = compute_image_fingerprint(img, sha256, "PNG")
    return f"/uploads/demo/{filename}", {
        "sha256": fp.sha256,
        "phash": fp.phash,
        "embedding": fp.embedding,
        "raw_signals": fp.raw_signals,
    }


def seed_database_if_empty(db: Session) -> None:
    if db.query(User).count() > 0:
        return

    now = datetime.now(timezone.utc)

    # 1. Departments
    departments_data = [
        ("ROADS", "Road Infrastructure & Footpaths", ["Road Damage", "Broken Footpaths", "Other Civic Infrastructure"], 48),
        ("SWM", "Solid Waste & Public Sanitation", ["Garbage Accumulation", "Public Sanitation"], 24),
        ("STORMWATER", "Stormwater Drainage & Flooding", ["Waterlogging & Flooding", "Damaged Drainage"], 36),
        ("ELECTRICAL", "Street Lighting & Electrical", ["Broken Streetlights"], 24),
        ("WATER", "Water Supply & Pipeline Maintenance", ["Water Leakage"], 24),
        ("FOREST", "Urban Forestry & Tree Clearance", ["Fallen Trees"], 18),
    ]
    dept_map: dict[str, Department] = {}
    for code, name, cats, sla in departments_data:
        dept = Department(
            code=code,
            name=name,
            categories_handled=cats,
            sla_hours_default=sla,
            contact_email=f"{code.lower()}@bbmp-demo.civicresolve.in",
        )
        db.add(dept)
        dept_map[code] = dept
    db.flush()

    # 2. Users (Citizens, Admin, Workers)
    citizen1 = User(
        email="ananya.citizen@civicresolve.in",
        full_name="Ananya Rao",
        phone="+91-98450-11223",
        role="citizen",
        password_hash=hash_password("Citizen@123"),
    )
    citizen2 = User(
        email="rohan.blr@civicresolve.in",
        full_name="Rohan Deshmukh",
        phone="+91-98801-44556",
        role="citizen",
        password_hash=hash_password("Citizen@123"),
    )
    admin = User(
        email="admin.bbmp@civicresolve.in",
        full_name="Meera Krishnan (BBMP Nodal Officer)",
        phone="+91-80-2222-1188",
        role="admin",
        password_hash=hash_password("Admin@123"),
    )
    db.add_all([citizen1, citizen2, admin])
    db.flush()

    db.add_all(
        [
            CitizenProfile(user_id=citizen1.id, ward="Koramangala", trust_score=92.0, reports_submitted=4, verified_confirmations=3),
            CitizenProfile(user_id=citizen2.id, ward="Indiranagar", trust_score=88.0, reports_submitted=3, verified_confirmations=2),
        ]
    )

    workers_spec = [
        ("ramesh.roads@civicresolve.in", "Ramesh Gowda", "ROADS", "BLR-RD-104", ["Road Damage", "Broken Footpaths"], "Koramangala / HSR", 12.9310, 77.6260, "available", 34, 4.7),
        ("karthik.elec@civicresolve.in", "Karthik Nair", "ELECTRICAL", "BLR-EL-209", ["Broken Streetlights"], "Indiranagar / MG Road", 12.9760, 77.6380, "available", 28, 4.8),
        ("lakshmi.swm@civicresolve.in", "Lakshmi Devi", "SWM", "BLR-SW-312", ["Garbage Accumulation", "Public Sanitation"], "Malleshwaram / Hebbal", 13.0050, 77.5710, "available", 41, 4.9),
        ("suresh.drain@civicresolve.in", "Suresh Babu", "STORMWATER", "BLR-DR-418", ["Waterlogging & Flooding", "Damaged Drainage", "Water Leakage"], "BTM / Whitefield", 12.9210, 77.6190, "busy", 25, 4.5),
    ]
    worker_users: dict[str, User] = {}
    for email, name, dcode, ecode, skills, zone, lat, lng, avail, done_cnt, rating in workers_spec:
        wu = User(
            email=email,
            full_name=name,
            phone="+91-99000-77001",
            role="worker",
            password_hash=hash_password("Worker@123"),
        )
        db.add(wu)
        db.flush()
        db.add(
            WorkerProfile(
                user_id=wu.id,
                department_id=dept_map[dcode].id,
                employee_code=ecode,
                skills=skills,
                zone=zone,
                current_lat=lat,
                current_lng=lng,
                availability_status=avail,
                completed_count=done_cnt,
                avg_rating=rating,
            )
        )
        worker_users[dcode] = wu

    # 3. Real Bengaluru Geographic Reference Landmarks (Publicly Sourced OSM Locations)
    amenities = [
        ("St. John's Medical College Hospital", "hospital", 12.9296, 77.6205, "Koramangala", None),
        ("National Public School Koramangala", "school", 12.9344, 77.6249, "Koramangala", None),
        ("Koramangala 80 Feet Road", "arterial_road", 12.9362, 77.6258, "Koramangala", "primary"),
        ("Manipal Hospital Old Airport Road", "hospital", 12.9583, 77.6489, "Indiranagar", None),
        ("Indiranagar Metro Station", "transit", 12.9784, 77.6386, "Indiranagar", None),
        ("100 Feet Road Indiranagar", "arterial_road", 12.9748, 77.6412, "Indiranagar", "primary"),
        ("National Public School Indiranagar", "school", 12.9721, 77.6462, "Indiranagar", None),
        ("Malleshwaram 18th Cross Govt High School", "school", 13.0086, 77.5698, "Malleshwaram", None),
        ("KC General Hospital Malleshwaram", "hospital", 12.9963, 77.5711, "Malleshwaram", None),
        ("Central Silk Board Junction", "transit", 12.9177, 77.6238, "BTM Layout", "primary"),
        ("Outer Ring Road (Silk Board - Marathahalli)", "arterial_road", 12.9225, 77.6352, "HSR Layout", "primary"),
        ("Manipal Hospital Whitefield", "hospital", 12.9848, 77.7285, "Whitefield", None),
        ("ITPL Main Road Whitefield", "arterial_road", 12.9854, 77.7364, "Whitefield", "primary"),
        ("Jayanagar 4th Block Bus Terminus", "transit", 12.9295, 77.5838, "Jayanagar", None),
        ("Sanjay Gandhi Institute of Trauma", "hospital", 12.9378, 77.5906, "Jayanagar", None),
    ]
    for name, atype, lat, lng, ward, road_imp in amenities:
        db.add(
            GeographicReferenceData(
                name=name,
                amenity_type=atype,
                latitude=lat,
                longitude=lng,
                ward=ward,
                road_importance=road_imp,
                source_tier="public_sourced",
                source_name="OpenStreetMap Public Landmarks (Bengaluru)",
                source_url="https://www.openstreetmap.org",
                retrieved_at=now,
            )
        )
    db.add(
        DatasetSource(
            name="OpenStreetMap Public Landmarks (Bengaluru)",
            source_tier="public_sourced",
            format_type="geojson",
            source_url="https://www.openstreetmap.org",
            record_count=len(amenities),
            notes="Verified coordinates of key Bengaluru schools, hospitals, metro hubs, and arterial corridors.",
            retrieved_at=now,
        )
    )
    db.flush()

    # Generate demo imagery
    img_pothole, fp_pothole = _create_demo_image("demo_pothole_koramangala.png", "pothole")
    img_pothole_2, fp_pothole_2 = _create_demo_image("demo_pothole_distinct_80ft.png", "pothole_2")
    img_repaired, fp_repaired = _create_demo_image("demo_repaired_road.png", "repaired_road")
    img_waterlog, fp_waterlog = _create_demo_image("demo_waterlog_btm.png", "waterlogging")
    img_garbage, fp_garbage = _create_demo_image("demo_garbage_malleshwaram.png", "garbage")
    img_clean, fp_clean = _create_demo_image("demo_clean_malleshwaram.png", "clean_street")
    img_light_dark, fp_light_dark = _create_demo_image("demo_streetlight_dark.png", "streetlight_dark")
    img_light_fix, fp_light_fix = _create_demo_image("demo_streetlight_fixed.png", "streetlight_fixed")
    img_drain, fp_drain = _create_demo_image("demo_drain_whitefield.png", "drainage")
    img_leak, fp_leak = _create_demo_image("demo_leak_jayanagar.png", "water_leak")
    img_tree, fp_tree = _create_demo_image("demo_tree_hsr.png", "tree")

    # 4. Demonstration Civic Issues across full lifecycle
    # Issue 1: Critical Pothole near NPS Koramangala & St John's Hospital (Duplicate cluster master!)
    iss1 = CivicIssue(
        complaint_code="CR-BLR-2026-001",
        title="Deep asphalt pothole near NPS Koramangala gate",
        description="Deep road cavity right beside school crossing and bus lane causing sudden braking.",
        category="Road Damage",
        subcategory="Pothole",
        severity="Critical",
        status="Government Verified",
        verification_status="Verified",
        latitude=12.9341,
        longitude=77.6246,
        address="12th Main, near National Public School, Koramangala",
        ward="Koramangala",
        reporter_id=citizen1.id,
        department_id=dept_map["ROADS"].id,
        supporting_count=2,
        data_source_tier="demonstration",
        data_source_name="Demonstration Seed Dataset (Bengaluru)",
        retrieved_at=now,
        latest_verified_at=now - timedelta(hours=3),
        created_at=now - timedelta(hours=18),
    )
    db.add(iss1)
    db.flush()
    db.add_all(
        [
            IssueEvidence(
                issue_id=iss1.id,
                uploader_id=citizen1.id,
                evidence_type="before",
                image_url=img_pothole,
                image_sha256=fp_pothole["sha256"],
                image_phash=fp_pothole["phash"],
                image_embedding=fp_pothole["embedding"],
                latitude=12.9341,
                longitude=77.6246,
                caption="Initial citizen photo showing deep pothole near school entrance.",
                uploaded_at=now - timedelta(hours=18),
                latest_verified_at=now - timedelta(hours=3),
            ),
            IssueEvidence(
                issue_id=iss1.id,
                uploader_id=citizen2.id,
                evidence_type="supporting",
                image_url=img_pothole,
                image_sha256=fp_pothole["sha256"],
                image_phash=fp_pothole["phash"],
                image_embedding=fp_pothole["embedding"],
                latitude=12.9342,
                longitude=77.6247,
                caption="Second citizen confirmation of same cavity during morning commute.",
                uploaded_at=now - timedelta(hours=7),
            ),
            AIAnalysisResult(
                issue_id=iss1.id,
                detected_category="Road Damage",
                detected_subcategory="Pothole",
                visible_problem="Deep asphalt pothole cavity near school corridor",
                estimated_severity="Critical",
                confidence_score=0.81,
                generated_description=CATEGORY_DEFAULTS["Road Damage"]["description"],
                recommended_action=CATEGORY_DEFAULTS["Road Damage"]["recommended_action"],
                adapter_name="demonstration_cv_heuristic",
                is_simulated=True,
                model_disclosure="Demonstration Seed / CV Heuristic Adapter — labeled clearly for evaluation.",
                raw_signals=fp_pothole["raw_signals"],
            ),
            StatusHistory(issue_id=iss1.id, from_status=None, to_status="Reported", changed_by_id=citizen1.id, changed_by_role="citizen", note="Submitted with GPS coordinates.", changed_at=now - timedelta(hours=18)),
            StatusHistory(issue_id=iss1.id, from_status="Reported", to_status="Government Verified", changed_by_id=admin.id, changed_by_role="admin", note="Verified high safety hazard near NPS Koramangala.", changed_at=now - timedelta(hours=3)),
        ]
    )
    calculate_priority(db, iss1)

    # Issue 2: Nearby DISTINCT pothole 42m away on 80ft Road (Demonstrates non-merging!)
    iss2 = CivicIssue(
        complaint_code="CR-BLR-2026-002",
        title="Separate road crater along Koramangala 80ft Road kerb",
        description="Distinct kerb-side asphalt collapse 42m north-east; visually distinct from CR-BLR-2026-001.",
        category="Road Damage",
        subcategory="Pothole",
        severity="High",
        status="Priority Assigned",
        verification_status="Pending",
        latitude=12.9344,
        longitude=77.6250,
        address="Koramangala 80ft Road Junction",
        ward="Koramangala",
        reporter_id=citizen2.id,
        department_id=dept_map["ROADS"].id,
        data_source_tier="demonstration",
        data_source_name="Demonstration Seed Dataset (Bengaluru)",
        retrieved_at=now,
        created_at=now - timedelta(hours=11),
    )
    db.add(iss2)
    db.flush()
    db.add_all(
        [
            IssueEvidence(
                issue_id=iss2.id,
                uploader_id=citizen2.id,
                evidence_type="before",
                image_url=img_pothole_2,
                image_sha256=fp_pothole_2["sha256"],
                image_phash=fp_pothole_2["phash"],
                image_embedding=fp_pothole_2["embedding"],
                latitude=12.9344,
                longitude=77.6250,
                caption="Kerb-side asphalt damage (separate physical site).",
                uploaded_at=now - timedelta(hours=11),
            ),
            AIAnalysisResult(
                issue_id=iss2.id,
                detected_category="Road Damage",
                detected_subcategory="Pothole",
                visible_problem="Kerb-adjacent asphalt collapse",
                estimated_severity="High",
                confidence_score=0.76,
                generated_description=CATEGORY_DEFAULTS["Road Damage"]["description"],
                recommended_action=CATEGORY_DEFAULTS["Road Damage"]["recommended_action"],
                adapter_name="demonstration_cv_heuristic",
                is_simulated=True,
                model_disclosure="Demonstration Seed / CV Heuristic Adapter.",
                raw_signals=fp_pothole_2["raw_signals"],
            ),
            DuplicateRelationship(
                master_issue_id=iss1.id,
                candidate_issue_id=iss2.id,
                distance_meters=42.3,
                visual_similarity=0.39,
                category_match=True,
                duplicate_confidence=0.41,
                decision_status="distinct",
                rationale="Within 42m of CR-BLR-2026-001, but low visual embedding similarity (39%) confirms a separate kerb-side pothole.",
                reviewed_by_id=admin.id,
                reviewed_at=now - timedelta(hours=9),
            ),
            StatusHistory(issue_id=iss2.id, from_status=None, to_status="Priority Assigned", changed_by_id=citizen2.id, changed_by_role="citizen", note="Marked distinct from nearby CR-BLR-2026-001 after visual embedding comparison.", changed_at=now - timedelta(hours=11)),
        ]
    )
    calculate_priority(db, iss2)

    # Issue 3: Waterlogging at Silk Board / BTM (In Progress with assigned worker)
    iss3 = CivicIssue(
        complaint_code="CR-BLR-2026-003",
        title="Stormwater stagnation blocking Silk Board service lane",
        description="Knee-deep stormwater pooling near Silk Board transit hub delaying buses and ambulances.",
        category="Waterlogging & Flooding",
        subcategory="Stormwater Stagnation",
        severity="High",
        status="In Progress",
        verification_status="Verified",
        latitude=12.9182,
        longitude=77.6234,
        address="Outer Ring Road Service Lane, Silk Board, BTM Layout",
        ward="BTM Layout",
        reporter_id=citizen1.id,
        department_id=dept_map["STORMWATER"].id,
        estimated_resolution_at=now + timedelta(hours=14),
        data_source_tier="demonstration",
        data_source_name="Demonstration Seed Dataset (Bengaluru)",
        retrieved_at=now,
        latest_verified_at=now - timedelta(hours=6),
        created_at=now - timedelta(hours=30),
    )
    db.add(iss3)
    db.flush()
    db.add_all(
        [
            IssueEvidence(
                issue_id=iss3.id,
                uploader_id=citizen1.id,
                evidence_type="before",
                image_url=img_waterlog,
                image_sha256=fp_waterlog["sha256"],
                image_phash=fp_waterlog["phash"],
                image_embedding=fp_waterlog["embedding"],
                latitude=12.9182,
                longitude=77.6234,
                caption="Standing water across two lanes.",
                uploaded_at=now - timedelta(hours=30),
                latest_verified_at=now - timedelta(hours=6),
            ),
            AIAnalysisResult(
                issue_id=iss3.id,
                detected_category="Waterlogging & Flooding",
                detected_subcategory="Stormwater Stagnation",
                visible_problem="Extensive surface water pooling along arterial lane",
                estimated_severity="High",
                confidence_score=0.79,
                generated_description=CATEGORY_DEFAULTS["Waterlogging & Flooding"]["description"],
                recommended_action=CATEGORY_DEFAULTS["Waterlogging & Flooding"]["recommended_action"],
                adapter_name="demonstration_cv_heuristic",
                is_simulated=True,
                model_disclosure="Demonstration Seed / CV Heuristic Adapter.",
                raw_signals=fp_waterlog["raw_signals"],
            ),
            StatusHistory(issue_id=iss3.id, from_status=None, to_status="Government Verified", changed_by_id=admin.id, changed_by_role="admin", note="Assigned to Stormwater crew.", changed_at=now - timedelta(hours=16)),
            StatusHistory(issue_id=iss3.id, from_status="Worker Assigned", to_status="In Progress", changed_by_id=worker_users["STORMWATER"].id, changed_by_role="worker", note="Crew deployed dewatering pump on-site.", changed_at=now - timedelta(hours=4)),
        ]
    )
    wo3 = WorkOrder(
        work_order_code="WO-BLR-1003",
        issue_id=iss3.id,
        department_id=dept_map["STORMWATER"].id,
        assigned_worker_id=worker_users["STORMWATER"].id,
        created_by_id=admin.id,
        urgency="High",
        required_action="Clear silt from storm inlet grates and pump out stagnated water.",
        status="In Progress",
        deadline=now + timedelta(hours=14),
    )
    db.add(wo3)
    db.flush()
    db.add(WorkerAssignment(work_order_id=wo3.id, worker_id=worker_users["STORMWATER"].id, assigned_by_id=admin.id, recommendation_score=87.5, recommendation_reason="Stormwater specialist nearest to BTM Layout", accepted_at=now - timedelta(hours=5)))
    calculate_priority(db, iss3)

    # Issue 4: Broken Streetlight Indiranagar (Completion Evidence Submitted -> Ready for Verification!)
    iss4 = CivicIssue(
        complaint_code="CR-BLR-2026-004",
        title="Darkened LED streetlight pole near Indiranagar Metro",
        description="Two consecutive streetlamps non-functional outside Indiranagar Metro exit B.",
        category="Broken Streetlights",
        subcategory="Non-functional Luminaire",
        severity="High",
        status="Completion Evidence Submitted",
        verification_status="Verified",
        latitude=12.9781,
        longitude=77.6391,
        address="CMH Road / 100ft Road Junction, Indiranagar",
        ward="Indiranagar",
        reporter_id=citizen2.id,
        department_id=dept_map["ELECTRICAL"].id,
        estimated_resolution_at=now + timedelta(hours=6),
        data_source_tier="demonstration",
        data_source_name="Demonstration Seed Dataset (Bengaluru)",
        retrieved_at=now,
        latest_verified_at=now - timedelta(hours=2),
        created_at=now - timedelta(hours=40),
    )
    db.add(iss4)
    db.flush()
    db.add_all(
        [
            IssueEvidence(
                issue_id=iss4.id,
                uploader_id=citizen2.id,
                evidence_type="before",
                image_url=img_light_dark,
                image_sha256=fp_light_dark["sha256"],
                image_phash=fp_light_dark["phash"],
                image_embedding=fp_light_dark["embedding"],
                latitude=12.9781,
                longitude=77.6391,
                caption="Unlit pole at 9:30 PM near metro pedestrian crossing.",
                uploaded_at=now - timedelta(hours=40),
            ),
            IssueEvidence(
                issue_id=iss4.id,
                uploader_id=worker_users["ELECTRICAL"].id,
                evidence_type="after",
                image_url=img_light_fix,
                image_sha256=fp_light_fix["sha256"],
                image_phash=fp_light_fix["phash"],
                image_embedding=fp_light_fix["embedding"],
                latitude=12.9781,
                longitude=77.6391,
                caption="Replaced faulty LED driver and verified illumination.",
                uploaded_at=now - timedelta(hours=2),
            ),
            AIAnalysisResult(
                issue_id=iss4.id,
                detected_category="Broken Streetlights",
                detected_subcategory="Non-functional Luminaire",
                visible_problem="Darkened luminaire on pedestrian corridor",
                estimated_severity="High",
                confidence_score=0.83,
                generated_description=CATEGORY_DEFAULTS["Broken Streetlights"]["description"],
                recommended_action=CATEGORY_DEFAULTS["Broken Streetlights"]["recommended_action"],
                adapter_name="demonstration_cv_heuristic",
                is_simulated=True,
                model_disclosure="Demonstration Seed / CV Heuristic Adapter.",
                raw_signals=fp_light_dark["raw_signals"],
            ),
            StatusHistory(issue_id=iss4.id, from_status="In Progress", to_status="Completion Evidence Submitted", changed_by_id=worker_users["ELECTRICAL"].id, changed_by_role="worker", note="Luminaire replaced; after photo uploaded for verification.", changed_at=now - timedelta(hours=2)),
        ]
    )
    wo4 = WorkOrder(
        work_order_code="WO-BLR-1004",
        issue_id=iss4.id,
        department_id=dept_map["ELECTRICAL"].id,
        assigned_worker_id=worker_users["ELECTRICAL"].id,
        created_by_id=admin.id,
        urgency="High",
        required_action="Replace faulty LED luminaire driver and test feeder fuse.",
        status="Completed",
        deadline=now + timedelta(hours=6),
        completion_notes="Replaced 90W LED driver & MCB fuse; tested at dusk.",
        completed_at=now - timedelta(hours=2),
        authenticity_check={
            "status": "repair_change_detected",
            "visual_similarity": 0.42,
            "requires_manual_audit": False,
            "summary": "Before/after comparison shows expected illumination change (42% structural continuity). Ready for verification.",
        },
    )
    db.add(wo4)
    calculate_priority(db, iss4)

    # Issue 5: Garbage Accumulation Malleshwaram (Resolved + Citizen Feedback)
    iss5 = CivicIssue(
        complaint_code="CR-BLR-2026-005",
        title="Overflowing waste heap near Malleshwaram 18th Cross school",
        description="Uncollected domestic and market waste blocking pedestrian corner.",
        category="Garbage Accumulation",
        subcategory="Uncollected Municipal Waste",
        severity="Medium",
        status="Resolved",
        verification_status="Verified",
        latitude=13.0082,
        longitude=77.5695,
        address="18th Cross, Malleshwaram",
        ward="Malleshwaram",
        reporter_id=citizen1.id,
        department_id=dept_map["SWM"].id,
        data_source_tier="demonstration",
        data_source_name="Demonstration Seed Dataset (Bengaluru)",
        retrieved_at=now,
        latest_verified_at=now - timedelta(days=2),
        resolved_at=now - timedelta(days=2),
        created_at=now - timedelta(days=5),
    )
    db.add(iss5)
    db.flush()
    db.add_all(
        [
            IssueEvidence(
                issue_id=iss5.id,
                uploader_id=citizen1.id,
                evidence_type="before",
                image_url=img_garbage,
                image_sha256=fp_garbage["sha256"],
                image_phash=fp_garbage["phash"],
                image_embedding=fp_garbage["embedding"],
                latitude=13.0082,
                longitude=77.5695,
                caption="Overflowing garbage heap on corner.",
                uploaded_at=now - timedelta(days=5),
            ),
            IssueEvidence(
                issue_id=iss5.id,
                uploader_id=worker_users["SWM"].id,
                evidence_type="after",
                image_url=img_clean,
                image_sha256=fp_clean["sha256"],
                image_phash=fp_clean["phash"],
                image_embedding=fp_clean["embedding"],
                latitude=13.0082,
                longitude=77.5695,
                caption="Cleared waste, sanitized road margin, and placed covered bin.",
                uploaded_at=now - timedelta(days=2, hours=3),
            ),
            Feedback(
                issue_id=iss5.id,
                citizen_id=citizen1.id,
                confirmed_resolved=True,
                rating=5,
                comment="Spot was cleared completely and bin installed.",
            ),
            StatusHistory(issue_id=iss5.id, from_status="Completion Evidence Submitted", to_status="Resolved", changed_by_id=citizen1.id, changed_by_role="citizen", note="Confirmed resolved with 5/5 rating.", changed_at=now - timedelta(days=2)),
        ]
    )
    wo5 = WorkOrder(
        work_order_code="WO-BLR-1005",
        issue_id=iss5.id,
        department_id=dept_map["SWM"].id,
        assigned_worker_id=worker_users["SWM"].id,
        created_by_id=admin.id,
        urgency="Medium",
        required_action="Clear blackspot waste and place covered community bin.",
        status="Verified",
        completion_notes="Waste cleared via compactor truck and lime-sanitized.",
        completed_at=now - timedelta(days=2, hours=3),
    )
    db.add(wo5)
    calculate_priority(db, iss5)

    # Issue 6: Potentially Stale Evidence (42 days old!) in Whitefield
    iss6 = CivicIssue(
        complaint_code="CR-BLR-2026-006",
        title="Collapsed storm drain slab on ITPL Main Road",
        description="Missing RCC drain slab exposing deep culvert beside ITPL pedestrian path.",
        category="Damaged Drainage",
        subcategory="Open or Collapsed Drain",
        severity="High",
        status="Priority Assigned",
        verification_status="Pending",
        evidence_freshness_status="Potentially Stale",
        latitude=12.9852,
        longitude=77.7360,
        address="ITPL Main Road, Whitefield",
        ward="Whitefield",
        reporter_id=citizen2.id,
        department_id=dept_map["STORMWATER"].id,
        data_source_tier="demonstration",
        data_source_name="Demonstration Seed Dataset (Bengaluru)",
        retrieved_at=now,
        latest_verified_at=now - timedelta(days=42),
        created_at=now - timedelta(days=42),
    )
    db.add(iss6)
    db.flush()
    db.add_all(
        [
            IssueEvidence(
                issue_id=iss6.id,
                uploader_id=citizen2.id,
                evidence_type="before",
                image_url=img_drain,
                image_sha256=fp_drain["sha256"],
                image_phash=fp_drain["phash"],
                image_embedding=fp_drain["embedding"],
                latitude=12.9852,
                longitude=77.7360,
                caption="Historical photo uploaded 42 days ago; marked potentially stale for re-verification.",
                is_stale=True,
                uploaded_at=now - timedelta(days=42),
            ),
            AIAnalysisResult(
                issue_id=iss6.id,
                detected_category="Damaged Drainage",
                detected_subcategory="Open or Collapsed Drain",
                visible_problem="Exposed storm drain opening without slab cover",
                estimated_severity="High",
                confidence_score=0.77,
                generated_description=CATEGORY_DEFAULTS["Damaged Drainage"]["description"],
                recommended_action=CATEGORY_DEFAULTS["Damaged Drainage"]["recommended_action"],
                adapter_name="demonstration_cv_heuristic",
                is_simulated=True,
                model_disclosure="Demonstration Seed / CV Heuristic Adapter.",
                raw_signals=fp_drain["raw_signals"],
            ),
            StatusHistory(issue_id=iss6.id, from_status=None, to_status="Priority Assigned", changed_by_id=citizen2.id, changed_by_role="citizen", note="Evidence >30 days old without fresh verification; marked Potentially Stale.", changed_at=now - timedelta(days=42)),
        ]
    )
    calculate_priority(db, iss6)

    # Issue 7: Recurring Water Leakage in Jayanagar (Reopened once before!)
    iss7 = CivicIssue(
        complaint_code="CR-BLR-2026-007",
        title="Recurring potable water pipe leak near Jayanagar 4th Block",
        description="Joint leakage reappeared after temporary clamp repair two weeks ago.",
        category="Water Leakage",
        subcategory="Potable Pipe Leak",
        severity="High",
        status="Reopened",
        verification_status="Verified",
        reopened_count=1,
        latitude=12.9298,
        longitude=77.5842,
        address="11th Main, Jayanagar 4th Block",
        ward="Jayanagar",
        reporter_id=citizen1.id,
        department_id=dept_map["WATER"].id,
        data_source_tier="demonstration",
        data_source_name="Demonstration Seed Dataset (Bengaluru)",
        retrieved_at=now,
        latest_verified_at=now - timedelta(hours=10),
        created_at=now - timedelta(days=9),
    )
    db.add(iss7)
    db.flush()
    db.add_all(
        [
            IssueEvidence(
                issue_id=iss7.id,
                uploader_id=citizen1.id,
                evidence_type="before",
                image_url=img_leak,
                image_sha256=fp_leak["sha256"],
                image_phash=fp_leak["phash"],
                image_embedding=fp_leak["embedding"],
                latitude=12.9298,
                longitude=77.5842,
                caption="Water bubbling from road seam again after prior fix.",
                uploaded_at=now - timedelta(hours=10),
            ),
            StatusHistory(issue_id=iss7.id, from_status="Resolved", to_status="Reopened", changed_by_id=citizen1.id, changed_by_role="citizen", note="Leakage returned within 10 days; reopened for permanent coupling replacement.", changed_at=now - timedelta(hours=10)),
        ]
    )
    calculate_priority(db, iss7)
    wo7 = WorkOrder(
        work_order_code="WO-BLR-1007",
        issue_id=iss7.id,
        department_id=dept_map["WATER"].id,
        assigned_worker_id=worker_users["STORMWATER"].id,
        created_by_id=admin.id,
        urgency="High",
        required_action="Replace leaking potable pipe coupling and pressure-test joint.",
        status="In Progress",
        deadline=now - timedelta(hours=5),
    )
    db.add(wo7)

    # Issue 8: Fallen Tree in HSR Layout (Flagged suspicious / needs official review + newly assigned demo)
    iss8 = CivicIssue(
        complaint_code="CR-BLR-2026-008",
        title="Fallen tree branch obstructing HSR Sector 2 crossroad",
        description="Heavy monsoon branch blocking single-lane turn near park.",
        category="Fallen Trees",
        subcategory="Obstructing Tree / Branch",
        severity="High",
        status="Worker Assigned",
        verification_status="Verified",
        latitude=12.9126,
        longitude=77.6442,
        address="27th Main, HSR Layout Sector 2",
        ward="HSR Layout",
        reporter_id=citizen2.id,
        department_id=dept_map["FOREST"].id,
        estimated_resolution_at=now + timedelta(hours=10),
        data_source_tier="demonstration",
        data_source_name="Demonstration Seed Dataset (Bengaluru)",
        retrieved_at=now,
        latest_verified_at=now - timedelta(hours=5),
        created_at=now - timedelta(hours=14),
    )
    db.add(iss8)
    db.flush()
    db.add_all(
        [
            IssueEvidence(
                issue_id=iss8.id,
                uploader_id=citizen2.id,
                evidence_type="before",
                image_url=img_tree,
                image_sha256=fp_tree["sha256"],
                image_phash=fp_tree["phash"],
                image_embedding=fp_tree["embedding"],
                latitude=12.9126,
                longitude=77.6442,
                caption="Fallen branch blocking left lane.",
                uploaded_at=now - timedelta(hours=14),
            ),
            StatusHistory(issue_id=iss8.id, from_status="Government Verified", to_status="Worker Assigned", changed_by_id=admin.id, changed_by_role="admin", note="Assigned to nearest available field responder.", changed_at=now - timedelta(hours=5)),
        ]
    )
    wo8 = WorkOrder(
        work_order_code="WO-BLR-1008",
        issue_id=iss8.id,
        department_id=dept_map["FOREST"].id,
        assigned_worker_id=worker_users["ROADS"].id,
        created_by_id=admin.id,
        urgency="High",
        required_action="Clear fallen branch from roadway and stack timber at kerb.",
        status="Assigned",
        deadline=now + timedelta(hours=10),
    )
    db.add(wo8)
    calculate_priority(db, iss8)

    # Seed initial issue follower so Followed Issues tab is demonstrated cleanly
    db.add(IssueFollower(issue_id=iss3.id, user_id=citizen2.id))

    # Seed notifications
    db.add_all(
        [
            Notification(
                user_id=citizen1.id,
                issue_id=iss1.id,
                title="Complaint Verified by BBMP",
                message="CR-BLR-2026-001 (NPS Koramangala Pothole) was verified as Critical priority.",
            ),
            Notification(
                user_id=citizen2.id,
                issue_id=iss4.id,
                title="Completion Evidence Submitted",
                message="CR-BLR-2026-004 (Indiranagar Streetlight) has repair photos ready for review.",
            ),
            Notification(
                user_id=worker_users["ROADS"].id,
                issue_id=iss8.id,
                title="New Work Order WO-BLR-1008",
                message="High-urgency clearance assigned at HSR Layout Sector 2.",
            ),
        ]
    )

    db.commit()
