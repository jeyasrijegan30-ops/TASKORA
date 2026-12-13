"""Category database model scoped per user."""

from datetime import datetime, timezone

from app.extensions import db

CATEGORY_COLOR_PALETTE = [
    "#7667E8",  # Electric Violet
    "#5B8DEF",  # Soft Blue
    "#20B486",  # Success Green
    "#F59E0B",  # Amber
    "#EC4899",  # Rose
    "#06B6D4",  # Cyan
    "#6366F1",  # Indigo
    "#64748B",  # Slate
]


class Category(db.Model):
    """Represents a custom task category owned by a single user."""

    __tablename__ = "categories"
    __table_args__ = (
        db.UniqueConstraint("user_id", "name", name="uq_category_user_name"),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name = db.Column(db.String(60), nullable=False)
    color = db.Column(db.String(7), nullable=False, default="#7667E8")
    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    user = db.relationship("User", back_populates="categories")
    tasks = db.relationship("Task", back_populates="category", passive_deletes=True)

    def to_dict(self, task_count=None) -> dict:
        """Serialize category to a JSON-friendly dictionary."""
        data = {
            "id": self.id,
            "name": self.name,
            "color": self.color,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
        if task_count is not None:
            data["task_count"] = task_count
        return data

    def __repr__(self) -> str:
        return f"<Category {self.id}: {self.name}>"
