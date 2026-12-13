"""Task activity log model for tracking recent user actions."""

from datetime import datetime, timezone

from app.extensions import db

ACTIVITY_ACTIONS = (
    "task_created",
    "task_updated",
    "priority_changed",
    "task_completed",
    "task_deleted",
)


class TaskActivity(db.Model):
    """Represents a logged task activity for a user's activity feed."""

    __tablename__ = "task_activities"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    task_id = db.Column(
        db.Integer,
        db.ForeignKey("tasks.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    task_title = db.Column(db.String(160), nullable=False)
    action = db.Column(db.String(40), nullable=False, index=True)
    details = db.Column(db.String(255), nullable=False, default="")
    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        index=True,
    )

    def to_dict(self) -> dict:
        """Serialize activity entry to JSON-friendly dictionary."""
        return {
            "id": self.id,
            "task_id": self.task_id,
            "task_title": self.task_title,
            "action": self.action,
            "details": self.details,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
