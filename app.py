from flask import Flask, render_template, request, redirect, session
import sqlite3
from datetime import date, timedelta
import os

from dotenv import load_dotenv
from flask_mail import Mail, Message

load_dotenv()

app = Flask(__name__)

app.secret_key = os.getenv("FLASK_SECRET_KEY")


# =========================
# EMAIL CONFIGURATION
# =========================

app.config["MAIL_SERVER"] = "smtp.gmail.com"
app.config["MAIL_PORT"] = 587
app.config["MAIL_USE_TLS"] = True
app.config["MAIL_USERNAME"] = app.config["MAIL_USERNAME"] = os.getenv("MAIL_USERNAME")
app.config["MAIL_PASSWORD"] = app.config["MAIL_PASSWORD"] = os.getenv("MAIL_PASSWORD")
app.config["MAIL_DEFAULT_SENDER"] = app.config["MAIL_DEFAULT_SENDER"] = os.getenv("MAIL_USERNAME")

mail = Mail(app)


# =========================
# DATABASE
# =========================

def create_database():

    connection = sqlite3.connect("gym.db")

    connection.execute("""
        CREATE TABLE IF NOT EXISTS members (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            phone TEXT NOT NULL,
            email TEXT,
            plan TEXT NOT NULL,
            start_date TEXT NOT NULL,
            expiry_date TEXT NOT NULL,
            amount REAL NOT NULL
        )
    """)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS payments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            member_id INTEGER NOT NULL,
            amount REAL NOT NULL,
            payment_date TEXT NOT NULL,
            payment_type TEXT NOT NULL,
            FOREIGN KEY (member_id) REFERENCES members(id)
        )
    """)

    old_members = connection.execute("""
        SELECT id, amount, start_date
        FROM members
        WHERE id NOT IN (
            SELECT member_id FROM payments
        )
    """).fetchall()

    for member_id, amount, start_date in old_members:

        connection.execute("""
            INSERT INTO payments
            (member_id, amount, payment_date, payment_type)
            VALUES (?, ?, ?, ?)
        """, (
            member_id,
            amount,
            start_date,
            "Membership"
        ))

    connection.commit()
    connection.close()


create_database()


# =========================
# EMAIL COLUMN MIGRATION
# =========================

connection = sqlite3.connect("gym.db")

try:

    connection.execute(
        "ALTER TABLE members ADD COLUMN email TEXT"
    )

    connection.commit()

except sqlite3.OperationalError:

    pass

connection.close()


# =========================
# EXPIRY ALERT COLUMN MIGRATION
# =========================

connection = sqlite3.connect("gym.db")

try:

    connection.execute(
        "ALTER TABLE members ADD COLUMN alert_sent_date TEXT"
    )

    connection.commit()

except sqlite3.OperationalError:

    pass

connection.close()


# =========================
# DUPLICATE ALERT TRACKING MIGRATION
# =========================

connection = sqlite3.connect("gym.db")

try:

    connection.execute(
        "ALTER TABLE members ADD COLUMN alert_sent_for_expiry TEXT"
    )

    connection.commit()

except sqlite3.OperationalError:

    pass

connection.close()


# =========================
# AUTOMATIC EXPIRY ALERTS
# =========================

def send_automatic_expiry_alerts():

    today = date.today()

    seven_days_later = today + timedelta(days=7)

    connection = sqlite3.connect("gym.db")

    members = connection.execute(
        """
        SELECT
            id,
            name,
            email,
            expiry_date,
            alert_sent_date
        FROM members
        WHERE email IS NOT NULL
        AND email != ''
        AND expiry_date >= ?
        AND expiry_date <= ?
        AND (
            alert_sent_for_expiry IS NULL
            OR alert_sent_for_expiry != expiry_date
        )
        """,
        (
            today.isoformat(),
            seven_days_later.isoformat()
        )
    ).fetchall()

    for member in members:

        member_id = member[0]
        member_name = member[1]
        member_email = member[2]
        expiry_date = member[3]

        try:

            message = Message(
                subject=f"Gym Membership Expiry Reminder - {member_name}",
                recipients=[member_email]
            )

            message.body = f"""
