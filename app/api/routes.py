"""REST API endpoints for tasks, categories, and subtasks."""

from flask import current_app, jsonify, request
from flask_login import current_user, login_required
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload

from app.api import api_bp
from app.extensions import db
from app.models import (
    TASK_PRIORITIES,
    TASK_STATUSES,
    VALID_THEMES,
    Category,
    Subtask,
    Task,
    User,
    get_or_create_user_settings,
)
from app.tasks.services import (
    get_user_categories_with_counts,
    get_user_dashboard_metrics,
    log_task_activity,
    parse_task_filters,
    query_user_tasks,
    validate_category_payload,
    validate_subtask_payload,
    validate_task_payload,
)


def _json_payload():
    """Return parsed JSON body or None if invalid."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return None
    return data


def _validation_error(errors: dict, message: str = "Validation failed."):
    """Return a consistent 400 JSON validation error response."""
    return jsonify({"error": message, "errors": errors}), 400


def _get_owned_task(task_id: int):
    """Fetch a task only if it belongs to the current user."""
    return (
        Task.query.options(
            selectinload(Task.category),
            selectinload(Task.subtasks),
        )
        .filter_by(id=task_id, user_id=current_user.id)
        .first()
    )


def _get_owned_category(category_id: int):
    """Fetch a category only if it belongs to the current user."""
    return Category.query.filter_by(id=category_id, user_id=current_user.id).first()


def _get_owned_subtask(subtask_id: int):
    """Fetch a subtask only if its parent task belongs to the current user."""
    return (
        Subtask.query.join(Task, Subtask.task_id == Task.id)
        .filter(Subtask.id == subtask_id, Task.user_id == current_user.id)
        .first()
    )


# ---------------------------------------------------------------------------
# Task endpoints
# ---------------------------------------------------------------------------


@api_bp.route("/settings", methods=["GET", "PATCH"])
@login_required
def user_settings_api():
    """Get or update user appearance, notification, and productivity settings."""
    settings = get_or_create_user_settings(current_user.id)
    if request.method == "GET":
        return jsonify({
            "settings": settings.to_dict(),
            "profile": {
                "full_name": current_user.full_name,
                "email": current_user.email,
            },
        }), 200

    data = _json_payload()
    if data is None:
        return jsonify({"error": "Invalid or missing JSON payload."}), 400

    if "theme" in data:
        if data["theme"] not in VALID_THEMES:
            return _validation_error({"theme": "Theme must be light, dark, or system."})
        settings.theme = data["theme"]

    if "avatar_url" in data and isinstance(data["avatar_url"], str):
        # External URLs are no longer accepted for profile photos
        pass

    for bool_field in (
        "notify_reminders",
        "notify_upcoming",
        "notify_overdue",
        "notify_daily_plan",
        "notify_achievements",
        "onboarding_completed",
    ):
        if bool_field in data:
            setattr(settings, bool_field, bool(data[bool_field]))

    if "default_priority" in data:
        if data["default_priority"] not in TASK_PRIORITIES:
            return _validation_error({"default_priority": "Invalid priority."})
        settings.default_priority = data["default_priority"]

    int_bounds = {
        "work_start_hour": (0, 23),
        "work_end_hour": (0, 23),
        "daily_task_goal": (1, 100),
        "pomodoro_focus_min": (5, 180),
        "pomodoro_short_break_min": (1, 60),
        "pomodoro_long_break_min": (5, 90),
        "daily_study_goal_min": (15, 720),
    }
    for field, (lo, hi) in int_bounds.items():
        if field in data:
            try:
                val = int(data[field])
            except (TypeError, ValueError):
                return _validation_error({field: f"{field} must be a number."})
            if val < lo or val > hi:
                return _validation_error({field: f"{field} must be between {lo} and {hi}."})
            setattr(settings, field, val)

    if "hidden_widgets" in data and isinstance(data["hidden_widgets"], list):
        settings.set_hidden_widgets([str(w) for w in data["hidden_widgets"]])

    db.session.commit()
    return jsonify({"message": "Settings saved.", "settings": settings.to_dict()}), 200


@api_bp.route("/profile", methods=["PATCH"])
@login_required
def update_profile_api():
    """Update authenticated user's name, email, and avatar URL."""
    data = _json_payload()
    if data is None:
        return jsonify({"error": "Invalid or missing JSON payload."}), 400

    settings = get_or_create_user_settings(current_user.id)

    if "full_name" in data:
        name = (data.get("full_name") or "").strip()
        if not name or len(name) > 120:
            return _validation_error({"full_name": "Full name must be 1 to 120 characters."})
        current_user.full_name = name

    if "email" in data:
        email = User.normalize_email(data.get("email") or "")
        if not email or "@" not in email or len(email) > 255:
            return _validation_error({"email": "Please enter a valid email address."})
        existing = User.query.filter(User.email == email, User.id != current_user.id).first()
        if existing is not None:
            return _validation_error({"email": "An account with this email already exists."})
        current_user.email = email

    if "avatar_url" in data and isinstance(data["avatar_url"], str):
        # External URLs are no longer accepted for profile photos
        pass

    db.session.commit()
    return jsonify({
        "message": "Profile updated.",
        "profile": {
            "full_name": current_user.full_name,
            "email": current_user.email,
            "avatar_url": settings.avatar_url,
        },
    }), 200


