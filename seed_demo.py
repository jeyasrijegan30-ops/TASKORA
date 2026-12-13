"""Idempotent demo data seeder for TASKORA.

Run explicitly:
    .venv\\Scripts\\python.exe seed_demo.py
"""

import argparse
import os
from datetime import date, timedelta

from app import create_app
from app.extensions import db
from app.models import Assignment, Category, Exam, StudyPlan, StudyTask, Task, User


def seed_demo_data(target_email: str | None = None) -> None:
    """Seed sample student records into the specified user's account."""
    app = create_app()
    email = (target_email or os.environ.get("SEED_TARGET_EMAIL") or "demo@taskora.app").strip().lower()
    demo_password = os.environ.get("DEMO_USER_PASSWORD", "DemoStudent123!")

    with app.app_context():
        user = User.query.filter_by(email=email).first()
        if user is None:
            if email == "demo@taskora.app":
                user = User(full_name="Alex Mercer (Demo)", email=email)
                user.set_password(demo_password)
                db.session.add(user)
                db.session.flush()
                print(f"Created demo user: {email}")
            else:
                raise SystemExit(f"User not found: {email}. Please register or pass an existing email.")
        else:
            print(f"Seeding existing user: {email} (id={user.id})")

        today = date.today()

        # 1. 6 Subjects
        subject_specs = [
            ("Python", "#7667E8"),
            ("DBMS", "#5B8DEF"),
            ("Artificial Intelligence", "#20B486"),
            ("Machine Learning", "#F59E0B"),
            ("Operating Systems", "#EF4444"),
            ("Computer Networks", "#EC4899"),
        ]
        subjects = {}
        for name, color in subject_specs:
            cat = Category.query.filter_by(user_id=user.id, name=name).first()
            if cat is None:
                cat = Category(user_id=user.id, name=name, color=color)
                db.session.add(cat)
                db.session.flush()
            subjects[name] = cat

        # 2. 5 Personal Tasks
        personal_tasks = [
            ("Organize semester study folder", "Low", "Completed", today - timedelta(days=1)),
            ("Renew university library card", "Medium", "To Do", today + timedelta(days=2)),
            ("Buy graph notebook for algorithms", "Low", "To Do", today + timedelta(days=4)),
            ("Back up laptop notes to cloud", "High", "In Progress", today),
            ("Schedule group project sync", "Medium", "To Do", today + timedelta(days=3)),
        ]
        for title, prio, status, due in personal_tasks:
            if Task.query.filter_by(user_id=user.id, title=title).first() is None:
                t = Task(user_id=user.id, title=title, priority=prio, due_date=due, task_type="general")
                t.set_status(status)
                db.session.add(t)

        # 3. 5 Assignments
        assignments = [
            ("Python", "REST API Mini Project", today + timedelta(days=2), "Pending", "Build a Flask CRUD endpoint."),
            ("DBMS", "ER Diagram & Normalization Lab", today + timedelta(days=5), "Pending", "Normalize to 3NF."),
            ("Machine Learning", "Linear Regression Notebook", today - timedelta(days=1), "Submitted", "Submitted on portal."),
            ("Operating Systems", "CPU Scheduling Simulator", today + timedelta(days=6), "Pending", "Compare FCFS and RR."),
            ("Computer Networks", "Subnetting Worksheet", today + timedelta(days=1), "Pending", "Complete CIDR exercises."),
        ]
        for sub_name, title, sub_date, status, desc in assignments:
            if Assignment.query.filter_by(user_id=user.id, title=title).first() is None:
                db.session.add(Assignment(
                    user_id=user.id,
                    category_id=subjects[sub_name].id,
                    title=title,
                    submission_date=sub_date,
                    status=status,
                    description=desc,
                ))

        # 4. 4 Exams
        exams = [
            ("Operating Systems", "OS Midterm Exam", today + timedelta(days=4), "09:30", "Hall B", "Chapters 1-4"),
            ("DBMS", "DBMS Practical Viva", today + timedelta(days=8), "14:00", "Lab 3", "SQL joins & triggers"),
            ("Artificial Intelligence", "AI Quiz 2", today + timedelta(days=11), "11:00", "Room 204", "Search & heuristics"),
            ("Computer Networks", "Networks Semester Exam", today + timedelta(days=18), "10:00", "Main Auditorium", "Full syllabus"),
        ]
        for sub_name, name, ex_date, ex_time, loc, notes in exams:
            if Exam.query.filter_by(user_id=user.id, name=name).first() is None:
                db.session.add(Exam(
                    user_id=user.id,
                    category_id=subjects[sub_name].id,
                    name=name,
                    exam_date=ex_date,
                    exam_time=ex_time,
                    location=loc,
                    notes=notes,
                ))

        # 5. 6 Study Tasks
        study_tasks = [
            ("Python", "Asyncio & Decorators", today, 45, "Write 3 decorator examples", False),
            ("DBMS", "B+ Tree Indexing", today, 60, "Trace insertion & split", False),
            ("Artificial Intelligence", "A* Search Algorithm", today + timedelta(days=1), 50, "Solve 2 grid problems", False),
            ("Machine Learning", "Gradient Descent Intuition", today - timedelta(days=1), 40, "Review cost function", True),
            ("Operating Systems", "Deadlock Avoidance", today + timedelta(days=2), 45, "Practice Banker's algorithm", False),
            ("Computer Networks", "TCP Congestion Control", today + timedelta(days=3), 35, "Summarize AIMD", False),
        ]
        for sub_name, topic, st_date, dur, goal, done in study_tasks:
            if StudyTask.query.filter_by(user_id=user.id, topic=topic).first() is None:
                db.session.add(StudyTask(
                    user_id=user.id,
                    category_id=subjects[sub_name].id,
                    topic=topic,
                    study_date=st_date,
                    duration_minutes=dur,
                    study_goal=goal,
                    is_completed=done,
                ))

        # 6. 4 Study Plans
        study_plans = [
            ("Machine Learning", "Complete Supervised Learning Module", "goal", today + timedelta(days=14), 180, "Planned"),
            ("Operating Systems", "Week 4 OS Revision", "weekly", today + timedelta(days=5), 120, "In Progress"),
            ("Python", "Daily Python Practice", "daily", today, 45, "Planned"),
            ("DBMS", "Master SQL Joins", "subject", today - timedelta(days=2), 60, "Completed"),
        ]
        for sub_name, title, p_type, t_date, dur, status in study_plans:
            if StudyPlan.query.filter_by(user_id=user.id, title=title).first() is None:
                db.session.add(StudyPlan(
                    user_id=user.id,
                    category_id=subjects[sub_name].id,
                    title=title,
                    plan_type=p_type,
                    target_date=t_date,
                    duration_minutes=dur,
                    status=status,
                ))

        db.session.commit()
        print("Demo data seeding complete.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed sample student data into a TASKORA account.")
    parser.add_argument("--email", help="Existing user email to seed (defaults to demo@taskora.app)")
    args = parser.parse_args()
    seed_demo_data(args.email)
