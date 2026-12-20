import os
import math
import sqlite3
from flask import (Flask, render_template, request, redirect,
                   url_for, flash)

app = Flask(__name__)
app.secret_key = "change-this-secret-key"

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DB_PATH = os.path.join(BASE_DIR, "db.sqlite")

PER_PAGE = 5
DEPARTMENTS = ["HR", "IT", "Finance", "Sales", "Marketing"]


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    # Delete the database if it exists, then regenerate it
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)

    conn = get_db()
    conn.execute(
        """
        CREATE TABLE employees (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            department TEXT NOT NULL,
            position TEXT NOT NULL,
            salary REAL NOT NULL
        )
        """
    )
    # Sample data so search, filter, pagination and charts work right away
    sample = [
        ("Asha Patil", "asha@example.com", "IT", "Developer", 55000),
        ("Rohan Kulkarni", "rohan@example.com", "HR", "HR Executive", 42000),
        ("Meera Joshi", "meera@example.com", "Finance", "Accountant", 48000),
        ("Kiran Desai", "kiran@example.com", "Sales", "Sales Manager", 60000),
        ("Sneha Naik", "sneha@example.com", "Marketing", "Designer", 45000),
        ("Vikram Shetty", "vikram@example.com", "IT", "System Admin", 52000),
        ("Pooja Hegde", "pooja@example.com", "IT", "Tester", 40000),
        ("Anil Kamat", "anil@example.com", "Finance", "Auditor", 58000),
        ("Divya Rao", "divya@example.com", "HR", "Recruiter", 41000),
        ("Suresh Gouda", "suresh@example.com", "Sales", "Sales Executive", 38000),
        ("Neha Bhat", "neha@example.com", "Marketing", "Content Writer", 36000),
        ("Arjun Pawar", "arjun@example.com", "IT", "Team Lead", 75000),
    ]
    conn.executemany(
        "INSERT INTO employees (name, email, department, position, salary) "
        "VALUES (?, ?, ?, ?, ?)",
        sample,
    )
    conn.commit()
    conn.close()


def read_form():
    """Read and validate the employee form. Returns (data, error)."""
    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip()
    department = request.form.get("department", "").strip()
    position = request.form.get("position", "").strip()
    try:
        salary = float(request.form.get("salary", ""))
    except ValueError:
        return None, "Salary must be a number."

    if not (name and email and department and position):
        return None, "All fields are required."
    if department not in DEPARTMENTS:
        return None, "Invalid department."
    if salary < 0:
        return None, "Salary cannot be negative."
    return (name, email, department, position, salary), None


def safe_next():
    """Return to the same search / filter / page after an action."""
    nxt = request.form.get("next", "")
    if nxt.startswith("/") and not nxt.startswith("//"):
        return nxt
    return url_for("index")


# READ + SEARCH + FILTER + PAGINATION
@app.route("/")
def index():
    q = request.args.get("q", "").strip()
    dept = request.args.get("department", "").strip()
    page = request.args.get("page", 1, type=int)
    edit_id = request.args.get("edit", type=int)

    where, params = [], []
    if q:
        where.append("(name LIKE ? OR email LIKE ? OR position LIKE ?)")
        params += [f"%{q}%"] * 3
    if dept:
        where.append("department = ?")
        params.append(dept)
    where_sql = ("WHERE " + " AND ".join(where)) if where else ""

    conn = get_db()
    total = conn.execute(
        f"SELECT COUNT(*) FROM employees {where_sql}", params
    ).fetchone()[0]

    pages = max(1, math.ceil(total / PER_PAGE))
    page = min(max(page, 1), pages)  # keep page within range

    employees = conn.execute(
        f"SELECT * FROM employees {where_sql} ORDER BY id LIMIT ? OFFSET ?",
        params + [PER_PAGE, (page - 1) * PER_PAGE],
    ).fetchall()

    edit_emp = None
    if edit_id:
        edit_emp = conn.execute(
            "SELECT * FROM employees WHERE id = ?", (edit_id,)
        ).fetchone()
    conn.close()

    return render_template(
        "index.html",
        employees=employees,
        departments=DEPARTMENTS,
        q=q,
        dept=dept,
        page=page,
        pages=pages,
        total=total,
        edit_emp=edit_emp,
        next_url=url_for("index", q=q, department=dept, page=page),
    )