@api_bp.route("/profile/photo", methods=["GET", "POST", "DELETE"])
@login_required
def profile_photo_api():
    """Serve, upload, or remove the authenticated user's private profile photo."""
    import os
    import uuid
    from flask import current_app, send_from_directory
    from flask_login import logout_user

    avatar_dir = os.path.join(current_app.instance_path, "uploads", "avatars")
    os.makedirs(avatar_dir, exist_ok=True)
    settings = get_or_create_user_settings(current_user.id)

    def _delete_existing_file():
        if settings.avatar_url:
            old_path = os.path.join(avatar_dir, os.path.basename(settings.avatar_url))
            if os.path.isfile(old_path):
                try:
                    os.remove(old_path)
                except OSError:
                    pass

    if request.method == "GET":
        if not settings.avatar_url:
            return jsonify({"error": "No profile photo."}), 404
        filename = os.path.basename(settings.avatar_url)
        file_path = os.path.join(avatar_dir, filename)
        if not os.path.isfile(file_path):
            return jsonify({"error": "Profile photo not found."}), 404
        return send_from_directory(avatar_dir, filename)

    if request.method == "DELETE":
        _delete_existing_file()
        settings.avatar_url = ""
        db.session.commit()
        return jsonify({"message": "Profile photo removed."}), 200

    # POST: upload new photo
    if "photo" not in request.files:
        return _validation_error({"photo": "Please choose an image file."})

    file = request.files["photo"]
    if not file or not file.filename:
        return _validation_error({"photo": "Please choose an image file."})

    ext = file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
    if ext not in ("jpg", "jpeg", "png", "webp"):
        return _validation_error({"photo": "Only JPG, JPEG, PNG, and WEBP images are allowed."})

    raw = file.read(5 * 1024 * 1024 + 1)
    if len(raw) > 5 * 1024 * 1024:
        return _validation_error({"photo": "Image must be 5 MB or smaller."})

    # Validate magic bytes to prevent unsafe/executable uploads
    is_jpeg = raw.startswith(b"\xff\xd8\xff")
    is_png = raw.startswith(b"\x89PNG\r\n\x1a\n")
    is_webp = raw.startswith(b"RIFF") and raw[8:12] == b"WEBP"
    if not (is_jpeg or is_png or is_webp):
        return _validation_error({"photo": "Invalid image file content."})

    _delete_existing_file()
    unique_name = f"{uuid.uuid4().hex}.{ext}"
    with open(os.path.join(avatar_dir, unique_name), "wb") as f:
        f.write(raw)

    settings.avatar_url = unique_name
    db.session.commit()
    return jsonify({"message": "Profile photo updated.", "photo_url": "/api/profile/photo"}), 200


@api_bp.route("/account", methods=["DELETE"])
@login_required
def delete_account_api():
    """Permanently delete the authenticated user's account after password confirmation."""
    import os
    from flask import current_app
    from flask_login import logout_user

    data = _json_payload()
    if data is None:
        return jsonify({"error": "Invalid or missing JSON payload."}), 400

    password = data.get("password") or ""
    if not current_user.check_password(password):
        return _validation_error({"password": "Incorrect password. Account was not deleted."})

    settings = get_or_create_user_settings(current_user.id)
    if settings.avatar_url:
        avatar_dir = os.path.join(current_app.instance_path, "uploads", "avatars")
        old_path = os.path.join(avatar_dir, os.path.basename(settings.avatar_url))
        if os.path.isfile(old_path):
            try:
                os.remove(old_path)
            except OSError:
                pass

    user_to_delete = current_user._get_current_object()
    logout_user()
    db.session.delete(user_to_delete)
    db.session.commit()
    return jsonify({"message": "Your account has been deleted."}), 200


@api_bp.route("/account/password", methods=["POST"])
@login_required
def change_password_api():
    """Change the authenticated user's password."""
    data = _json_payload()
    if data is None:
        return jsonify({"error": "Invalid or missing JSON payload."}), 400

    current_pw = data.get("current_password") or ""
    new_pw = data.get("new_password") or ""
    confirm_pw = data.get("confirm_password") or ""

    if not current_user.check_password(current_pw):
        return _validation_error({"current_password": "Current password is incorrect."})
    if len(new_pw) < 8:
        return _validation_error({"new_password": "New password must be at least 8 characters."})
    if new_pw != confirm_pw:
        return _validation_error({"confirm_password": "Passwords do not match."})

    current_user.set_password(new_pw)
    db.session.commit()
    return jsonify({"message": "Password updated successfully."}), 200


