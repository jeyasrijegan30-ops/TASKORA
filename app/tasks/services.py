"""Validation, query filtering, and ownership-enforced helpers for tasks, categories, and subtasks."""

import re
from datetime import date, timedelta

from sqlalchemy import case, func, or_
from sqlalchemy.orm import selectinload

from app.extensions import db
from app.models import (
    CATEGORY_COLOR_PALETTE,
    PRIORITY_WEIGHTS,
    TASK_PRIORITIES,
    TASK_STATUSES,
    Category,
    Subtask,
    Task,
    TaskActivity,
)

HEX_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
DUE_FILTERS = ("", "overdue", "today", "week", "upcoming", "no_due")
SORT_OPTIONS = (
    "created_desc",
    "created_asc",
    "due_date_asc",
    "due_date_desc",
    "priority_desc",
    "priority_asc",
)


def parse_iso_date(value, field_label: str, errors: dict, field_key: str):
    """Parse an optional YYYY-MM-DD date string or date object."""
    if value is None or value == "":
        return None
    if isinstance(value, date):
        return value
    if not isinstance(value, str):
        errors[field_key] = f"{field_label} must be a valid YYYY-MM-DD date."
        return None
    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        errors[field_key] = f"{field_label} must be in YYYY-MM-DD format."
        return None


def parse_optional_int(value, field_label: str, errors: dict, field_key: str, min_val=1, max_val=10080):
    """Parse an optional positive integer within bounds."""
    if value is None or value == "":
        return None
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        errors[field_key] = f"{field_label} must be a whole number."
        return None
    if parsed < min_val or parsed > max_val:
        errors[field_key] = f"{field_label} must be between {min_val} and {max_val}."
        return None
    return parsed


def validate_task_payload(data: dict, user_id: int, existing_task: Task = None, partial: bool = False):
    """Validate create or update payload for a Task owned by user_id."""
    if not isinstance(data, dict):
        return {}, {"_error": "Request payload must be a JSON object."}

    errors = {}
    cleaned = {}

    if not partial or "title" in data:
        raw_title = data.get("title")
        title = raw_title.strip() if isinstance(raw_title, str) else ""
        if not title:
            errors["title"] = "Task title is required."
        elif len(title) > 160:
            errors["title"] = "Task title must be 160 characters or fewer."
        else:
            cleaned["title"] = title

    if not partial or "description" in data:
        raw_desc = data.get("description")
        if raw_desc is None:
            cleaned["description"] = ""
        elif not isinstance(raw_desc, str):
            errors["description"] = "Description must be text."
        elif len(raw_desc) > 5000:
            errors["description"] = "Description must be 5000 characters or fewer."
        else:
            cleaned["description"] = raw_desc.strip()

    if not partial or "priority" in data:
        priority = data.get("priority", "Medium")
        if priority not in TASK_PRIORITIES:
            errors["priority"] = f"Priority must be one of: {', '.join(TASK_PRIORITIES)}."
        else:
            cleaned["priority"] = priority

    if not partial or "status" in data:
        status = data.get("status", "To Do")
        if status not in TASK_STATUSES:
            errors["status"] = f"Status must be one of: {', '.join(TASK_STATUSES)}."
        else:
            cleaned["status"] = status

    if not partial or "category_id" in data:
        raw_cat = data.get("category_id")
        if raw_cat in (None, "", 0, "0"):
            cleaned["category_id"] = None
        else:
            try:
                cat_id = int(raw_cat)
            except (TypeError, ValueError):
                errors["category_id"] = "Invalid category selection."
                cat_id = None

            if cat_id is not None:
                category = Category.query.filter_by(id=cat_id, user_id=user_id).first()
                if category is None:
                    errors["category_id"] = "Selected category was not found."
                else:
                    cleaned["category_id"] = category.id

    if not partial or "start_date" in data:
        cleaned["start_date"] = parse_iso_date(
            data.get("start_date"), "Start date", errors, "start_date"
        )

    if not partial or "due_date" in data:
        cleaned["due_date"] = parse_iso_date(
            data.get("due_date"), "Due date", errors, "due_date"
        )

    effective_start = cleaned.get(
        "start_date", existing_task.start_date if existing_task and "start_date" not in cleaned else None
    )
    effective_due = cleaned.get(
        "due_date", existing_task.due_date if existing_task and "due_date" not in cleaned else None
    )
    if effective_start and effective_due and effective_due < effective_start:
        errors["due_date"] = "Due date cannot be earlier than start date."

    if not partial or "estimated_minutes" in data:
        cleaned["estimated_minutes"] = parse_optional_int(
            data.get("estimated_minutes"),
            "Estimated duration",
            errors,
            "estimated_minutes",
            min_val=1,
            max_val=10080,
        )

    return cleaned, errors


