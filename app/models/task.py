"""Task database model with priority, status, dates, and subtask progress."""

from datetime import date, datetime, timezone

from app.extensions import db

TASK_PRIORITIES = ("Low", "Medium", "High", "Urgent")
TASK_STATUSES = ("To Do", "In Progress", "Completed")
PRIORITY_WEIGHTS = {
    "Low": 1,
    "Medium": 2,
    "High": 3,
    "Urgent": 4,
}


class Task(db.Model):
    """Represents a user-owned task in TASKORA."""

    __tablename__ = "tasks"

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
    description = db.Column(db.Text, nullable=False, default="")
    priority = db.Column(db.String(20), nullable=False, default="Medium", index=True)
    status = db.Column(db.String(20), nullable=False, default="To Do", index=True)
    start_date = db.Column(db.Date, nullable=True)
    due_date = db.Column(db.Date, nullable=True, index=True)
    estimated_minutes = db.Column(db.Integer, nullable=True)
    actual_minutes = db.Column(db.Integer, nullable=True)
    recurrence = db.Column(db.String(20), nullable=False, default="")
    is_archived = db.Column(db.Boolean, nullable=False, default=False, index=True)
    task_type = db.Column(db.String(30), nullable=False, default="general")
    exam_time = db.Column(db.String(20), nullable=False, default="")
    exam_type = db.Column(db.String(30), nullable=False, default="")
    exam_location = db.Column(db.String(160), nullable=False, default="")
    syllabus = db.Column(db.Text, nullable=False, default="")
    topic = db.Column(db.String(160), nullable=False, default="")
    study_goal = db.Column(db.String(255), nullable=False, default="")
    notes = db.Column(db.Text, nullable=False, default="")
    completed_at = db.Column(db.DateTime(timezone=True), nullable=True)
    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        index=True,
    )
    updated_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    user = db.relationship("User", back_populates="tasks")
    category = db.relationship("Category", back_populates="tasks")
    subtasks = db.relationship(
        "Subtask",
        back_populates="task",
        cascade="all, delete-orphan",
        order_by="Subtask.position.asc(), Subtask.id.asc()",
    )

    @property
    def subtask_total(self) -> int:
        return len(self.subtasks)

    @property
    def subtask_completed(self) -> int:
        return sum(1 for item in self.subtasks if item.is_completed)

    @property
    def subtask_progress(self) -> int:
        total = self.subtask_total
        if total == 0:
            return 0
        return int(round((self.subtask_completed / total) * 100))

    @property
    def is_overdue(self) -> bool:
        return bool(self.due_date and self.status != "Completed" and self.due_date < date.today())

    @property
    def formatted_duration(self) -> str:
        """Return human-readable estimated duration such as '1h 30m'."""
        if not self.estimated_minutes:
            return ""
        hours, minutes = divmod(self.estimated_minutes, 60)
        if hours and minutes:
            return f"{hours}h {minutes}m"
        if hours:
            return f"{hours}h"
        return f"{minutes}m"

    def set_status(self, new_status: str) -> None:
        """Update task status and maintain completed_at timestamp."""
        self.status = new_status
        if new_status == "Completed":
            if self.completed_at is None:
                self.completed_at = datetime.now(timezone.utc)
        else:
            self.completed_at = None

    def progress_summary(self) -> dict:
        """Return subtask completion summary."""
        return {
            "completed": self.subtask_completed,
            "total": self.subtask_total,
            "percent": self.subtask_progress,
        }

    def to_dict(self, include_subtasks: bool = True) -> dict:
        """Serialize task to a JSON-friendly dictionary."""
        data = {
            "id": self.id,
            "title": self.title,
            "description": self.description or "",
            "priority": self.priority,
            "status": self.status,
            "category_id": self.category_id,
            "category": self.category.to_dict() if self.category else None,
            "start_date": self.start_date.isoformat() if self.start_date else None,
            "due_date": self.due_date.isoformat() if self.due_date else None,
            "estimated_minutes": self.estimated_minutes,
            "formatted_duration": self.formatted_duration,
            "task_type": self.task_type or "general",
            "exam_time": self.exam_time or "",
            "exam_type": self.exam_type or "",
            "exam_location": self.exam_location or "",
            "syllabus": self.syllabus or "",
            "topic": self.topic or "",
            "study_goal": self.study_goal or "",
            "notes": self.notes or "",
            "is_overdue": self.is_overdue,
            "subtask_completed": self.subtask_completed,
            "subtask_total": self.subtask_total,
            "subtask_progress": self.subtask_progress,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
        if include_subtasks:
            data["subtasks"] = [sub.to_dict() for sub in self.subtasks]
        return data

    def __repr__(self) -> str:
        return f"<Task {self.id}: {self.title}>"