Hello {member_name},

This is an automatic reminder from our gym.

Your gym membership is scheduled to expire on:

{expiry_date}

Please renew your membership to continue using the gym services.

If you have already renewed your membership, please ignore this email.

Thank you for choosing our gym.

Gym Management
"""

            mail.send(message)

            connection.execute(
                """
                UPDATE members
                SET alert_sent_for_expiry = ?
                WHERE id = ?
                """,
                (expiry_date, member_id)
            )

        except Exception as error:

            print(
                f"Automatic expiry alert failed for {member_email}: {error}"
            )

    connection.commit()
    connection.close()


# =========================
# LOGIN
# =========================

@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        username = request.form["username"]
        password = request.form["password"]

        if (
    username == os.getenv("ADMIN_USERNAME")
    and password == os.getenv("ADMIN_PASSWORD")
):

            session["logged_in"] = True

            return redirect("/")

        else:

            return render_template(
                "login.html",
                error="Invalid username or password"
            )

    return render_template("login.html")


# =========================
# LOGOUT
# =========================

@app.route("/logout")
def logout():

    session.clear()

    return redirect("/login")


# =========================
# LOGIN CHECK
# =========================

def check_login():

    return session.get("logged_in") == True


# =========================
# DASHBOARD
# =========================

@app.route("/")
def home():

    if not check_login():
        return redirect("/login")

    # Automatically send expiry reminders when the dashboard is opened.
    # Only members expiring today through the next 7 days are emailed,
    # and each member receives at most one automatic alert per day.
    send_automatic_expiry_alerts()

    connection = sqlite3.connect("gym.db")

    total_members = connection.execute(
        "SELECT COUNT(*) FROM members"
    ).fetchone()[0]

    today = date.today()

    active_members = connection.execute(
        """
        SELECT COUNT(*)
        FROM members
        WHERE expiry_date >= ?
        """,
        (today.isoformat(),)
    ).fetchone()[0]

    seven_days_later = (
        today + timedelta(days=7)
    ).isoformat()

    expiring_soon = connection.execute(
        """
        SELECT COUNT(*)
        FROM members
        WHERE expiry_date >= ?
        AND expiry_date <= ?
        """,
        (
            today.isoformat(),
            seven_days_later
        )
    ).fetchone()[0]

    expired_members = connection.execute(
        """
        SELECT COUNT(*)
        FROM members
        WHERE expiry_date < ?
        """,
        (today.isoformat(),)
    ).fetchone()[0]

    total_revenue = connection.execute(
        """
        SELECT COALESCE(SUM(amount), 0)
        FROM payments
        """
    ).fetchone()[0]

    # EXPIRING MEMBERS

    expiring_members = connection.execute(
        """
        SELECT
            id,
            name,
            phone,
            plan,
            expiry_date,
            CAST(julianday(expiry_date) - julianday(?) AS INTEGER)
            AS days_remaining
        FROM members
        WHERE expiry_date >= ?
        AND expiry_date <= ?
        ORDER BY expiry_date ASC
        """,
        (
            today.isoformat(),
            today.isoformat(),
            seven_days_later
        )
    ).fetchall()

    # EXPIRED MEMBERS

    expired_member_list = connection.execute(
        """
        SELECT
            id,
            name,
            phone,
            plan,
            expiry_date
        FROM members
        WHERE expiry_date < ?
        ORDER BY expiry_date ASC
        """,
        (today.isoformat(),)
    ).fetchall()

    # MONTHLY REVENUE

    monthly_revenue = connection.execute(
        """
        SELECT
            substr(payment_date, 1, 7) AS month,
            SUM(amount) AS revenue
        FROM payments
        GROUP BY substr(payment_date, 1, 7)
        ORDER BY month DESC
        """
    ).fetchall()

    connection.close()

    return render_template(
        "index.html",
        total_members=total_members,
        active_members=active_members,
        expiring_soon=expiring_soon,
        expired_members=expired_members,
        total_revenue=total_revenue,
        monthly_revenue=monthly_revenue,
        expiring_members=expiring_members,
        expired_member_list=expired_member_list
    )


# =========================
# ADD MEMBER
# =========================

@app.route("/add-member", methods=["GET", "POST"])
def add_member():

    if not check_login():
        return redirect("/login")

    if request.method == "POST":

        name = request.form["name"]
        phone = request.form["phone"]
        email = request.form["email"]
        plan = request.form["plan"]
        start_date = request.form["start_date"]
        expiry_date = request.form["expiry_date"]
        amount = request.form["amount"]

        connection = sqlite3.connect("gym.db")

        cursor = connection.execute(
            """
            INSERT INTO members
            (
                name,
                phone,
                email,
                plan,
                start_date,
                expiry_date,
                amount
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                name,
                phone,
                email,
                plan,
                start_date,
                expiry_date,
                amount
            )
        )

        member_id = cursor.lastrowid

        connection.execute(
            """
            INSERT INTO payments
            (
                member_id,
                amount,
                payment_date,
                payment_type
            )
            VALUES (?, ?, ?, ?)
            """,
            (
                member_id,
                amount,
                date.today().isoformat(),
                "Membership"
            )
        )

        connection.commit()
        connection.close()

        return redirect("/")

    return render_template("add_member.html")


