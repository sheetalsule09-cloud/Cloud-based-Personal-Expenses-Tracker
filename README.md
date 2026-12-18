# Cloud Based Personal Expense Tracker

A Flask web application to record personal expenses and track monthly commitments (EMIs, SIP, bills, recharge, subscriptions and insurance).

## Run on your computer (Windows)

1. Open this folder in Visual Studio Code and open the terminal.
2. Create a virtual environment: `py -m venv venv`
3. Activate it: `source venv/Scripts/activate` (Git Bash) or `venv\Scripts\activate` (PowerShell / Command Prompt)
4. Install the libraries: `pip install flask flask-sqlalchemy flask-login`
5. Run: `python app.py`
6. Open http://127.0.0.1:5000

A local SQLite database is created automatically in the `instance` folder.

## Deploy on Render

- Build command: `pip install -r requirements.txt`
- Start command: `gunicorn app:app`
- Environment variables: `DATABASE_URL` (Internal Database URL of the Render PostgreSQL database), `SECRET_KEY` (any long random text), `PYTHON_VERSION` (3.12.8)

## Files

- `app.py` : database models, login system and all routes
- `templates/` : HTML pages
- `static/` : style.css and illustration.svg
- `requirements.txt` : libraries for the cloud deployment
