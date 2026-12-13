"""Database models package."""

from app.models.academic import Assignment, Exam, StudyTask
from app.models.ai_chat import AIConversation, AIMessage
from app.models.activity import ACTIVITY_ACTIONS, TaskActivity
from app.models.category import CATEGORY_COLOR_PALETTE, Category
from app.models.settings import VALID_THEMES, UserSettings, get_or_create_user_settings
from app.models.study_plan import PLAN_STATUSES, PLAN_TYPES, StudyPlan
from app.models.subtask import Subtask
from app.models.task import PRIORITY_WEIGHTS, TASK_PRIORITIES, TASK_STATUSES, Task
from app.models.user import User

__all__ = [
    "User",
    "Category",
    "CATEGORY_COLOR_PALETTE",
    "Task",
    "TASK_PRIORITIES",
    "TASK_STATUSES",
    "PRIORITY_WEIGHTS",
    "Subtask",
    "TaskActivity",
    "ACTIVITY_ACTIONS",
    "UserSettings",
    "VALID_THEMES",
    "get_or_create_user_settings",
    "StudyPlan",
    "PLAN_TYPES",
    "PLAN_STATUSES",
    "Assignment",
    "Exam",
    "StudyTask",
    "AIConversation",
    "AIMessage",
]
