from flask import Flask, render_template, request, jsonify, session, redirect, url_for
from flask.sessions import SecureCookieSessionInterface
import pandas as pd
import os
from dotenv import load_dotenv
from google import genai
import mysql.connector
import math
from werkzeug.security import generate_password_hash
from werkzeug.security import check_password_hash

# Load environment variables before reading configuration
load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY")
if not app.secret_key:
    raise RuntimeError("FLASK_SECRET_KEY is missing from the .env file.")


class RoleBasedSessionInterface(SecureCookieSessionInterface):
    """Use separate signed session cookies for Admin and User pages."""
    def get_cookie_name(self, app):
        if request.path.startswith("/admin"):
            return "solarconnect_admin_session"
        return "solarconnect_user_session"


# Admin and User logins now have independent browser sessions.
app.session_interface = RoleBasedSessionInterface()

# GEMINI AI CONFIGURATION

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

client = genai.Client(api_key=GEMINI_API_KEY) if GEMINI_API_KEY else None
# MYSQL DATABASE CONNECTION
def get_db_connection():
    return mysql.connector.connect(
        host=os.getenv("MYSQL_HOST"),
        user=os.getenv("MYSQL_USER"),
        password=os.getenv("MYSQL_PASSWORD"),
        database=os.getenv("MYSQL_DATABASE")
    )


def user_required():
    """Return True only when a regular user is authenticated."""
    return bool(session.get("user_id"))
# NASA dataset location
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

DATASET_PATH = os.path.join(
    BASE_DIR,
    "dataset",
    "Bengaluru_NASA_Solar_Data.csv"
)


# LOAD NASA DATASET
def load_data():

    df = pd.read_csv(DATASET_PATH)

    df["Date"] = pd.to_datetime(
        df["Date"], errors="coerce"
    )

    df["Solar_Radiation_kWh_m2_day"] = pd.to_numeric(
        df["Solar_Radiation_kWh_m2_day"],
        errors="coerce"
    )

    df = df.dropna(
        subset=["Date", "Solar_Radiation_kWh_m2_day"]
    )

    return df

@app.route("/")
def index():
    if session.get("user_id"):
        return redirect(url_for("home"))
    return redirect(url_for("user_login"))

# HOME DASHBOARD
@app.route("/dashboard")
def home():
    if not session.get("user_id"):
        return redirect(url_for("user_login"))

    df = load_data()

    average_radiation = round(
        df["Solar_Radiation_kWh_m2_day"].mean(), 2
    )

    db = None
    cursor = None

    dashboard_consumption = None
    dashboard_potential = None
    dashboard_savings = None

    try:
        db = get_db_connection()
        cursor = db.cursor()

        cursor.execute("""
            SELECT monthly_consumption
            FROM energy_audit
            WHERE user_id = %s
            ORDER BY audit_id DESC
            LIMIT 1
        """, (session["user_id"],))
        row = cursor.fetchone()
        if row:
            dashboard_consumption = float(row[0])

        cursor.execute("""
            SELECT monthly_generation
            FROM solar_calculations
            WHERE user_id = %s
            ORDER BY calculation_id DESC
            LIMIT 1
        """, (session["user_id"],))
        row = cursor.fetchone()
        if row:
            dashboard_potential = float(row[0])

        cursor.execute("""
            SELECT monthly_savings
            FROM savings_records
            WHERE user_id = %s
            ORDER BY savings_id DESC
            LIMIT 1
        """, (session["user_id"],))
        row = cursor.fetchone()
        if row:
            dashboard_savings = float(row[0])

    except Exception:
        app.logger.exception("Unable to load dashboard metrics")

    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()

    return render_template(
        "index.html",
        average_radiation=average_radiation,
        dashboard_consumption=dashboard_consumption,
        dashboard_potential=dashboard_potential,
        dashboard_savings=dashboard_savings
    )


# SOLAR PLANNER PAGE
@app.route("/solar-planner")
def solar_planner():
    if not user_required():
        return redirect(url_for("user_login"))


    return render_template("solar_planner.html")

# ENERGY AUDIT PAGE
@app.route("/energy-audit")
def energy_audit():
    if not user_required():
        return redirect(url_for("user_login"))

    return render_template("energy_audit.html")

# COMMUNITY GREEN INITIATIVES PAGE
@app.route("/community")
def community():
    if not user_required():
        return redirect(url_for("user_login"))

    return render_template("community.html")

# ENERGY SAVINGS TRACKER PAGE
@app.route("/savings-tracker")
def savings_tracker():
    if not user_required():
        return redirect(url_for("user_login"))

    return render_template("savings_tracker.html")

#solar awareness

@app.route("/solar-awareness")
def solar_awareness():
    if not user_required():
        return redirect(url_for("user_login"))

    db = None
    cursor = None

    try:
        db = get_db_connection()
        cursor = db.cursor(dictionary=True)

        cursor.execute("""
            SELECT *
            FROM solar_awareness_content
            WHERE is_active = 1
            ORDER BY section_key, display_order, content_id
        """)

        awareness_contents = cursor.fetchall()

        return render_template(
            "solar_awareness.html",
            awareness_contents=awareness_contents
        )

    except Exception:
        app.logger.exception("Unable to load solar awareness content")
        return "Unable to load solar awareness content.", 500

    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()


