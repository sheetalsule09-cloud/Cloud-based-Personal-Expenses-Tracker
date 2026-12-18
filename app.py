import os
import calendar
from datetime import date, datetime
from flask import Flask, render_template, request, redirect, url_for, flash
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash

# Create the Flask application
app = Flask(__name__)

# Secret key is used to protect login sessions; on the cloud it is read from an environment variable
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-secret-key")

# Use the cloud database if DATABASE_URL is set, otherwise use a local SQLite file
db_url = os.environ.get("DATABASE_URL", "sqlite:///expenses.db")

# Some cloud providers give "postgres://", but SQLAlchemy needs "postgresql://"
if db_url.startswith("postgres://"):
    db_url = db_url.replace("postgres://", "postgresql://", 1)
app.config["SQLALCHEMY_DATABASE_URI"] = db_url

# Connect the database and the login manager to the app
db = SQLAlchemy(app)
login_manager = LoginManager(app)

# If a user is not logged in, redirect them to the "login" page
login_manager.login_view = "login"

# Fixed list of expense categories shown in the dropdown
CATEGORIES = ["Food", "Travel", "Bills", "Shopping", "Health", "Education", "Entertainment", "Other"]

# Sections of the Monthly Commitments tracker shown on the dashboard
COMMIT_KINDS = [
    {"key": "EMI", "title": "EMIs", "icon": "bi-bank", "color": "#6c5ce7", "hint": "Home, car, phone or personal loan EMI"},
    {"key": "SIP", "title": "SIP Investments", "icon": "bi-graph-up-arrow", "color": "#00b894", "hint": "Mutual fund or other monthly SIP"},
    {"key": "Bill", "title": "Bills", "icon": "bi-lightning-charge", "color": "#ff7a59", "hint": "Electricity, water, gas, internet or rent"},
    {"key": "Recharge", "title": "Recharge", "icon": "bi-phone", "color": "#0984e3", "hint": "Mobile, DTH or broadband recharge"},
    {"key": "Subscription", "title": "Subscriptions", "icon": "bi-play-btn", "color": "#e84393", "hint": "OTT, music, cloud storage or app plans"},
    {"key": "Insurance", "title": "Insurance", "icon": "bi-shield-check", "color": "#e1a100", "hint": "Life, health or vehicle insurance premium"},
]
COMMIT_KEYS = [k["key"] for k in COMMIT_KINDS]


# Table 1: stores registered users
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password = db.Column(db.String(255), nullable=False)  # stored as a hash, never as plain text