@api_bp.route("/ai/assistant", methods=["POST"])
@login_required
def ai_assistant_api():
    """Persistent, database-grounded AI productivity assistant for the authenticated user."""
    import json
    import os
    import re
    import urllib.error
    import urllib.request
    from datetime import date, timedelta
    from app.models import AIConversation, AIMessage, Assignment, Exam, StudyPlan, StudyTask

    data = _json_payload()
    if data is None:
        return jsonify({"error": "Invalid or missing JSON payload."}), 400

    prompt = (data.get("message") or "").strip()
    if not prompt:
        return _validation_error({"message": "Please enter a question or request."})

    conv_id = data.get("conversation_id")
    conv = None
    if conv_id:
        conv = AIConversation.query.filter_by(id=int(conv_id), user_id=current_user.id).first()
    if conv is None:
        conv = (
            AIConversation.query.filter_by(user_id=current_user.id)
            .order_by(AIConversation.updated_at.desc(), AIConversation.id.desc())
            .first()
        )
    if conv is None:
        conv = AIConversation(user_id=current_user.id, title=prompt[:60])
        db.session.add(conv)
        db.session.flush()
    elif conv.title == "New Chat":
        conv.title = prompt[:60]

    db.session.add(AIMessage(conversation_id=conv.id, role="user", content=prompt))
    db.session.flush()

    q = prompt.lower()
    today = date.today()
    tasks = Task.query.filter_by(user_id=current_user.id, is_archived=False).all()
    assignments = Assignment.query.filter_by(user_id=current_user.id).order_by(Assignment.submission_date.asc()).all()
    exams = Exam.query.filter_by(user_id=current_user.id).order_by(Exam.exam_date.asc()).all()
    study_tasks = StudyTask.query.filter_by(user_id=current_user.id).all()
    plans = StudyPlan.query.filter_by(user_id=current_user.id).all()

    def _finish(reply_text, requires_confirmation=False, configured=True, action_taken=None):
        db.session.add(AIMessage(conversation_id=conv.id, role="assistant", content=reply_text))
        db.session.commit()
        return jsonify({
            "reply": reply_text,
            "conversation_id": conv.id,
            "requires_confirmation": requires_confirmation,
            "configured": configured,
            "action_taken": action_taken,
        }), 200

    # 1. Destructive actions require confirmation
    if any(w in q for w in ("delete ", "remove ")):
        return _finish(
            f"Please confirm before I delete anything: \"{prompt[:100]}\". Use the Delete button on the item to confirm.",
            requires_confirmation=True,
        )

    # 2. Controlled creation actions
    if any(w in q for w in ("add ", "create ")) and "assignment" in q:
        due = today + timedelta(days=1) if "tomorrow" in q else today
        cleaned = re.sub(r"^(add|create)\s+(a|an|the)?\s*", "", prompt, flags=re.I)
        cleaned = re.sub(r"\s+due\s+(tomorrow|today).*$", "", cleaned, flags=re.I).strip() or "New Assignment"
        item = Assignment(user_id=current_user.id, title=cleaned[:160], submission_date=due, status="Pending")
        db.session.add(item)
        db.session.flush()
        return _finish(f"Added assignment: \"{item.title}\" (Due {due.isoformat()}).", action_taken="assignment_created")

    if any(w in q for w in ("add ", "create ")) and "study task" in q:
        cleaned = re.sub(r"^(add|create)\s+(a|an|the)?\s*study\s+task\s*(for|on|about)?\s*", "", prompt, flags=re.I).strip() or "Study Session"
        item = StudyTask(user_id=current_user.id, topic=cleaned[:160], study_date=today)
        db.session.add(item)
        db.session.flush()
        return _finish(f"Added study task: \"{item.topic}\" for {today.isoformat()}.", action_taken="study_task_created")

    if any(w in q for w in ("add ", "create ")) and "task" in q:
        m = re.search(r"(?:called|named|titled)\s+(.+)$", prompt, flags=re.I)
        title = m.group(1).strip() if m else re.sub(r"^(add|create)\s+(a|an|the)?\s*(personal\s+)?task\s*", "", prompt, flags=re.I).strip()
        title = title or "Personal Task"
        item = Task(user_id=current_user.id, title=title[:160], task_type="general")
        db.session.add(item)
        db.session.flush()
        return _finish(f"Created personal task: \"{item.title}\".", action_taken="task_created")

    # 3. Fast local DB retrieval & follow-up context
    if "assignment" in q:
        pending_a = [a for a in assignments if a.status != "Submitted"]
        if not pending_a:
            return _finish("You have no pending assignments right now.")
        lines = [f"• {a.title} (Due {a.submission_date.isoformat()})" for a in pending_a[:8]]
        return _finish(f"You have {len(pending_a)} pending assignment(s):\n" + "\n".join(lines))

    if "exam" in q:
        if not exams:
            return _finish("You have no upcoming exams scheduled.")
        lines = [f"• {e.name} ({e.exam_date.isoformat()})" for e in exams[:8]]
        return _finish(f"You have {len(exams)} upcoming exam(s):\n" + "\n".join(lines))

    if "nearest" in q or "which one" in q:
        recent_msgs = AIMessage.query.filter_by(conversation_id=conv.id).order_by(AIMessage.id.desc()).limit(4).all()
        recent_text = " ".join(m.content.lower() for m in recent_msgs)
        if "exam" in recent_text and exams:
            return _finish(f"Your nearest exam is \"{exams[0].name}\" on {exams[0].exam_date.isoformat()}.")
        if "assignment" in recent_text and assignments:
            return _finish(f"Your nearest assignment is \"{assignments[0].title}\" due {assignments[0].submission_date.isoformat()}.")

    if "pending task" in q or "my task" in q:
        pending_t = [t for t in tasks if t.status != "Completed"]
        if not pending_t:
            return _finish("You have no pending personal tasks.")
        lines = [f"• {t.title} [{t.priority}]" for t in pending_t[:8]]
        return _finish(f"You have {len(pending_t)} pending task(s):\n" + "\n".join(lines))

    if "study plan" in q:
        if not plans:
            return _finish("You have no study plans yet. Visit My Plans to create one!")
        lines = [f"• {p.title} [{p.status}]" for p in plans[:8]]
        return _finish(f"Your study plans:\n" + "\n".join(lines))

    # 4. Gemini LLM with compact context (last 6 messages + compact DB summary)
    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not gemini_key:
        return _finish(
            "TASKORA AI is not configured yet. Add GEMINI_API_KEY to your .env file to enable AI responses.",
            configured=False,
        )

    history = AIMessage.query.filter_by(conversation_id=conv.id).order_by(AIMessage.id.desc()).limit(6).all()
    history_text = "\n".join(f"{m.role}: {m.content}" for m in reversed(history))
    db_summary = (
        f"Tasks({len(tasks)}), Assignments({len(assignments)}), Exams({len(exams)}), "
        f"StudyTasks({len(study_tasks)}), Plans({len(plans)})."
    )
    full_prompt = (
        f"You are TASKORA AI for {current_user.full_name}. Data: {db_summary}\n"
        f"Recent conversation:\n{history_text}\n"
        f"Reply concisely and never invent tasks."
    )

    try:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-flash-latest:generateContent?key={gemini_key}"
        body = json.dumps({"contents": [{"parts": [{"text": full_prompt}]}]}).encode("utf-8")
        req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=90) as resp:
            res_json = json.loads(resp.read().decode("utf-8"))
        reply = res_json["candidates"][0]["content"]["parts"][0]["text"]
    except TimeoutError:
        return jsonify({"error": "Sorry, the response is taking longer than expected. Please try again."}), 504
    except Exception as exc:
        safe_msg = str(exc).split("key=")[0]
        return jsonify({"error": f"AI provider error ({type(exc).__name__}): {safe_msg}"}), 502

    return _finish(reply)

    if "exam" in q:
        exams = [t for t in pending if t.task_type == "exam"]
        if not exams:
            reply = "You have no upcoming exams scheduled right now."
        else:
            lines = [f"• {t.title}" + (f" (Exam: {t.due_date.isoformat()})" if t.due_date else "") for t in exams[:8]]
            reply = f"You have {len(exams)} upcoming exam(s):\n" + "\n".join(lines)
    elif "assignment" in q:
        assigns = [t for t in pending if t.task_type in ("assignment", "general", "project")]
        if not assigns:
            reply = "You have no pending assignments!"
        else:
            lines = [f"• {t.title} [{t.priority}]" + (f" — Due {t.due_date.isoformat()}" if t.due_date else "") for t in assigns[:8]]
            reply = f"You have {len(assigns)} pending assignment(s):\n" + "\n".join(lines)
    elif "subject" in q:
        by_sub = {}
        for t in pending:
            sub_name = t.category.name if t.category else "General"
            by_sub[sub_name] = by_sub.get(sub_name, 0) + 1
        if not by_sub:
            reply = "All subjects are caught up!"
        else:
            lines = [f"• {name}: {cnt} pending task(s)" for name, cnt in by_sub.items()]
            reply = "Subjects with pending tasks:\n" + "\n".join(lines)
    elif "overdue" in q:
        if not overdue:
            reply = "Great news—you have 0 overdue tasks right now!"
        else:
            lines = [f"• {t.title} (Due {t.due_date.isoformat()}, {t.priority})" for t in overdue[:8]]
            reply = f"You have {len(overdue)} overdue task(s):\n" + "\n".join(lines)
    elif any(w in q for w in ("summary", "summarize", "status", "how many")):
        reply = (
            f"Here is your real-time task summary:\n"
            f"• Pending: {len(pending)} ({len(due_today)} due today, {len(overdue)} overdue)\n"
            f"• Completed: {len(completed)}\n"
            f"• Daily goal: {settings.daily_task_goal} tasks/day"
        )
    elif any(w in q for w in ("priority", "priorities", "focus", "what should i do")):
        ranked = sorted(
            pending,
            key=lambda t: (not t.is_overdue, t.due_date != today, {"Urgent": 0, "High": 1, "Medium": 2, "Low": 3}.get(t.priority, 4)),
        )[:5]
        if not ranked:
            reply = "You have no pending tasks! Enjoy your free time or add a new goal."
        else:
            lines = [f"{i+1}. {t.title} [{t.priority}]" + (f" — Due {t.due_date.isoformat()}" if t.due_date else "") for i, t in enumerate(ranked)]
            reply = "Recommended priorities for today:\n" + "\n".join(lines)
    elif "schedule" in q or "plan" in q:
        hour = settings.work_start_hour
        if not pending:
            reply = "No pending tasks to schedule."
        else:
            lines = []
            for t in pending[:5]:
                dur = t.estimated_minutes or 30
                lines.append(f"• {hour:02d}:00 — {t.title} ({dur} min)")
                hour = min(23, hour + max(1, round(dur / 60)))
            reply = f"Suggested daily schedule (starting {settings.work_start_hour:02d}:00):\n" + "\n".join(lines)
    else:
        # Natural-language keyword search across user's tasks
        tokens = [w for w in q.split() if len(w) > 2]
        matches = [
            t for t in tasks
            if any(tok in (t.title or "").lower() or tok in (t.description or "").lower() for tok in tokens)
        ][:6]
        if matches:
            lines = [f"• {t.title} [{t.status}, {t.priority}]" for t in matches]
            reply = f"Found {len(matches)} matching task(s):\n" + "\n".join(lines)
        else:
            reply = (
                f"You currently have {len(pending)} pending and {len(completed)} completed tasks. "
                f"Ask me about overdue tasks, daily priorities, a daily schedule, or search by keyword!"
            )

    return jsonify({
        "reply": reply,
        "requires_confirmation": False,
        "stats": {"pending": len(pending), "completed": len(completed), "overdue": len(overdue)},
    }), 200


