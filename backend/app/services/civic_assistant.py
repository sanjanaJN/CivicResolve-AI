from datetime import date, datetime, timedelta, timezone
from typing import Optional

import httpx
from sqlalchemy.orm import Session

from app.config import settings
from app.models import CivicIssue, Department, IssueFollower, Notification, WorkOrder


def _utc(dt: Optional[datetime]) -> Optional[datetime]:
    if not dt:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def notify_issue_followers(
    db: Session,
    issue: CivicIssue,
    title: str,
    message: str,
    exclude_user_ids: Optional[set[str]] = None,
) -> int:
    """Create notifications for all followers of an issue without duplicating reporter/actor."""
    excluded = set(exclude_user_ids or set())
    followers = (
        db.query(IssueFollower)
        .filter(IssueFollower.issue_id == issue.id)
        .all()
    )
    created = 0
    for f in followers:
        if f.user_id in excluded:
            continue
        db.add(
            Notification(
                user_id=f.user_id,
                issue_id=issue.id,
                title=title,
                message=message,
            )
        )
        created += 1
    return created


def compute_deadline_info(
    deadline: Optional[datetime],
    wo_status: Optional[str],
    approaching_hours: int = 12,
) -> dict:
    """Compute remaining time, approaching flag, and overdue status from a stored deadline."""
    dl = _utc(deadline)
    if not dl:
        return {
            "deadline_status": "none",
            "remaining_seconds": None,
            "is_overdue": False,
            "is_approaching": False,
        }
    if wo_status in ("Completed", "Verified"):
        return {
            "deadline_status": "completed",
            "remaining_seconds": 0,
            "is_overdue": False,
            "is_approaching": False,
        }

    now = datetime.now(timezone.utc)
    remaining = int((dl - now).total_seconds())
    if remaining < 0:
        return {
            "deadline_status": "overdue",
            "remaining_seconds": remaining,
            "is_overdue": True,
            "is_approaching": False,
        }
    if remaining <= approaching_hours * 3600:
        return {
            "deadline_status": "approaching",
            "remaining_seconds": remaining,
            "is_overdue": False,
            "is_approaching": True,
        }
    return {
        "deadline_status": "on_track",
        "remaining_seconds": remaining,
        "is_overdue": False,
        "is_approaching": False,
    }


def _collect_live_metrics(db: Session) -> dict:
    """Aggregate exact counts from database records for Ask Civic AI."""
    master_issues = db.query(CivicIssue).filter(CivicIssue.is_master == True).all()  # noqa: E712
    departments = db.query(Department).all()
    work_orders = db.query(WorkOrder).all()

    pending_by_ward: dict[str, int] = {}
    unresolved_critical: list[dict] = []
    unresolved_total = 0
    resolved_total = 0
    by_category: dict[str, int] = {}

    for iss in master_issues:
        by_category[iss.category] = by_category.get(iss.category, 0) + 1
        is_closed = iss.status in ("Resolved", "Rejected")
        if iss.status == "Resolved":
            resolved_total += 1
        if not is_closed:
            unresolved_total += 1
            pending_by_ward[iss.ward] = pending_by_ward.get(iss.ward, 0) + 1
            pri_level = (
                iss.priority_assessments[0].priority_level
                if iss.priority_assessments
                else iss.severity
            )
            if pri_level == "Critical" or iss.severity == "Critical":
                unresolved_critical.append(
                    {
                        "complaint_code": iss.complaint_code,
                        "title": iss.title,
                        "ward": iss.ward,
                        "status": iss.status,
                    }
                )

    dept_workloads: list[dict] = []
    for d in departments:
        d_issues = [i for i in master_issues if i.department_id == d.id]
        pending_d = sum(1 for i in d_issues if i.status not in ("Resolved", "Rejected"))
        resolved_d = sum(1 for i in d_issues if i.status == "Resolved")
        dept_workloads.append(
            {
                "code": d.code,
                "name": d.name,
                "pending_count": pending_d,
                "resolved_count": resolved_d,
                "total_count": len(d_issues),
            }
        )
    dept_workloads.sort(key=lambda x: (-x["pending_count"], -x["total_count"]))

    overdue_items: list[dict] = []
    approaching_items: list[dict] = []
    for wo in work_orders:
        info = compute_deadline_info(wo.deadline, wo.status)
        if info["is_overdue"] or info["is_approaching"]:
            issue = wo.issue
            entry = {
                "work_order_code": wo.work_order_code,
                "complaint_code": issue.complaint_code if issue else None,
                "title": issue.title if issue else None,
                "ward": issue.ward if issue else None,
                "worker": wo.assigned_worker.full_name if wo.assigned_worker else "Unassigned",
                "status": wo.status,
                "deadline": _utc(wo.deadline).isoformat() if wo.deadline else None,
                "remaining_seconds": info["remaining_seconds"],
            }
            if info["is_overdue"]:
                overdue_items.append(entry)
            else:
                approaching_items.append(entry)

    sorted_wards = sorted(pending_by_ward.items(), key=lambda kv: -kv[1])
    sorted_cats = sorted(by_category.items(), key=lambda kv: -kv[1])

    return {
        "total_master_issues": len(master_issues),
        "unresolved_total": unresolved_total,
        "resolved_total": resolved_total,
        "pending_by_ward": [{"ward": k, "pending_count": v} for k, v in sorted_wards],
        "unresolved_critical_count": len(unresolved_critical),
        "unresolved_critical_issues": unresolved_critical,
        "department_workloads": dept_workloads,
        "overdue_work_orders": overdue_items,
        "approaching_work_orders": approaching_items,
        "by_category": [{"category": k, "count": v} for k, v in sorted_cats],
    }


