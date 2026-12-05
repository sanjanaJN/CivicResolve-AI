import io
import os
from pathlib import Path
import sys

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
import pytest

# Ensure backend package root is importable
BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

# Use isolated test SQLite DB before importing app.database
TEST_DB_PATH = BACKEND_DIR / "test_civicresolve.db"
if TEST_DB_PATH.exists():
    TEST_DB_PATH.unlink()
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_PATH.as_posix()}"

from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.services.seed_data import seed_database_if_empty  # noqa: E402


def _make_png_bytes(style: str = "pothole") -> bytes:
    img = Image.new("RGB", (320, 240), (90, 92, 95))
    d = ImageDraw.Draw(img)
    if style == "pothole":
        d.ellipse([70, 50, 250, 190], fill=(28, 26, 25), outline=(140, 130, 120), width=5)
    elif style == "garbage":
        d.rectangle([0, 0, 320, 110], fill=(215, 208, 190))
        d.rectangle([40, 120, 280, 220], fill=(210, 70, 50))
        d.ellipse([110, 140, 220, 210], fill=(55, 165, 95))
    elif style == "repaired":
        d.rectangle([0, 0, 320, 240], fill=(86, 90, 94))
        d.rectangle([60, 45, 260, 195], fill=(60, 64, 68), outline=(110, 114, 118), width=3)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    seed_database_if_empty(db)
    db.close()
    with TestClient(app) as c:
        yield c
    if TEST_DB_PATH.exists():
        try:
            TEST_DB_PATH.unlink()
        except PermissionError:
            pass


def _auth_header(client: TestClient, email: str, password: str) -> dict[str, str]:
    res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_rbac_and_registration(client: TestClient):
    # Register new citizen
    reg = client.post(
        "/api/auth/register",
        json={
            "email": "test.citizen@civicresolve.in",
            "password": "Password123",
            "full_name": "Test Citizen",
            "ward": "Indiranagar",
        },
    )
    assert reg.status_code == 201
    citizen_hdr = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    # Citizen cannot access admin overview
    forbidden = client.get("/api/admin/overview", headers=citizen_hdr)
    assert forbidden.status_code == 403

    # Worker cannot access admin overview
    worker_hdr = _auth_header(client, "ramesh.roads@civicresolve.in", "Worker@123")
    assert client.get("/api/admin/overview", headers=worker_hdr).status_code == 403


def test_public_transparency_strips_pii(client: TestClient):
    res = client.get("/api/issues/public")
    assert res.status_code == 200
    data = res.json()
    assert len(data["items"]) >= 8
    for item in data["items"]:
        assert "reporter" not in item