def validate_category_payload(data: dict, user_id: int, existing_category: Category = None, partial: bool = False):
    """Validate create or update payload for a user-scoped Category."""
    if not isinstance(data, dict):
        return {}, {"_error": "Request payload must be a JSON object."}

    errors = {}
    cleaned = {}

    if not partial or "name" in data:
        raw_name = data.get("name")
        name = raw_name.strip() if isinstance(raw_name, str) else ""
        if not name:
            errors["name"] = "Category name is required."
        elif len(name) > 60:
            errors["name"] = "Category name must be 60 characters or fewer."
        else:
            duplicate_query = Category.query.filter(
                Category.user_id == user_id,
                func.lower(Category.name) == name.lower(),
            )
            if existing_category is not None:
                duplicate_query = duplicate_query.filter(Category.id != existing_category.id)
            if duplicate_query.first() is not None:
                errors["name"] = "You already have a category with that name."
            else:
                cleaned["name"] = name

    if not partial or "color" in data:
        raw_color = data.get("color") or CATEGORY_COLOR_PALETTE[0]
        color = raw_color.strip().upper() if isinstance(raw_color, str) else ""
        if not HEX_COLOR_RE.match(color):
            errors["color"] = "Color must be a valid hex code like #7667E8."
        else:
            cleaned["color"] = color

    return cleaned, errors


def validate_subtask_payload(data: dict, partial: bool = False):
    """Validate create or update payload for a Subtask."""
    if not isinstance(data, dict):
        return {}, {"_error": "Request payload must be a JSON object."}

    errors = {}
    cleaned = {}

    if not partial or "title" in data:
        raw_title = data.get("title")
        title = raw_title.strip() if isinstance(raw_title, str) else ""
        if not title:
            errors["title"] = "Subtask title is required."
        elif len(title) > 160:
            errors["title"] = "Subtask title must be 160 characters or fewer."
        else:
            cleaned["title"] = title

    if "is_completed" in data:
        raw_done = data.get("is_completed")
        if isinstance(raw_done, bool):
            cleaned["is_completed"] = raw_done
        elif isinstance(raw_done, str) and raw_done.lower() in ("true", "false", "1", "0"):
            cleaned["is_completed"] = raw_done.lower() in ("true", "1")
        else:
            errors["is_completed"] = "Completion state must be a boolean."
    elif not partial:
        cleaned["is_completed"] = False

    return cleaned, errors


def parse_task_filters(args) -> dict:
    """Normalize search, filter, and sort query parameters."""
    search = (args.get("q") or "").strip()
    status = (args.get("status") or "").strip()
    priority = (args.get("priority") or "").strip()
    category_id = (args.get("category_id") or "").strip()
    due_filter = (args.get("due_filter") or "").strip()
    sort = (args.get("sort") or "created_desc").strip()

    if status not in TASK_STATUSES:
        status = ""
    if priority not in TASK_PRIORITIES:
        priority = ""
    if due_filter not in DUE_FILTERS:
        due_filter = ""
    if sort not in SORT_OPTIONS:
        sort = "created_desc"

    return {
        "q": search,
        "status": status,
        "priority": priority,
        "category_id": category_id,
        "due_filter": due_filter,
        "sort": sort,
    }