def _format_duration_abs(seconds: int) -> str:
    hrs = abs(seconds) // 3600
    mins = (abs(seconds) % 3600) // 60
    if hrs >= 24:
        days = hrs // 24
        rem_h = hrs % 24
        return f"{days}d {rem_h}h"
    if hrs > 0:
        return f"{hrs}h {mins}m"
    return f"{mins}m"


def _data_driven_fallback_answer(question: str, metrics: dict) -> tuple[str, list[dict]]:
    q = question.lower()
    highlights: list[dict] = []

    if any(k in q for k in ("area", "ward", "zone", "most pending", "pending complaint", "where")):
        wards = metrics["pending_by_ward"]
        if not wards:
            return "There are currently 0 pending complaints across all wards.", []
        top_count = wards[0]["pending_count"]
        top_wards = [w for w in wards if w["pending_count"] == top_count]
        ward_names = ", ".join(w["ward"] for w in top_wards)
        highlights = wards[:5]
        return (
            f"{ward_names} {'have' if len(top_wards) > 1 else 'has'} the highest number of pending complaints "
            f"({top_count} unresolved issue{'s' if top_count != 1 else ''}). "
            f"Total unresolved across Bengaluru: {metrics['unresolved_total']}.",
            highlights,
        )

    if any(k in q for k in ("critical", "urgent", "severe")):
        cnt = metrics["unresolved_critical_count"]
        items = metrics["unresolved_critical_issues"]
        if cnt == 0:
            return "There are 0 unresolved critical civic issues right now.", []
        codes = ", ".join(f"{i['complaint_code']} ({i['ward']})" for i in items[:5])
        highlights = items[:5]
        return (
            f"There {'is' if cnt == 1 else 'are'} {cnt} unresolved critical civic issue{'s' if cnt != 1 else ''}: {codes}.",
            highlights,
        )

    if any(k in q for k in ("department", "workload", "team", "busy")):
        depts = metrics["department_workloads"]
        if not depts or depts[0]["pending_count"] == 0:
            return "No departments currently have pending civic workload.", depts[:3]
        top_pending = depts[0]["pending_count"]
        top_depts = [d for d in depts if d["pending_count"] == top_pending]
        names = ", ".join(f"{d['name']} ({d['pending_count']} pending)" for d in top_depts)
        highlights = depts[:5]
        return (
            f"Highest pending workload: {names}. Total unresolved issues across departments: {metrics['unresolved_total']}.",
            highlights,
        )

    if any(k in q for k in ("overdue", "deadline", "late", "delay", "sla")):
        overdue = metrics["overdue_work_orders"]
        approaching = metrics["approaching_work_orders"]
        if not overdue and not approaching:
            return "No assigned work orders are currently overdue or within 12 hours of their deadline.", []
        parts = []
        if overdue:
            desc = ", ".join(
                f"{o['complaint_code'] or o['work_order_code']} ({o['ward']}, overdue by {_format_duration_abs(o['remaining_seconds'])})"
                for o in overdue[:5]
            )
            parts.append(f"{len(overdue)} overdue work order(s): {desc}")
        else:
            parts.append("0 overdue work orders")
        if approaching:
            desc_a = ", ".join(
                f"{a['complaint_code'] or a['work_order_code']} (due in {_format_duration_abs(a['remaining_seconds'])})"
                for a in approaching[:5]
            )
            parts.append(f"{len(approaching)} approaching deadline (<12h): {desc_a}")
        highlights = (overdue + approaching)[:5]
        return "; ".join(parts) + ".", highlights

    if any(k in q for k in ("category", "type", "pothole", "garbage", "common")):
        cats = metrics["by_category"]
        if not cats:
            return "No civic issues recorded in the database yet.", []
        top = cats[0]
        highlights = cats[:5]
        return (
            f"The most reported category is {top['category']} with {top['count']} issue(s) "
            f"out of {metrics['total_master_issues']} total master issues.",
            highlights,
        )

    # Default factual overview summary
    top_ward = metrics["pending_by_ward"][0] if metrics["pending_by_ward"] else None
    top_dept = metrics["department_workloads"][0] if metrics["department_workloads"] else None
    summary_parts = [
        f"Total master issues: {metrics['total_master_issues']} ({metrics['unresolved_total']} unresolved, {metrics['resolved_total']} resolved).",
        f"Unresolved critical issues: {metrics['unresolved_critical_count']}.",
        f"Overdue work orders: {len(metrics['overdue_work_orders'])} (approaching <12h: {len(metrics['approaching_work_orders'])}).",
    ]
    if top_ward:
        summary_parts.append(f"Top pending ward: {top_ward['ward']} ({top_ward['pending_count']} pending).")
    if top_dept:
        summary_parts.append(f"Top department workload: {top_dept['name']} ({top_dept['pending_count']} pending).")
    return " ".join(summary_parts), metrics["pending_by_ward"][:3]