# =========================
# VIEW MEMBERS
# =========================

# =========================
# VIEW MEMBERS
# =========================

@app.route("/members")
def members():

    if not check_login():
        return redirect("/login")

    connection = sqlite3.connect("gym.db")

    members = connection.execute(
        """
        SELECT
            id,
            name,
            phone,
            email,
            plan,
            start_date,
            expiry_date,
            amount
        FROM members
        ORDER BY id DESC
        """
    ).fetchall()

    connection.close()

    # Add membership status
    today = date.today()

    members_with_status = []

    for member in members:

        expiry = date.fromisoformat(member[6])

        days_remaining = (expiry - today).days

        if days_remaining < 0:
            status = "Expired"

        elif days_remaining <= 7:
            status = "Expiring Soon"

        else:
            status = "Active"

        members_with_status.append(
            member + (status, days_remaining)
        )

    return render_template(
        "members.html",
        members=members_with_status
    )

# =========================
# DELETE MEMBER
# =========================

@app.route("/delete-member/<int:member_id>")
def delete_member(member_id):

    if not check_login():
        return redirect("/login")

    connection = sqlite3.connect("gym.db")

    connection.execute(
        """
        DELETE FROM payments
        WHERE member_id = ?
        """,
        (member_id,)
    )

    connection.execute(
        """
        DELETE FROM members
        WHERE id = ?
        """,
        (member_id,)
    )

    connection.commit()
    connection.close()

    return redirect("/members")


# =========================
# EDIT MEMBER
# =========================

@app.route("/edit-member/<int:member_id>", methods=["GET", "POST"])
def edit_member(member_id):

    if not check_login():
        return redirect("/login")

    connection = sqlite3.connect("gym.db")

    if request.method == "POST":

        name = request.form["name"]
        phone = request.form["phone"]
        email = request.form["email"]
        plan = request.form["plan"]
        start_date = request.form["start_date"]
        expiry_date = request.form["expiry_date"]
        amount = request.form["amount"]

        connection.execute(
            """
            UPDATE members
            SET
                name = ?,
                phone = ?,
                email = ?,
                plan = ?,
                start_date = ?,
                expiry_date = ?,
                amount = ?
            WHERE id = ?
            """,
            (
                name,
                phone,
                email,
                plan,
                start_date,
                expiry_date,
                amount,
                member_id
            )
        )

        connection.commit()
        connection.close()

        return redirect("/members")

    member = connection.execute(
        """
        SELECT
            id,
            name,
            phone,
            email,
            plan,
            start_date,
            expiry_date,
            amount
        FROM members
        WHERE id = ?
        """,
        (member_id,)
    ).fetchone()

    connection.close()

    return render_template(
        "edit_member.html",
        member=member
    )


# =========================
# ADD PAYMENT
# =========================