def query_user_tasks(user_id: int, filters: dict) -> list[Task]:
    """Query tasks belonging to user_id with combined search, filter, and sort."""
    query = (
        Task.query.options(
            selectinload(Task.category),
            selectinload(Task.subtasks),
        )
        .filter(Task.user_id == user_id)
    )

    search = filters.get("q")
    if search:
        pattern = f"%{search}%"
        query = query.filter(
            or_(
                Task.title.ilike(pattern),
                Task.description.ilike(pattern),
            )
        )

    status = filters.get("status")
    if status:
        query = query.filter(Task.status == status)

    priority = filters.get("priority")
    if priority:
        query = query.filter(Task.priority == priority)

    category_id = filters.get("category_id")
    if category_id == "uncategorized":
        query = query.filter(Task.category_id.is_(None))
    elif category_id:
        try:
            cat_int = int(category_id)
            query = query.filter(Task.category_id == cat_int)
        except ValueError:
            pass

    due_filter = filters.get("due_filter")
    today = date.today()
    if due_filter == "overdue":
        query = query.filter(
            Task.due_date.is_not(None),
            Task.due_date < today,
            Task.status != "Completed",
        )
    elif due_filter == "today":
        query = query.filter(Task.due_date == today)
    elif due_filter == "week":
        query = query.filter(
            Task.due_date.is_not(None),
            Task.due_date >= today,
            Task.due_date <= today + timedelta(days=7),
        )
    elif due_filter == "upcoming":
        query = query.filter(Task.due_date.is_not(None), Task.due_date >= today)
    elif due_filter == "no_due":
        query = query.filter(Task.due_date.is_(None))

    priority_rank = case(PRIORITY_WEIGHTS, value=Task.priority, else_=0)
    sort = filters.get("sort", "created_desc")
    if sort == "due_date_asc":
        query = query.order_by(Task.due_date.is_(None), Task.due_date.asc(), Task.created_at.desc())
    elif sort == "due_date_desc":
        query = query.order_by(Task.due_date.is_(None), Task.due_date.desc(), Task.created_at.desc())
    elif sort == "priority_desc":
        query = query.order_by(priority_rank.desc(), Task.due_date.is_(None), Task.due_date.asc())
    elif sort == "priority_asc":
        query = query.order_by(priority_rank.asc(), Task.created_at.desc())
    elif sort == "created_asc":
        query = query.order_by(Task.created_at.asc())
    else:
        query = query.order_by(Task.created_at.desc())

    return query.all()


def get_user_categories_with_counts(user_id: int) -> list[dict]:
    """Return user's categories ordered by name with associated task counts."""
    rows = (
        db.session.query(Category, func.count(Task.id).label("task_count"))
        .outerjoin(Task, (Task.category_id == Category.id) & (Task.user_id == user_id))
        .filter(Category.user_id == user_id)
        .group_by(Category.id)
        .order_by(func.lower(Category.name).asc())
        .all()
    )
    return [cat.to_dict(task_count=count) for cat, count in rows]


def log_task_activity(
    user_id: int,
    task_id: int | None,
    task_title: str,
    action: str,
    details: str = "",
) -> TaskActivity:
    """Record a task activity entry in the current database session."""
    entry = TaskActivity(
        user_id=user_id,
        task_id=task_id,
        task_title=(task_title or "Untitled task")[:160],
        action=action,
        details=(details or "")[:255],
    )
    db.session.add(entry)
    return entry