def answer_civic_ai_question(db: Session, question: str) -> dict:
    """Answer admin analytics questions using verified DB metrics and optional Gemini API."""
    metrics = _collect_live_metrics(db)

    if settings.GEMINI_API_KEY:
        try:
            prompt = (
                "You are CivicResolve AI Assistant for Bengaluru BBMP officials. "
                "Answer the admin's question concisely using ONLY the verified JSON database metrics below. "
                "Do not invent or estimate any numbers not present in the JSON.\n\n"
                f"VERIFIED_METRICS:\n{metrics}\n\n"
                f"QUESTION: {question}"
            )
            url = (
                f"https://generativelanguage.googleapis.com/v1beta/models/"
                f"{settings.AI_VISION_MODEL}:generateContent?key={settings.GEMINI_API_KEY}"
            )
            with httpx.Client(timeout=12.0) as client:
                resp = client.post(
                    url,
                    json={"contents": [{"parts": [{"text": prompt}]}]},
                )
                resp.raise_for_status()
                body = resp.json()
                answer_text = (
                    body.get("candidates", [{}])[0]
                    .get("content", {})
                    .get("parts", [{}])[0]
                    .get("text", "")
                    .strip()
                )
                if answer_text:
                    return {
                        "answer": answer_text,
                        "mode": "gemini_civic_ai",
                        "is_ai_generated": True,
                        "disclosure": f"Answered via {settings.AI_VISION_MODEL} grounded strictly in live database metrics.",
                        "highlights": metrics["pending_by_ward"][:4],
                        "metrics_snapshot": {
                            "total_master_issues": metrics["total_master_issues"],
                            "unresolved_total": metrics["unresolved_total"],
                            "unresolved_critical_count": metrics["unresolved_critical_count"],
                            "overdue_count": len(metrics["overdue_work_orders"]),
                        },
                    }
        except Exception:
            pass

    answer_text, highlights = _data_driven_fallback_answer(question, metrics)
    return {
        "answer": answer_text,
        "mode": "data_driven_fallback",
        "is_ai_generated": False,
        "disclosure": "Data-Driven Query Fallback: Computed directly from live SQLite/PostgreSQL records without external LLM.",
        "highlights": highlights,
        "metrics_snapshot": {
            "total_master_issues": metrics["total_master_issues"],
            "unresolved_total": metrics["unresolved_total"],
            "unresolved_critical_count": metrics["unresolved_critical_count"],
            "overdue_count": len(metrics["overdue_work_orders"]),
        },
    }