# Table 2: stores expenses; each expense belongs to one user through user_id
class Expense(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    category = db.Column(db.String(50), nullable=False)
    date = db.Column(db.Date, nullable=False)
    note = db.Column(db.String(200), default="")


# Table 3: stores monthly commitments (EMI, SIP, bills, recharge, etc.) of each user
class Commitment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    kind = db.Column(db.String(20), nullable=False)
    name = db.Column(db.String(100), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    due_day = db.Column(db.Integer, nullable=False)  # day of the month on which it is due
    note = db.Column(db.String(200), default="")
    last_paid = db.Column(db.String(7), default="")  # month in which it was last paid, like 2026-12


# Tells Flask-Login how to find the logged-in user from the session
@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


# Create the tables automatically if they do not exist yet (existing tables are not changed)
with app.app_context():
    db.create_all()


# Reads and validates the add/edit form; returns None if anything is invalid
def read_form():
    try:
        amount = float(request.form["amount"])
        expense_date = datetime.strptime(request.form["date"], "%Y-%m-%d").date()
    except (ValueError, KeyError):
        return None
    category = request.form.get("category")
    note = request.form.get("note", "").strip()
    # Amount must be positive and the category must be from our list
    if amount <= 0 or category not in CATEGORIES:
        return None
    return amount, category, expense_date, note


# Reads and validates the commitment form; returns None if anything is invalid
def read_commit_form():
    try:
        amount = float(request.form["amount"])
        due_day = int(request.form["due_day"])
    except (ValueError, KeyError):
        return None
    kind = request.form.get("kind")
    name = request.form.get("name", "").strip()
    note = request.form.get("note", "").strip()
    if kind not in COMMIT_KEYS or not name or len(name) > 100 or len(note) > 200:
        return None
    # Amount must be positive and the due day must be a valid day of the month
    if amount <= 0 or not 1 <= due_day <= 31:
        return None
    return kind, name, amount, due_day, note


# Builds all the data needed by the Monthly Commitments section of the dashboard
def build_commitments(user_id):
    today = date.today()
    month_key = today.strftime("%Y-%m")
    last_day = calendar.monthrange(today.year, today.month)[1]
    items = Commitment.query.filter_by(user_id=user_id).order_by(Commitment.due_day, Commitment.id).all()

    sections = []
    pending = []
    total = paid_total = 0.0
    count = paid_count = 0

    for kind in COMMIT_KINDS:
        rows = []
        for c in items:
            if c.kind != kind["key"]:
                continue
            is_paid = c.last_paid == month_key
            # If the due day is 31 but the month has 30 days, it is treated as the last day
            days_left = min(c.due_day, last_day) - today.day
            if is_paid:
                status, label = "paid", "Paid this month"
            elif days_left < 0:
                status, label = "overdue", "Overdue by %d day%s" % (-days_left, "" if days_left == -1 else "s")
            elif days_left == 0:
                status, label = "today", "Due today"
            elif days_left <= 3:
                status, label = "soon", "Due in %d day%s" % (days_left, "" if days_left == 1 else "s")
            else:
                status, label = "upcoming", "Due in %d days" % days_left
            row = {
                "id": c.id, "name": c.name, "amount": c.amount, "due_day": c.due_day, "note": c.note,
                "is_paid": is_paid, "status": status, "label": label, "days_left": days_left, "kind": kind["title"],
            }
            rows.append(row)
            total += c.amount
            count += 1
            if is_paid:
                paid_total += c.amount
                paid_count += 1
            else:
                pending.append(row)
        sections.append({
            "key": kind["key"], "title": kind["title"], "icon": kind["icon"], "color": kind["color"],
            "rows": rows, "total": sum(r["amount"] for r in rows),
        })

    next_due = min(pending, key=lambda r: r["days_left"]) if pending else None
    percent = round(paid_total / total * 100) if total else 0
    return {
        "month_name": today.strftime("%B %Y"),
        "sections": sections,
        "total": total,
        "paid": paid_total,
        "pending": total - paid_total,
        "count": count,
        "paid_count": paid_count,
        "percent": percent,
        "next_due": next_due,
    }


# Home page: send everyone to the dashboard
@app.route("/")
def index():
    return redirect(url_for("dashboard"))


# Registration page: GET shows the form, POST saves the new user
@app.route("/register", methods=["GET", "POST"])
def register():
    # Already logged-in users do not need to register again
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        username = request.form["username"].strip()
        password = request.form["password"]
        if not username or len(password) < 6:
            flash("Enter a username and a password of at least 6 characters.", "danger")
        elif User.query.filter_by(username=username).first():
            flash("Username already exists.", "danger")
        else:
            # Hash the password before saving it
            user = User(username=username, password=generate_password_hash(password))
            db.session.add(user)
            db.session.commit()
            flash("Registration successful. Please login.", "success")
            return redirect(url_for("login"))
    return render_template("register.html")


# Login page: checks username and password
@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        username = request.form["username"].strip()
        password = request.form["password"]
        user = User.query.filter_by(username=username).first()
        # Compare the typed password with the stored hash
        if user and check_password_hash(user.password, password):
            login_user(user)
            return redirect(url_for("dashboard"))
        flash("Invalid username or password.", "danger")
    return render_template("login.html")


# Logout: ends the session
@app.route("/logout")
@login_required
def logout():
    logout_user()
    flash("You have been logged out.", "info")
    return redirect(url_for("login"))


# Dashboard: shows totals, chart data, the list of expenses and the commitments summary card
@app.route("/dashboard")
@login_required
def dashboard():
    # Get only the logged-in user's expenses, newest first
    expenses = (
        Expense.query.filter_by(user_id=current_user.id)
        .order_by(Expense.date.desc(), Expense.id.desc())
        .all()
    )
    today = date.today()

    # Keep only the expenses of the current month
    month_items = [e for e in expenses if e.date.year == today.year and e.date.month == today.month]

    # Calculate the overall total and this month's total
    total = sum(e.amount for e in expenses)
    month_total = sum(e.amount for e in month_items)

    # Add up this month's spending for each category (used by the chart)
    by_category = {}
    for e in month_items:
        by_category[e.category] = by_category.get(e.category, 0) + e.amount
    labels = list(by_category.keys())
    values = [round(v, 2) for v in by_category.values()]

    return render_template(
        "dashboard.html",
        expenses=expenses,
        total=total,
        month_total=month_total,
        labels=labels,
        values=values,
        commit=build_commitments(current_user.id),
    )


# Add a new expense
@app.route("/add", methods=["GET", "POST"])
@login_required
def add_expense():
    if request.method == "POST":
        data = read_form()
        if data is None:
            flash("Please enter valid details.", "danger")
        else:
            amount, category, expense_date, note = data
            db.session.add(
                Expense(user_id=current_user.id, amount=amount, category=category, date=expense_date, note=note)
            )
            db.session.commit()
            flash("Expense added.", "success")
            return redirect(url_for("dashboard"))
    return render_template("form.html", expense=None, categories=CATEGORIES, today=date.today().isoformat())


# Edit an existing expense; filter by user_id so users cannot edit others' data
@app.route("/edit/<int:expense_id>", methods=["GET", "POST"])
@login_required
def edit_expense(expense_id):
    expense = Expense.query.filter_by(id=expense_id, user_id=current_user.id).first_or_404()
    if request.method == "POST":
        data = read_form()
        if data is None:
            flash("Please enter valid details.", "danger")
        else:
            expense.amount, expense.category, expense.date, expense.note = data
            db.session.commit()
            flash("Expense updated.", "success")
            return redirect(url_for("dashboard"))
    return render_template("form.html", expense=expense, categories=CATEGORIES, today=date.today().isoformat())


# Delete an expense; only POST is allowed so it cannot be triggered by a simple link
@app.route("/delete/<int:expense_id>", methods=["POST"])
@login_required
def delete_expense(expense_id):
    expense = Expense.query.filter_by(id=expense_id, user_id=current_user.id).first_or_404()
    db.session.delete(expense)
    db.session.commit()
    flash("Expense deleted.", "info")
    return redirect(url_for("dashboard"))


# Monthly Commitments page: opened from the fourth card on the dashboard
@app.route("/commitments")
@login_required
def commitments():
    return render_template("commitments.html", commit=build_commitments(current_user.id))


# Add a new monthly commitment; the section (kind) can be preselected from the tracker page button
@app.route("/commitment/add", methods=["GET", "POST"])
@login_required
def add_commitment():
    if request.method == "POST":
        data = read_commit_form()
        if data is None:
            flash("Please enter valid details.", "danger")
        else:
            kind, name, amount, due_day, note = data
            db.session.add(
                Commitment(user_id=current_user.id, kind=kind, name=name, amount=amount, due_day=due_day, note=note)
            )
            db.session.commit()
            flash("Commitment added.", "success")
            return redirect(url_for("commitments"))
    selected = request.args.get("kind", "EMI")
    return render_template("commitment_form.html", item=None, kinds=COMMIT_KINDS, selected=selected)


# Edit an existing commitment; filter by user_id so users cannot edit others' data
@app.route("/commitment/edit/<int:commit_id>", methods=["GET", "POST"])
@login_required
def edit_commitment(commit_id):
    item = Commitment.query.filter_by(id=commit_id, user_id=current_user.id).first_or_404()
    if request.method == "POST":
        data = read_commit_form()
        if data is None:
            flash("Please enter valid details.", "danger")
        else:
            item.kind, item.name, item.amount, item.due_day, item.note = data
            db.session.commit()
            flash("Commitment updated.", "success")
            return redirect(url_for("commitments"))
    return render_template("commitment_form.html", item=item, kinds=COMMIT_KINDS, selected=item.kind)


# Delete a commitment; only POST is allowed
@app.route("/commitment/delete/<int:commit_id>", methods=["POST"])
@login_required
def delete_commitment(commit_id):
    item = Commitment.query.filter_by(id=commit_id, user_id=current_user.id).first_or_404()
    db.session.delete(item)
    db.session.commit()
    flash("Commitment deleted.", "info")
    return redirect(url_for("commitments"))


# Mark a commitment as paid for this month, or undo it if it was already marked
@app.route("/commitment/toggle/<int:commit_id>", methods=["POST"])
@login_required
def toggle_commitment(commit_id):
    item = Commitment.query.filter_by(id=commit_id, user_id=current_user.id).first_or_404()
    month_key = date.today().strftime("%Y-%m")
    item.last_paid = "" if item.last_paid == month_key else month_key
    db.session.commit()
    return redirect(url_for("commitments"))


# Run the development server when this file is executed directly
if __name__ == "__main__":
    app.run(debug=True)
