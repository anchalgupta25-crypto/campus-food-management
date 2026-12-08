


import csv
import io
import os
from datetime import date, timedelta
from functools import wraps

from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    session,
    send_file
)

from werkzeug.security import (
    check_password_hash,
    generate_password_hash
)

from database import get_db, init_db, close_db


app = Flask(__name__)

app.secret_key = os.environ.get(
    "SECRET_KEY",
    "development-only-change-this-before-deployment"
)

VALID_DAYS = [
    "Monday", "Tuesday", "Wednesday",
    "Thursday", "Friday", "Saturday", "Sunday"
]

VALID_MEALS = [
    "Breakfast", "Lunch", "Snacks", "Dinner"
]


with app.app_context():
    init_db()

app.teardown_appcontext(close_db)


# Get Monday of current week
def get_week_start():

    today = date.today()

    monday = today - timedelta(
        days=today.weekday()
    )

    return monday.isoformat()


# Convert selected date into Monday of that week
def normalize_week(value):

    selected_date = date.fromisoformat(value)

    monday = selected_date - timedelta(
        days=selected_date.weekday()
    )

    return monday.isoformat()


# Check whether admin is logged in and still active
def admin_required(function):

    @wraps(function)
    def wrapper(*args, **kwargs):

        admin_id = session.get("admin_id")

        if not admin_id:
            flash("Please login first!", "warning")
            return redirect(url_for("admin_login"))

        db = get_db()

        admin = db.execute(
            """
            SELECT *
            FROM admins
            WHERE id = ? AND is_active = 1
            """,
            (admin_id,)
        ).fetchone()

        if admin is None:

            session.clear()

            flash(
                "Your admin access is not active!",
                "danger"
            )

            return redirect(url_for("admin_login"))

        session["admin_name"] = admin["name"]
        session["admin_role"] = admin["role"]

        return function(*args, **kwargs)

    return wrapper


# Only Main Admin can manage other admins
def main_admin_required(function):

    @wraps(function)
    @admin_required
    def wrapper(*args, **kwargs):

        if session.get("admin_role") != "main_admin":

            flash(
                "Only Main Admin can manage admin accounts!",
                "danger"
            )

            return redirect(url_for("admin_dashboard"))

        return function(*args, **kwargs)

    return wrapper


# Home page
@app.route("/")
def index():

    db = get_db()

    week_start = get_week_start()

    menu_items = db.execute(
        """
        SELECT * FROM menu_items
        WHERE week_start = ?
        ORDER BY
            CASE day
                WHEN 'Monday' THEN 1
                WHEN 'Tuesday' THEN 2
                WHEN 'Wednesday' THEN 3
                WHEN 'Thursday' THEN 4
                WHEN 'Friday' THEN 5
                WHEN 'Saturday' THEN 6
                WHEN 'Sunday' THEN 7
            END,
            CASE meal
                WHEN 'Breakfast' THEN 1
                WHEN 'Lunch' THEN 2
                WHEN 'Snacks' THEN 3
                WHEN 'Dinner' THEN 4
            END
        """,
        (week_start,)
    ).fetchall()

    stats = db.execute(
        """
        SELECT
            COUNT(*) AS total,
            AVG(rating) AS average
        FROM feedback
        """
    ).fetchone()

    return render_template(
        "index.html",
        menu_items=menu_items,
        stats=stats
    )


# Weekly menu page
@app.route("/menu")
def menu():

    db = get_db()

    selected_week = request.args.get(
        "week",
        get_week_start()
    )

    try:
        selected_week = normalize_week(selected_week)

    except (ValueError, TypeError):
        selected_week = get_week_start()

    menu_items = db.execute(
        """
        SELECT * FROM menu_items
        WHERE week_start = ?
        ORDER BY
            CASE day
                WHEN 'Monday' THEN 1
                WHEN 'Tuesday' THEN 2
                WHEN 'Wednesday' THEN 3
                WHEN 'Thursday' THEN 4
                WHEN 'Friday' THEN 5
                WHEN 'Saturday' THEN 6
                WHEN 'Sunday' THEN 7
            END,
            CASE meal
                WHEN 'Breakfast' THEN 1
                WHEN 'Lunch' THEN 2
                WHEN 'Snacks' THEN 3
                WHEN 'Dinner' THEN 4
            END
        """,
        (selected_week,)
    ).fetchall()

    return render_template(
        "menu.html",
        menu_items=menu_items,
        week=selected_week
    )