# SOLAR RADIATION API
@app.route("/api/solar-data")
def solar_data():

    df = load_data()

    selected_year = request.args.get("year", "all")

    if selected_year != "all":
        df = df[df["Date"].dt.year == int(selected_year)]

    df["Month"] = df["Date"].dt.month

    monthly = (
        df.groupby("Month")["Solar_Radiation_kWh_m2_day"]
        .mean()
        .reindex(range(1, 13))
    )

    labels = [
        "Jan", "Feb", "Mar", "Apr",
        "May", "Jun", "Jul", "Aug",
        "Sep", "Oct", "Nov", "Dec"
    ]

    values = [
        round(value, 2) if pd.notna(value) else None
        for value in monthly
    ]

    return jsonify({
        "labels": labels,
        "values": values,
        "year": selected_year
    })


# SOLAR GENERATION CALCULATOR API
@app.route("/api/solar-calculator", methods=["POST"])
def solar_calculator():
    if not user_required():
        return jsonify({"error": "Please log in as a user."}), 401


    data = request.get_json()

    rooftop_area = float(data.get("rooftop_area", 0))
    panel_efficiency = float(data.get("panel_efficiency", 0.20))
    performance_ratio = float(data.get("performance_ratio", 0.80))

    if rooftop_area <= 0:
        return jsonify({
            "error": "Enter a valid rooftop area"
        }), 400

    if not 0 < panel_efficiency <= 1:
        return jsonify({
            "error": "Panel efficiency must be between 0 and 1"
        }), 400

    if not 0 < performance_ratio <= 1:
        return jsonify({
            "error": "Performance ratio must be between 0 and 1"
        }), 400

    df = load_data()

    average_radiation = (
        df["Solar_Radiation_kWh_m2_day"].mean()
    )

        # Estimate usable rooftop area
    usable_rooftop_area = rooftop_area * 0.70

    # Calculate solar electricity generation
    daily_generation = (
        usable_rooftop_area
        * panel_efficiency
        * average_radiation
        * performance_ratio
    )

    monthly_generation = daily_generation * 30
    annual_generation = daily_generation * 365

        # SAVE SOLAR CALCULATION TO MYSQL
    db = None
    cursor = None

    try:
        db = get_db_connection()
        cursor = db.cursor()

        cursor.execute("""
    INSERT INTO solar_calculations (
        user_id,
        rooftop_area,
        daily_generation,
        monthly_generation,
        annual_generation
    )
    VALUES (%s, %s, %s, %s, %s)
""", (
    session.get("user_id"),
    rooftop_area,
    daily_generation,
    monthly_generation,
    annual_generation
))

        db.commit()

    except Exception:
        app.logger.exception("Unable to save solar calculation")
        return jsonify({
            "error": "Calculation completed, but unable to save it to the database."
        }), 500

    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()

    return jsonify({
        "average_solar_radiation": round(average_radiation, 2),
        "daily_generation_kwh": round(daily_generation, 2),
        "monthly_generation_kwh": round(monthly_generation, 2),
        "annual_generation_kwh": round(annual_generation, 2)
    })
# SAVE ENERGY AUDIT TO MYSQL
@app.route("/api/energy-audit", methods=["POST"])
def save_energy_audit():
    if not user_required():
        return jsonify({"error": "Please log in as a user."}), 401


    data = request.get_json(silent=True) or {}

    try:
        sanctioned_load = float(data["sanctioned_load"])
        monthly_consumption = float(data["monthly_consumption"])
        household_members = int(data["household_members"])
        daily_consumption = float(data["daily_consumption"])
        energy_charge = float(data["energy_charge"])
        fixed_charge = float(data["fixed_charge"])
        estimated_total = float(data["estimated_total"])

        if (
            sanctioned_load <= 0
            or monthly_consumption <= 0
            or household_members <= 0
        ):
            return jsonify({"error": "Invalid energy audit values"}), 400

        db = get_db_connection()
        cursor = db.cursor()

        cursor.execute("""
    INSERT INTO energy_audit (
        user_id,
        sanctioned_load,
        monthly_consumption,
        household_members,
        daily_consumption,
        energy_charge,
        fixed_charge,
        estimated_total
    )
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
""", (
    session.get("user_id"),
    sanctioned_load,
    monthly_consumption,
    household_members,
    daily_consumption,
    energy_charge,
    fixed_charge,
    estimated_total
))

        db.commit()

        cursor.close()
        db.close()

        return jsonify({"message": "Energy audit saved successfully"})

    except Exception:
        app.logger.exception("Unable to save energy audit")
        return jsonify({"error": "Unable to save energy audit"}), 500