def test_ai_preview_report_duplicate_and_priority_flow(client: TestClient):
    citizen_hdr = _auth_header(client, "ananya.citizen@civicresolve.in", "Citizen@123")
    pothole_img = _make_png_bytes("pothole")

    # 1. Analyze preview near NPS Koramangala (school + hospital coverage)
    preview = client.post(
        "/api/issues/analyze-preview",
        headers=citizen_hdr,
        data={"latitude": "12.9340", "longitude": "77.6245", "category_hint": "AUTO"},
        files={"image": ("pothole.png", pothole_img, "image/png")},
    )
    assert preview.status_code == 200, preview.text
    p_json = preview.json()
    assert p_json["analysis"]["is_simulated"] is True
    assert 0.0 <= p_json["analysis"]["confidence_score"] <= 1.0

    # 2. Submit report near school
    created = client.post(
        "/api/issues",
        headers=citizen_hdr,
        data={
            "latitude": "12.9349",
            "longitude": "77.6248",
            "title": "Test Pothole Near School",
            "description": "Deep pothole near school crossing",
            "category": "Road Damage",
            "ward": "Koramangala",
        },
        files={"image": ("pothole1.png", pothole_img, "image/png")},
    )
    assert created.status_code == 201, created.text
    issue_a = created.json()["issue"]
    score_near_school = issue_a["priority_detail"]["total_score"]
    assert issue_a["priority_detail"]["sensitive_proximity_score"] is not None

    # 3. Same photo & GPS -> Duplicate detection flags likely_duplicate; link as confirmation
    dup_preview = client.post(
        "/api/issues/analyze-preview",
        headers=citizen_hdr,
        data={"latitude": "12.93495", "longitude": "77.62485", "category_hint": "Road Damage"},
        files={"image": ("pothole_dup.png", pothole_img, "image/png")},
    )
    assert dup_preview.status_code == 200
    cands = dup_preview.json()["duplicate_candidates"]
    match_a = next((c for c in cands if c["master_issue_id"] == issue_a["id"]), None)
    assert match_a is not None
    assert match_a["classification"] == "likely_duplicate"

    # Link as supporting confirmation
    linked = client.post(
        "/api/issues",
        headers=citizen_hdr,
        data={
            "latitude": "12.93495",
            "longitude": "77.62485",
            "link_to_master_id": issue_a["id"],
            "description": "Confirming same pothole",
        },
        files={"image": ("pothole_support.png", pothole_img, "image/png")},
    )
    assert linked.status_code == 201
    assert linked.json()["issue"]["supporting_count"] == 2

    # 4. Different visual image at nearby location (25m away) -> NOT classified likely_duplicate!
    garbage_img = _make_png_bytes("garbage")
    distinct_preview = client.post(
        "/api/issues/analyze-preview",
        headers=citizen_hdr,
        data={"latitude": "12.9351", "longitude": "77.6249", "category_hint": "Garbage Accumulation"},
        files={"image": ("garbage_nearby.png", garbage_img, "image/png")},
    )
    assert distinct_preview.status_code == 200
    d_cands = distinct_preview.json()["duplicate_candidates"]
    match_distinct = next((c for c in d_cands if c["master_issue_id"] == issue_a["id"]), None)
    assert match_distinct is not None
    assert match_distinct["classification"] == "nearby_distinct"

    # 5. Report in area without geo reference coverage -> Sensitive proximity marked Unknown
    remote_created = client.post(
        "/api/issues",
        headers=citizen_hdr,
        data={
            "latitude": "13.1800",
            "longitude": "77.4100",
            "title": "Remote Road Damage",
            "description": "Road damage in unmapped outer sector",
            "category": "Road Damage",
        },
        files={"image": ("remote_pothole.png", pothole_img, "image/png")},
    )
    assert remote_created.status_code == 201
    remote_issue = remote_created.json()["issue"]
    assert remote_issue["priority_detail"]["sensitive_proximity_score"] is None
    assert len(remote_issue["priority_detail"]["unknown_factors"]) == 1
    assert score_near_school > remote_issue["priority_detail"]["total_score"]


def test_admin_assignment_worker_completion_and_verification(client: TestClient):
    admin_hdr = _auth_header(client, "admin.bbmp@civicresolve.in", "Admin@123")
    worker_hdr = _auth_header(client, "ramesh.roads@civicresolve.in", "Worker@123")
    citizen_hdr = _auth_header(client, "ananya.citizen@civicresolve.in", "Citizen@123")

    # Find first open issue
    issues = client.get("/api/issues", headers=admin_hdr).json()["items"]
    target = next(i for i in issues if i["complaint_code"] == "CR-BLR-2026-001")

    # Admin priority override
    ov_res = client.post(
        f"/api/admin/issues/{target['id']}/override-priority",
        headers=admin_hdr,
        json={"priority_level": "Critical", "total_score": 96, "reason": "School reopening tomorrow morning."},
    )
    assert ov_res.status_code == 200
    assert ov_res.json()["issue"]["priority_detail"]["is_override"] is True

    # Smart worker recommendation & assign
    recs = client.get(f"/api/admin/issues/{target['id']}/recommended-workers", headers=admin_hdr).json()["workers"]
    assert len(recs) >= 1
    ramesh = next(w for w in recs if w["employee_code"] == "BLR-RD-104")

    assign_res = client.post(
        f"/api/admin/issues/{target['id']}/assign",
        headers=admin_hdr,
        json={
            "worker_id": ramesh["worker_id"],
            "urgency": "Critical",
            "required_action": "Patch pothole before school buses arrive.",
            "deadline_hours": 12,
        },
    )
    assert assign_res.status_code == 200
    wo_id = assign_res.json()["issue"]["work_orders"][0]["id"]

    # Worker accepts & starts work
    assert client.post(f"/api/worker/work-orders/{wo_id}/status", headers=worker_hdr, json={"status": "Accepted"}).status_code == 200
    assert client.post(f"/api/worker/work-orders/{wo_id}/status", headers=worker_hdr, json={"status": "In Progress"}).status_code == 200

    # Worker cannot complete without photo (missing multipart file -> 422)
    no_photo = client.post(
        f"/api/worker/work-orders/{wo_id}/complete",
        headers=worker_hdr,
        data={"completion_notes": "Done without photo"},
    )
    assert no_photo.status_code == 422

    # Worker uploads completion photo
    repaired_img = _make_png_bytes("repaired")
    comp = client.post(
        f"/api/worker/work-orders/{wo_id}/complete",
        headers=worker_hdr,
        data={"completion_notes": "Resurfaced pothole with hot-mix asphalt and compacted."},
        files={"image": ("after.png", repaired_img, "image/png")},
    )
    assert comp.status_code == 200, comp.text
    assert comp.json()["issue"]["status"] == "Completion Evidence Submitted"

    # Citizen confirms resolved + 5-star feedback
    fb = client.post(
        f"/api/issues/{target['id']}/feedback",
        headers=citizen_hdr,
        json={"confirmed_resolved": True, "rating": 5, "comment": "Smoothly repaired!"},
    )
    assert fb.status_code == 200
    assert fb.json()["issue"]["status"] == "Resolved"