@api_bp.route("/plans", methods=["GET", "POST"])
@login_required
def study_plans_api():
    """List or create study plans for the authenticated student."""
    from datetime import date
    from app.models import PLAN_STATUSES, PLAN_TYPES, StudyPlan

    if request.method == "GET":
        plans = (
            StudyPlan.query.options(selectinload(StudyPlan.category))
            .filter_by(user_id=current_user.id)
            .order_by(StudyPlan.target_date.is_(None), StudyPlan.target_date.asc(), StudyPlan.created_at.desc())
            .all()
        )
        return jsonify({"plans": [p.to_dict() for p in plans]}), 200

    data = _json_payload()
    if data is None:
        return jsonify({"error": "Invalid or missing JSON payload."}), 400

    title = (data.get("title") or "").strip()
    if not title or len(title) > 160:
        return _validation_error({"title": "Plan title is required (max 160 chars)."})

    plan_type = data.get("plan_type", "daily")
    if plan_type not in PLAN_TYPES:
        plan_type = "daily"

    target_date = None
    if data.get("target_date"):
        try:
            target_date = date.fromisoformat(str(data["target_date"]))
        except ValueError:
            return _validation_error({"target_date": "Invalid date format (YYYY-MM-DD)."})

    cat_id = data.get("category_id") or None
    if cat_id:
        cat = Category.query.filter_by(id=int(cat_id), user_id=current_user.id).first()
        cat_id = cat.id if cat else None

    plan = StudyPlan(
        user_id=current_user.id,
        category_id=cat_id,
        title=title,
        plan_type=plan_type,
        target_date=target_date,
        duration_minutes=int(data["duration_minutes"]) if data.get("duration_minutes") else None,
        status=data.get("status") if data.get("status") in PLAN_STATUSES else "Planned",
        notes=(data.get("notes") or "").strip()[:5000],
    )
    db.session.add(plan)
    db.session.commit()
    return jsonify({"message": "Study plan created.", "plan": plan.to_dict()}), 201


@api_bp.route("/plans/<int:plan_id>", methods=["PATCH", "DELETE"])
@login_required
def study_plan_detail_api(plan_id: int):
    """Update or delete a user-owned study plan."""
    from datetime import date
    from app.models import PLAN_STATUSES, PLAN_TYPES, StudyPlan

    plan = StudyPlan.query.filter_by(id=plan_id, user_id=current_user.id).first()
    if plan is None:
        return jsonify({"error": "Study plan not found."}), 404

    if request.method == "DELETE":
        db.session.delete(plan)
        db.session.commit()
        return jsonify({"message": "Study plan deleted."}), 200

    data = _json_payload()
    if data is None:
        return jsonify({"error": "Invalid or missing JSON payload."}), 400

    if "title" in data:
        t = (data["title"] or "").strip()
        if not t:
            return _validation_error({"title": "Plan title cannot be empty."})
        plan.title = t[:160]
    if "plan_type" in data and data["plan_type"] in PLAN_TYPES:
        plan.plan_type = data["plan_type"]
    if "status" in data and data["status"] in PLAN_STATUSES:
        plan.status = data["status"]
    if "notes" in data:
        plan.notes = (data["notes"] or "").strip()[:5000]
    if "duration_minutes" in data:
        plan.duration_minutes = int(data["duration_minutes"]) if data["duration_minutes"] else None
    if "target_date" in data:
        plan.target_date = date.fromisoformat(str(data["target_date"])) if data["target_date"] else None

    db.session.commit()
    return jsonify({"message": "Study plan updated.", "plan": plan.to_dict()}), 200