# Student feedback
@app.route("/feedback", methods=["GET", "POST"])
def feedback():

    db = get_db()

    if request.method == "POST":

        food_name = request.form.get(
            "food_name", ""
        ).strip()

        rating = request.form.get(
            "rating", ""
        ).strip()

        comment = request.form.get(
            "comment", ""
        ).strip()

        meal_date = request.form.get(
            "meal_date", ""
        ).strip()

        try:
            rating = int(rating)

            if not 1 <= rating <= 5:
                raise ValueError

            date.fromisoformat(meal_date)

        except (ValueError, TypeError):
            flash(
                "Please enter a valid rating and date!",
                "danger"
            )
            return redirect(url_for("feedback"))

        if not food_name:
            flash(
                "Please select a food item!",
                "danger"
            )
            return redirect(url_for("feedback"))

        db.execute(
            """
            INSERT INTO feedback
            (food_name, rating, comment, meal_date)
            VALUES (?, ?, ?, ?)
            """,
            (food_name, rating, comment, meal_date)
        )

        db.commit()

        flash(
            "Your feedback has been submitted successfully!",
            "success"
        )

        return redirect(url_for("feedback"))

    foods = db.execute(
        """
        SELECT DISTINCT name
        FROM menu_items
        ORDER BY name
        """
    ).fetchall()

    return render_template(
        "feedback.html",
        foods=foods,
        today=date.today().isoformat()
    )


# Student suggestions
@app.route("/suggestions", methods=["GET", "POST"])
def suggestions():

    db = get_db()

    if request.method == "POST":

        category = request.form.get(
            "category", ""
        ).strip()

        suggestion = request.form.get(
            "suggestion", ""
        ).strip()

        if not category or not suggestion:

            flash(
                "Please fill all required fields!",
                "danger"
            )

            return redirect(url_for("suggestions"))

        db.execute(
            """
            INSERT INTO suggestions
            (category, suggestion)
            VALUES (?, ?)
            """,
            (category, suggestion)
        )

        db.commit()

        flash(
            "Your suggestion has been submitted!",
            "success"
        )

        return redirect(url_for("suggestions"))

    return render_template("suggestions.html")


# Admin login
@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():

    if request.method == "POST":

        username = request.form.get(
            "username", ""
        ).strip()

        password = request.form.get(
            "password", ""
        )

        db = get_db()

        admin = db.execute(
            """
            SELECT *
            FROM admins
            WHERE username = ? AND is_active = 1
            """,
            (username,)
        ).fetchone()

        if (
            admin
            and check_password_hash(
                admin["password_hash"],
                password
            )
        ):

            session.clear()

            session["admin_id"] = admin["id"]
            session["admin_name"] = admin["name"]
            session["admin_role"] = admin["role"]

            flash(
                "Login successful!",
                "success"
            )

            return redirect(
                url_for("admin_dashboard")
            )

        flash(
            "Invalid username or password!",
            "danger"
        )

    return render_template("admin_login.html")


# Admin logout
@app.route("/admin/logout")
@admin_required
def admin_logout():

    session.clear()

    flash(
        "You have been logged out!",
        "success"
    )

    return redirect(url_for("index"))


# Admin dashboard
@app.route("/admin/dashboard")
@admin_required
def admin_dashboard():

    db = get_db()

    counts = {
        "menu": db.execute(
            "SELECT COUNT(*) FROM menu_items"
        ).fetchone()[0],

        "feedback": db.execute(
            "SELECT COUNT(*) FROM feedback"
        ).fetchone()[0],

        "suggestions": db.execute(
            "SELECT COUNT(*) FROM suggestions"
        ).fetchone()[0]
    }

    average = db.execute(
        "SELECT AVG(rating) FROM feedback"
    ).fetchone()[0]

    recent = db.execute(
        """
        SELECT * FROM feedback
        ORDER BY id DESC
        LIMIT 10
        """
    ).fetchall()

    return render_template(
        "admin_dashboard.html",
        counts=counts,
        average=average,
        recent=recent
    )