# GET COMMUNITY INITIATIVES FROM MYSQL
@app.route("/api/community-initiatives")
def get_community_initiatives():

    db = None
    cursor = None

    try:
        db = get_db_connection()
        cursor = db.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                initiative_id,
                initiative_name,
                description,
                location,
                initiative_date,
                status
            FROM community_initiatives
            ORDER BY initiative_id
        """)

        initiatives = cursor.fetchall()

        return jsonify(initiatives)

    except Exception:
        app.logger.exception("Unable to retrieve community initiatives")
        return jsonify({
            "error": "Unable to load community initiatives"
        }), 500

    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()

# JOIN COMMUNITY INITIATIVE
@app.route("/api/community-join", methods=["POST"])
def join_community_initiative():
    if not user_required():
        return jsonify({"error": "Please log in as a user."}), 401


    if not session.get("user_id"):
        return jsonify({
            "error": "Please log in to join an initiative."
        }), 401

    data = request.get_json(silent=True) or {}
    db = None
    cursor = None


    try:
        initiative_id = int(data.get("initiative_id", 0))

        if initiative_id <= 0:
            return jsonify({
                "error": "Invalid initiative."
            }), 400

        db = get_db_connection()
        cursor = db.cursor()

        cursor.execute("""
            INSERT INTO community_participants (
                user_id, initiative_id
            )
            VALUES (%s, %s)
        """, (
            session["user_id"],
            initiative_id
        ))

        db.commit()

        return jsonify({
            "message": "Successfully joined the initiative!"
        })

    except mysql.connector.IntegrityError:
        return jsonify({
            "error": "You have already joined this initiative or it does not exist."
        }), 409

    except Exception:
        app.logger.exception("Unable to join community initiative")
        return jsonify({
            "error": "Unable to join initiative."
        }), 500

    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()

# GET USER'S JOINED COMMUNITY INITIATIVES
@app.route("/api/my-community-initiatives", methods=["GET"])
def get_my_community_initiatives():
    if not user_required():
        return jsonify({"error": "Please log in as a user."}), 401


    if not session.get("user_id"):
        return jsonify({
            "error": "Please log in to view your initiatives."
        }), 401

    db = None
    cursor = None

    try:
        db = get_db_connection()
        cursor = db.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                ci.initiative_id,
                ci.initiative_name,
                ci.description,
                ci.location,
                ci.initiative_date,
                ci.status,
                cp.joined_at
            FROM community_participants cp
            JOIN community_initiatives ci
                ON cp.initiative_id = ci.initiative_id
            WHERE cp.user_id = %s
            ORDER BY cp.joined_at DESC
        """, (session["user_id"],))

        initiatives = cursor.fetchall()

        return jsonify({
            "initiatives": initiatives
        })

    except Exception:
        app.logger.exception("Unable to load joined initiatives")
        return jsonify({
            "error": "Unable to load your initiatives."
        }), 500

    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()

@app.route("/api/savings-tracker", methods=["POST"])
def save_savings_record():
    if not user_required():
        return jsonify({"error": "Please log in as a user."}), 401

    data = request.get_json(silent=True) or {}

    try:
        fields = [
            "monthly_consumption",
            "sanctioned_load",
            "tariff",
            "monthly_solar_generation",
            "solar_energy_used",
            "grid_consumption_after_solar",
            "bill_without_solar",
            "bill_with_solar",
            "monthly_savings",
            "annual_savings",
            "monthly_co2_reduction",
            "annual_co2_reduction"
        ]

        values = [float(data[field]) for field in fields]

        if not all(math.isfinite(value) for value in values):
            return jsonify({"error": "Invalid savings values"}), 400

        db = get_db_connection()
        cursor = db.cursor()

        cursor.execute("""
    INSERT INTO savings_records (
        user_id,
        monthly_consumption, sanctioned_load, tariff,
        monthly_solar_generation, solar_energy_used,
        grid_consumption_after_solar, bill_without_solar,
        bill_with_solar, monthly_savings, annual_savings,
        monthly_co2_reduction, annual_co2_reduction
    )
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
""", (session.get("user_id"), *values))


        db.commit()
        cursor.close()
        db.close()

        return jsonify({"message": "Savings record saved successfully"})

    except Exception:
        app.logger.exception("Unable to save savings record")
        return jsonify({"error": "Unable to save savings record"}), 500


# AI ASSISTANT PAGE
@app.route("/ai-assistant")
def ai_assistant():
    if not user_required():
        return redirect(url_for("user_login"))

    return render_template("ai_assistant.html")


# GEMINI CHAT API
@app.route("/api/chat", methods=["POST"])
def chat():
    if not user_required():
        return jsonify({"error": "Please log in as a user."}), 401


    if client is None:
        return jsonify({
            "error": "Gemini API key is not configured."
        }), 500

    data = request.get_json(silent=True) or {}
    user_message = data.get("message", "").strip()

    if not user_message:
        return jsonify({
            "error": "Please enter a message."
        }), 400

    try:
        response = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=[
    """
    You are SolarConnect AI Assistant, a helpful expert in
    residential rooftop solar energy in India.

    IMPORTANT RESPONSE RULES:
    1. Never start with Hello, Hi, Greetings, or introduce yourself.
    2. Answer the user's question directly.
    3. Do not repeat the chatbot's welcome message.
    4. Use simple, clear and concise language.
    5. Use headings only when necessary.
    6. Use bullet points for lists.
    7. Use bold text for important information.
    8. Avoid unnecessary long explanations.
    9. Do not invent government subsidy amounts or rules.
    10. Mention when information needs official verification.
    """
    + "\n\nUser question: " + user_message
]
        )

        return jsonify({
            "reply": response.text
        })

    except Exception as e:
        app.logger.exception("Gemini API error")

        return jsonify({
            "error": "Unable to get an AI response. Please try again."
        }), 500

