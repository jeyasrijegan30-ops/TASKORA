"""Independent academic models: Assignment, Exam, and StudyTask."""

from datetime import datetime, timezone

from app.extensions import db


class Assignment(db.Model):
    """Student assignment with subject, submission date, and status."""

    __tablename__ = "assignments"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    category_id = db.Column(db.Integer, db.ForeignKey("categories.id", ondelete="SET NULL"), nullable=True, index=True)
    title = db.Column(db.String(160), nullable=False)
    submission_date = db.Column(db.Date, nullable=False, index=True)
    description = db.Column(db.Text, nullable=False, default="")
    status = db.Column(db.String(20), nullable=False, default="Pending")
    created_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)

    category = db.relationship("Category")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "category_id": self.category_id,
            "subject": self.category.name if self.category else "General",
            "submission_date": self.submission_date.isoformat() if self.submission_date else None,
            "description": self.description or "",
            "status": self.status,
        }


class Exam(db.Model):
    """Student exam with subject, exam date, time, location, and notes."""

    __tablename__ = "exams"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    category_id = db.Column(db.Integer, db.ForeignKey("categories.id", ondelete="SET NULL"), nullable=True, index=True)
    name = db.Column(db.String(160), nullable=False)
    exam_date = db.Column(db.Date, nullable=False, index=True)
    exam_time = db.Column(db.String(20), nullable=False, default="")
    location = db.Column(db.String(160), nullable=False, default="")
    notes = db.Column(db.Text, nullable=False, default="")
    created_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)

    category = db.relationship("Category")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "category_id": self.category_id,
            "subject": self.category.name if self.category else "General",
            "exam_date": self.exam_date.isoformat() if self.exam_date else None,
            "exam_time": self.exam_time or "",
            "location": self.location or "",
            "notes": self.notes or "",
        }


class StudyTask(db.Model):
    """Student study activity with topic, subject, date, duration, and goal."""

    __tablename__ = "study_tasks"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    category_id = db.Column(db.Integer, db.ForeignKey("categories.id", ondelete="SET NULL"), nullable=True, index=True)
    topic = db.Column(db.String(160), nullable=False)
    study_date = db.Column(db.Date, nullable=True, index=True)
    duration_minutes = db.Column(db.Integer, nullable=True)
    study_goal = db.Column(db.String(255), nullable=False, default="")
    is_completed = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)

    category = db.relationship("Category")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "topic": self.topic,
            "category_id": self.category_id,
            "subject": self.category.name if self.category else "General",
            "study_date": self.study_date.isoformat() if self.study_date else None,
            "duration_minutes": self.duration_minutes,
            "study_goal": self.study_goal or "",
            "is_completed": self.is_completed,
        }