@app.route("/add-payment", methods=["GET", "POST"])
def add_payment():

    if not check_login():
        return redirect("/login")

    connection = sqlite3.connect("gym.db")

    if request.method == "POST":

        member_id = request.form["member_id"]
        amount = request.form["amount"]
        payment_date = request.form["payment_date"]
        payment_type = request.form["payment_type"]

        connection.execute(
            """
            INSERT INTO payments
            (
                member_id,
                amount,
                payment_date,
                payment_type
            )
            VALUES (?, ?, ?, ?)
            """,
            (
                member_id,
                amount,
                payment_date,
                payment_type
            )
        )

        connection.commit()
        connection.close()

        return redirect("/payments")

    members = connection.execute(
        """
        SELECT id, name
        FROM members
        ORDER BY name
        """
    ).fetchall()

    connection.close()

    return render_template(
        "add_payment.html",
        members=members
    )


# =========================
# RENEW MEMBERSHIP
# =========================

@app.route("/renew-membership", methods=["GET", "POST"])
def renew_membership():

    if not check_login():
        return redirect("/login")

    connection = sqlite3.connect("gym.db")

    if request.method == "POST":

        member_id = request.form["member_id"]
        expiry_date = request.form["expiry_date"]
        amount = request.form["amount"]
        payment_date = request.form["payment_date"]

        connection.execute(
            """
            UPDATE members
            SET
                expiry_date = ?,
                amount = ?
            WHERE id = ?
            """,
            (
                expiry_date,
                amount,
                member_id
            )
        )

        connection.execute(
            """
            INSERT INTO payments
            (
                member_id,
                amount,
                payment_date,
                payment_type
            )
            VALUES (?, ?, ?, ?)
            """,
            (
                member_id,
                amount,
                payment_date,
                "Renewal"
            )
        )

        connection.commit()
        connection.close()

        return redirect("/members")

    members = connection.execute(
        """
        SELECT
            id,
            name,
            expiry_date
        FROM members
        ORDER BY name
        """
    ).fetchall()

    connection.close()

    selected_member_id = request.args.get("member_id")

    return render_template(
        "renew_membership.html",
        members=members,
        selected_member_id=selected_member_id
    )


# =========================
# PAYMENT HISTORY
# =========================

@app.route("/payments")
def payments():

    if not check_login():
        return redirect("/login")

    connection = sqlite3.connect("gym.db")

    payments = connection.execute(
        """
        SELECT
            payments.id,
            members.name,
            payments.amount,
            payments.payment_date,
            payments.payment_type
        FROM payments
        JOIN members
        ON payments.member_id = members.id
        ORDER BY payments.id DESC
        """
    ).fetchall()

    connection.close()

    return render_template(
        "payments.html",
        payments=payments
    )


# =========================
# EXPIRING MEMBERS
# =========================

@app.route("/expiring-members")
def expiring_members():

    if not check_login():
        return redirect("/login")

    connection = sqlite3.connect("gym.db")

    today = date.today()

    seven_days_later = today + timedelta(days=7)

    members = connection.execute(
        """
        SELECT
            id,
            name,
            phone,
            plan,
            expiry_date
        FROM members
        WHERE expiry_date >= ?
        AND expiry_date <= ?
        ORDER BY expiry_date ASC
        """,
        (
            today.isoformat(),
            seven_days_later.isoformat()
        )
    ).fetchall()

    connection.close()

    return render_template(
        "expiring_members.html",
        members=members
    )


# =========================
# EXPIRED MEMBERS
# =========================

@app.route("/expired-members")
def expired_members():

    if not check_login():
        return redirect("/login")

    connection = sqlite3.connect("gym.db")

    today = date.today().isoformat()

    members = connection.execute(
        """
        SELECT
            id,
            name,
            phone,
            plan,
            expiry_date
        FROM members
        WHERE expiry_date < ?
        ORDER BY expiry_date ASC
        """,
        (today,)
    ).fetchall()

    connection.close()

    return render_template(
        "expired_members.html",
        members=members
    )


# =========================
# PAYMENT RECEIPT
# =========================