@app.route("/admin-register", methods=["GET", "POST"])
def admin_register():

    db = None
    cursor = None

    try:
        db = get_db_connection()
        cursor = db.cursor()

        cursor.execute("SELECT COUNT(*) FROM admin")
        admin_count = cursor.fetchone()[0]

        # Allow registration only for the first admin
        if admin_count > 0:
            return "Admin registration is already completed."

        if request.method == "POST":

            username = request.form.get("username", "").strip()
            password = request.form.get("password", "")
            confirm_password = request.form.get("confirm_password", "")

            if not username or not password:
                return render_template(
                    "admin_register.html",
                    error="Please enter all required details."
                )

            if password != confirm_password:
                return render_template(
                    "admin_register.html",
                    error="Passwords do not match."
                )

            if len(password) < 8:
                return render_template(
                    "admin_register.html",
                    error="Password must contain at least 8 characters."
                )

            password_hash = generate_password_hash(password)

            cursor.execute("""
                INSERT INTO admin (username, password_hash)
                VALUES (%s, %s)
            """, (username, password_hash))

            db.commit()

            return render_template(
                "admin_register.html",
                success="Administrator registered successfully."
            )

        return render_template("admin_register.html")

    except Exception:
        app.logger.exception("Admin registration failed")
        return "Unable to complete admin registration.", 500

    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()

@app.route("/admin-login", methods=["GET", "POST"])
def admin_login():

    if request.method == "POST":

        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        db = None
        cursor = None

        try:
            db = get_db_connection()
            cursor = db.cursor(dictionary=True)

            cursor.execute(
                "SELECT * FROM admin WHERE username = %s",
                (username,)
            )

            admin = cursor.fetchone()

            if admin and check_password_hash(
                admin["password_hash"], password
            ):
                # Clear only the Admin session cookie; the User cookie is separate.
                session.clear()
                session["admin_id"] = admin["admin_id"]
                session["admin_username"] = admin["username"]

                return redirect(url_for("admin_dashboard"))

            return render_template(
                "admin_login.html",
                error="Invalid username or password."
            )

        except Exception:
            app.logger.exception("Admin login failed")
            return render_template(
                "admin_login.html",
                error="Unable to process login. Please try again."
            ), 500

        finally:
            if cursor:
                cursor.close()
            if db:
                db.close()

    return render_template("admin_login.html")

@app.route("/admin-dashboard")
def admin_dashboard():
    if not session.get("admin_id"):
        return redirect(url_for("admin_login"))

    db = None
    cursor = None
    try:
        db = get_db_connection()
        cursor = db.cursor()

        cursor.execute("SELECT COUNT(*) FROM users")
        total_users = cursor.fetchone()[0]
        cursor.execute("SELECT COUNT(*) FROM solar_calculations")
        total_calculations = cursor.fetchone()[0]
        cursor.execute("SELECT COUNT(*) FROM energy_audit")
        total_audits = cursor.fetchone()[0]
        cursor.execute("SELECT COUNT(*) FROM community_initiatives")
        total_initiatives = cursor.fetchone()[0]
        cursor.execute("SELECT COUNT(*) FROM savings_records")
        total_savings_records = cursor.fetchone()[0]

        return render_template(
            "admin_dashboard.html",
            total_users=total_users,
            total_calculations=total_calculations,
            total_audits=total_audits,
            total_initiatives=total_initiatives,
            total_savings_records=total_savings_records
        )
    except Exception:
        app.logger.exception("Admin dashboard loading failed")
        return "Unable to load admin dashboard.", 500
    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()

# ADMIN SOLAR AWARENESS MANAGEMENT

@app.route("/admin-solar-awareness")
def admin_solar_awareness():
    if not session.get("admin_id"):
        return redirect(url_for("admin_login"))

    db = None
    cursor = None

    try:
        db = get_db_connection()
        cursor = db.cursor(dictionary=True)

        cursor.execute("""
            SELECT *
            FROM solar_awareness_content
            ORDER BY section_key, display_order, content_id
        """)

        contents = cursor.fetchall()

        return render_template(
            "admin_solar_awareness.html",
            contents=contents
        )

    except Exception:
        app.logger.exception("Unable to load solar awareness content")
        return "Unable to load solar awareness content.", 500

    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()


@app.route("/admin-solar-awareness/create", methods=["POST"])
def admin_create_solar_awareness():
    if not session.get("admin_id"):
        return redirect(url_for("admin_login"))

    section_key = request.form.get("section_key", "").strip()
    section_heading = request.form.get("section_heading", "").strip()
    title = request.form.get("title", "").strip()
    content = request.form.get("content", "").strip()
    amount = request.form.get("amount", "").strip()
    location = request.form.get("location", "").strip()
    website_url = request.form.get("website_url", "").strip()
    phone = request.form.get("phone", "").strip()
    link_label = request.form.get("link_label", "").strip()
    display_order = request.form.get("display_order", "0").strip()

    if not section_key or not title:
        return redirect(url_for("admin_solar_awareness"))

    try:
        display_order = int(display_order)
    except ValueError:
        return redirect(url_for("admin_solar_awareness"))

    db = None
    cursor = None

    try:
        db = get_db_connection()
        cursor = db.cursor()

        cursor.execute("""
            INSERT INTO solar_awareness_content
            (section_key, section_heading, title, content, amount,
             location, website_url, phone, link_label, display_order)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """, (
            section_key, section_heading, title, content, amount,
            location, website_url, phone, link_label, display_order
        ))

        db.commit()

        return redirect(url_for("admin_solar_awareness"))

    except Exception:
        if db:
            db.rollback()
        app.logger.exception("Unable to add solar awareness content")
        return "Unable to add solar awareness content.", 500

    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()