# Admin management page
@app.route(
    "/admin/users",
    methods=["GET", "POST"]
)
@main_admin_required
def manage_admins():

    db = get_db()

    if request.method == "POST":

        name = request.form.get(
            "name", ""
        ).strip()

        username = request.form.get(
            "username", ""
        ).strip()

        password = request.form.get(
            "password", ""
        )

        if not name or not username:

            flash(
                "Name and username are required!",
                "danger"
            )

            return redirect(url_for("manage_admins"))

        if not password.isdigit() or len(password) != 4:

            flash(
                "Password must be exactly 4 digits!",
                "danger"
            )

            return redirect(url_for("manage_admins"))

        password_hash = generate_password_hash(
            password
        )

        try:

            db.execute(
                """
                INSERT INTO admins
                (name, username, password_hash, role)
                VALUES (?, ?, ?, 'admin')
                """,
                (name, username, password_hash)
            )

            db.commit()

            flash(
                "New admin account created successfully!",
                "success"
            )

        except Exception:

            db.rollback()

            flash(
                "Username already exists or account could not be created!",
                "danger"
            )

        return redirect(url_for("manage_admins"))

    admins = db.execute(
        """
        SELECT id, name, username, role,
               is_active, created_at
        FROM admins
        ORDER BY id
        """

        
    ).fetchall()

    return render_template(
        "admin_users.html",
        admins=admins,
        current_admin_id=session.get("admin_id")
    )


# Activate or deactivate an admin
@app.route(
    "/admin/users/toggle/<int:admin_id>",
    methods=["POST"]
)
@main_admin_required
def toggle_admin(admin_id):

    db = get_db()

    if admin_id == session.get("admin_id"):

        flash(
            "You cannot deactivate your own account!",
            "danger"
        )

        return redirect(url_for("manage_admins"))

    target = db.execute(
        """
        SELECT id, role, is_active
        FROM admins
        WHERE id = ?
        """,
        (admin_id,)
    ).fetchone()

    if target is None:

        flash(
            "Admin account not found!",
            "danger"
        )

        return redirect(url_for("manage_admins"))

    if target["role"] == "main_admin":

        flash(
            "Main Admin account cannot be deactivated!",
            "danger"
        )

        return redirect(url_for("manage_admins"))

    new_status = 0 if target["is_active"] else 1

    db.execute(
        """
        UPDATE admins
        SET is_active = ?
        WHERE id = ?
        """,
        (new_status, admin_id)
    )

    db.commit()

    flash(
        "Admin access status updated!",
        "success"
    )

    return redirect(url_for("manage_admins"))


# Edit admin
@app.route(
    "/admin/users/edit/<int:admin_id>",
    methods=["GET", "POST"]
)
@main_admin_required
def edit_admin(admin_id):

    db = get_db()

    admin = db.execute(
        """
        SELECT id, name, username, role
        FROM admins
        WHERE id = ?
        """,
        (admin_id,)
    ).fetchone()

    if admin is None or admin["role"] == "main_admin":

        flash(
            "Admin not found or cannot be edited!",
            "danger"
        )

        return redirect(url_for("manage_admins"))

    if request.method == "POST":

        name = request.form.get(
            "name", ""
        ).strip()

        username = request.form.get(
            "username", ""
        ).strip()

        password = request.form.get(
            "password", ""
        ).strip()

        if not name or not username:

            flash(
                "Name and username are required!",
                "danger"
            )

            return redirect(
                url_for("edit_admin", admin_id=admin_id)
            )

        if password and (
            not password.isdigit() or len(password) != 4
        ):

            flash(
                "Password must be exactly 4 digits!",
                "danger"
            )

            return redirect(
                url_for("edit_admin", admin_id=admin_id)
            )

        try:

            if password:

                password_hash = generate_password_hash(
                    password
                )

                db.execute(
                    """
                    UPDATE admins
                    SET name = ?,
                        username = ?,
                        password_hash = ?
                    WHERE id = ?
                    """,
                    (
                        name,
                        username,
                        password_hash,
                        admin_id
                    )
                )

            else:

                db.execute(
                    """
                    UPDATE admins
                    SET name = ?,
                        username = ?
                    WHERE id = ?
                    """,
                    (
                        name,
                        username,
                        admin_id
                    )
                )

            db.commit()

            flash(
                "Admin updated successfully!",
                "success"
            )

        except Exception:

            db.rollback()

            flash(
                "Username already exists or update failed!",
                "danger"
            )

        return redirect(url_for("manage_admins"))

    return render_template(
        "edit_admin.html",
        admin=admin
    )


