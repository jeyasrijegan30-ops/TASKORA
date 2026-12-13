"""StudyPlan database model for student daily/weekly/exam study planning."""

from datetime import datetime, timezone

from app.extensions import db

PLAN_TYPES = ("daily", "weekly", "subject", "exam_prep", "goal")
PLAN_STATUSES = ("Planned", "In Progress", "Completed")


class StudyPlan(db.Model):
    """Represents a user-owned study plan or study session."""

    __tablename__ = "study_plans"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    category_id = db.Column(
        db.Integer,
        db.ForeignKey("categories.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    title = db.Column(db.String(160), nullable=False)
    plan_type = db.Column(db.String(30), nullable=False, default="daily")
    target_date = db.Column(db.Date, nullable=True, index=True)
    duration_minutes = db.Column(db.Integer, nullable=True)
    status = db.Column(db.String(20), nullable=False, default="Planned")
    notes = db.Column(db.Text, nullable=False, default="")
    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    category = db.relationship("Category")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "plan_type": self.plan_type,
            "target_date": self.target_date.isoformat() if self.target_date else None,
            "duration_minutes": self.duration_minutes,
            "status": self.status,
            "notes": self.notes or "",
            "category_id": self.category_id,
            "category": self.category.to_dict() if self.category else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