@app.route("/admin-solar-awareness/<int:content_id>/edit", methods=["POST"])
def admin_edit_solar_awareness(content_id):
    if not session.get("admin_id"):
        return redirect(url_for("admin_login"))

    section_key = request.form.get("section_key", "").strip()
    section_heading = request.form.get("section_heading", "").strip()
    title = request.form.get("title", "").strip()
    content = request.form.get("content", "").strip()
    amount = request.form.get("amount", "").strip()
    location = request.form.get("location", "").strip()
    website_url = request.form.get("website_url", "").strip()
    phone = request.form.get("phone", "").strip()
    link_label = request.form.get("link_label", "").strip()
    display_order = request.form.get("display_order", "0").strip()
    is_active = 1 if request.form.get("is_active") == "1" else 0

    if not section_key or not title:
        return redirect(url_for("admin_solar_awareness"))

    try:
        display_order = int(display_order)
    except ValueError:
        return redirect(url_for("admin_solar_awareness"))

    db = None
    cursor = None

    try:
        db = get_db_connection()
        cursor = db.cursor()

        cursor.execute("""
            UPDATE solar_awareness_content
            SET section_key = %s,
                section_heading = %s,
                title = %s,
                content = %s,
                amount = %s,
                location = %s,
                website_url = %s,
                phone = %s,
                link_label = %s,
                display_order = %s,
                is_active = %s
            WHERE content_id = %s
        """, (
            section_key, section_heading, title, content, amount,
            location, website_url, phone, link_label,
            display_order, is_active, content_id
        ))

        db.commit()

        return redirect(url_for("admin_solar_awareness"))

    except Exception:
        if db:
            db.rollback()
        app.logger.exception("Unable to update solar awareness content")
        return "Unable to update solar awareness content.", 500

    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()


@app.route("/admin-solar-awareness/<int:content_id>/delete", methods=["POST"])
def admin_delete_solar_awareness(content_id):
    if not session.get("admin_id"):
        return redirect(url_for("admin_login"))

    db = None
    cursor = None

    try:
        db = get_db_connection()
        cursor = db.cursor()

        cursor.execute("""
            DELETE FROM solar_awareness_content
            WHERE content_id = %s
        """, (content_id,))

        db.commit()
        return redirect(url_for("admin_solar_awareness"))

    except Exception:
        if db:
            db.rollback()
        app.logger.exception("Unable to delete solar awareness content")
        return "Unable to delete solar awareness content.", 500

    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()


@app.route("/admin-users")
def admin_users():
    if not session.get("admin_id"):
        return redirect(url_for("admin_login"))

    db = None
    cursor = None
    try:
        db = get_db_connection()
        cursor = db.cursor(dictionary=True)
        cursor.execute("""
            SELECT user_id, full_name, email, created_at
            FROM users
            ORDER BY created_at DESC
        """)
        users = cursor.fetchall()
        return render_template("admin_users.html", users=users)
    except Exception:
        app.logger.exception("Unable to load registered users")
        return "Unable to load registered users.", 500
    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()


@app.route("/admin-users/<int:user_id>/edit", methods=["POST"])
def admin_edit_user(user_id):
    if not session.get("admin_id"):
        return redirect(url_for("admin_login"))

    full_name = request.form.get("full_name", "").strip()
    email = request.form.get("email", "").strip().lower()
    if not full_name or not email:
        return redirect(url_for("admin_users", error="Name and email are required."))

    db = None
    cursor = None
    try:
        db = get_db_connection()
        cursor = db.cursor()
        cursor.execute(
            "UPDATE users SET full_name = %s, email = %s WHERE user_id = %s",
            (full_name, email, user_id)
        )
        db.commit()
        return redirect(url_for("admin_users", message="User details updated."))
    except mysql.connector.IntegrityError:
        return redirect(url_for("admin_users", error="That email address is already in use."))
    except Exception:
        app.logger.exception("Unable to update user")
        return "Unable to update user.", 500
    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()



@app.route("/admin-users/<int:user_id>/delete", methods=["POST"])
def admin_delete_user(user_id):
    if not session.get("admin_id"):
        return redirect(url_for("admin_login"))

    db = None
    cursor = None
    try:
        db = get_db_connection()
        cursor = db.cursor()
        # Remove the user's dependent records before deleting the account.
        for table in ("community_participants", "solar_calculations", "energy_audit", "savings_records", "household_details"):
            cursor.execute(f"DELETE FROM {table} WHERE user_id = %s", (user_id,))
        cursor.execute("DELETE FROM users WHERE user_id = %s", (user_id,))
        db.commit()
        return redirect(url_for("admin_users", message="User and associated records deleted."))
    except Exception:
        if db:
            db.rollback()
        app.logger.exception("Unable to delete user")
        return "Unable to delete user. Check related database constraints.", 500
    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()


@app.route("/admin-calculations")
def admin_calculations():
    if not session.get("admin_id"):
        return redirect(url_for("admin_login"))

    db = None
    cursor = None
    try:
        db = get_db_connection()
        cursor = db.cursor(dictionary=True)
        cursor.execute("""
            SELECT sc.calculation_id, sc.user_id, u.full_name, u.email,
                   sc.rooftop_area, sc.daily_generation,
                   sc.monthly_generation, sc.annual_generation, sc.created_at
            FROM solar_calculations sc
            LEFT JOIN users u ON sc.user_id = u.user_id
            ORDER BY sc.created_at DESC
        """)
        calculations = cursor.fetchall()
        return render_template("admin_calculations.html", calculations=calculations)
    except Exception:
        app.logger.exception("Unable to load solar calculations")
        return "Unable to load solar calculations.", 500
    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()