def test_dataset_import_and_csv_export(client: TestClient):
    admin_hdr = _auth_header(client, "admin.bbmp@civicresolve.in", "Admin@123")
    csv_payload = "name,amenity_type,latitude,longitude,ward\nBengaluru Test Hospital,hospital,12.9711,77.6111,MG Road"
    imp = client.post(
        "/api/admin/datasets/import",
        headers=admin_hdr,
        json={
            "dataset_name": "Test Hospital CSV",
            "source_tier": "official_verified",
            "format_type": "csv",
            "target_kind": "amenities",
            "content": csv_payload,
        },
    )
    assert imp.status_code == 200, imp.text
    assert imp.json()["records_imported"] == 1

    csv_export = client.get("/api/admin/export-csv", headers=admin_hdr)
    assert csv_export.status_code == 200
    assert "Complaint ID" in csv_export.text


def test_follow_issue_and_follower_notifications(client: TestClient):
    citizen_hdr = _auth_header(client, "ananya.citizen@civicresolve.in", "Citizen@123")
    citizen2_hdr = _auth_header(client, "rohan.blr@civicresolve.in", "Citizen@123")
    admin_hdr = _auth_header(client, "admin.bbmp@civicresolve.in", "Admin@123")

    issues = client.get("/api/issues", headers=citizen_hdr).json()["items"]
    verified = next(i for i in issues if i["complaint_code"] == "CR-BLR-2026-003")
    pending = next(i for i in issues if i["complaint_code"] == "CR-BLR-2026-002")

    # Cannot follow unverified issue
    bad_flw = client.post(f"/api/issues/{pending['id']}/follow", headers=citizen_hdr)
    assert bad_flw.status_code == 400

    # Follow verified issue
    flw = client.post(f"/api/issues/{verified['id']}/follow", headers=citizen2_hdr)
    # citizen2 may already follow CR-BLR-2026-003 from seed; test duplicate follow prevention + citizen1 follow
    if flw.status_code == 201:
        dup_flw = client.post(f"/api/issues/{verified['id']}/follow", headers=citizen2_hdr)
        assert dup_flw.status_code == 409
    else:
        assert flw.status_code == 409

    # Citizen1 follows CR-BLR-2026-008
    iss8 = next(i for i in issues if i["complaint_code"] == "CR-BLR-2026-008")
    f8 = client.post(f"/api/issues/{iss8['id']}/follow", headers=citizen_hdr)
    assert f8.status_code == 201
    assert f8.json()["is_following"] is True

    # Duplicate follow prevented
    f8_dup = client.post(f"/api/issues/{iss8['id']}/follow", headers=citizen_hdr)
    assert f8_dup.status_code == 409

    # Followed list includes CR-BLR-2026-008
    followed_list = client.get("/api/issues/followed", headers=citizen_hdr).json()["items"]
    assert any(i["id"] == iss8["id"] for i in followed_list)

    # Admin verifies/updates iss8 -> follower receives notification
    client.post(
        f"/api/admin/issues/{iss8['id']}/verify",
        headers=admin_hdr,
        json={"decision": "verify", "note": "Field inspection scheduled."},
    )
    notifs = client.get("/api/notifications", headers=citizen_hdr).json()["items"]
    assert any("CR-BLR-2026-008" in n["title"] for n in notifs)

    # Unfollow works cleanly
    unflw = client.delete(f"/api/issues/{iss8['id']}/follow", headers=citizen_hdr)
    assert unflw.status_code == 200
    assert unflw.json()["is_following"] is False