_PHRASE_TRANSLATIONS: dict[str, dict[str, str]] = {
    "kn": {
        "Road Damage": "ರಸ್ತೆ ಹಾನಿ",
        "Pothole": "ಗುಂಡಿ",
        "Garbage Accumulation": "ಕಸದ ರಾಶಿ",
        "Waterlogging & Flooding": "ನೀರು ನಿಲ್ಲುವಿಕೆ ಮತ್ತು ಪ್ರವಾಹ",
        "Broken Streetlights": "ಮುರಿದ ಬೀದಿ ದೀಪಗಳು",
        "Damaged Drainage": "ಹಾನಿಗೊಳಗಾದ ಒಳಚರಂಡಿ",
        "Water Leakage": "ನೀರಿನ ಸೋರಿಕೆ",
        "Broken Footpaths": "ಮುರಿದ ಪಾದಚಾರಿ ಮಾರ್ಗ",
        "Fallen Trees": "ಬಿದ್ದ ಮರಗಳು",
        "Public Sanitation": "ಸಾರ್ವಜನಿಕ ನೈರ್ಮಲ್ಯ",
        "Other Civic Infrastructure": "ಇತರೆ ನಾಗರಿಕ ಮೂಲಸೌಕರ್ಯ",
        "Priority Assigned": "ಆದ್ಯತೆ ನಿಗದಿಯಾಗಿದೆ",
        "Government Verified": "ಸರ್ಕಾರದಿಂದ ಪರಿಶೀಲಿಸಲಾಗಿದೆ",
        "Worker Assigned": "ಕೆಲಸಗಾರನನ್ನು ನಿಯೋಜಿಸಲಾಗಿದೆ",
        "In Progress": "ಕೆಲಸ ಪ್ರಗತಿಯಲ್ಲಿದೆ",
        "Completion Evidence Submitted": "ಪೂರ್ಣಗೊಳಿಸಿದ ಪುರಾವೆ ಸಲ್ಲಿಸಲಾಗಿದೆ",
        "Resolved": "ಪರಿಹರಿಸಲಾಗಿದೆ",
        "Reopened": "ಮರುತೆರೆಯಲಾಗಿದೆ",
    },
    "hi": {
        "Road Damage": "सड़क क्षति",
        "Pothole": "गड्ढा",
        "Garbage Accumulation": "कचरे का ढेर",
        "Waterlogging & Flooding": "जलभराव और बाढ़",
        "Broken Streetlights": "खराब स्ट्रीटलाइट",
        "Damaged Drainage": "क्षतिग्रस्त नाली",
        "Water Leakage": "पानी का रिसाव",
        "Broken Footpaths": "टूटा फुटपाथ",
        "Fallen Trees": "गिरे हुए पेड़",
        "Public Sanitation": "सार्वजनिक स्वच्छता",
        "Other Civic Infrastructure": "अन्य नागरिक बुनियादी ढांचा",
        "Priority Assigned": "प्राथमिकता निर्धारित",
        "Government Verified": "सरकारी स्तर पर सत्यापित",
        "Worker Assigned": "कर्मचारी नियुक्त",
        "In Progress": "कार्य प्रगति पर है",
        "Completion Evidence Submitted": "कार्य पूर्ण होने का प्रमाण जमा",
        "Resolved": "समाधान हो गया",
        "Reopened": "पुनः खोला गया",
    },
}


def translate_civic_text(text: str, target_language: str) -> dict:
    """Translate complaint descriptions via Gemini if available, otherwise rule/phrase fallback."""
    clean_text = text.strip()
    if target_language == "en" or not clean_text:
        return {
            "translated_text": clean_text,
            "target_language": target_language,
            "is_fallback": False,
            "disclosure": "Original English text.",
        }

    lang_name = "Kannada" if target_language == "kn" else "Hindi"
    if settings.GEMINI_API_KEY:
        try:
            prompt = (
                f"Translate the following Bengaluru civic complaint text accurately into {lang_name}. "
                "Return ONLY the translated text without commentary.\n\n"
                f"{clean_text}"
            )
            url = (
                f"https://generativelanguage.googleapis.com/v1beta/models/"
                f"{settings.AI_VISION_MODEL}:generateContent?key={settings.GEMINI_API_KEY}"
            )
            with httpx.Client(timeout=10.0) as client:
                resp = client.post(url, json={"contents": [{"parts": [{"text": prompt}]}]})
                resp.raise_for_status()
                translated = (
                    resp.json()
                    .get("candidates", [{}])[0]
                    .get("content", {})
                    .get("parts", [{}])[0]
                    .get("text", "")
                    .strip()
                )
                if translated:
                    return {
                        "translated_text": translated,
                        "target_language": target_language,
                        "is_fallback": False,
                        "disclosure": f"Translated to {lang_name} via Gemini.",
                    }
        except Exception:
            pass

    # Deterministic fallback: substitute known civic terms and preserve original context clearly
    mapping = _PHRASE_TRANSLATIONS.get(target_language, {})
    replaced = clean_text
    for src, dst in mapping.items():
        if src.lower() in replaced.lower():
            # Case-insensitive simple replacement preserving surrounding context
            idx = replaced.lower().find(src.lower())
            while idx != -1:
                replaced = replaced[:idx] + f"{dst} ({src})" + replaced[idx + len(src) :]
                idx = replaced.lower().find(src.lower(), idx + len(dst) + len(src) + 3)

    prefix = "ನಾಗರಿಕ ವರದಿ" if target_language == "kn" else "नागरिक शिकायत"
    return {
        "translated_text": f"[{prefix}] {replaced}",
        "target_language": target_language,
        "is_fallback": True,
        "disclosure": f"Offline translation fallback ({lang_name} civic dictionary active; live translation API not configured).",
    }


