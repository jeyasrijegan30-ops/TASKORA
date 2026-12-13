"""Core navigation and protected workspace views."""

from datetime import date

from flask import redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.main import main_bp
from app.models import CATEGORY_COLOR_PALETTE, TASK_PRIORITIES, TASK_STATUSES
from app.tasks.services import (
    get_user_categories_with_counts,
    get_user_dashboard_metrics,
    parse_task_filters,
    query_user_tasks,
)


@main_bp.route("/")
def index():
    """Route visitors to the workspace if signed in, or to the login page."""
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard"))
    return redirect(url_for("auth.login"))


@main_bp.route("/dashboard")
@login_required
def dashboard():
    """Productivity overview dashboard built strictly from the user's real data."""
    metrics = get_user_dashboard_metrics(current_user.id)
    categories = get_user_categories_with_counts(current_user.id)
    dashboard_tasks = {t.id: t.to_dict() for t in (metrics["todays_tasks"] + metrics["upcoming_deadlines"])}
    return render_template(
        "main/dashboard.html",
        metrics=metrics,
        today_date=date.today(),
        tasks_json=list(dashboard_tasks.values()),
        categories=categories,
        priorities=TASK_PRIORITIES,
        statuses=TASK_STATUSES,
        color_palette=CATEGORY_COLOR_PALETTE,
    )


@main_bp.route("/tasks")
@login_required
def tasks_view():
    """Task list view with combined search, filtering, sorting, and subtask progress."""
    filters = parse_task_filters(request.args)
    tasks = query_user_tasks(current_user.id, filters)
    categories = get_user_categories_with_counts(current_user.id)
    return render_template(
        "main/tasks.html",
        tasks=tasks,
        tasks_json=[task.to_dict() for task in tasks],
        categories=categories,
        filters=filters,
        priorities=TASK_PRIORITIES,
        statuses=TASK_STATUSES,
        color_palette=CATEGORY_COLOR_PALETTE,
    )


@main_bp.route("/board")
@login_required
def board_view():
    """Student-friendly My Plans study planner backed by StudyPlan."""
    from app.models import StudyPlan

    plans = (
        StudyPlan.query.filter_by(user_id=current_user.id)
        .order_by(StudyPlan.target_date.is_(None), StudyPlan.target_date.asc(), StudyPlan.created_at.desc())
        .all()
    )
    categories = get_user_categories_with_counts(current_user.id)

    sections = {
        "goals": [p for p in plans if p.status != "Completed" and p.plan_type == "goal"],
        "weekly": [p for p in plans if p.status != "Completed" and p.plan_type == "weekly"],
        "daily": [p for p in plans if p.status != "Completed" and p.plan_type == "daily"],
        "sessions": [p for p in plans if p.status != "Completed" and p.plan_type in ("subject", "exam_prep")],
        "completed": [p for p in plans if p.status == "Completed"],
    }

    return render_template(
        "main/board.html",
        sections=sections,
        categories=categories,
        priorities=TASK_PRIORITIES,
        statuses=TASK_STATUSES,
        color_palette=CATEGORY_COLOR_PALETTE,
    )


@main_bp.route("/categories")
@login_required
def categories_view():
    """Custom category management view for the authenticated user."""
    categories = get_user_categories_with_counts(current_user.id)
    return render_template(
        "main/categories.html",
        categories=categories,
        priorities=TASK_PRIORITIES,
        statuses=TASK_STATUSES,
        color_palette=CATEGORY_COLOR_PALETTE,
    )


@main_bp.route("/calendar")
@login_required
def calendar_view():
    """Interactive task calendar with monthly, weekly, and daily views."""
    filters = parse_task_filters(request.args)
    tasks = query_user_tasks(current_user.id, filters)
    categories = get_user_categories_with_counts(current_user.id)
    return render_template(
        "main/calendar.html",
        tasks_json=[task.to_dict() for task in tasks],
        categories=categories,
        filters=filters,
        priorities=TASK_PRIORITIES,
        statuses=TASK_STATUSES,
        color_palette=CATEGORY_COLOR_PALETTE,
        today_iso=date.today().isoformat(),
    )


@main_bp.route("/analytics")
@login_required
def analytics_view():
    """Student learning progress backed by real database records."""
    from app.tasks.services import get_student_progress

    progress = get_student_progress(current_user.id)
    categories = get_user_categories_with_counts(current_user.id)
    return render_template(
        "main/analytics.html",
        progress=progress,
        categories=categories,
        priorities=TASK_PRIORITIES,
        statuses=TASK_STATUSES,
        color_palette=CATEGORY_COLOR_PALETTE,
    )


@main_bp.route("/assistant")
@login_required
def assistant_view():
    """Dedicated TASKORA AI Assistant chat page."""
    import os

    ai_configured = bool(os.environ.get("GEMINI_API_KEY") or os.environ.get("OPENAI_API_KEY"))
    categories = get_user_categories_with_counts(current_user.id)
    return render_template(
        "main/assistant.html",
        ai_configured=ai_configured,
        categories=categories,
        priorities=TASK_PRIORITIES,
        statuses=TASK_STATUSES,
        color_palette=CATEGORY_COLOR_PALETTE,
    )


@main_bp.route("/settings")
@login_required
def settings_view():
    """Workspace and user profile settings view."""
    categories = get_user_categories_with_counts(current_user.id)
    return render_template(
        "main/settings.html",
        categories=categories,
        priorities=TASK_PRIORITIES,
        statuses=TASK_STATUSES,
        color_palette=CATEGORY_COLOR_PALETTE,
    )


@main_bp.route("/assignments")
@login_required
def assignments_view():
    """Dedicated Assignments module."""
    from app.models import Assignment

    items = Assignment.query.filter_by(user_id=current_user.id).order_by(Assignment.submission_date.asc()).all()
    categories = get_user_categories_with_counts(current_user.id)
    return render_template("main/assignments.html", assignments=items, categories=categories)


@main_bp.route("/exams")
@login_required
def exams_view():
    """Dedicated Exams module."""
    from app.models import Exam

    items = Exam.query.filter_by(user_id=current_user.id).order_by(Exam.exam_date.asc()).all()
    categories = get_user_categories_with_counts(current_user.id)
    return render_template("main/exams.html", exams=items, categories=categories)


@main_bp.route("/study-tasks")
@login_required
def study_tasks_view():
    """Dedicated Study Tasks module."""
    from app.models import StudyTask

    items = StudyTask.query.filter_by(user_id=current_user.id).order_by(StudyTask.study_date.is_(None), StudyTask.study_date.asc()).all()
    categories = get_user_categories_with_counts(current_user.id)
    return render_template("main/study_tasks.html", study_tasks=items, categories=categories)
