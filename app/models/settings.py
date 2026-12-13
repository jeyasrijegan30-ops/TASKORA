"""User preferences and settings model."""

import json
from datetime import datetime, timezone

from app.extensions import db

VALID_THEMES = ("light", "dark", "system")


class UserSettings(db.Model):
    """Stores per-user appearance, notification, productivity, and dashboard preferences."""

    __tablename__ = "user_settings"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )

    # Appearance
    theme = db.Column(db.String(20), nullable=False, default="system")
    avatar_url = db.Column(db.String(500), nullable=False, default="")

    # Notifications
    notify_reminders = db.Column(db.Boolean, nullable=False, default=True)
    notify_upcoming = db.Column(db.Boolean, nullable=False, default=True)
    notify_overdue = db.Column(db.Boolean, nullable=False, default=True)
    notify_daily_plan = db.Column(db.Boolean, nullable=False, default=True)
    notify_achievements = db.Column(db.Boolean, nullable=False, default=True)

    # Productivity Preferences
    default_priority = db.Column(db.String(20), nullable=False, default="Medium")
    work_start_hour = db.Column(db.Integer, nullable=False, default=9)
    work_end_hour = db.Column(db.Integer, nullable=False, default=17)
    daily_task_goal = db.Column(db.Integer, nullable=False, default=5)
    pomodoro_focus_min = db.Column(db.Integer, nullable=False, default=25)
    pomodoro_short_break_min = db.Column(db.Integer, nullable=False, default=5)
    pomodoro_long_break_min = db.Column(db.Integer, nullable=False, default=15)
    daily_study_goal_min = db.Column(db.Integer, nullable=False, default=120)

    # UX & Dashboard customization
    dashboard_widgets = db.Column(db.Text, nullable=False, default="{}")
    onboarding_completed = db.Column(db.Boolean, nullable=False, default=False)

    updated_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    user = db.relationship("User", backref=db.backref("settings", uselist=False, cascade="all, delete-orphan"))

    def get_hidden_widgets(self) -> list[str]:
        try:
            data = json.loads(self.dashboard_widgets or "{}")
            return data.get("hidden", []) if isinstance(data, dict) else []
        except ValueError:
            return []

    def set_hidden_widgets(self, hidden: list[str]) -> None:
        self.dashboard_widgets = json.dumps({"hidden": list(dict.fromkeys(hidden))})

    def to_dict(self) -> dict:
        return {
            "theme": self.theme,
            "avatar_url": self.avatar_url,
            "notify_reminders": self.notify_reminders,
            "notify_upcoming": self.notify_upcoming,
            "notify_overdue": self.notify_overdue,
            "notify_daily_plan": self.notify_daily_plan,
            "notify_achievements": self.notify_achievements,
            "default_priority": self.default_priority,
            "work_start_hour": self.work_start_hour,
            "work_end_hour": self.work_end_hour,
            "daily_task_goal": self.daily_task_goal,
            "pomodoro_focus_min": self.pomodoro_focus_min,
            "pomodoro_short_break_min": self.pomodoro_short_break_min,
            "pomodoro_long_break_min": self.pomodoro_long_break_min,
            "daily_study_goal_min": self.daily_study_goal_min,
            "hidden_widgets": self.get_hidden_widgets(),
            "onboarding_completed": self.onboarding_completed,
        }


def get_or_create_user_settings(user_id: int) -> UserSettings:
    """Return existing UserSettings for user_id or create default row."""
    settings = UserSettings.query.filter_by(user_id=user_id).first()
    if settings is None:
        settings = UserSettings(user_id=user_id)
        db.session.add(settings)
        db.session.commit()
    return settings
