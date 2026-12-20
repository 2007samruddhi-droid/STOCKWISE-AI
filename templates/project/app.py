import os
import sqlite3
from flask import Flask, render_template, request, redirect, url_for

app = Flask(__name__)

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DB_PATH = os.path.join(BASE_DIR, "db.sqlite")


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
        CREATE TABLE students (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL
        )
        """
    )
    conn.commit()
    conn.close()


# READ: show all students
@app.route("/")
def index():
    conn = get_db()
    students = conn.execute("SELECT * FROM students ORDER BY id").fetchall()
    conn.close()
    return render_template("index.html", students=students)


# CREATE: save a new student name
@app.route("/add", methods=["POST"])
def add():
    name = request.form["name"].strip()
    if name:
        conn = get_db()
        conn.execute("INSERT INTO students (name) VALUES (?)", (name,))
        conn.commit()
        conn.close()
    return redirect(url_for("index"))


# UPDATE: change an existing student's name
@app.route("/update/<int:student_id>", methods=["POST"])
def update(student_id):
    name = request.form["name"].strip()
    if name:
        conn = get_db()
        conn.execute(
            "UPDATE students SET name = ? WHERE id = ?", (name, student_id)
        )
        conn.commit()
        conn.close()
    return redirect(url_for("index"))


# DELETE: remove a student
@app.route("/delete/<int:student_id>", methods=["POST"])
def delete(student_id):
    conn = get_db()
    conn.execute("DELETE FROM students WHERE id = ?", (student_id,))
    conn.commit()
    conn.close()
    return redirect(url_for("index"))


if __name__ == "__main__":
    init_db()
    # use_reloader=False stops init_db() from running twice
    # (which would wipe the data on the auto-reload)
    app.run(debug=True, use_reloader=False)