@app.route("/admin-calculations/<int:calculation_id>/edit", methods=["POST"])
def admin_edit_calculation(calculation_id):
    if not session.get("admin_id"):
        return redirect(url_for("admin_login"))

    try:
        rooftop_area = float(request.form.get("rooftop_area", ""))
        daily_generation = float(request.form.get("daily_generation", ""))
        monthly_generation = float(request.form.get("monthly_generation", ""))
        annual_generation = float(request.form.get("annual_generation", ""))
        values = (rooftop_area, daily_generation, monthly_generation, annual_generation)
        if not all(math.isfinite(value) and value > 0 for value in values):
            return redirect(url_for("admin_calculations", error="All values must be valid positive numbers."))

        db = get_db_connection()
        cursor = db.cursor()
        cursor.execute("""
            UPDATE solar_calculations
            SET rooftop_area = %s, daily_generation = %s,
                monthly_generation = %s, annual_generation = %s
            WHERE calculation_id = %s
        """, (*values, calculation_id))
        db.commit()
        cursor.close()
        db.close()
        return redirect(url_for("admin_calculations", message="Solar calculation updated."))
    except (TypeError, ValueError):
        return redirect(url_for("admin_calculations", error="Enter valid numeric values."))
    except Exception:
        app.logger.exception("Unable to update solar calculation")
        return "Unable to update solar calculation.", 500


@app.route("/admin-calculations/<int:calculation_id>/delete", methods=["POST"])
def admin_delete_calculation(calculation_id):
    if not session.get("admin_id"):
        return redirect(url_for("admin_login"))

    db = None
    cursor = None
    try:
        db = get_db_connection()
        cursor = db.cursor()
        cursor.execute("DELETE FROM solar_calculations WHERE calculation_id = %s", (calculation_id,))
        db.commit()
        return redirect(url_for("admin_calculations", message="Solar calculation deleted."))
    except Exception:
        if db:
            db.rollback()
        app.logger.exception("Unable to delete solar calculation")
        return "Unable to delete solar calculation.", 500
    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()


@app.route("/admin-energy-audits")
def admin_energy_audits():
    if not session.get("admin_id"):
        return redirect(url_for("admin_login"))

    db = None
    cursor = None
    try:
        db = get_db_connection()
        cursor = db.cursor(dictionary=True)
        cursor.execute("""
            SELECT ea.audit_id, ea.user_id, u.full_name, u.email,
                   ea.sanctioned_load, ea.monthly_consumption,
                   ea.household_members, ea.daily_consumption,
                   ea.energy_charge, ea.fixed_charge, ea.estimated_total,
                   ea.created_at
            FROM energy_audit ea
            LEFT JOIN users u ON ea.user_id = u.user_id
            ORDER BY ea.audit_id DESC
        """)
        audits = cursor.fetchall()
        return render_template("admin_energy_audits.html", audits=audits)
    except Exception:
        app.logger.exception("Unable to load energy audit records")
        return "Unable to load energy audit records.", 500
    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()


@app.route("/admin-energy-audits/<int:audit_id>/edit", methods=["POST"])
def admin_edit_energy_audit(audit_id):
    if not session.get("admin_id"):
        return redirect(url_for("admin_login"))

    try:
        sanctioned_load = float(request.form.get("sanctioned_load", ""))
        monthly_consumption = float(request.form.get("monthly_consumption", ""))
        household_members = int(request.form.get("household_members", ""))
        daily_consumption = float(request.form.get("daily_consumption", ""))
        energy_charge = float(request.form.get("energy_charge", ""))
        fixed_charge = float(request.form.get("fixed_charge", ""))
        estimated_total = float(request.form.get("estimated_total", ""))
        values = (sanctioned_load, monthly_consumption, household_members,
                  daily_consumption, energy_charge, fixed_charge, estimated_total)
        if (not all(math.isfinite(float(value)) for value in values)
                or sanctioned_load <= 0 or monthly_consumption <= 0
                or household_members <= 0 or daily_consumption < 0
                or energy_charge < 0 or fixed_charge < 0 or estimated_total < 0):
            return redirect(url_for("admin_energy_audits", error="Enter valid audit values."))

        db = None
        cursor = None
        try:
            db = get_db_connection()
            cursor = db.cursor()
            cursor.execute("""
                UPDATE energy_audit
                SET sanctioned_load = %s, monthly_consumption = %s,
                    household_members = %s, daily_consumption = %s,
                    energy_charge = %s, fixed_charge = %s,
                    estimated_total = %s
                WHERE audit_id = %s
            """, (*values, audit_id))
            db.commit()
            return redirect(url_for("admin_energy_audits", message="Energy audit updated."))
        finally:
            if cursor:
                cursor.close()
            if db:
                db.close()
    except (TypeError, ValueError):
        return redirect(url_for("admin_energy_audits", error="Enter valid numeric values."))
    except Exception:
        app.logger.exception("Unable to update energy audit")
        return "Unable to update energy audit.", 500


@app.route("/admin-energy-audits/<int:audit_id>/delete", methods=["POST"])
def admin_delete_energy_audit(audit_id):
    if not session.get("admin_id"):
        return redirect(url_for("admin_login"))

    db = None
    cursor = None
    try:
        db = get_db_connection()
        cursor = db.cursor()
        cursor.execute("DELETE FROM energy_audit WHERE audit_id = %s", (audit_id,))
        db.commit()
        return redirect(url_for("admin_energy_audits", message="Energy audit deleted."))
    except Exception:
        if db:
            db.rollback()
        app.logger.exception("Unable to delete energy audit")
        return "Unable to delete energy audit.", 500
    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()


