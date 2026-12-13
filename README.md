# TASKORA – Student Productivity & Task Management

TASKORA is a student-focused productivity companion built with Flask, SQLite, SQLAlchemy, and vanilla JavaScript. It helps college students manage personal tasks, assignments, exams, study tasks, study plans, and academic progress—with a persistent Gemini-powered AI Assistant.

## Features
- **Dashboard**: My Assignments, Upcoming Exams with countdowns, Today's Study Plan, Study Goals, Upcoming Deadlines, and Recent Academic Activity.
- **Independent Academic Modules**: Dedicated **Assignments**, **Exams**, and **Study Tasks** modules with full CRUD.
- **My Plans**: Student-friendly study planner (My Study Goals, This Week, Daily Study Plan, Study Sessions, Completed Goals).
- **Calendar & Progress**: Month/Week/Day calendar and real database-driven subject/assignment/exam progress.
- **TASKORA AI Assistant**: Persistent conversation history, real database retrieval, controlled task/assignment creation, and Gemini API integration.
- **Settings**: Light/Dark/System themes, private circular profile photo upload, notifications, study preferences, and subject management.

## Tech Stack
- **Backend**: Python, Flask 3, Flask-SQLAlchemy, Flask-Login, Flask-WTF (CSRF)
- **Database**: SQLite (with safe schema migrations)
- **Frontend**: Jinja2, CSS Variables (Light/Dark), Vanilla JavaScript, Lucide Icons

## Local Setup

1. **Create and activate a virtual environment**:
   ```powershell
   python -m venv .venv
   .venv\Scripts\activate
   ```

2. **Install dependencies**:
   ```powershell
   pip install -r requirements.txt
   ```

3. **Configure environment variables**:
   Copy `.env.example` to `.env` and set your own values:
   ```env
   SECRET_KEY=your-random-secret-key
   GEMINI_API_KEY=your-google-ai-studio-key
   ```

4. **Run the application**:
   ```powershell
   python run.py
   ```
   Open `http://127.0.0.1:5000` in your browser.

## Optional Demo Data
To load a fictional student demo account (`demo@taskora.app`) without affecting existing users:
```powershell
python seed_demo.py
```
Set `DEMO_USER_PASSWORD` in `.env` to customize the demo password (default: `DemoStudent123!`).

## Production Deployment (Linux)
```bash
gunicorn -w 4 -b 0.0.0.0:8000 "app:create_app('production')"
```

## Security Notes
- **Never** commit `.env`, API keys, `instance/`, or `*.db` files to GitHub.
- `.gitignore` is configured to exclude `.env`, virtual environments, and local SQLite databases.