@api_bp.route("/progress", methods=["GET"])
@login_required
def student_progress_api():
    """Return real database-driven student learning progress."""
    from app.tasks.services import get_student_progress

    return jsonify(get_student_progress(current_user.id)), 200


@api_bp.route("/dashboard/metrics", methods=["GET"])
@login_required
def dashboard_metrics():
    """Return real-time dashboard statistics, chart data, and recent activities."""
    metrics = get_user_dashboard_metrics(current_user.id)
    return jsonify({
        "total": metrics["total"],
        "todo": metrics["todo"],
        "in_progress": metrics["in_progress"],
        "completed": metrics["completed"],
        "overdue": metrics["overdue"],
        "due_today": metrics["due_today"],
        "completion_rate": metrics["completion_rate"],
        "weekly_completion": metrics["weekly_completion"],
        "status_distribution": metrics["status_distribution"],
        "priority_distribution": metrics["priority_distribution"],
        "recent_activities": [a.to_dict() for a in metrics["recent_activities"]],
    }), 200


@api_bp.route("/tasks", methods=["GET"])
@login_required
def list_tasks():
    """List tasks for the current user with search, filter, and sort support."""
    filters = parse_task_filters(request.args)
    tasks = query_user_tasks(current_user.id, filters)
    return jsonify(
        {
            "tasks": [task.to_dict() for task in tasks],
            "total": len(tasks),
            "filters": filters,
        }
    ), 200


@api_bp.route("/tasks", methods=["POST"])
@login_required
def create_task():
    """Create a new task for the authenticated user."""
    data = _json_payload()
    if data is None:
        return jsonify({"error": "Invalid or missing JSON payload."}), 400

    cleaned, errors = validate_task_payload(data, current_user.id, partial=False)
    if errors:
        return _validation_error(errors, next(iter(errors.values())))

    task = Task(
        user_id=current_user.id,
        title=cleaned["title"],
        description=cleaned.get("description", ""),
        priority=cleaned.get("priority", "Medium"),
        category_id=cleaned.get("category_id"),
        start_date=cleaned.get("start_date"),
        due_date=cleaned.get("due_date"),
        estimated_minutes=cleaned.get("estimated_minutes"),
        task_type=data.get("task_type") or "general",
        exam_time=(data.get("exam_time") or "")[:20],
        exam_type=(data.get("exam_type") or "")[:30],
        exam_location=(data.get("exam_location") or "")[:160],
        syllabus=(data.get("syllabus") or "")[:5000],
        topic=(data.get("topic") or "")[:160],
        study_goal=(data.get("study_goal") or "")[:255],
        notes=(data.get("notes") or "")[:5000],
    )
    task.set_status(cleaned.get("status", "To Do"))

    db.session.add(task)
    db.session.flush()
    log_task_activity(
        current_user.id,
        task.id,
        task.title,
        "task_created",
        f"Priority: {task.priority}",
    )
    db.session.commit()

    # Reload with relationships for consistent response serialization
    created = _get_owned_task(task.id)
    return jsonify({"message": "Task created.", "task": created.to_dict()}), 201


@api_bp.route("/tasks/<int:task_id>", methods=["GET"])
@login_required
def get_task(task_id: int):
    """Return details for a single user-owned task."""
    task = _get_owned_task(task_id)
    if task is None:
        return jsonify({"error": "Task not found."}), 404
    return jsonify({"task": task.to_dict()}), 200


@api_bp.route("/tasks/<int:task_id>", methods=["PUT", "PATCH"])
@login_required
def update_task(task_id: int):
    """Update a user-owned task."""
    task = _get_owned_task(task_id)
    if task is None:
        return jsonify({"error": "Task not found."}), 404

    data = _json_payload()
    if data is None:
        return jsonify({"error": "Invalid or missing JSON payload."}), 400

    is_partial = request.method == "PATCH"
    cleaned, errors = validate_task_payload(
        data, current_user.id, existing_task=task, partial=is_partial
    )
    if errors:
        return _validation_error(errors, next(iter(errors.values())))

    old_priority = task.priority
    old_status = task.status

    for field in ("title", "description", "priority", "category_id", "start_date", "due_date", "estimated_minutes"):
        if field in cleaned:
            setattr(task, field, cleaned[field])

    if "status" in cleaned:
        task.set_status(cleaned["status"])

    if "priority" in cleaned and cleaned["priority"] != old_priority:
        log_task_activity(
            current_user.id,
            task.id,
            task.title,
            "priority_changed",
            f"{old_priority} → {task.priority}",
        )
    if "status" in cleaned and cleaned["status"] == "Completed" and old_status != "Completed":
        log_task_activity(
            current_user.id,
            task.id,
            task.title,
            "task_completed",
            "Marked as completed",
        )
    elif not ("priority" in cleaned and cleaned["priority"] != old_priority):
        log_task_activity(
            current_user.id,
            task.id,
            task.title,
            "task_updated",
            f"Status: {task.status}",
        )

    db.session.commit()
    updated = _get_owned_task(task.id)
    return jsonify({"message": "Task updated.", "task": updated.to_dict()}), 200


@api_bp.route("/tasks/<int:task_id>/status", methods=["PATCH"])
@login_required
def update_task_status(task_id: int):
    """Update only the status of a user-owned task (used by quick actions & Kanban drag-and-drop)."""
    task = _get_owned_task(task_id)
    if task is None:
        return jsonify({"error": "Task not found."}), 404

    data = _json_payload()
    if data is None:
        return jsonify({"error": "Invalid or missing JSON payload."}), 400

    new_status = data.get("status")
    if new_status not in TASK_STATUSES:
        return _validation_error(
            {"status": f"Status must be one of: {', '.join(TASK_STATUSES)}."},
            f"Status must be one of: {', '.join(TASK_STATUSES)}.",
        )

    old_status = task.status
    task.set_status(new_status)
    if new_status == "Completed" and old_status != "Completed":
        log_task_activity(
            current_user.id,
            task.id,
            task.title,
            "task_completed",
            "Marked as completed",
        )
    else:
        log_task_activity(
            current_user.id,
            task.id,
            task.title,
            "task_updated",
            f"Status: {new_status}",
        )
    db.session.commit()
    updated = _get_owned_task(task.id)
    return jsonify({"message": "Task status updated.", "task": updated.to_dict()}), 200