@app.route("/admin-community-initiatives")
def admin_community_initiatives():
    if not session.get("admin_id"):
        return redirect(url_for("admin_login"))

    db = None
    cursor = None
    try:
        db = get_db_connection()
        cursor = db.cursor(dictionary=True)
        cursor.execute("""
            SELECT initiative_id, initiative_name, description, location,
                   initiative_date, status, created_at
            FROM community_initiatives
            ORDER BY initiative_id DESC
        """)
        initiatives = cursor.fetchall()
        return render_template("admin_community_initiatives.html", initiatives=initiatives)
    except Exception:
        app.logger.exception("Unable to load community initiatives for admin")
        return "Unable to load community initiatives.", 500
    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()


@app.route("/admin-community-initiatives/create", methods=["POST"])
def admin_create_community_initiative():
    if not session.get("admin_id"):
        return redirect(url_for("admin_login"))

    name = request.form.get("initiative_name", "").strip()
    description = request.form.get("description", "").strip()
    location = request.form.get("location", "").strip()
    initiative_date = request.form.get("initiative_date") or None
    status = request.form.get("status", "Upcoming").strip() or "Upcoming"
    if not name:
        return redirect(url_for("admin_community_initiatives", error="Initiative name is required."))

    db = None
    cursor = None
    try:
        db = get_db_connection()
        cursor = db.cursor()
        cursor.execute("""
            INSERT INTO community_initiatives
                (initiative_name, description, location, initiative_date, status)
            VALUES (%s, %s, %s, %s, %s)
        """, (name, description, location, initiative_date, status))
        db.commit()
        return redirect(url_for("admin_community_initiatives", message="Community initiative added."))
    except Exception:
        if db:
            db.rollback()
        app.logger.exception("Unable to create community initiative")
        return "Unable to create community initiative.", 500
    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()


@app.route("/admin-community-initiatives/<int:initiative_id>/edit", methods=["POST"])
def admin_edit_community_initiative(initiative_id):
    if not session.get("admin_id"):
        return redirect(url_for("admin_login"))

    name = request.form.get("initiative_name", "").strip()
    description = request.form.get("description", "").strip()
    location = request.form.get("location", "").strip()
    initiative_date = request.form.get("initiative_date") or None
    status = request.form.get("status", "Upcoming").strip() or "Upcoming"
    if not name:
        return redirect(url_for("admin_community_initiatives", error="Initiative name is required."))

    db = None
    cursor = None
    try:
        db = get_db_connection()
        cursor = db.cursor()
        cursor.execute("""
            UPDATE community_initiatives
            SET initiative_name = %s, description = %s, location = %s,
                initiative_date = %s, status = %s
            WHERE initiative_id = %s
        """, (name, description, location, initiative_date, status, initiative_id))
        db.commit()
        return redirect(url_for("admin_community_initiatives", message="Community initiative updated."))
    except Exception:
        if db:
            db.rollback()
        app.logger.exception("Unable to update community initiative")
        return "Unable to update community initiative.", 500
    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()


@app.route("/admin-community-initiatives/<int:initiative_id>/delete", methods=["POST"])
def admin_delete_community_initiative(initiative_id):
    if not session.get("admin_id"):
        return redirect(url_for("admin_login"))

    db = None
    cursor = None
    try:
        db = get_db_connection()
        cursor = db.cursor()
        # Remove participation links first because they reference this initiative.
        cursor.execute("DELETE FROM community_participants WHERE initiative_id = %s", (initiative_id,))
        cursor.execute("DELETE FROM community_initiatives WHERE initiative_id = %s", (initiative_id,))
        db.commit()
        return redirect(url_for("admin_community_initiatives", message="Initiative and its participation records deleted."))
    except Exception:
        if db:
            db.rollback()
        app.logger.exception("Unable to delete community initiative")
        return "Unable to delete community initiative.", 500
    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()


@app.route("/admin-savings-records")
def admin_savings_records():
    if not session.get("admin_id"):
        return redirect(url_for("admin_login"))
    db = None
    cursor = None
    try:
        db = get_db_connection()
        cursor = db.cursor(dictionary=True)
        cursor.execute("""
            SELECT sr.*, u.full_name, u.email
            FROM savings_records sr
            LEFT JOIN users u ON sr.user_id = u.user_id
            ORDER BY sr.savings_id DESC
        """)
        records = cursor.fetchall()
        return render_template("admin_savings_records.html", records=records)
    except Exception:
        app.logger.exception("Unable to load savings records")
        return "Unable to load savings records.", 500
    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()


@app.route("/admin-savings-records/<int:savings_id>/edit", methods=["POST"])
def admin_edit_savings_record(savings_id):
    if not session.get("admin_id"):
        return redirect(url_for("admin_login"))
    fields = [
        "monthly_consumption", "sanctioned_load", "tariff",
        "monthly_solar_generation", "solar_energy_used",
        "grid_consumption_after_solar", "bill_without_solar",
        "bill_with_solar", "monthly_savings", "annual_savings",
        "monthly_co2_reduction", "annual_co2_reduction"
    ]
    db = None
    cursor = None
    try:
        values = [float(request.form.get(field, "")) for field in fields]
        if not all(math.isfinite(value) and value >= 0 for value in values):
            raise ValueError("Values must be finite and non-negative")
        db = get_db_connection()
        cursor = db.cursor()
        assignments = ", ".join(f"{field} = %s" for field in fields)
        cursor.execute(f"UPDATE savings_records SET {assignments} WHERE savings_id = %s", (*values, savings_id))
        db.commit()
        return redirect(url_for("admin_savings_records", message="Savings record updated."))
    except (ValueError, TypeError):
        return redirect(url_for("admin_savings_records", error="Enter valid non-negative numeric values."))
    except Exception:
        if db:
            db.rollback()
        app.logger.exception("Unable to update savings record")
        return "Unable to update savings record.", 500
    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()


