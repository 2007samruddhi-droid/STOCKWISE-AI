import re
import sqlite3
from datetime import date, datetime

from flask import Flask, flash, g, redirect, render_template, request, url_for

app = Flask(__name__)
app.secret_key = "change-this-secret-key"
DATABASE = "db.sqllite"

ROOM_RATES = {"Standard": 2500, "Deluxe": 4000, "Suite": 7500, "Family": 5500}  # per night (₹)
ROOM_CAPACITY = {"Standard": 2, "Deluxe": 3, "Suite": 4, "Family": 6}
STATUSES = ["Booked", "Checked-in", "Checked-out", "Cancelled"]
TOTAL_ROOMS = 30
PER_PAGE = 5

NAME_RE = re.compile(r"^[A-Za-z][A-Za-z .'-]{1,59}$")
EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
PHONE_RE = re.compile(r"^[6-9]\d{9}$")
ROOM_NO_RE = re.compile(r"^\d{3}$")
FIELDS = ("guest_name", "email", "phone", "room_type", "room_number",
          "guests", "check_in", "check_out", "status", "notes")
DEFAULT_FORM = {"room_type": "Standard", "guests": 1, "status": "Booked"}


# ---------------------------------------------------------------- database
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    with sqlite3.connect(DATABASE) as db:
        db.execute(
            """CREATE TABLE IF NOT EXISTS bookings (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                guest_name  TEXT    NOT NULL,
                email       TEXT    NOT NULL,
                phone       TEXT    NOT NULL,
                room_type   TEXT    NOT NULL,
                room_number TEXT    NOT NULL,
                guests      INTEGER NOT NULL,
                check_in    DATE    NOT NULL,
                check_out   DATE    NOT NULL,
                nights      INTEGER NOT NULL,
                total_cost  REAL    NOT NULL,
                status      TEXT    NOT NULL DEFAULT 'Booked',
                notes       TEXT,
                created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )"""
        )


# -------------------------------------------------------------- validation
def validate(form, booking_id=None):
    """Validate form input. Returns (data, errors); data includes nights and
    total_cost (= nights x room-type rate) when there are no errors."""
    data = {k: form.get(k, "").strip() for k in FIELDS}
    errors = []

    if not NAME_RE.match(data["guest_name"]):
        errors.append("Guest name must be 2-60 characters (letters, spaces, . ' - only).")
    if len(data["email"]) > 100 or not EMAIL_RE.match(data["email"]):
        errors.append("Enter a valid email address (e.g. name@example.com).")
    if not PHONE_RE.match(data["phone"]):
        errors.append("Phone must be a 10-digit mobile number starting with 6, 7, 8 or 9.")
    if data["room_type"] not in ROOM_RATES:
        errors.append("Select a valid room type.")
    if not ROOM_NO_RE.match(data["room_number"]):
        errors.append("Room number must be 3 digits (e.g. 101).")
    if data["status"] not in STATUSES:
        errors.append("Select a valid status.")
    if len(data["notes"]) > 200:
        errors.append("Notes can be at most 200 characters.")

    guests = None
    try:
        guests = int(data["guests"])
        limit = ROOM_CAPACITY.get(data["room_type"], 6)
        if not 1 <= guests <= limit:
            errors.append(f"{data['room_type'] or 'This room'} allows 1 to {limit} guests.")
    except ValueError:
        errors.append("Number of guests must be a whole number.")

    ci = co = None
    try:
        ci = datetime.strptime(data["check_in"], "%Y-%m-%d").date()
        co = datetime.strptime(data["check_out"], "%Y-%m-%d").date()
    except ValueError:
        errors.append("Valid check-in and check-out dates are required.")

    nights = 0
    if ci and co:
        nights = (co - ci).days
        if nights < 1:
            errors.append("Check-out must be after check-in.")
        elif nights > 30:
            errors.append("Maximum stay is 30 nights.")
        if data["status"] == "Booked" and ci < date.today():
            errors.append("Check-in date cannot be in the past for a new booking.")

    # prevent double-booking the same room on overlapping dates
    if not errors and data["status"] in ("Booked", "Checked-in"):
        clash = get_db().execute(
            """SELECT id FROM bookings
               WHERE room_number = ? AND status IN ('Booked', 'Checked-in')
                 AND id != ? AND check_in < ? AND check_out > ?""",
            (data["room_number"], booking_id or 0, data["check_out"], data["check_in"]),
        ).fetchone()
        if clash:
            errors.append(f"Room {data['room_number']} is already booked for these dates (booking #{clash['id']}).")

    if not errors:
        data["guests"] = guests
        data["nights"] = nights
        data["total_cost"] = nights * ROOM_RATES[data["room_type"]]  # automatic cost
    return data, errors