@api_bp.route("/tasks/<int:task_id>/duplicate", methods=["POST"])
@login_required
def duplicate_task(task_id: int):
    """Duplicate a user-owned task and its subtasks."""
    task = _get_owned_task(task_id)
    if task is None:
        return jsonify({"error": "Task not found."}), 404

    clone = Task(
        user_id=current_user.id,
        category_id=task.category_id,
        title=f"{task.title} (Copy)"[:160],
        description=task.description,
        priority=task.priority,
        status="To Do",
        start_date=task.start_date,
        due_date=task.due_date,
        estimated_minutes=task.estimated_minutes,
        recurrence=task.recurrence,
        task_type=task.task_type,
    )
    db.session.add(clone)
    db.session.flush()
    for idx, sub in enumerate(task.subtasks):
        db.session.add(Subtask(task_id=clone.id, title=sub.title, is_completed=False, position=idx))
    log_task_activity(current_user.id, clone.id, clone.title, "task_created", "Duplicated task")
    db.session.commit()
    created = _get_owned_task(clone.id)
    return jsonify({"message": "Task duplicated.", "task": created.to_dict()}), 201


@api_bp.route("/tasks/bulk", methods=["POST"])
@login_required
def bulk_tasks_action():
    """Perform bulk actions (complete, archive, delete) on user-owned tasks."""
    data = _json_payload()
    if data is None:
        return jsonify({"error": "Invalid or missing JSON payload."}), 400

    action = data.get("action")
    task_ids = data.get("task_ids") or []
    if not isinstance(task_ids, list) or not task_ids:
        return _validation_error({"task_ids": "Select at least one task."})

    tasks = Task.query.filter(Task.user_id == current_user.id, Task.id.in_(task_ids)).all()
    if not tasks:
        return jsonify({"error": "No matching tasks found."}), 404

    if action == "complete":
        for t in tasks:
            t.set_status("Completed")
            log_task_activity(current_user.id, t.id, t.title, "task_completed", "Bulk completed")
    elif action == "archive":
        for t in tasks:
            t.is_archived = True
    elif action == "delete":
        for t in tasks:
            log_task_activity(current_user.id, None, t.title, "task_deleted", "Bulk deleted")
            db.session.delete(t)
    else:
        return _validation_error({"action": "Unsupported bulk action."})

    db.session.commit()
    return jsonify({"message": f"Bulk {action} completed for {len(tasks)} task(s).", "count": len(tasks)}), 200


@api_bp.route("/tasks/<int:task_id>", methods=["DELETE"])
@login_required
def delete_task(task_id: int):
    """Delete a user-owned task and its subtasks."""
    task = _get_owned_task(task_id)
    if task is None:
        return jsonify({"error": "Task not found."}), 404

    task_title = task.title
    db.session.delete(task)
    log_task_activity(
        current_user.id,
        None,
        task_title,
        "task_deleted",
        "Task removed",
    )
    db.session.commit()
    return jsonify({"message": "Task deleted."}), 200


# ---------------------------------------------------------------------------
# Category endpoints
# ---------------------------------------------------------------------------


@api_bp.route("/categories", methods=["GET"])
@login_required
def list_categories():
    """List custom categories owned by the current user."""
    categories = get_user_categories_with_counts(current_user.id)
    return jsonify({"categories": categories}), 200


@api_bp.route("/categories", methods=["POST"])
@login_required
def create_category():
    """Create a custom category for the current user."""
    data = _json_payload()
    if data is None:
        return jsonify({"error": "Invalid or missing JSON payload."}), 400

    cleaned, errors = validate_category_payload(data, current_user.id, partial=False)
    if errors:
        return _validation_error(errors, next(iter(errors.values())))

    category = Category(
        user_id=current_user.id,
        name=cleaned["name"],
        color=cleaned["color"],
    )
    try:
        db.session.add(category)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return _validation_error(
            {"name": "You already have a category with that name."},
            "You already have a category with that name.",
        )

    return jsonify({"message": "Category created.", "category": category.to_dict(task_count=0)}), 201


@api_bp.route("/categories/<int:category_id>", methods=["PUT", "PATCH"])
@login_required
def update_category(category_id: int):
    """Update a user-owned category's name or color."""
    category = _get_owned_category(category_id)
    if category is None:
        return jsonify({"error": "Category not found."}), 404

    data = _json_payload()
    if data is None:
        return jsonify({"error": "Invalid or missing JSON payload."}), 400

    is_partial = request.method == "PATCH"
    cleaned, errors = validate_category_payload(
        data, current_user.id, existing_category=category, partial=is_partial
    )
    if errors:
        return _validation_error(errors, next(iter(errors.values())))

    if "name" in cleaned:
        category.name = cleaned["name"]
    if "color" in cleaned:
        category.color = cleaned["color"]

    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return _validation_error(
            {"name": "You already have a category with that name."},
            "You already have a category with that name.",
        )

    count = Task.query.filter_by(user_id=current_user.id, category_id=category.id).count()
    return jsonify({"message": "Category updated.", "category": category.to_dict(task_count=count)}), 200


@api_bp.route("/categories/<int:category_id>", methods=["DELETE"])
@login_required
def delete_category(category_id: int):
    """Safely delete a user-owned category without deleting its associated tasks."""
    category = _get_owned_category(category_id)
    if category is None:
        return jsonify({"error": "Category not found."}), 404

    # Detach tasks safely before removing the category
    Task.query.filter_by(user_id=current_user.id, category_id=category.id).update(
        {Task.category_id: None}, synchronize_session=False
    )
    db.session.delete(category)
    db.session.commit()
    return jsonify({"message": "Category deleted."}), 200


# ---------------------------------------------------------------------------
# Subtask endpoints
# ---------------------------------------------------------------------------