@app.route("/admin-savings-records/<int:savings_id>/delete", methods=["POST"])
def admin_delete_savings_record(savings_id):
    if not session.get("admin_id"):
        return redirect(url_for("admin_login"))
    db = None
    cursor = None
    try:
        db = get_db_connection()
        cursor = db.cursor()
        cursor.execute("DELETE FROM savings_records WHERE savings_id = %s", (savings_id,))
        db.commit()
        return redirect(url_for("admin_savings_records", message="Savings record deleted."))
    except Exception:
        if db:
            db.rollback()
        app.logger.exception("Unable to delete savings record")
        return "Unable to delete savings record.", 500
    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()


@app.route("/admin-logout")
def admin_logout():
    session.pop("admin_id", None)
    session.pop("admin_username", None)
    return redirect(url_for("user_login"))


@app.route("/register", methods=["GET", "POST"])
def user_register():

    if request.method == "POST":

        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not full_name or not email or not password:
            return render_template(
                "user_register.html",
                error="Please fill in all required fields."
            )

        if password != confirm_password:
            return render_template(
                "user_register.html",
                error="Passwords do not match."
            )

        if len(password) < 8:
            return render_template(
                "user_register.html",
                error="Password must contain at least 8 characters."
            )

        db = None
        cursor = None

        try:
            db = get_db_connection()
            cursor = db.cursor()

            cursor.execute(
                "SELECT user_id FROM users WHERE email = %s",
                (email,)
            )

            if cursor.fetchone():
                return render_template(
                    "user_register.html",
                    error="This email is already registered."
                )

            password_hash = generate_password_hash(password)

            cursor.execute("""
                INSERT INTO users (full_name, email, password_hash)
                VALUES (%s, %s, %s)
            """, (full_name, email, password_hash))

            db.commit()

            return render_template(
                "user_register.html",
                success="Account created successfully! You can now log in."
            )

        except Exception:
            app.logger.exception("User registration failed")
            return render_template(
                "user_register.html",
                error="Unable to create your account. Please try again."
            ), 500

        finally:
            if cursor:
                cursor.close()
            if db:
                db.close()

    return render_template("user_register.html")

@app.route("/login", methods=["GET", "POST"])
def user_login():

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not email or not password:
            return render_template(
                "user_login.html",
                error="Please enter your email and password."
            )

        db = None
        cursor = None

        try:
            db = get_db_connection()
            cursor = db.cursor(dictionary=True)

            cursor.execute(
                "SELECT * FROM users WHERE email = %s",
                (email,)
            )

            user = cursor.fetchone()

            if user and check_password_hash(user["password_hash"], password):

                # Clear only the User session cookie; the Admin cookie is separate.
                session.clear()
                session["user_id"] = user["user_id"]
                session["user_name"] = user["full_name"]
                session["user_email"] = user["email"]

                return redirect(url_for("home"))

            return render_template(
                "user_login.html",
                error="Invalid email or password."
            )

        except Exception:
            app.logger.exception("User login failed")
            return render_template(
                "user_login.html",
                error="Unable to log in. Please try again."
            ), 500

        finally:
            if cursor:
                cursor.close()
            if db:
                db.close()

    return render_template("user_login.html")
@app.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        new_password = request.form.get("new_password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not email or not new_password or not confirm_password:
            return render_template(
                "forgot_password.html",
                error="Please fill in all fields."
            )

        if new_password != confirm_password:
            return render_template(
                "forgot_password.html",
                error="Passwords do not match."
            )

        if len(new_password) < 8:
            return render_template(
                "forgot_password.html",
                error="Password must contain at least 8 characters."
            )

        db = None
        cursor = None

        try:
            db = get_db_connection()
            cursor = db.cursor()

            cursor.execute(
                "SELECT user_id FROM users WHERE email = %s",
                (email,)
            )

            user = cursor.fetchone()

            if not user:
                return render_template(
                    "forgot_password.html",
                    error="No account found with this email."
                )

            password_hash = generate_password_hash(new_password)

            cursor.execute(
                "UPDATE users SET password_hash = %s WHERE email = %s",
                (password_hash, email)
            )

            db.commit()

            return render_template(
                "forgot_password.html",
                success="Password reset successfully! You can now log in."
            )

        except Exception:
            app.logger.exception("Password reset failed")
            return render_template(
                "forgot_password.html",
                error="Unable to reset password. Please try again."
            ), 500

        finally:
            if cursor:
                cursor.close()
            if db:
                db.close()

    return render_template("forgot_password.html")

@app.route("/user-dashboard")
def user_dashboard():
    if not user_required():
        return redirect(url_for("user_login"))
    return render_template(
        "user_dashboard.html",
        user_name=session.get("user_name"),
        user_email=session.get("user_email")
    )
@app.route("/user-logout")
def user_logout():

    session.pop("user_id", None)
    session.pop("user_name", None)
    session.pop("user_email", None)

    return redirect(url_for("user_login"))

# RUN APPLICATION
if __name__ == "__main__":
    app.run(debug=True)