def test_deadline_alerts_ask_ai_pulse_qr_and_translate(client: TestClient):
    admin_hdr = _auth_header(client, "admin.bbmp@civicresolve.in", "Admin@123")
    citizen_hdr = _auth_header(client, "ananya.citizen@civicresolve.in", "Citizen@123")

    # 1. Deadline alerts (seeded WO-BLR-1007 is overdue, WO-BLR-1008 is approaching)
    dl = client.get("/api/admin/deadline-alerts", headers=admin_hdr)
    assert dl.status_code == 200
    dl_data = dl.json()
    assert dl_data["overdue_count"] >= 1
    assert dl_data["approaching_count"] >= 1

    # 2. Ask Civic AI (data-driven fallback when no external key) + RBAC
    assert (
        client.post(
            "/api/admin/ask-ai",
            headers=citizen_hdr,
            json={"question": "Which issues are overdue?"},
        ).status_code
        == 403
    )
    for q in [
        "Which area has the most pending complaints?",
        "How many critical issues are unresolved?",
        "Which department has the highest workload?",
        "Which issues are overdue?",
    ]:
        ai_res = client.post("/api/admin/ask-ai", headers=admin_hdr, json={"question": q})
        assert ai_res.status_code == 200, ai_res.text
        body = ai_res.json()
        assert body["answer"]
        assert "metrics_snapshot" in body

    # 3. Daily Civic Pulse
    pulse = client.get("/api/admin/daily-pulse", headers=admin_hdr)
    assert pulse.status_code == 200
    p_data = pulse.json()
    assert "summary" in p_data
    assert len(p_data["daily_trend"]) == 7

    # 4. QR Public Issue Tracking strips PII and exact coordinates
    track = client.get("/api/issues/track/CR-BLR-2026-003")
    assert track.status_code == 200, track.text
    t_data = track.json()
    assert t_data["complaint_code"] == "CR-BLR-2026-003"
    assert "latitude" not in t_data
    assert "longitude" not in t_data
    assert "reporter" not in t_data
    assert "progress_percent" in t_data

    # Unverified issue not exposed on public QR tracking
    assert client.get("/api/issues/track/CR-BLR-2026-002").status_code == 404

    # 5. Multilingual translation fallback
    tr = client.post(
        "/api/translate",
        json={"text": "Road Damage Pothole near school", "target_language": "kn"},
    )
    assert tr.status_code == 200
    assert tr.json()["target_language"] == "kn"
    assert tr.json()["translated_text"]

    # 6. Adding photo to existing issue runs AI analysis and appends evidence
    iss7 = next(
        i for i in client.get("/api/issues", headers=citizen_hdr).json()["items"]
        if i["complaint_code"] == "CR-BLR-2026-007"
    )
    pothole_img = _make_png_bytes("pothole")
    add_photo = client.post(
        f"/api/issues/{iss7['id']}/refresh-evidence",
        headers=citizen_hdr,
        data={"caption": "Close-up pipe leak photo", "evidence_type": "supporting", "run_ai_analysis": "true"},
        files={"image": ("leak_extra.png", pothole_img, "image/png")},
    )
    assert add_photo.status_code == 200, add_photo.text
    updated_iss7 = add_photo.json()["issue"]
    assert len(updated_iss7["evidence_items"]) >= 2
    assert updated_iss7["ai_analysis"] is not None