# ------------------------------------------------------------------ pages
def render_index(form=None, edit_id=None, view_id=None, errors=None):
    q = request.args.get("q", "").strip()
    status = request.args.get("status", "")
    room_type = request.args.get("room_type", "")
    page = max(request.args.get("page", 1, type=int), 1)

    where, params = [], []
    if q:
        where.append("(guest_name LIKE ? OR email LIKE ? OR phone LIKE ? OR room_number LIKE ?)")
        params += [f"%{q}%"] * 4
    if status in STATUSES:
        where.append("status = ?")
        params.append(status)
    if room_type in ROOM_RATES:
        where.append("room_type = ?")
        params.append(room_type)
    clause = ("WHERE " + " AND ".join(where)) if where else ""

    db = get_db()
    total = db.execute(f"SELECT COUNT(*) FROM bookings {clause}", params).fetchone()[0]
    pages = max((total + PER_PAGE - 1) // PER_PAGE, 1)
    page = min(page, pages)
    bookings = db.execute(
        f"SELECT * FROM bookings {clause} ORDER BY id DESC LIMIT ? OFFSET ?",
        params + [PER_PAGE, (page - 1) * PER_PAGE],
    ).fetchall()
    viewed = None
    if view_id:
        viewed = db.execute("SELECT * FROM bookings WHERE id = ?", (view_id,)).fetchone()

    return render_template(
        "index.html", bookings=bookings, viewed=viewed, total=total, page=page, pages=pages,
        q=q, status=status, room_type=room_type, form=form or DEFAULT_FORM, edit_id=edit_id,
        errors=errors or [], statuses=STATUSES, room_rates=ROOM_RATES,
        room_capacity=ROOM_CAPACITY, today=date.today().isoformat(),
    )


@app.route("/")
def index():
    edit_id = request.args.get("edit", type=int)
    view_id = request.args.get("view", type=int)
    form = None
    if edit_id:
        row = get_db().execute("SELECT * FROM bookings WHERE id = ?", (edit_id,)).fetchone()
        if row is None:
            flash("Booking not found.", "danger")
            return redirect(url_for("index"))
        form = dict(row)
    return render_index(form=form, edit_id=edit_id, view_id=view_id)


@app.route("/add", methods=["POST"])
def add():
    data, errors = validate(request.form)
    if errors:
        return render_index(form=data, errors=errors)
    db = get_db()
    db.execute(
        """INSERT INTO bookings (guest_name, email, phone, room_type, room_number, guests,
               check_in, check_out, nights, total_cost, status, notes)
           VALUES (:guest_name, :email, :phone, :room_type, :room_number, :guests,
               :check_in, :check_out, :nights, :total_cost, :status, :notes)""",
        data,
    )
    db.commit()
    flash(f"Booking added. Total cost: ₹{data['total_cost']:,.0f} "
          f"({data['nights']} nights × ₹{ROOM_RATES[data['room_type']]:,}).", "success")
    return redirect(url_for("index"))


@app.route("/update/<int:booking_id>", methods=["POST"])
def update(booking_id):
    data, errors = validate(request.form, booking_id)
    if errors:
        return render_index(form=data, edit_id=booking_id, errors=errors)
    data["id"] = booking_id
    db = get_db()
    db.execute(
        """UPDATE bookings SET guest_name=:guest_name, email=:email, phone=:phone,
               room_type=:room_type, room_number=:room_number, guests=:guests,
               check_in=:check_in, check_out=:check_out, nights=:nights,
               total_cost=:total_cost, status=:status, notes=:notes
           WHERE id=:id""",
        data,
    )
    db.commit()
    flash(f"Booking #{booking_id} updated. New total: ₹{data['total_cost']:,.0f}.", "success")
    return redirect(url_for("index", view=booking_id))


@app.route("/delete/<int:booking_id>", methods=["POST"])
def delete(booking_id):
    db = get_db()
    db.execute("DELETE FROM bookings WHERE id = ?", (booking_id,))
    db.commit()
    flash(f"Booking #{booking_id} deleted.", "success")
    return redirect(url_for("index"))


@app.route("/dashboard")
def dashboard():
    db = get_db()

    def one(sql, *p):
        return db.execute(sql, p).fetchone()[0]

    total = one("SELECT COUNT(*) FROM bookings")
    in_house = one("SELECT COUNT(*) FROM bookings WHERE status = 'Checked-in'")
    cancelled = one("SELECT COUNT(*) FROM bookings WHERE status = 'Cancelled'")
    stats = {
        "total": total,
        "revenue": one("SELECT COALESCE(SUM(total_cost), 0) FROM bookings WHERE status != 'Cancelled'"),
        "avg_stay": one("SELECT COALESCE(AVG(nights), 0) FROM bookings WHERE status != 'Cancelled'"),
        "avg_value": one("SELECT COALESCE(AVG(total_cost), 0) FROM bookings WHERE status != 'Cancelled'"),
        "in_house": in_house,
        "occupancy": round(100 * in_house / TOTAL_ROOMS, 1),
        "cancel_rate": round(100 * cancelled / total, 1) if total else 0,
    }

    status_rows = db.execute("SELECT status, COUNT(*) c FROM bookings GROUP BY status").fetchall()
    type_rows = db.execute(
        """SELECT room_type, COUNT(*) c, SUM(total_cost) r FROM bookings
           WHERE status != 'Cancelled' GROUP BY room_type ORDER BY r DESC""").fetchall()
    month_rows = db.execute(
        """SELECT strftime('%Y-%m', check_in) m, SUM(total_cost) r FROM bookings
           WHERE status != 'Cancelled' GROUP BY m ORDER BY m DESC LIMIT 12""").fetchall()[::-1]
    recent = db.execute("SELECT * FROM bookings ORDER BY id DESC LIMIT 5").fetchall()

    charts = {
        "status": {"labels": [r["status"] for r in status_rows], "data": [r["c"] for r in status_rows]},
        "types": {"labels": [r["room_type"] for r in type_rows], "revenue": [r["r"] for r in type_rows]},
        "months": {"labels": [r["m"] for r in month_rows], "revenue": [r["r"] for r in month_rows]},
    }
    return render_template("dashboard.html", stats=stats, charts=charts, recent=recent)


init_db()

if __name__ == "__main__":
    app.run(debug=True)