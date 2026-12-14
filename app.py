
import sqlite3
import os
from functools import wraps
from flask import (
    Flask, render_template, request, redirect,
    url_for, session, flash
)
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "change-this-secret-key")

DATABASE = "tasks.db"

ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "FriendsAdmin2026!")


# DATABASE CONNECTION
def get_db():
    db = sqlite3.connect(DATABASE)
    db.row_factory = sqlite3.Row
    return db


# CREATE DATABASE TABLES
def initialize_database():
    db = get_db()

    db.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            password TEXT NOT NULL,
            role TEXT DEFAULT 'member'
        )
    """)

    db.execute("""
        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            description TEXT NOT NULL,
            submitted_by INTEGER NOT NULL,
            assigned_to INTEGER,
            status TEXT DEFAULT 'Pending',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(submitted_by) REFERENCES users(id),
            FOREIGN KEY(assigned_to) REFERENCES users(id)
        )
    """)

    # CREATE ADMIN ACCOUNT
    admin = db.execute(
        "SELECT * FROM users WHERE username = ?",
        (ADMIN_USERNAME,)
    ).fetchone()

    if not admin:
        db.execute("""
            INSERT INTO users (username, name, password, role)
            VALUES (?, ?, ?, 'admin')
        """, (
            ADMIN_USERNAME,
            "IT Administrator",
            generate_password_hash(ADMIN_PASSWORD)
        ))

    db.commit()
    db.close()


# GET CURRENT USER
def get_user():
    if "user_id" not in session:
        return None

    db = get_db()
    user = db.execute(
        "SELECT * FROM users WHERE id = ?",
        (session["user_id"],)
    ).fetchone()
    db.close()

    return user


# REQUIRE LOGIN
def login_required(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        if not get_user():
            return redirect(url_for("login"))
        return function(*args, **kwargs)
    return wrapper


# REQUIRE ADMIN
def admin_required(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        user = get_user()

        if not user:
            return redirect(url_for("login"))

        if user["role"] != "admin":
            return "ACCESS DENIED: ADMIN ONLY", 403

        return function(*args, **kwargs)
    return wrapper


# HOME PAGE
@app.route("/")
def home():
    if get_user():
        return redirect(url_for("dashboard"))

    return redirect(url_for("login"))


# REGISTER
@app.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":
        name = request.form["name"].strip()
        username = request.form["username"].strip().lower()
        password = request.form["password"]

        if not name or not username or not password:
            flash("Please complete every field.")
            return redirect(url_for("register"))

        if len(password) < 8:
            flash("Password must be at least 8 characters.")
            return redirect(url_for("register"))

        if username == ADMIN_USERNAME:
            flash("That username is reserved.")
            return redirect(url_for("register"))

        db = get_db()

        try:
            db.execute("""
                INSERT INTO users (username, name, password, role)
                VALUES (?, ?, ?, 'member')
            """, (
                username,
                name,
                generate_password_hash(password)
            ))

            db.commit()
            flash("Account created! You can now sign in.")

        except sqlite3.IntegrityError:
            flash("Username already exists.")

        finally:
            db.close()

        return redirect(url_for("login"))

    return render_template("register.html")


# LOGIN
@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":
        username = request.form["username"].strip().lower()
        password = request.form["password"]

        db = get_db()

        user = db.execute(
            "SELECT * FROM users WHERE username = ?",
            (username,)
        ).fetchone()

        db.close()

        if user and check_password_hash(user["password"], password):
            session.clear()
            session["user_id"] = user["id"]

            return redirect(url_for("dashboard"))

        flash("Incorrect username or password.")

    return render_template("login.html")


# LOGOUT
@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


# DASHBOARD
@app.route("/dashboard")
@login_required
def dashboard():

    db = get_db()

    tasks = db.execute("""
        SELECT
            tasks.*,
            submitter.username AS submitter_username,
            assignee.name AS assignee_name
        FROM tasks
        JOIN users AS submitter
            ON tasks.submitted_by = submitter.id
        LEFT JOIN users AS assignee
            ON tasks.assigned_to = assignee.id
        ORDER BY tasks.id DESC
    """).fetchall()
    members = db.execute("""
        SELECT id, name FROM users
        WHERE role = 'member'
        ORDER BY name
    """).fetchall()

    total = db.execute(
        "SELECT COUNT(*) FROM tasks"
    ).fetchone()[0]

    pending = db.execute(
        "SELECT COUNT(*) FROM tasks WHERE status = 'Pending'"
    ).fetchone()[0]

    in_progress = db.execute(
        "SELECT COUNT(*) FROM tasks WHERE status = 'In Progress'"
    ).fetchone()[0]

    completed = db.execute(
        "SELECT COUNT(*) FROM tasks WHERE status = 'Completed'"
    ).fetchone()[0]

    db.close()

    return render_template(
        "dashboard.html",
        tasks=tasks,
        members=members,
        total=total,
        pending=pending,
        in_progress=in_progress,
        completed=completed,
        user=get_user()
    )


# SUBMIT NEW TASK
@app.route("/new-task", methods=["GET", "POST"])
@login_required
def new_task():

    if request.method == "POST":

        title = request.form["title"].strip()
        description = request.form["description"].strip()

        if not title or not description:
            flash("Please complete both fields.")
            return redirect(url_for("new_task"))

        db = get_db()

        db.execute("""
            INSERT INTO tasks
            (title, description, submitted_by)
            VALUES (?, ?, ?)
        """, (
            title,
            description,
            session["user_id"]
        ))

        db.commit()
        db.close()

        flash("Task successfully submitted!")

        return redirect(url_for("dashboard"))

    return render_template("new_task.html")


# ADMIN: ASSIGN TASK AND CHANGE STATUS
@app.route("/manage-task/<int:task_id>", methods=["POST"])
@admin_required
def manage_task(task_id):

    assigned_to = request.form.get("assigned_to")
    status = request.form.get("status")

    valid_statuses = ["Pending", "In Progress", "Completed"]

    if status not in valid_statuses:
        flash("Invalid task status.")
        return redirect(url_for("dashboard"))

    db = get_db()

    if assigned_to:
        member = db.execute("""
            SELECT id FROM users
            WHERE id = ? AND role = 'member'
        """, (assigned_to,)).fetchone()

        if not member:
            db.close()
            flash("Please select a valid member.")
            return redirect(url_for("dashboard"))

    db.execute("""
        UPDATE tasks
        SET assigned_to = ?, status = ?
        WHERE id = ?
    """, (assigned_to or None, status, task_id))

    db.commit()
    db.close()

    flash("Task successfully updated!")

    return redirect(url_for("dashboard"))


# ADMIN: DELETE TASK
@app.route("/delete-task/<int:task_id>", methods=["POST"])
@admin_required
def delete_task(task_id):
    db = get_db()
    cursor = db.execute(
        "DELETE FROM tasks WHERE id = ?",
        (task_id,)
    )
    db.commit()
    deleted = cursor.rowcount
    db.close()

    if deleted:
        flash("Task deleted.")
    else:
        flash("That task no longer exists.")

    return redirect(url_for("dashboard"))


# START WEBSITE
if __name__ == "__main__":
    initialize_database()
    app.run(debug=True, port=int(os.environ.get("PORT", "5000")), use_reloader=False)