@api_bp.route("/tasks/<int:task_id>/subtasks", methods=["GET"])
@login_required
def list_subtasks(task_id: int):
    """List subtasks for a user-owned task."""
    task = _get_owned_task(task_id)
    if task is None:
        return jsonify({"error": "Task not found."}), 404

    return jsonify(
        {
            "subtasks": [sub.to_dict() for sub in task.subtasks],
            "task_progress": task.progress_summary(),
        }
    ), 200


@api_bp.route("/tasks/<int:task_id>/subtasks", methods=["POST"])
@login_required
def create_subtask(task_id: int):
    """Add a subtask to a user-owned parent task."""
    task = _get_owned_task(task_id)
    if task is None:
        return jsonify({"error": "Task not found."}), 404

    data = _json_payload()
    if data is None:
        return jsonify({"error": "Invalid or missing JSON payload."}), 400

    cleaned, errors = validate_subtask_payload(data, partial=False)
    if errors:
        return _validation_error(errors, next(iter(errors.values())))

    max_pos = (
        db.session.query(func.coalesce(func.max(Subtask.position), -1))
        .filter(Subtask.task_id == task.id)
        .scalar()
    )
    subtask = Subtask(
        task_id=task.id,
        title=cleaned["title"],
        is_completed=cleaned.get("is_completed", False),
        position=max_pos + 1,
    )
    db.session.add(subtask)
    db.session.commit()

    refreshed = _get_owned_task(task.id)
    return jsonify(
        {
            "message": "Subtask added.",
            "subtask": subtask.to_dict(),
            "task_progress": refreshed.progress_summary(),
        }
    ), 201


@api_bp.route("/subtasks/<int:subtask_id>", methods=["PUT", "PATCH"])
@login_required
def update_subtask(subtask_id: int):
    """Edit or toggle completion on a subtask owned by the current user."""
    subtask = _get_owned_subtask(subtask_id)
    if subtask is None:
        return jsonify({"error": "Subtask not found."}), 404

    data = _json_payload()
    if data is None:
        return jsonify({"error": "Invalid or missing JSON payload."}), 400

    is_partial = request.method == "PATCH"
    cleaned, errors = validate_subtask_payload(data, partial=is_partial)
    if errors:
        return _validation_error(errors, next(iter(errors.values())))

    if "title" in cleaned:
        subtask.title = cleaned["title"]
    if "is_completed" in cleaned:
        subtask.is_completed = cleaned["is_completed"]

    db.session.commit()
    parent_task = _get_owned_task(subtask.task_id)
    return jsonify(
        {
            "message": "Subtask updated.",
            "subtask": subtask.to_dict(),
            "task_progress": parent_task.progress_summary(),
        }
    ), 200


@api_bp.route("/subtasks/<int:subtask_id>", methods=["DELETE"])
@login_required
def delete_subtask(subtask_id: int):
    """Delete a subtask owned by the current user."""
    subtask = _get_owned_subtask(subtask_id)
    if subtask is None:
        return jsonify({"error": "Subtask not found."}), 404

    parent_task_id = subtask.task_id
    db.session.delete(subtask)
    db.session.commit()

    parent_task = _get_owned_task(parent_task_id)
    return jsonify(
        {
            "message": "Subtask deleted.",
            "task_progress": parent_task.progress_summary() if parent_task else {"completed": 0, "total": 0, "percent": 0},
        }
    ), 200


# ---------------------------------------------------------------------------
# Independent Academic Modules: Assignments, Exams, Study Tasks
# ---------------------------------------------------------------------------


@api_bp.route("/assignments", methods=["GET", "POST"])
@login_required
def assignments_api():
    from datetime import date
    from app.models import Assignment

    if request.method == "GET":
        rows = Assignment.query.options(selectinload(Assignment.category)).filter_by(user_id=current_user.id).order_by(Assignment.submission_date.asc()).all()
        return jsonify({"assignments": [r.to_dict() for r in rows]}), 200

    data = _json_payload() or {}
    title = (data.get("title") or "").strip()
    if not title:
        return _validation_error({"title": "Assignment name is required."})
    try:
        sub_date = date.fromisoformat(str(data.get("submission_date") or ""))
    except ValueError:
        return _validation_error({"submission_date": "Valid submission date is required."})

    cat_id = data.get("category_id") or None
    if cat_id:
        cat = Category.query.filter_by(id=int(cat_id), user_id=current_user.id).first()
        cat_id = cat.id if cat else None

    item = Assignment(
        user_id=current_user.id,
        category_id=cat_id,
        title=title[:160],
        submission_date=sub_date,
        description=(data.get("description") or "").strip()[:5000],
        status=data.get("status") if data.get("status") in ("Pending", "Submitted") else "Pending",
    )
    db.session.add(item)
    db.session.commit()
    return jsonify({"message": "Assignment added.", "assignment": item.to_dict()}), 201


@api_bp.route("/assignments/<int:item_id>", methods=["PATCH", "DELETE"])
@login_required
def assignment_detail_api(item_id: int):
    from datetime import date
    from app.models import Assignment

    item = Assignment.query.filter_by(id=item_id, user_id=current_user.id).first()
    if item is None:
        return jsonify({"error": "Assignment not found."}), 404
    if request.method == "DELETE":
        db.session.delete(item)
        db.session.commit()
        return jsonify({"message": "Assignment deleted."}), 200

    data = _json_payload() or {}
    if "title" in data and (data["title"] or "").strip():
        item.title = data["title"].strip()[:160]
    if "submission_date" in data and data["submission_date"]:
        item.submission_date = date.fromisoformat(str(data["submission_date"]))
    if "description" in data:
        item.description = (data["description"] or "").strip()[:5000]
    if "status" in data and data["status"] in ("Pending", "Submitted"):
        item.status = data["status"]
    db.session.commit()
    return jsonify({"message": "Assignment updated.", "assignment": item.to_dict()}), 200