# Delete admin
@app.route(
    "/admin/users/delete/<int:admin_id>",
    methods=["POST"]
)
@main_admin_required
def delete_admin(admin_id):

    db = get_db()

    if admin_id == session.get("admin_id"):

        flash(
            "You cannot delete your own account!",
            "danger"
        )

        return redirect(url_for("manage_admins"))

    target = db.execute(
        """
        SELECT id, role
        FROM admins
        WHERE id = ?
        """,
        (admin_id,)
    ).fetchone()

    if target is None:

        flash(
            "Admin account not found!",
            "danger"
        )

        return redirect(url_for("manage_admins"))

    if target["role"] == "main_admin":

        flash(
            "Main Admin account cannot be deleted!",
            "danger"
        )

        return redirect(url_for("manage_admins"))

    db.execute(
        """
        DELETE FROM admins
        WHERE id = ?
        """,
        (admin_id,)
    )

    db.commit()

    flash(
        "Admin account deleted successfully!",
        "success"
    )

    return redirect(url_for("manage_admins"))


# Add new menu
@app.route(
    "/admin/menu/add",
    methods=["GET", "POST"]
)
@admin_required
def add_menu():

    db = get_db()

    if request.method == "POST":

        name = request.form.get(
            "name", ""
        ).strip()

        day = request.form.get(
            "day", ""
        ).strip()

        meal = request.form.get(
            "meal", ""
        ).strip()

        week_start = request.form.get(
            "week_start", ""
        ).strip()

        description = request.form.get(
            "description", ""
        ).strip()

        try:

            selected_date = date.fromisoformat(
                week_start
            )

            if selected_date.weekday() != 0:
                raise ValueError

        except (ValueError, TypeError):

            flash(
                "Please select a valid Monday!",
                "danger"
            )

            return redirect(url_for("add_menu"))

        if (
            not name
            or day not in VALID_DAYS
            or meal not in VALID_MEALS
        ):

            flash(
                "Please enter valid menu details!",
                "danger"
            )

            return redirect(url_for("add_menu"))

        db.execute(
            """
            INSERT INTO menu_items
            (name, day, meal, week_start, description)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                name,
                day,
                meal,
                week_start,
                description
            )
        )

        db.commit()

        flash(
            "New food menu added successfully!",
            "success"
        )

        return redirect(
            url_for(
                "manage_menu",
                week=week_start
            )
        )

    return render_template(
        "add_menu.html",
        default_week=get_week_start()
    )


# Manage weekly menu
@app.route("/admin/menu")
@admin_required
def manage_menu():

    db = get_db()

    selected = request.args.get(
        "week",
        get_week_start()
    )

    try:
        selected = normalize_week(selected)

    except (ValueError, TypeError):
        selected = get_week_start()

    menu_items = db.execute(
        """
        SELECT * FROM menu_items
        WHERE week_start = ?
        ORDER BY
            CASE day
                WHEN 'Monday' THEN 1
                WHEN 'Tuesday' THEN 2
                WHEN 'Wednesday' THEN 3
                WHEN 'Thursday' THEN 4
                WHEN 'Friday' THEN 5
                WHEN 'Saturday' THEN 6
                WHEN 'Sunday' THEN 7
            END,
            CASE meal
                WHEN 'Breakfast' THEN 1
                WHEN 'Lunch' THEN 2
                WHEN 'Snacks' THEN 3
                WHEN 'Dinner' THEN 4
            END
        """,
        (selected,)
    ).fetchall()

    return render_template(
        "manage_menu.html",
        menu_items=menu_items,
        selected=selected
    )


# Edit menu
@app.route(
    "/admin/menu/edit/<int:item_id>",
    methods=["GET", "POST"]
)
@admin_required
def edit_menu(item_id):

    db = get_db()

    item = db.execute(
        """
        SELECT *
        FROM menu_items
        WHERE id = ?
        """,
        (item_id,)
    ).fetchone()

    if item is None:

        flash(
            "Menu item not found!",
            "danger"
        )

        return redirect(url_for("manage_menu"))

    if request.method == "POST":

        name = request.form.get(
            "name", ""
        ).strip()

        day = request.form.get(
            "day", ""
        ).strip()

        meal = request.form.get(
            "meal", ""
        ).strip()

        week_start = request.form.get(
            "week_start", ""
        ).strip()

        description = request.form.get(
            "description", ""
        ).strip()

        try:

            selected_date = date.fromisoformat(
                week_start
            )

            if selected_date.weekday() != 0:
                raise ValueError

        except (ValueError, TypeError):

            flash(
                "Please select a valid Monday!",
                "danger"
            )

            return redirect(
                url_for(
                    "edit_menu",
                    item_id=item_id
                )
            )

        if (
            not name
            or day not in VALID_DAYS
            or meal not in VALID_MEALS
        ):

            flash(
                "Please enter valid menu details!",
                "danger"
            )

            return redirect(
                url_for(
                    "edit_menu",
                    item_id=item_id
                )
            )

        db.execute(
            """
            UPDATE menu_items
            SET name = ?,
                day = ?,
                meal = ?,
                week_start = ?,
                description = ?
            WHERE id = ?
            """,
            (
                name,
                day,
                meal,
                week_start,
                description,
                item_id
            )
        )

        db.commit()

        flash(
            "Menu updated successfully!",
            "success"
        )

        return redirect(
            url_for(
                "manage_menu",
                week=week_start
            )
        )

    return render_template(
        "edit_menu.html",
        item=item
    )


# Delete menu
@app.route(
    "/admin/menu/delete/<int:item_id>",
    methods=["POST"]
)
@admin_required
def delete_menu(item_id):

    db = get_db()

    item = db.execute(
        """
        SELECT week_start
        FROM menu_items
        WHERE id = ?
        """,
        (item_id,)
    ).fetchone()

    if item is None:

        flash(
            "Menu item not found!",
            "danger"
        )

        return redirect(url_for("manage_menu"))

    week_start = item["week_start"]

    db.execute(
        """
        DELETE FROM menu_items
        WHERE id = ?
        """,
        (item_id,)
    )

    db.commit()

    flash(
        "Menu item deleted successfully!",
        "success"
    )

    return redirect(
        url_for(
            "manage_menu",
            week=week_start
        )
    )


# Reports page
@app.route("/admin/reports")
@admin_required
def reports():

    db = get_db()

    summary = db.execute(
        """
        SELECT
            COUNT(*) AS total,
            AVG(rating) AS average,
            SUM(
                CASE
                    WHEN rating >= 4 THEN 1
                    ELSE 0
                END
            ) AS positive
        FROM feedback
        """
    ).fetchone()

    by_food = db.execute(
        """
        SELECT
            food_name,
            COUNT(*) AS total,
            AVG(rating) AS average
        FROM feedback
        GROUP BY food_name
        ORDER BY total DESC
        """
    ).fetchall()

    by_day = db.execute(
        """
        SELECT
            meal_date,
            COUNT(*) AS total,
            AVG(rating) AS average
        FROM feedback
        GROUP BY meal_date
        ORDER BY meal_date DESC
        """
    ).fetchall()

    all_suggestions = db.execute(
        """
        SELECT *
        FROM suggestions
        ORDER BY id DESC
        """
    ).fetchall()

    return render_template(
        "reports.html",
        summary=summary,
        by_food=by_food,
        by_day=by_day,
        suggestions=all_suggestions
    )


# Export feedback as CSV
@app.route("/admin/export")
@admin_required
def export_csv():

    db = get_db()

    feedback_data = db.execute(
        """
        SELECT
            id,
            food_name,
            rating,
            comment,
            meal_date,
            created_at
        FROM feedback
        ORDER BY id DESC
        """
    ).fetchall()

    output = io.StringIO()

    writer = csv.writer(output)

    writer.writerow([
        "ID",
        "Food Name",
        "Rating",
        "Comment",
        "Meal Date",
        "Created At"
    ])

    for item in feedback_data:

        writer.writerow([
            item["id"],
            item["food_name"],
            item["rating"],
            item["comment"],
            item["meal_date"],
            item["created_at"]
        ])

    memory_file = io.BytesIO()

    memory_file.write(
        output.getvalue().encode("utf-8-sig")
    )

    memory_file.seek(0)
    output.close()

    return send_file(
        memory_file,
        mimetype="text/csv",
        as_attachment=True,
        download_name="campus_food_feedback.csv"
    )


# 404 page
@app.errorhandler(404)
def page_not_found(error):

    return render_template("404.html"), 404


# Run application
if __name__ == "__main__":

    app.run(debug=True)