# DASHBOARD (analytics)
@app.route("/dashboard")
def dashboard():
    conn = get_db()

    # Summary cards
    summary = conn.execute(
        "SELECT COUNT(*) AS total, "
        "COALESCE(AVG(salary), 0) AS avg_salary, "
        "COALESCE(SUM(salary), 0) AS payroll, "
        "COALESCE(MAX(salary), 0) AS max_salary "
        "FROM employees"
    ).fetchone()

    # Employees and average salary per department
    rows = conn.execute(
        "SELECT department, COUNT(*) AS cnt, AVG(salary) AS avg_sal "
        "FROM employees GROUP BY department"
    ).fetchall()
    by_dept = {r["department"]: (r["cnt"], r["avg_sal"]) for r in rows}
    dept_labels = DEPARTMENTS
    dept_counts = [by_dept.get(d, (0, 0))[0] for d in DEPARTMENTS]
    dept_avg_salary = [round(by_dept.get(d, (0, 0))[1] or 0, 2) for d in DEPARTMENTS]

    # Salary range distribution
    ranges = conn.execute(
        """
        SELECT
            SUM(CASE WHEN salary < 40000 THEN 1 ELSE 0 END),
            SUM(CASE WHEN salary >= 40000 AND salary < 50000 THEN 1 ELSE 0 END),
            SUM(CASE WHEN salary >= 50000 AND salary < 60000 THEN 1 ELSE 0 END),
            SUM(CASE WHEN salary >= 60000 THEN 1 ELSE 0 END)
        FROM employees
        """
    ).fetchone()
    range_labels = ["Below 40k", "40k - 49k", "50k - 59k", "60k and above"]
    range_counts = [int(x or 0) for x in ranges]

    # Top 5 highest paid employees
    top = conn.execute(
        "SELECT name, salary FROM employees ORDER BY salary DESC LIMIT 5"
    ).fetchall()
    top_names = [t["name"] for t in top]
    top_salaries = [t["salary"] for t in top]

    conn.close()

    return render_template(
        "dashboard.html",
        summary=summary,
        dept_labels=dept_labels,
        dept_counts=dept_counts,
        dept_avg_salary=dept_avg_salary,
        range_labels=range_labels,
        range_counts=range_counts,
        top_names=top_names,
        top_salaries=top_salaries,
    )


# CREATE
@app.route("/add", methods=["POST"])
def add():
    data, error = read_form()
    if error:
        flash(error, "danger")
        return redirect(safe_next())
    try:
        conn = get_db()
        conn.execute(
            "INSERT INTO employees (name, email, department, position, salary) "
            "VALUES (?, ?, ?, ?, ?)",
            data,
        )
        conn.commit()
        conn.close()
        flash("Employee added.", "success")
    except sqlite3.IntegrityError:
        flash("An employee with this email already exists.", "danger")
    return redirect(safe_next())


# UPDATE
@app.route("/update/<int:emp_id>", methods=["POST"])
def update(emp_id):
    data, error = read_form()
    if error:
        flash(error, "danger")
        return redirect(safe_next())
    try:
        conn = get_db()
        conn.execute(
            "UPDATE employees SET name = ?, email = ?, department = ?, "
            "position = ?, salary = ? WHERE id = ?",
            data + (emp_id,),
        )
        conn.commit()
        conn.close()
        flash("Employee updated.", "success")
    except sqlite3.IntegrityError:
        flash("An employee with this email already exists.", "danger")
    return redirect(safe_next())


# DELETE
@app.route("/delete/<int:emp_id>", methods=["POST"])
def delete(emp_id):
    conn = get_db()
    conn.execute("DELETE FROM employees WHERE id = ?", (emp_id,))
    conn.commit()
    conn.close()
    flash("Employee deleted.", "success")
    return redirect(safe_next())


if __name__ == "__main__":
    init_db()
    # use_reloader=False stops init_db() from running twice
    # (which would wipe the data on the auto-reload)
    app.run(debug=True, use_reloader=False)