@api_bp.route("/exams", methods=["GET", "POST"])
@login_required
def exams_api():
    from datetime import date
    from app.models import Exam

    if request.method == "GET":
        rows = Exam.query.options(selectinload(Exam.category)).filter_by(user_id=current_user.id).order_by(Exam.exam_date.asc()).all()
        return jsonify({"exams": [r.to_dict() for r in rows]}), 200

    data = _json_payload() or {}
    name = (data.get("name") or "").strip()
    if not name:
        return _validation_error({"name": "Exam name is required."})
    try:
        ex_date = date.fromisoformat(str(data.get("exam_date") or ""))
    except ValueError:
        return _validation_error({"exam_date": "Valid exam date is required."})

    cat_id = data.get("category_id") or None
    if cat_id:
        cat = Category.query.filter_by(id=int(cat_id), user_id=current_user.id).first()
        cat_id = cat.id if cat else None

    item = Exam(
        user_id=current_user.id,
        category_id=cat_id,
        name=name[:160],
        exam_date=ex_date,
        exam_time=(data.get("exam_time") or "")[:20],
        location=(data.get("location") or "").strip()[:160],
        notes=(data.get("notes") or "").strip()[:5000],
    )
    db.session.add(item)
    db.session.commit()
    return jsonify({"message": "Exam added.", "exam": item.to_dict()}), 201


@api_bp.route("/exams/<int:item_id>", methods=["PATCH", "DELETE"])
@login_required
def exam_detail_api(item_id: int):
    from datetime import date
    from app.models import Exam

    item = Exam.query.filter_by(id=item_id, user_id=current_user.id).first()
    if item is None:
        return jsonify({"error": "Exam not found."}), 404
    if request.method == "DELETE":
        db.session.delete(item)
        db.session.commit()
        return jsonify({"message": "Exam deleted."}), 200

    data = _json_payload() or {}
    if "name" in data and (data["name"] or "").strip():
        item.name = data["name"].strip()[:160]
    if "exam_date" in data and data["exam_date"]:
        item.exam_date = date.fromisoformat(str(data["exam_date"]))
    if "exam_time" in data:
        item.exam_time = (data["exam_time"] or "")[:20]
    if "location" in data:
        item.location = (data["location"] or "").strip()[:160]
    if "notes" in data:
        item.notes = (data["notes"] or "").strip()[:5000]
    db.session.commit()
    return jsonify({"message": "Exam updated.", "exam": item.to_dict()}), 200


@api_bp.route("/study-tasks", methods=["GET", "POST"])
@login_required
def study_tasks_api():
    from datetime import date
    from app.models import StudyTask

    if request.method == "GET":
        rows = StudyTask.query.options(selectinload(StudyTask.category)).filter_by(user_id=current_user.id).order_by(StudyTask.study_date.is_(None), StudyTask.study_date.asc()).all()
        return jsonify({"study_tasks": [r.to_dict() for r in rows]}), 200

    data = _json_payload() or {}
    topic = (data.get("topic") or "").strip()
    if not topic:
        return _validation_error({"topic": "Topic name is required."})

    st_date = None
    if data.get("study_date"):
        try:
            st_date = date.fromisoformat(str(data["study_date"]))
        except ValueError:
            return _validation_error({"study_date": "Invalid study date."})

    cat_id = data.get("category_id") or None
    if cat_id:
        cat = Category.query.filter_by(id=int(cat_id), user_id=current_user.id).first()
        cat_id = cat.id if cat else None

    item = StudyTask(
        user_id=current_user.id,
        category_id=cat_id,
        topic=topic[:160],
        study_date=st_date,
        duration_minutes=int(data["duration_minutes"]) if data.get("duration_minutes") else None,
        study_goal=(data.get("study_goal") or "").strip()[:255],
    )
    db.session.add(item)
    db.session.commit()
    return jsonify({"message": "Study task added.", "study_task": item.to_dict()}), 201


@api_bp.route("/study-tasks/<int:item_id>", methods=["PATCH", "DELETE"])
@login_required
def study_task_detail_api(item_id: int):
    from datetime import date
    from app.models import StudyTask

    item = StudyTask.query.filter_by(id=item_id, user_id=current_user.id).first()
    if item is None:
        return jsonify({"error": "Study task not found."}), 404
    if request.method == "DELETE":
        db.session.delete(item)
        db.session.commit()
        return jsonify({"message": "Study task deleted."}), 200

    data = _json_payload() or {}
    if "topic" in data and (data["topic"] or "").strip():
        item.topic = data["topic"].strip()[:160]
    if "study_date" in data:
        item.study_date = date.fromisoformat(str(data["study_date"])) if data["study_date"] else None
    if "duration_minutes" in data:
        item.duration_minutes = int(data["duration_minutes"]) if data["duration_minutes"] else None
    if "study_goal" in data:
        item.study_goal = (data["study_goal"] or "").strip()[:255]
    if "is_completed" in data:
        item.is_completed = bool(data["is_completed"])
    db.session.commit()
    return jsonify({"message": "Study task updated.", "study_task": item.to_dict()}), 200


@api_bp.route("/ai/conversations", methods=["GET", "POST"])
@login_required
def ai_conversations_api():
    """List user's AI conversations or create a new chat."""
    from app.models import AIConversation

    if request.method == "POST":
        conv = AIConversation(user_id=current_user.id, title="New Chat")
        db.session.add(conv)
        db.session.commit()
        return jsonify({"conversation": conv.to_dict(include_messages=True)}), 201

    convs = (
        AIConversation.query.filter_by(user_id=current_user.id)
        .order_by(AIConversation.updated_at.desc(), AIConversation.id.desc())
        .limit(20)
        .all()
    )
    if not convs:
        conv = AIConversation(user_id=current_user.id, title="New Chat")
        db.session.add(conv)
        db.session.commit()
        convs = [conv]

    active = convs[0]
    return jsonify({
        "conversations": [c.to_dict() for c in convs],
        "active_conversation": active.to_dict(include_messages=True),
    }), 200


@api_bp.route("/ai/conversations/<int:conv_id>", methods=["GET"])
@login_required
def ai_conversation_detail_api(conv_id: int):
    """Return a single user-owned AI conversation with its messages."""
    from app.models import AIConversation

    conv = AIConversation.query.filter_by(id=conv_id, user_id=current_user.id).first()
    if conv is None:
        return jsonify({"error": "Conversation not found."}), 404
    return jsonify({"conversation": conv.to_dict(include_messages=True)}), 200