def compute_daily_pulse(
    db: Session,
    target_date_str: Optional[str] = None,
    ward: Optional[str] = None,
) -> dict:
    """Compute Daily Civic Pulse statistics and 7-day trend from real database records."""
    if target_date_str:
        try:
            selected_date = date.fromisoformat(target_date_str)
        except ValueError:
            selected_date = datetime.now(timezone.utc).date()
    else:
        selected_date = datetime.now(timezone.utc).date()

    q = db.query(CivicIssue).filter(CivicIssue.is_master == True)  # noqa: E712
    all_master = q.all()
    available_wards = sorted({i.ward for i in all_master if i.ward})

    filtered = [i for i in all_master if not ward or i.ward == ward]

    new_on_date = 0
    resolved_on_date = 0
    critical_unresolved = 0
    pending_total = 0
    by_category_date: dict[str, int] = {}
    by_ward_date: dict[str, dict] = {}

    trend_dates = [selected_date - timedelta(days=offset) for offset in range(6, -1, -1)]
    trend_map: dict[str, dict] = {
        d.isoformat(): {"date": d.isoformat(), "label": d.strftime("%b %d"), "new_reports": 0, "resolved_reports": 0}
        for d in trend_dates
    }

    for iss in filtered:
        created_utc = _utc(iss.created_at)
        resolved_utc = _utc(iss.resolved_at)
        c_date = created_utc.date() if created_utc else None
        r_date = resolved_utc.date() if resolved_utc else None

        if c_date == selected_date:
            new_on_date += 1
            by_category_date[iss.category] = by_category_date.get(iss.category, 0) + 1
            w_entry = by_ward_date.setdefault(iss.ward, {"ward": iss.ward, "new_reports": 0, "pending": 0})
            w_entry["new_reports"] += 1

        if r_date == selected_date and iss.status == "Resolved":
            resolved_on_date += 1

        if iss.status not in ("Resolved", "Rejected"):
            pending_total += 1
            pri_level = iss.priority_assessments[0].priority_level if iss.priority_assessments else iss.severity
            if pri_level == "Critical" or iss.severity == "Critical":
                critical_unresolved += 1
            w_entry = by_ward_date.setdefault(iss.ward, {"ward": iss.ward, "new_reports": 0, "pending": 0})
            w_entry["pending"] += 1

        if c_date and c_date.isoformat() in trend_map:
            trend_map[c_date.isoformat()]["new_reports"] += 1
        if r_date and iss.status == "Resolved" and r_date.isoformat() in trend_map:
            trend_map[r_date.isoformat()]["resolved_reports"] += 1

    return {
        "selected_date": selected_date.isoformat(),
        "ward": ward or "All Wards",
        "available_wards": available_wards,
        "summary": {
            "new_reports": new_on_date,
            "resolved_reports": resolved_on_date,
            "critical_issues": critical_unresolved,
            "pending_complaints": pending_total,
            "total_matching_issues": len(filtered),
        },
        "daily_trend": list(trend_map.values()),
        "by_category_on_date": [
            {"category": k, "count": v}
            for k, v in sorted(by_category_date.items(), key=lambda x: -x[1])
        ],
        "by_ward_snapshot": sorted(by_ward_date.values(), key=lambda x: (-x["pending"], -x["new_reports"])),
    }