def get_user_dashboard_metrics(user_id: int) -> dict:
    """Compute real task, chart, and activity metrics for the authenticated user's dashboard."""
    tasks = (
        Task.query.options(
            selectinload(Task.category),
            selectinload(Task.subtasks),
        )
        .filter(Task.user_id == user_id)
        .order_by(Task.due_date.is_(None), Task.due_date.asc(), Task.created_at.desc())
        .all()
    )

    today = date.today()
    total = len(tasks)
    todo = sum(1 for t in tasks if t.status == "To Do")
    in_progress = sum(1 for t in tasks if t.status == "In Progress")
    completed = sum(1 for t in tasks if t.status == "Completed")
    overdue = sum(1 for t in tasks if t.is_overdue)
    due_today = sum(1 for t in tasks if t.due_date == today and t.status != "Completed")

    todays_tasks = sorted(
        [t for t in tasks if t.due_date == today],
        key=lambda t: (t.status == "Completed", -PRIORITY_WEIGHTS.get(t.priority, 0), t.id),
    )

    from app.models import Assignment, Exam, StudyTask

    assignments = (
        Assignment.query.options(selectinload(Assignment.category))
        .filter(Assignment.user_id == user_id, Assignment.status != "Submitted")
        .order_by(Assignment.submission_date.asc())
        .limit(6)
        .all()
    )

    exam_rows = (
        Exam.query.options(selectinload(Exam.category))
        .filter(Exam.user_id == user_id, Exam.exam_date >= today)
        .order_by(Exam.exam_date.asc())
        .limit(5)
        .all()
    )
    upcoming_exams = [{"exam": ex, "days_left": (ex.exam_date - today).days} for ex in exam_rows]

    todays_study_tasks = (
        StudyTask.query.options(selectinload(StudyTask.category))
        .filter(StudyTask.user_id == user_id, StudyTask.study_date == today, StudyTask.is_completed.is_(False))
        .all()
    )

    upcoming_deadlines = [
        t for t in tasks if t.status != "Completed" and not t.is_archived and t.due_date is not None
    ][:6]

    # Weekly task completion (last 7 days including today)
    week_days = [today - timedelta(days=offset) for offset in range(6, -1, -1)]
    completion_by_day = {day: 0 for day in week_days}
    for task in tasks:
        if task.status == "Completed" and task.completed_at is not None:
            completed_day = task.completed_at.date()
            if completed_day in completion_by_day:
                completion_by_day[completed_day] += 1

    weekly_completion = {
        "labels": [day.strftime("%a") for day in week_days],
        "dates": [day.isoformat() for day in week_days],
        "counts": [completion_by_day[day] for day in week_days],
    }

    status_distribution = {
        "labels": list(TASK_STATUSES),
        "counts": [todo, in_progress, completed],
    }

    priority_distribution = {
        "labels": list(TASK_PRIORITIES),
        "counts": [
            sum(1 for t in tasks if t.priority == priority)
            for priority in TASK_PRIORITIES
        ],
    }

    recent_activities = (
        TaskActivity.query.filter_by(user_id=user_id)
        .order_by(TaskActivity.created_at.desc(), TaskActivity.id.desc())
        .limit(12)
        .all()
    )

    category_count = Category.query.filter_by(user_id=user_id).count()
    active_focus_tasks = [t for t in tasks if t.status != "Completed"][:5]

    return {
        "total": total,
        "todo": todo,
        "in_progress": in_progress,
        "completed": completed,
        "overdue": overdue,
        "due_today": due_today,
        "category_count": category_count,
        "completion_rate": int(round((completed / total) * 100)) if total else 0,
        "active_focus_tasks": active_focus_tasks,
        "todays_tasks": todays_tasks,
        "todays_study_tasks": todays_study_tasks,
        "assignments": assignments,
        "upcoming_exams": upcoming_exams,
        "upcoming_deadlines": upcoming_deadlines,
        "weekly_completion": weekly_completion,
        "status_distribution": status_distribution,
        "priority_distribution": priority_distribution,
        "recent_activities": recent_activities,
    }


def get_student_progress(user_id: int) -> dict:
    """Compute real database-driven student learning progress."""
    from app.models import StudyPlan

    tasks = (
        Task.query.options(selectinload(Task.category))
        .filter(Task.user_id == user_id, Task.is_archived.is_(False))
        .all()
    )
    plans = StudyPlan.query.filter_by(user_id=user_id).all()

    by_subject = {}
    for t in tasks:
        name = t.category.name if t.category else "General"
        color = t.category.color if t.category else "#7667E8"
        if name not in by_subject:
            by_subject[name] = {"name": name, "color": color, "total": 0, "completed": 0}
        by_subject[name]["total"] += 1
        if t.status == "Completed":
            by_subject[name]["completed"] += 1

    subjects = []
    for s in by_subject.values():
        s["percent"] = int(round((s["completed"] / s["total"]) * 100)) if s["total"] else 0
        subjects.append(s)

    assign_tasks = [t for t in tasks if t.task_type in ("assignment", "project", "general")]
    assign_done = sum(1 for t in assign_tasks if t.status == "Completed")

    exam_tasks = [t for t in tasks if t.task_type == "exam"]
    exam_done = sum(1 for t in exam_tasks if t.status == "Completed")

    study_tasks_done = sum(1 for t in tasks if t.task_type == "study" and t.status == "Completed")
    plans_done = sum(1 for p in plans if p.status == "Completed")

    return {
        "has_data": bool(tasks or plans),
        "subjects": subjects,
        "assignments": {
            "total": len(assign_tasks),
            "completed": assign_done,
            "percent": int(round((assign_done / len(assign_tasks)) * 100)) if assign_tasks else 0,
        },
        "exams": {
            "total": len(exam_tasks),
            "completed": exam_done,
            "upcoming": len(exam_tasks) - exam_done,
        },
        "study_plans": {
            "total": len(plans),
            "completed": plans_done,
        },
        "study_sessions_completed": study_tasks_done + plans_done,
    }
