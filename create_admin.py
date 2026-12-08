
import sqlite3
from getpass import getpass

from werkzeug.security import generate_password_hash
from database import DATABASE


def create_main_admin():

    name = input("Enter your name: ").strip()
    username = input("Create username: ").strip()

    password = getpass("Create password: ")
    confirm_password = getpass("Confirm password: ")

    if not name or not username:
        print("Name and username are required.")
        return

    if not password.isdigit() or len(password) != 4:
        print("Password must be exactly 4 digits.")
        return

    if password != confirm_password:
        print("Passwords do not match.")
        return

    db = sqlite3.connect(DATABASE)

    try:
        existing = db.execute(
            "SELECT id FROM admins WHERE role = 'main_admin'"
        ).fetchone()

        if existing:
            print("A Main Admin account already exists.")
            return

        password_hash = generate_password_hash(password)

        db.execute(
            """
            INSERT INTO admins
            (name, username, password_hash, role, is_active)
            VALUES (?, ?, ?, 'main_admin', 1)
            """,
            (name, username, password_hash)
        )

        db.commit()

        print("Main Admin account created successfully!")

    except sqlite3.IntegrityError:
        print("This username already exists.")

    finally:
        db.close()


if __name__ == "__main__":
    create_main_admin()