@app.route("/receipt/<int:payment_id>")
def receipt(payment_id):

    if not check_login():
        return redirect("/login")

    connection = sqlite3.connect("gym.db")

    payment = connection.execute(
        """
        SELECT
            payments.id,
            members.name,
            members.phone,
            members.email,
            payments.payment_date,
            payments.payment_type,
            payments.amount
        FROM payments
        JOIN members
        ON payments.member_id = members.id
        WHERE payments.id = ?
        """,
        (payment_id,)
    ).fetchone()

    connection.close()

    if payment is None:

        return "Payment not found"

    return render_template(
        "receipt.html",
        payment=payment
    )


# =========================
# SEND PAYMENT RECEIPT
# =========================

@app.route("/send-receipt/<int:payment_id>")
def send_receipt(payment_id):

    if not check_login():
        return redirect("/login")

    connection = sqlite3.connect("gym.db")

    payment = connection.execute(
        """
        SELECT
            payments.id,
            members.name,
            members.phone,
            members.email,
            payments.payment_date,
            payments.payment_type,
            payments.amount
        FROM payments
        JOIN members
        ON payments.member_id = members.id
        WHERE payments.id = ?
        """,
        (payment_id,)
    ).fetchone()

    connection.close()

    if payment is None:

        return "Payment not found"

    member_name = payment[1]

    member_email = payment[3]

    payment_date = payment[4]

    payment_type = payment[5]

    amount = payment[6]

    if not member_email:

        return "This member does not have an email address."

    try:

        message = Message(
            subject=f"Gym Payment Receipt - {member_name}",
            recipients=[member_email]
        )

        message.body = f"""
Hello {member_name},

Thank you for your payment.

GYM PAYMENT RECEIPT
----------------------------

Receipt No: {payment_id}
Member Name: {member_name}
Payment Date: {payment_date}
Payment Type: {payment_type}
Amount Paid: ₹{amount}

Thank you for choosing our gym.

Gym Management
"""

        mail.send(message)

        return f"""
        <h2>✅ Email sent successfully!</h2>

        <p>Your receipt has been sent to {member_email}.</p>

        <a href="/receipt/{payment_id}">
            Back to Receipt
        </a>
        """

    except Exception as error:
        return f"""
        <h2>Email could not be sent.</h2>

        <p>
        Please check your Gmail settings and App Password.
        </p>

        <p>
        Error: {error}
        </p>

        <br>

        <a href="/receipt/{payment_id}">
            Back to Receipt
        </a>
        """


# =========================
# SEND EXPIRY ALERT
# =========================

@app.route("/send-expiry-alert/<int:member_id>")
def send_expiry_alert(member_id):

    if not check_login():
        return redirect("/login")

    connection = sqlite3.connect("gym.db")

    member = connection.execute(
        """
        SELECT
            id,
            name,
            email,
            expiry_date
        FROM members
        WHERE id = ?
        """,
        (member_id,)
    ).fetchone()

    connection.close()

    if member is None:

        return "Member not found"

    member_name = member[1]

    member_email = member[2]

    expiry_date = member[3]

    if not member_email:

        return """
        <h2>Email could not be sent.</h2>

        <p>
        This member does not have an email address.
        </p>

        <br>

        <a href="/">
            Back to Dashboard
        </a>
        """

    try:

        message = Message(
            subject=f"Gym Membership Expiry Reminder - {member_name}",
            recipients=[member_email]
        )

        message.body = f"""
Hello {member_name},

This is a reminder from our gym.

Your gym membership is scheduled to expire on:

{expiry_date}

Please renew your membership to continue using the gym services.

If you have already renewed your membership, please ignore this message.

Thank you for choosing our gym.

Gym Management
"""

        mail.send(message)

        return f"""
        <h2>✅ Expiry alert sent successfully!</h2>

        <p>
        Email sent to: {member_email}
        </p>

        <p>
        Member: {member_name}
        </p>

        <br>

        <a href="/">
            Back to Dashboard
        </a>
        """

    except Exception as error:

        return f"""
        <h2>❌ Email could not be sent.</h2>

        <p>
        Please check your Gmail settings and App Password.
        </p>

        <p>
        Error: {error}
        </p>

        <br>

        <a href="/">
            Back to Dashboard
        </a>
        """


# =========================
# RUN APPLICATION
# =========================
if __name__ == "__main__":
    app.run(host="0.0.0.0", debug=True, port=5001)