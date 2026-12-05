import os
import sqlite3
from datetime import datetime
from functools import wraps
from flask import (
    Flask,
    request,
    redirect,
    url_for,
    session,
    render_template_string,
)
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get("COCO_GOLD_SECRET_KEY", "coco-gold-melsiripura-secret-2026")
DB_NAME = "coco_gold_report_system.db"


# ---------------------------------------------------------
# DATABASE CONNECTION & SCHEMA
# ---------------------------------------------------------
def get_db():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with get_db() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                username TEXT NOT NULL UNIQUE,
                email TEXT NOT NULL UNIQUE,
                role TEXT NOT NULL DEFAULT 'Staff',
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS suppliers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                phone TEXT,
                address TEXT
            );

            CREATE TABLE IF NOT EXISTS buyers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                buyer_type TEXT DEFAULT 'Wholesaler',
                phone TEXT,
                address TEXT
            );

            CREATE TABLE IF NOT EXISTS purchases (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                purchase_date TEXT NOT NULL,
                supplier_id INTEGER,
                weight_kg REAL NOT NULL,
                rate_per_kg REAL NOT NULL,
                total_cost REAL NOT NULL,
                quality_notes TEXT,
                recorded_by TEXT,
                FOREIGN KEY (supplier_id) REFERENCES suppliers(id)
            );

            CREATE TABLE IF NOT EXISTS drying_batches (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                batch_date TEXT NOT NULL,
                batch_code TEXT NOT NULL,
                machine_name TEXT DEFAULT 'NC Engineering Tray Dehydrator (50 kg)',
                raw_coconut_used_kg REAL NOT NULL,
                koppara_produced_kg REAL NOT NULL,
                shells_recovered_kg REAL NOT NULL,
                run_hours REAL DEFAULT 2.0,
                temp_c REAL DEFAULT 65.0,
                notes TEXT,
                recorded_by TEXT
            );

            CREATE TABLE IF NOT EXISTS charcoal_batches (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                batch_date TEXT NOT NULL,
                batch_code TEXT NOT NULL,
                shells_used_kg REAL NOT NULL,
                charcoal_produced_kg REAL NOT NULL,
                safety_checked TEXT DEFAULT 'Yes',
                notes TEXT,
                recorded_by TEXT
            );

            CREATE TABLE IF NOT EXISTS sales (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sale_date TEXT NOT NULL,
                buyer_id INTEGER,
                product TEXT NOT NULL,
                weight_kg REAL NOT NULL,
                rate_per_kg REAL NOT NULL,
                total_amount REAL NOT NULL,
                payment_status TEXT DEFAULT 'Paid',
                recorded_by TEXT,
                FOREIGN KEY (buyer_id) REFERENCES buyers(id)
            );

            CREATE TABLE IF NOT EXISTS expenses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                expense_date TEXT NOT NULL,
                category TEXT NOT NULL,
                description TEXT,
                amount REAL NOT NULL,
                recorded_by TEXT
            );
        """)

        existing_user = conn.execute("SELECT id FROM users LIMIT 1").fetchone()
        if not existing_user:
            conn.execute(
                """INSERT INTO users (full_name, username, email, role, password_hash, created_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    "W.D. Isuru Nuwan Dhanushka",
                    "admin",
                    "nd8888934@gmail.com",
                    "Owner",
                    generate_password_hash("CocoGold@2026"),
                    datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                ),
            )


# ---------------------------------------------------------
# AUTHENTICATION DECORATORS & HELPERS
# ---------------------------------------------------------
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login", next=request.path, msg="Please sign in to access Coco Gold."))
        return f(*args, **kwargs)
    return decorated_function


def owner_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        if session.get("role") != "Owner":
            return redirect(url_for("index", tab="dashboard", msg="Owner permission required for this section."))
        return f(*args, **kwargs)
    return decorated_function


def get_current_user():
    if "user_id" not in session:
        return None
    with get_db() as conn:
        return conn.execute("SELECT * FROM users WHERE id = ?", (session["user_id"],)).fetchone()


def get_summary_metrics():
    with get_db() as conn:
        raw_bought = conn.execute("SELECT COALESCE(SUM(weight_kg), 0) FROM purchases").fetchone()[0]
        raw_used = conn.execute("SELECT COALESCE(SUM(raw_coconut_used_kg), 0) FROM drying_batches").fetchone()[0]

        koppara_made = conn.execute("SELECT COALESCE(SUM(koppara_produced_kg), 0) FROM drying_batches").fetchone()[0]
        koppara_sold = conn.execute("SELECT COALESCE(SUM(weight_kg), 0) FROM sales WHERE product = 'Koppara'").fetchone()[0]

        shells_recovered = conn.execute("SELECT COALESCE(SUM(shells_recovered_kg), 0) FROM drying_batches").fetchone()[0]
        shells_used = conn.execute("SELECT COALESCE(SUM(shells_used_kg), 0) FROM charcoal_batches").fetchone()[0]

        charcoal_made = conn.execute("SELECT COALESCE(SUM(charcoal_produced_kg), 0) FROM charcoal_batches").fetchone()[0]
        charcoal_sold = conn.execute("SELECT COALESCE(SUM(weight_kg), 0) FROM sales WHERE product = 'Charcoal'").fetchone()[0]

        total_purchase_cost = conn.execute("SELECT COALESCE(SUM(total_cost), 0) FROM purchases").fetchone()[0]
        total_other_expenses = conn.execute("SELECT COALESCE(SUM(amount), 0) FROM expenses").fetchone()[0]
        total_sales_revenue = conn.execute("SELECT COALESCE(SUM(total_amount), 0) FROM sales").fetchone()[0]

    raw_stock_kg = round(max(0.0, raw_bought - raw_used), 2)
    koppara_stock_kg = round(max(0.0, koppara_made - koppara_sold), 2)
    shells_stock_kg = round(max(0.0, shells_recovered - shells_used), 2)
    charcoal_stock_kg = round(max(0.0, charcoal_made - charcoal_sold), 2)

    machinery_investment = 425000.00
    est_2h_balance = 27125.00 - 15000.00 - round(54017.50 / 30.0, 2)
    est_3h_balance = 27125.00 - 15000.00 - 3026.14

    raw_slices = [
        {
            "label": "Dehusked Coconut Stock",
            "value": raw_stock_kg,
            "unit": "kg",
            "color": "#2e8b57",
        },
        {
            "label": "Koppara Stock",
            "value": koppara_stock_kg,
            "unit": "kg",
            "color": "#eab643",
        },
        {
            "label": "Coconut Shells Available",
            "value": shells_stock_kg,
            "unit": "kg",
            "color": "#207a78",
        },
        {
            "label": "Shell Charcoal Stock",
            "value": charcoal_stock_kg,
            "unit": "kg",
            "color": "#d9822b",
        },
    ]

    total_stock = sum(s["value"] for s in raw_slices)
    if total_stock > 0:
        pie_slices = [
            {
                "label": s["label"],
                "value": s["value"],
                "unit": s["unit"],
                "pct": round((s["value"] / total_stock) * 100.0, 1),
                "color": s["color"],
            }
            for s in raw_slices
        ]
    else:
        # Equal preview slices when no stock has been recorded yet
        pie_slices = [
            {
                "label": s["label"],
                "value": 0.0,
                "unit": s["unit"],
                "pct": 25.0,
                "color": s["color"],
            }
            for s in raw_slices
        ]

    return {
        "raw_stock_kg": raw_stock_kg,
        "koppara_stock_kg": koppara_stock_kg,
        "shells_stock_kg": shells_stock_kg,
        "charcoal_stock_kg": charcoal_stock_kg,
        "raw_bought": round(raw_bought, 2),
        "koppara_made": round(koppara_made, 2),
        "charcoal_made": round(charcoal_made, 2),
        "total_purchase_cost": round(total_purchase_cost, 2),
        "total_other_expenses": round(total_other_expenses, 2),
        "total_sales_revenue": round(total_sales_revenue, 2),
        "net_cashflow": round(total_sales_revenue - (total_purchase_cost + total_other_expenses), 2),
        "machinery_investment": machinery_investment,
        "est_2h_balance": round(est_2h_balance, 2),
        "est_3h_balance": round(est_3h_balance, 2),
        "pie_slices": pie_slices,
        "total_stock_kg": round(total_stock, 2),
    }


# ---------------------------------------------------------
# AUTHENTICATION COVER TEMPLATE (RETURNING DOTS + UNCOMFORTABLE RUNNER)
# ---------------------------------------------------------
AUTH_TEMPLATE = """<!DOCTYPE html>
<html lang="en" data-theme="dark">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Coco Gold — {{ mode|title }}</title>
    <script>
        (function() {
            const saved = localStorage.getItem("coco_gold_theme") || "dark";
            document.documentElement.setAttribute("data-theme", saved);
        })();
    </script>
    <style>
        :root {
            --room-bg-1: #dce8dc;
            --room-bg-2: #c2d6c3;
            --desk-line: rgba(45, 90, 39, 0.25);
            --lamp-stem: #3a4f3b;
            --lamp-dome: #1c2e1c;
            --lamp-cord: #7c947d;
            --suit-main: #1b3618;
            --suit-dark: #10240e;
            --shirt-color: #ffffff;
            --tie-color: #c8962e;
            --skin-color: #e6b894;
            --case-body: #3d2410;
            --case-lid: #543318;
            --case-trim: #eab643;
            --card-bg: rgba(255, 255, 255, 0.95);
            --card-border: rgba(45, 90, 39, 0.22);
            --card-shadow: 0 24px 56px rgba(20, 46, 17, 0.22);
            --text: #1b281a;
            --muted: #566654;
            --primary: #2d5a27;
            --primary-dark: #1d3c19;
            --gold: #c8962e;
            --gold-bright: #eab643;
            --logo-box-bg: #f7f4e8;
            --logo-box-border: rgba(200, 150, 46, 0.34);
            --input-bg: rgba(255, 255, 255, 0.96);
            --input-border: #c6d3c5;
            --hint-bg: rgba(235, 244, 235, 0.9);
            --hint-border: rgba(45, 90, 39, 0.16);
            --alert-bg: #fff4ce;
            --alert-text: #785506;
            --alert-border: #f5df96;
            --toggle-bg: rgba(255, 255, 255, 0.86);
            --toggle-border: rgba(45, 90, 39, 0.22);
            --beam-rgb: 56, 189, 248;
            --bulb-color: #bae6fd;
            --ease-out: cubic-bezier(0.22, 1, 0.36, 1);
        }

        [data-theme="dark"] {
            --room-bg-1: #0b161a;
            --room-bg-2: #050a0d;
            --desk-line: rgba(255, 255, 255, 0.08);
            --lamp-stem: #232e36;
            --lamp-dome: #171f28;
            --lamp-cord: #6d8191;
            --suit-main: #234720;
            --suit-dark: #142b12;
            --shirt-color: #f3f7f3;
            --tie-color: #eab643;
            --skin-color: #dca982;
            --case-body: #4a2b12;
            --case-lid: #663d1b;
            --case-trim: #ffd066;
            --card-bg: rgba(16, 22, 29, 0.92);
            --card-border: rgba(255, 255, 255, 0.10);
            --card-shadow: 0 28px 65px rgba(0, 0, 0, 0.78);
            --text: #f0f4f8;
            --muted: #93a3b0;
            --primary: #3e7d36;
            --primary-dark: #2c5e25;
            --gold: #eab643;
            --gold-bright: #ffd066;
            --logo-box-bg: #17202a;
            --logo-box-border: rgba(234, 182, 67, 0.35);
            --input-bg: rgba(10, 15, 20, 0.88);
            --input-border: #273340;
            --hint-bg: rgba(24, 32, 42, 0.85);
            --hint-border: rgba(234, 182, 67, 0.20);
            --alert-bg: rgba(88, 63, 10, 0.72);
            --alert-text: #ffe49e;
            --alert-border: rgba(234, 182, 67, 0.35);
            --toggle-bg: rgba(20, 27, 35, 0.88);
            --toggle-border: rgba(255, 255, 255, 0.14);
        }

        @keyframes floatDust {
            0%, 100% { transform: translateY(0) scale(1); opacity: 0.2; }
            50% { transform: translateY(-16px) scale(1.2); opacity: 0.7; }
        }

        @keyframes cordPullAnim {
            0% { transform: translateY(0); }
            45% { transform: translateY(22px); }
            75% { transform: translateY(-4px); }
            100% { transform: translateY(0); }
        }

        /* Bulb & lamp-footer beam flash on switch pull */
        @keyframes bulbFlash {
            0% { opacity: 0.2; transform: scale(0.92); }
            18% { opacity: 1; transform: scale(1.16); }
            36% { opacity: 0.35; transform: scale(0.96); }
            58% { opacity: 1; transform: scale(1.12); }
            100% { opacity: 1; transform: scale(1); }
        }

        @keyframes beamFlash {
            0% { opacity: 0.15; transform: scaleY(0.85); }
            18% { opacity: 1; transform: scaleY(1.05); }
            36% { opacity: 0.3; transform: scaleY(0.94); }
            58% { opacity: 1; transform: scaleY(1.03); }
            100% { opacity: 1; transform: scaleY(1); }
        }

        @keyframes legWalkA {
            0%, 100% { transform: rotate(28deg); }
            50% { transform: rotate(-28deg); }
        }

        @keyframes legWalkB {
            0%, 100% { transform: rotate(-28deg); }
            50% { transform: rotate(28deg); }
        }

        @keyframes armSwingWalk {
            0%, 100% { transform: rotate(-20deg); }
            50% { transform: rotate(20deg); }
        }

        @keyframes armWave {
            0%, 100% { transform: rotate(-142deg); }
            50% { transform: rotate(-112deg); }
        }

        @keyframes walkBob {
            0%, 100% { transform: translateY(0px); }
            50% { transform: translateY(-5px); }
        }

        @keyframes suitcaseGlowPulse {
            0%, 100% { opacity: 0.45; transform: scale(0.95); }
            50% { opacity: 1; transform: scale(1.12); }
        }

        * { box-sizing: border-box; font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; }

        body {
            margin: 0;
            min-height: 100vh;
            background: radial-gradient(circle at 24% 46%, var(--room-bg-1), var(--room-bg-2) 75%);
            color: var(--text);
            display: flex;
            align-items: center;
            justify-content: center;
            padding: 24px;
            position: relative;
            overflow-x: hidden;
            transition: background 0.5s ease, color 0.35s ease;
        }

        .dust {
            position: fixed;
            width: 4px;
            height: 4px;
            border-radius: 50%;
            background: rgba(var(--beam-rgb), 0.72);
            box-shadow: 0 0 8px rgba(var(--beam-rgb), 0.8);
            pointer-events: none;
            animation: floatDust 4.5s ease-in-out infinite;
        }

        .corner-badge {
            position: fixed;
            top: 18px;
            left: 18px;
            z-index: 40;
            font-size: 11.5px;
            font-weight: 700;
            letter-spacing: 0.5px;
            padding: 7px 13px;
            border-radius: 999px;
            background: var(--toggle-bg);
            color: var(--muted);
            border: 1px solid var(--toggle-border);
            backdrop-filter: blur(10px);
        }

        .top-controls {
            position: fixed;
            top: 18px;
            right: 18px;
            z-index: 40;
            display: flex;
            gap: 10px;
            align-items: center;
        }

        .color-dots {
            display: inline-flex;
            align-items: center;
            gap: 7px;
            background: var(--toggle-bg);
            border: 1px solid var(--toggle-border);
            padding: 7px 12px;
            border-radius: 999px;
            backdrop-filter: blur(12px);
        }

        .color-dot {
            width: 14px;
            height: 14px;
            border-radius: 50%;
            border: 2px solid transparent;
            cursor: pointer;
            transition: transform 0.2s ease, border-color 0.2s ease;
        }
        .color-dot:hover { transform: scale(1.2); }
        .color-dot.active { border-color: #ffffff; transform: scale(1.18); }

        .pill-btn {
            background: var(--toggle-bg);
            color: var(--text);
            border: 1px solid var(--toggle-border);
            border-radius: 999px;
            padding: 8px 14px;
            font-size: 12.5px;
            font-weight: 700;
            cursor: pointer;
            backdrop-filter: blur(12px);
            display: inline-flex;
            align-items: center;
            gap: 7px;
            transition: transform 0.2s var(--ease-out), border-color 0.25s ease;
        }
        .pill-btn:hover { transform: translateY(-2px); border-color: var(--gold); }

        /* -------------------------------------------------------
           STAGE: LAMP + TAPERED BULB-TO-FOOTER BEAM + CARD
        ------------------------------------------------------- */
        .stage {
            position: relative;
            width: min(980px, 100%);
            min-height: 520px;
            display: flex;
            align-items: center;
            justify-content: center;
            gap: 64px;
            z-index: 10;
        }

        .desk-floor {
            position: absolute;
            bottom: 24px;
            left: 3%;
            right: 3%;
            height: 2px;
            background: linear-gradient(90deg, transparent, var(--desk-line), transparent);
        }

        .lamp-zone {
            position: relative;
            width: 190px;
            height: 430px;
            flex-shrink: 0;
            display: flex;
            align-items: flex-end;
            justify-content: center;
            user-select: none;
        }

        /* Light starts at the bulb and tapers down to the lamp footer */
        .light-beam {
            position: absolute;
            top: 154px;
            left: 50%;
            width: 184px;
            height: 224px;
            margin-left: -96px;
            clip-path: polygon(39% 0%, 55% 0%, 100% 100%, 0% 100%);
            background:
                radial-gradient(
                    ellipse at 50% 4%,
                    rgba(var(--beam-rgb), 0.85) 0%,
                    rgba(var(--beam-rgb), 0.34) 38%,
                    rgba(var(--beam-rgb), 0.10) 68%,
                    rgba(var(--beam-rgb), 0) 92%
                ),
                conic-gradient(
                    from 154deg at 50% 3%,
                    transparent 0deg,
                    rgba(var(--beam-rgb), 0.36) 16deg,
                    rgba(var(--beam-rgb), 0.44) 26deg,
                    rgba(var(--beam-rgb), 0.36) 36deg,
                    transparent 52deg
                );
            -webkit-mask-image: linear-gradient(to bottom, rgba(0, 0, 0, 1) 0%, rgba(0, 0, 0, 0.78) 72%, rgba(0, 0, 0, 0) 100%);
            mask-image: linear-gradient(to bottom, rgba(0, 0, 0, 1) 0%, rgba(0, 0, 0, 0.78) 72%, rgba(0, 0, 0, 0) 100%);
            opacity: 0;
            transform-origin: 50% 2%;
            transform: scaleY(0.75);
            pointer-events: none;
            filter: blur(6px);
            transition: opacity 0.38s ease, transform 0.48s var(--ease-out);
            z-index: 2;
        }

        body.lamp-on .light-beam {
            opacity: 1;
            transform: scaleY(1);
        }

        body.lamp-on.flashing .light-beam {
            animation: beamFlash 0.42s ease-out;
        }

        .lamp-svg {
            position: relative;
            width: 190px;
            height: 380px;
            margin-bottom: 20px;
            z-index: 4;
            overflow: visible;
        }

        .bulb-glow {
            fill: #24303a;
            transform-origin: 100px 135px;
            transition: fill 0.25s ease, filter 0.25s ease;
        }
        body.lamp-on .bulb-glow {
            fill: var(--bulb-color);
            filter: blur(1px) drop-shadow(0 0 18px rgba(var(--beam-rgb), 0.98));
        }
        body.lamp-on.flashing .bulb-glow {
            animation: bulbFlash 0.42s ease-out;
        }

        .pull-cord-group {
            cursor: pointer;
            transform-origin: 158px 134px;
        }
        .pull-cord-group.pulling {
            animation: cordPullAnim 0.45s cubic-bezier(0.34, 1.56, 0.64, 1);
        }
        .pull-bob {
            fill: var(--bulb-color);
            filter: drop-shadow(0 0 8px rgba(var(--beam-rgb), 0.65));
            transition: fill 0.25s ease, transform 0.2s ease;
        }
        .pull-cord-group:hover .pull-bob {
            fill: #ffffff;
        }

        .lamp-hint {
            position: absolute;
            bottom: -4px;
            left: 50%;
            transform: translateX(-50%);
            font-size: 12px;
            font-weight: 600;
            color: var(--muted);
            white-space: nowrap;
            background: var(--toggle-bg);
            border: 1px solid var(--toggle-border);
            padding: 5px 12px;
            border-radius: 999px;
            cursor: pointer;
            transition: border-color 0.25s ease, color 0.25s ease;
            z-index: 8;
        }
        .lamp-hint:hover {
            border-color: var(--gold);
            color: var(--text);
        }

        /* -------------------------------------------------------
           AUTH CARD (REVEALED WHEN LAMP IS ON; NO LIGHT COVER OVER CARD)
        ------------------------------------------------------- */
        .auth-card {
            position: relative;
            z-index: 12;
            background: var(--card-bg);
            backdrop-filter: blur(18px);
            width: 100%;
            max-width: 440px;
            border-radius: 18px;
            padding: 26px 28px;
            box-shadow: var(--card-shadow);
            border: 1px solid var(--card-border);
            opacity: 0;
            transform: translateX(-26px) scale(0.95);
            filter: brightness(0.32);
            pointer-events: none;
            transition:
                opacity 0.48s var(--ease-out),
                transform 0.52s var(--ease-out),
                filter 0.48s ease,
                box-shadow 0.48s ease,
                border-color 0.48s ease;
        }

        body.lamp-on .auth-card {
            opacity: 1;
            transform: translateX(0) scale(1);
            filter: brightness(1);
            pointer-events: auto;
        }

        .brand {
            display: flex;
            flex-direction: column;
            align-items: center;
            text-align: center;
            margin-bottom: 16px;
        }
        .logo-hero {
            display: block;
            width: auto;
            max-width: 100%;
            max-height: 105px;
            object-fit: contain;
            background: var(--logo-box-bg);
            border: 1px solid var(--logo-box-border);
            border-radius: 12px;
            padding: 8px 14px;
            margin: 0 auto 10px;
        }
        .brand h1 { margin: 0; font-size: 21px; letter-spacing: 0.6px; }
        .brand p { margin: 3px 0 0; font-size: 12px; color: var(--muted); }

        .mode-tabs {
            display: grid;
            grid-template-columns: 1fr 1fr;
            gap: 6px;
            background: rgba(128, 128, 128, 0.12);
            padding: 4px;
            border-radius: 10px;
            margin-bottom: 14px;
        }
        .mode-tab {
            text-align: center;
            padding: 7px 10px;
            border-radius: 7px;
            font-size: 13px;
            font-weight: 700;
            text-decoration: none;
            color: var(--muted);
            transition: background 0.25s ease, color 0.25s ease;
        }
        .mode-tab.active {
            background: var(--primary);
            color: #ffffff;
        }

        label { display: block; font-size: 12.5px; font-weight: 600; margin: 10px 0 4px; }
        input {
            width: 100%;
            padding: 10px 12px;
            background: var(--input-bg);
            color: var(--text);
            border: 1px solid var(--input-border);
            border-radius: 8px;
            font-size: 13.5px;
            transition: border-color 0.2s ease, box-shadow 0.2s ease;
        }
        input:focus {
            outline: none;
            border-color: rgba(var(--beam-rgb), 0.9);
            box-shadow: 0 0 0 3px rgba(var(--beam-rgb), 0.22);
        }

        .submit-btn {
            margin-top: 18px;
            width: 100%;
            padding: 11px;
            background: linear-gradient(135deg, var(--primary), var(--primary-dark));
            color: #ffffff;
            border: none;
            border-radius: 9px;
            font-size: 14.5px;
            font-weight: 700;
            cursor: pointer;
            transition: transform 0.2s var(--ease-out), box-shadow 0.25s ease;
        }
        .submit-btn:hover {
            transform: translateY(-2px);
            box-shadow: 0 10px 22px rgba(29, 60, 25, 0.35);
        }

        .alert {
            background: var(--alert-bg);
            color: var(--alert-text);
            border: 1px solid var(--alert-border);
            padding: 9px 12px;
            border-radius: 8px;
            font-size: 12.5px;
            margin-bottom: 12px;
        }

        .hint-box {
            margin-top: 14px;
            background: var(--hint-bg);
            border: 1px solid var(--hint-border);
            padding: 10px 12px;
            border-radius: 8px;
            font-size: 11.5px;
        }

        /* -------------------------------------------------------
           POST-LOGIN BUSINESSMAN & BRIEFCASE STAGE
        ------------------------------------------------------- */
        .post-login-stage {
            position: fixed;
            inset: 0;
            z-index: 50;
            background: radial-gradient(circle at center, rgba(27, 54, 24, 0.92), rgba(10, 21, 13, 0.96));
            color: #ffffff;
            display: none;
            align-items: center;
            justify-content: center;
            cursor: pointer;
            opacity: 0;
            visibility: hidden;
            transition: opacity 0.55s var(--ease-out), visibility 0.55s;
        }
        .post-login-stage.active {
            display: flex;
            opacity: 1;
            visibility: visible;
        }
        .post-login-stage.hidden {
            opacity: 0;
            visibility: hidden;
            pointer-events: none;
        }

        .post-scene {
            position: relative;
            width: min(780px, 96vw);
            height: 310px;
            display: flex;
            align-items: flex-end;
            justify-content: center;
        }

        .post-floor {
            position: absolute;
            bottom: 36px;
            left: 6%;
            right: 6%;
            height: 3px;
            border-radius: 999px;
            background: linear-gradient(90deg, transparent, var(--desk-line), var(--gold-bright), var(--desk-line), transparent);
        }

        .post-caption {
            position: absolute;
            bottom: 6px;
            font-size: 12.5px;
            font-weight: 600;
            letter-spacing: 0.4px;
            color: #ffe8a3;
            text-align: center;
        }

        .businessman-actor {
            position: absolute;
            bottom: 38px;
            left: 50%;
            width: 112px;
            height: 186px;
            transform: translateX(-350px);
            transition: transform 1.65s cubic-bezier(0.25, 0.9, 0.35, 1), opacity 0.5s ease;
            will-change: transform;
        }
        .businessman-actor.at-center { transform: translateX(-78px); }
        .businessman-actor.step-back { transform: translateX(-122px); }
        .businessman-actor.fade-away { opacity: 0.22; transform: translateX(-145px) scale(0.97); }

        .bm-body-group {
            transform-origin: 56px 115px;
            transition: transform 0.38s var(--ease-out);
        }
        .businessman-actor.walking .bm-body-group { animation: walkBob 0.36s ease-in-out infinite; }
        .businessman-actor.bending .bm-body-group { transform: rotate(22deg) translate(8px, 14px); }

        .bm-leg-a { transform-origin: 54px 116px; }
        .bm-leg-b { transform-origin: 58px 116px; }
        .bm-arm-free { transform-origin: 54px 66px; transition: transform 0.35s ease; }
        .bm-arm-case { transform-origin: 60px 66px; transition: transform 0.35s var(--ease-out); }

        .businessman-actor.walking .bm-leg-a { animation: legWalkA 0.36s ease-in-out infinite; }
        .businessman-actor.walking .bm-leg-b { animation: legWalkB 0.36s ease-in-out infinite; }
        .businessman-actor.walking .bm-arm-free { animation: armSwingWalk 0.36s ease-in-out infinite; }
        .businessman-actor.bending .bm-arm-case { transform: rotate(-24deg); }
        .businessman-actor.waving .bm-arm-free { animation: armWave 0.52s ease-in-out infinite; }

        .suitcase-actor {
            position: absolute;
            bottom: 66px;
            left: 50%;
            width: 96px;
            height: 68px;
            transform: translateX(-322px);
            transition:
                transform 1.65s cubic-bezier(0.25, 0.9, 0.35, 1),
                bottom 0.42s var(--ease-out);
            z-index: 5;
        }
        .suitcase-actor.carried-center { transform: translateX(-48px); }
        .suitcase-actor.on-floor { bottom: 39px; transform: translateX(-48px); }
        .suitcase-actor.expanding {
            bottom: 95px;
            transform: translateX(-48px) scale(2.5);
            opacity: 0;
            transition: transform 0.65s var(--ease-out), bottom 0.65s var(--ease-out), opacity 0.55s ease;
        }

        .case-glow {
            position: absolute;
            inset: -16px;
            border-radius: 50%;
            background: radial-gradient(circle, rgba(234, 182, 67, 0.72) 0%, rgba(234, 182, 67, 0) 72%);
            opacity: 0;
            pointer-events: none;
        }
        .suitcase-actor.opened .case-glow { animation: suitcaseGlowPulse 0.9s ease-in-out infinite; }

        .case-lid-group {
            transform-origin: 48px 26px;
            transition: transform 0.55s cubic-bezier(0.22, 1, 0.36, 1);
        }
        .suitcase-actor.opened .case-lid-group { transform: scaleY(-0.85) translateY(-6px); }

        @media (max-width: 820px) {
            .stage {
                flex-direction: column;
                gap: 16px;
                padding-top: 46px;
            }
            .lamp-zone {
                width: 175px;
                height: 270px;
            }
            .lamp-svg {
                width: 175px;
                height: 240px;
                margin-bottom: 14px;
            }
            .light-beam {
                top: 98px;
                left: 50%;
                width: 164px;
                height: 152px;
                margin-left: -82px;
                transform: scaleY(0.75);
            }
            body.lamp-on .light-beam {
                transform: scaleY(1);
            }
            .auth-card {
                transform: translateY(-18px) scale(0.95);
            }
            body.lamp-on .auth-card {
                transform: translateY(0) scale(1);
            }
        }
    </style>
</head>
<body>

<span class="dust" style="top:22%;left:16%;animation-delay:0s;"></span>
<span class="dust" style="top:34%;left:42%;animation-delay:1.2s;"></span>
<span class="dust" style="bottom:28%;left:24%;animation-delay:2.1s;"></span>
<span class="dust" style="top:26%;right:22%;animation-delay:0.8s;"></span>
<span class="dust" style="bottom:22%;right:28%;animation-delay:1.8s;"></span>

<div class="corner-badge">COCO GOLD &bull; {{ mode|upper }}</div>

<div class="top-controls">
    <div class="color-dots" title="Lamp Glow Color">
        <button type="button" class="color-dot active" style="background:#38bdf8;" onclick="setBeamColor('56, 189, 248', '#bae6fd', this)" aria-label="Cyan Light"></button>
        <button type="button" class="color-dot" style="background:#eab643;" onclick="setBeamColor('234, 182, 67', '#ffe28a', this)" aria-label="Gold Light"></button>
        <button type="button" class="color-dot" style="background:#46b873;" onclick="setBeamColor('70, 184, 115', '#a8f5c6', this)" aria-label="Emerald Light"></button>
        <button type="button" class="color-dot" style="background:#e8eef5;" onclick="setBeamColor('232, 238, 245', '#ffffff', this)" aria-label="White Light"></button>
    </div>
    <button type="button" class="pill-btn" id="themeToggle" onclick="toggleTheme()" aria-label="Toggle dark or light mode">
        <span id="themeIcon">☀️</span>
        <span id="themeLabel">Light Mode</span>
    </button>
</div>

<div class="stage">
    <div class="desk-floor"></div>

    <!-- MODERN DOME LAMP WITH HANGING PULL CORD -->
    <div class="lamp-zone">
        <div class="light-beam"></div>

        <svg class="lamp-svg" viewBox="0 0 220 380">
            <!-- Flat Circular Footer / Base -->
            <rect x="52" y="346" width="96" height="8" rx="4" fill="var(--lamp-stem)" />
            <rect x="66" y="341" width="68" height="6" rx="3" fill="var(--lamp-dome)" />

            <!-- Straight Vertical Stem -->
            <rect x="96" y="132" width="8" height="212" rx="4" fill="var(--lamp-stem)" />

            <!-- Hanging Pull Chain & Pill Bob -->
            <g class="pull-cord-group" id="pullCord" onclick="toggleLamp()" role="button" tabindex="0" aria-label="Pull lamp cord">
                <rect x="142" y="132" width="32" height="105" fill="transparent" />
                <line x1="158" y1="134" x2="158" y2="198" stroke="var(--lamp-cord)" stroke-width="2" />
                <rect class="pull-bob" x="153" y="198" width="10" height="18" rx="5" />
            </g>

            <!-- Glowing Bulb Under Dome -->
            <ellipse class="bulb-glow" cx="100" cy="135" rx="24" ry="12" />

            <!-- Sleek Curved Dome Hood -->
            <path d="M36 134 C36 86, 164 86, 164 134 Z" fill="var(--lamp-dome)" />
            <rect x="34" y="131" width="132" height="5" rx="2.5" fill="var(--lamp-stem)" />
        </svg>

        <div class="lamp-hint" id="lampHint" onclick="toggleLamp()">Pull the cord to turn ON</div>
    </div>

    <!-- LOGIN / REGISTER CARD -->
    <div class="auth-card" id="authCard">
        <div class="brand">
            <img class="logo-hero" src="{{ url_for('static', filename='images/coco_gold_logo.png') }}" alt="Coco Gold">
            <h1>Welcome Back</h1>
            <p>Sign in to Coco Gold Business Management System</p>
        </div>

        <div class="mode-tabs">
            <a href="/login" class="mode-tab {{ 'active' if mode == 'login' else '' }}">Sign In</a>
            <a href="/register" class="mode-tab {{ 'active' if mode == 'register' else '' }}">Sign Up</a>
        </div>

        {% if msg %}
            <div class="alert">{{ msg }}</div>
        {% endif %}

        {% if mode == 'login' %}
            <form method="POST" action="/login" id="loginForm">
                <label>Username or Email</label>
                <input type="text" name="identifier" placeholder="UserName or user@example.com" required>
                <label>Password</label>
                <input type="password" name="password" placeholder="Enter password" required>
                <button type="submit" class="submit-btn">Sign In &rarr;</button>
            </form>
            
        {% else %}
            <form method="POST" action="/register">
                <label>Full Name</label>
                <input type="text" name="full_name" placeholder="Enter full name" required>
                <label>Username</label>
                <input type="text" name="username" placeholder="Choose username" required>
                <label>Email Address</label>
                <input type="email" name="email" placeholder="Enter email" required>
                <label>Password</label>
                <input type="password" name="password" minlength="6" placeholder="Min 6 characters" required>
                <button type="submit" class="submit-btn">Create Account &rarr;</button>
            </form>
        {% endif %}
    </div>
</div>

<!-- POST-LOGIN BUSINESSMAN + BRIEFCASE STAGE -->
<div class="post-login-stage" id="postLoginStage" onclick="finishPostLoginNow()" title="Click anywhere to continue">
    <div class="post-scene">
        <div class="post-floor"></div>

        <div class="businessman-actor" id="businessmanActor" aria-hidden="true">
            <svg viewBox="0 0 112 186">
                <g class="bm-leg-b">
                    <rect x="49" y="114" width="11" height="54" rx="5" fill="var(--suit-dark)" />
                    <path d="M47 166 h17 a4 4 0 0 1 4 4 v4 h-21 z" fill="#111111" />
                </g>
                <g class="bm-leg-a">
                    <rect x="52" y="114" width="11" height="54" rx="5" fill="var(--suit-main)" />
                    <path d="M50 166 h17 a4 4 0 0 1 4 4 v4 h-21 z" fill="#1b1b1b" />
                </g>
                <g class="bm-body-group">
                    <g class="bm-arm-free">
                        <rect x="46" y="62" width="10" height="44" rx="5" fill="var(--suit-dark)" />
                        <circle cx="51" cy="108" r="4.5" fill="var(--skin-color)" />
                    </g>
                    <path d="M40 60 C40 54, 72 54, 72 60 L75 118 L38 118 Z" fill="var(--suit-main)" />
                    <polygon points="50,57 62,57 56,82" fill="var(--shirt-color)" />
                    <polygon points="54.5,60 57.5,60 59,80 56,85 53,80" fill="var(--tie-color)" />
                    <rect x="52" y="45" width="8" height="11" rx="3" fill="var(--skin-color)" />
                    <circle cx="57" cy="33" r="14" fill="var(--skin-color)" />
                    <path d="M43 31 C43 18, 71 18, 71 30 C67 24, 49 24, 43 31 Z" fill="#1e1b18" />
                    <g class="bm-arm-case">
                        <rect x="54" y="62" width="11" height="46" rx="5" fill="var(--suit-main)" />
                        <circle cx="60" cy="110" r="5" fill="var(--skin-color)" />
                    </g>
                </g>
            </svg>
        </div>

        <div class="suitcase-actor" id="suitcaseActor" aria-hidden="true">
            <div class="case-glow"></div>
            <svg viewBox="0 0 96 68">
                <rect x="10" y="20" width="76" height="40" rx="5" fill="#ffd066" />
                <rect x="8" y="26" width="80" height="36" rx="6" fill="var(--case-body)" stroke="var(--case-trim)" stroke-width="2" />
                <path d="M8 54 v8 h8 M88 54 v8 h-8" stroke="var(--case-trim)" stroke-width="3" fill="none" />
                <g class="case-lid-group">
                    <path d="M36 16 v-6 a4 4 0 0 1 4 -4 h16 a4 4 0 0 1 4 4 v6" fill="none" stroke="var(--case-trim)" stroke-width="3.5" />
                    <rect x="8" y="16" width="80" height="14" rx="5" fill="var(--case-lid)" stroke="var(--case-trim)" stroke-width="2" />
                    <rect x="26" y="24" width="8" height="7" rx="1.5" fill="var(--case-trim)" />
                    <rect x="62" y="24" width="8" height="7" rx="1.5" fill="var(--case-trim)" />
                </g>
            </svg>
        </div>

        <div class="post-caption" id="postCaption">Login successful — unlocking Coco Gold workspace...</div>
    </div>
</div>

<script>
    function syncThemeButton() {
        const isDark = document.documentElement.getAttribute("data-theme") === "dark";
        document.getElementById("themeIcon").textContent = isDark ? "☀️" : "🌙";
        document.getElementById("themeLabel").textContent = isDark ? "Light Mode" : "Dark Mode";
    }

    function toggleTheme() {
        const current = document.documentElement.getAttribute("data-theme") || "dark";
        const next = current === "dark" ? "light" : "dark";
        document.documentElement.setAttribute("data-theme", next);
        localStorage.setItem("coco_gold_theme", next);
        syncThemeButton();
    }
    syncThemeButton();

    function setBeamColor(rgb, bulbHex, btn) {
        document.documentElement.style.setProperty("--beam-rgb", rgb);
        document.documentElement.style.setProperty("--bulb-color", bulbHex);
        document.querySelectorAll(".color-dot").forEach((d) => d.classList.remove("active"));
        if (btn) btn.classList.add("active");
    }

    function playSwitchClick() {
        try {
            const AudioCtx = window.AudioContext || window.webkitAudioContext;
            const ctx = new AudioCtx();
            const osc = ctx.createOscillator();
            const gain = ctx.createGain();
            osc.type = "triangle";
            osc.frequency.setValueAtTime(620, ctx.currentTime);
            osc.frequency.exponentialRampToValueAtTime(140, ctx.currentTime + 0.045);
            gain.gain.setValueAtTime(0.18, ctx.currentTime);
            gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.05);
            osc.connect(gain);
            gain.connect(ctx.destination);
            osc.start();
            osc.stop(ctx.currentTime + 0.055);
        } catch (e) {}
    }

    const pullCord = document.getElementById("pullCord");
    const lampHint = document.getElementById("lampHint");
    let flashTimer = null;

    function triggerBulbFlash() {
        document.body.classList.remove("flashing");
        void document.body.offsetWidth;
        document.body.classList.add("flashing");
        clearTimeout(flashTimer);
        flashTimer = setTimeout(() => {
            document.body.classList.remove("flashing");
        }, 450);
    }

    function setLampState(isOn, withFlash = false) {
        document.body.classList.toggle("lamp-on", isOn);
        lampHint.textContent = isOn
            ? "Pull the cord to turn OFF"
            : "Pull the cord to turn ON";
        if (isOn && withFlash) {
            triggerBulbFlash();
        }
    }

    function toggleLamp() {
        playSwitchClick();
        pullCord.classList.remove("pulling");
        void pullCord.offsetWidth;
        pullCord.classList.add("pulling");

        const nextState = !document.body.classList.contains("lamp-on");
        setLampState(nextState, nextState);
    }

    pullCord.addEventListener("keydown", function(e) {
        if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            toggleLamp();
        }
    });

    const hasAlert = {{ 'true' if msg else 'false' }};
    const isRegisterMode = {{ 'true' if mode == 'register' else 'false' }};
    if (hasAlert || isRegisterMode) {
        setLampState(true, true);
    } else {
        setLampState(false, false);
    }

    // Post-login businessman & briefcase animation
    const postStage = document.getElementById("postLoginStage");
    const businessman = document.getElementById("businessmanActor");
    const suitcase = document.getElementById("suitcaseActor");
    const postCaption = document.getElementById("postCaption");
    const loginForm = document.getElementById("loginForm");
    let postTimers = [];
    let isSubmittingAfterAnim = false;

    function clearPostTimers() {
        postTimers.forEach((t) => clearTimeout(t));
        postTimers = [];
    }

    function finishPostLoginNow() {
        clearPostTimers();
        postStage.classList.add("hidden");
        if (loginForm && !isSubmittingAfterAnim) {
            isSubmittingAfterAnim = true;
            loginForm.submit();
        }
    }

    function playPostLoginAnimation(onComplete) {
        clearPostTimers();
        postStage.classList.remove("hidden");
        postStage.classList.add("active");
        businessman.className = "businessman-actor";
        suitcase.className = "suitcase-actor";
        postCaption.textContent = "Login successful — arriving with Coco Gold briefcase...";

        postTimers.push(setTimeout(() => {
            businessman.classList.add("walking", "at-center");
            suitcase.classList.add("carried-center");
        }, 60));

        postTimers.push(setTimeout(() => {
            businessman.classList.remove("walking");
            businessman.classList.add("bending");
            suitcase.classList.add("on-floor");
            postCaption.textContent = "Setting down the briefcase...";
        }, 1680));

        postTimers.push(setTimeout(() => {
            businessman.classList.remove("bending");
            businessman.classList.add("step-back", "waving");
            suitcase.classList.add("opened");
            postCaption.textContent = "Opening Coco Gold system...";
        }, 2160));

        postTimers.push(setTimeout(() => {
            businessman.classList.add("fade-away");
            suitcase.classList.add("expanding");
            postCaption.textContent = "Entering dashboard...";
        }, 2760));

        postTimers.push(setTimeout(() => {
            postStage.classList.add("hidden");
            if (typeof onComplete === "function") onComplete();
        }, 3320));
    }

    if (loginForm) {
        loginForm.addEventListener("submit", function(e) {
            if (isSubmittingAfterAnim) return;
            if (!loginForm.checkValidity()) return;
            e.preventDefault();
            isSubmittingAfterAnim = true;
            playPostLoginAnimation(() => {
                loginForm.submit();
            });
        });
    }

    {% if play_post_login_anim %}
    playPostLoginAnimation();
    {% endif %}
</script>
</body>
</html>
"""


# ---------------------------------------------------------
# MAIN SYSTEM TEMPLATE (ONE-BY-ONE PIE CHART + COLOR HIGHLIGHTS)
# ---------------------------------------------------------
APP_TEMPLATE = """
<!DOCTYPE html>
<html lang="en" data-theme="light">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Coco Gold — Business Management System</title>
    <script>
        (function() {
            const saved = localStorage.getItem("coco_gold_theme") || "light";
            document.documentElement.setAttribute("data-theme", saved);
        })();
    </script>
    <style>
        @keyframes fadeSlideUp {
            from { opacity: 0; transform: translateY(14px); }
            to { opacity: 1; transform: translateY(0); }
        }
        @keyframes alertDrop {
            from { opacity: 0; transform: translateY(-8px); }
            to { opacity: 1; transform: translateY(0); }
        }
        @keyframes accentBarPulse {
            0%, 100% { filter: brightness(1); }
            50% { filter: brightness(1.18); }
        }
        @keyframes legendPop {
            from { opacity: 0; transform: translateY(8px) scale(0.98); }
            to { opacity: 1; transform: translateY(0) scale(1); }
        }
        @keyframes doorSwingOpen {
            0% { transform: perspective(500px) rotateY(0deg); }
            100% { transform: perspective(500px) rotateY(-78deg); }
        }
        @keyframes manFallThroughDoor {
            0% {
                transform: translate(0px, 0px) rotate(0deg);
                opacity: 1;
            }
            45% {
                transform: translate(42px, 14px) rotate(48deg);
                opacity: 1;
            }
            100% {
                transform: translate(78px, 130px) rotate(105deg);
                opacity: 0;
            }
        }
        :root {
            --primary: #2d5a27;
            --primary-dark: #1f401b;
            --gold: #c8962e;
            --gold-bright: #eab643;
            --accent-emerald: #2e8b57;
            --accent-amber: #d9822b;
            --accent-teal: #207a78;
            --bg: #f4f6f4;
            --nav-bg: #ffffff;
            --card: #ffffff;
            --card-hover-border: #c8962e;
            --text: #222222;
            --muted: #666666;
            --border: #dcdcdc;
            --table-head: #f7faf7;
            --row-hover: #fdf7e7;
            --row-line: #eeeeee;
            --dash-line: #e5e5e5;
            --track-bg: #e7ede7;
            --legend-bg: #f8faf8;
            --badge-bg: #e3f4e8;
            --badge-text: #1b5e32;
            --badge-gold-bg: #fdf0cc;
            --badge-gold-text: #875d06;
            --alert-bg: #fff3cd;
            --alert-text: #856404;
            --alert-border: #ffeeba;
            --shadow: 0 2px 8px rgba(0, 0, 0, 0.05);
            --shadow-hover: 0 12px 26px rgba(200, 150, 46, 0.18);
            --ease-smooth: cubic-bezier(0.22, 1, 0.36, 1);
        }

        [data-theme="dark"] {
            --primary: #3d7a34;
            --primary-dark: #285621;
            --gold: #eab643;
            --gold-bright: #ffd066;
            --accent-emerald: #46b873;
            --accent-amber: #f29d38;
            --accent-teal: #38b2ac;
            --bg: #0c140e;
            --nav-bg: #121f15;
            --card: #16261a;
            --card-hover-border: #eab643;
            --text: #edf4ed;
            --muted: #9eb29d;
            --border: #283d2c;
            --table-head: #1c3121;
            --row-hover: #24361d;
            --row-line: #233827;
            --dash-line: #273d2b;
            --track-bg: #223526;
            --legend-bg: #1c3021;
            --badge-bg: rgba(70, 184, 115, 0.22);
            --badge-text: #8ef0b4;
            --badge-gold-bg: rgba(234, 182, 67, 0.24);
            --badge-gold-text: #ffd675;
            --alert-bg: rgba(92, 66, 10, 0.65);
            --alert-text: #ffe5a3;
            --alert-border: rgba(234, 182, 67, 0.35);
            --shadow: 0 4px 14px rgba(0, 0, 0, 0.35);
            --shadow-hover: 0 14px 28px rgba(234, 182, 67, 0.16);
        }

        * { box-sizing: border-box; font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; }
        body {
            margin: 0;
            background: var(--bg);
            color: var(--text);
            transition: background-color 0.35s var(--ease-smooth), color 0.3s ease;
        }
        header {
            background: linear-gradient(135deg, #163013, #2d5a27);
            color: #ffffff;
            padding: 14px 28px;
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-wrap: wrap;
            gap: 12px;
            border-bottom: 4px solid var(--gold);
        }
        .brand-header {
            display: flex;
            align-items: center;
            gap: 14px;
        }
        .logo-header {
            height: 52px;
            width: auto;
            max-width: 132px;
            object-fit: contain;
            background: #f8f5e8;
            border: 1.5px solid var(--gold-bright);
            border-radius: 8px;
            padding: 3px 6px;
            transition: transform 0.22s var(--ease-out);
        }
        .logo-header:hover { transform: scale(1.04); }
        header h1 { margin: 0; font-size: 20px; }
        header .sub { font-size: 12px; color: #e8d8b0; margin-top: 2px; }
        .user-bar { display: flex; align-items: center; gap: 10px; font-size: 13px; flex-wrap: wrap; }
        
        .theme-btn,
    .logout-btn {
        background: rgba(255, 255, 255, 0.16);
        color: #ffffff;
        border: 1px solid rgba(255, 255, 255, 0.35);
        padding: 6px 12px;
        border-radius: 6px;
        text-decoration: none;
        font-weight: 600;
        font-size: 12.5px;
        cursor: pointer;
        display: inline-flex;
        align-items: center;
        gap: 6px;
        transition: background-color 0.2s ease, transform 0.16s ease, border-color 0.2s ease;
    }

    .theme-btn:hover,
    .logout-btn:hover {
        background: rgba(255, 255, 255, 0.28);
        border-color: var(--gold-bright, #eab643);
        transform: translateY(-1px);
    }

    .logout-btn {
        position: relative;
        overflow: hidden;
    }

    .cg-exit-stage {
        position: relative;
        width: 22px;
        height: 16px;
        display: inline-flex;
        align-items: center;
        justify-content: flex-end;
        flex-shrink: 0;
    }

    .cg-door-frame {
        width: 11px;
        height: 15px;
        border-radius: 3px 3px 1px 1px;
        background: rgba(234, 182, 67, 0.16);
        border: 1.4px solid var(--gold-bright, #eab643);
        position: relative;
        display: flex;
        align-items: center;
        justify-content: center;
    }

    .cg-door-leaf {
        width: 100%;
        height: 100%;
        border-radius: 2px 2px 1px 1px;
        background: linear-gradient(135deg, #5c3a18, #8c5824);
        transform-origin: right center;
        transition: transform 0.3s cubic-bezier(0.22, 1, 0.36, 1), opacity 0.22s ease;
    }

    .cg-runner {
        position: absolute;
        left: 0;
        bottom: 0;
        width: 13px;
        height: 15px;
        color: #ffffff;
        opacity: 0;
        transform: translateX(-3px);
        transition: transform 0.35s cubic-bezier(0.22, 1, 0.36, 1), opacity 0.2s ease;
        pointer-events: none;
    }

    .logout-btn:hover .cg-door-leaf,
    .logout-btn.exiting .cg-door-leaf {
        transform: perspective(60px) rotateY(-68deg);
    }

    .logout-btn:hover .cg-runner {
        opacity: 1;
        transform: translateX(2px);
    }

    .logout-btn.exiting .cg-runner {
        opacity: 1;
        transform: translateX(10px) scale(0.85);
    }
        nav {
            background: var(--nav-bg);
            padding: 10px 28px;
            border-bottom: 1px solid var(--border);
            display: flex;
            flex-wrap: wrap;
            gap: 8px;
            transition: background-color 0.35s ease, border-color 0.35s ease;
        }
        nav a {
            text-decoration: none;
            color: var(--text);
            font-weight: 600;
            font-size: 13.5px;
            padding: 7px 13px;
            border-radius: 6px;
            transition: background-color 0.2s ease, color 0.2s ease, transform 0.16s ease, box-shadow 0.2s ease;
        }
        nav a:hover {
            background: var(--badge-gold-bg);
            color: var(--badge-gold-text);
            transform: translateY(-1px);
        }
        nav a.active {
            background: linear-gradient(135deg, var(--primary), var(--accent-emerald));
            color: #ffffff;
            box-shadow: 0 4px 12px rgba(46, 139, 87, 0.32);
        }

        .container {
            max-width: 1220px;
            margin: 22px auto;
            padding: 0 20px;
            animation: fadeSlideUp 0.4s var(--ease-smooth) both;
        }
        .grid-4 { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 16px; margin-bottom: 20px; }
        .grid-3 { display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 16px; margin-bottom: 20px; }
        .grid-2 { display: grid; grid-template-columns: 1fr 1.6fr; gap: 20px; align-items: start; }
        @media (max-width: 900px) { .grid-2 { grid-template-columns: 1fr; } }

        .card {
            position: relative;
            background: var(--card);
            border-radius: 10px;
            padding: 18px;
            box-shadow: var(--shadow);
            border: 1px solid var(--border);
            border-top: 3px solid var(--card-accent, var(--primary));
            overflow: hidden;
            margin-bottom: 20px;
            transition: transform 0.24s var(--ease-smooth), box-shadow 0.24s var(--ease-smooth), border-color 0.24s ease, background-color 0.35s ease;
        }
        .grid-4 .card, .grid-3 .card, .grid-2 .card { margin-bottom: 0; }
        .card:hover {
            transform: translateY(-4px);
            box-shadow: var(--shadow-hover);
            border-color: var(--card-hover-border);
            animation: accentBarPulse 1.8s ease-in-out infinite;
        }

        .grid-4 .card:nth-child(1) { --card-accent: var(--accent-emerald); }
        .grid-4 .card:nth-child(2) { --card-accent: var(--gold-bright); }
        .grid-4 .card:nth-child(3) { --card-accent: var(--accent-teal); }
        .grid-4 .card:nth-child(4) { --card-accent: var(--accent-amber); }

        .grid-3 .card:nth-child(1) { --card-accent: var(--gold-bright); }
        .grid-3 .card:nth-child(2) { --card-accent: var(--accent-teal); }
        .grid-3 .card:nth-child(3) { --card-accent: var(--accent-emerald); }

        /* One-by-One Pie Chart Styles */
        .pie-card { --card-accent: var(--gold-bright); }
        .pie-header-row {
            display: flex;
            justify-content: space-between;
            align-items: center;
            gap: 12px;
            border-bottom: 2px solid var(--row-line);
            padding-bottom: 8px;
            margin-bottom: 16px;
        }
        .pie-header-row h2 {
            margin: 0;
            border: none;
            padding: 0;
        }
        .replay-btn {
            background: var(--badge-gold-bg);
            color: var(--badge-gold-text);
            border: 1px solid var(--gold);
            border-radius: 6px;
            padding: 5px 11px;
            font-size: 12px;
            font-weight: 700;
            cursor: pointer;
            transition: transform 0.16s ease, filter 0.2s ease;
        }
        .replay-btn:hover { filter: brightness(1.06); transform: translateY(-1px); }

        .pie-layout {
            display: grid;
            grid-template-columns: 230px 1fr;
            gap: 24px;
            align-items: center;
        }
        @media (max-width: 720px) {
            .pie-layout { grid-template-columns: 1fr; justify-items: center; }
        }
        .pie-svg-wrap {
            position: relative;
            width: 210px;
            height: 210px;
            display: flex;
            align-items: center;
            justify-content: center;
        }
        .pie-svg-wrap svg {
            width: 210px;
            height: 210px;
            transform: rotate(-90deg);
            overflow: visible;
        }
        .pie-center-label {
            position: absolute;
            text-align: center;
            pointer-events: none;
        }
        .pie-center-val {
            font-size: 20px;
            font-weight: 800;
            color: var(--text);
            line-height: 1.1;
        }
        .pie-center-sub {
            font-size: 11px;
            color: var(--muted);
            margin-top: 3px;
            font-weight: 600;
        }
        .pie-legend {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
            gap: 12px;
            width: 100%;
        }
        .pie-legend-item {
            background: var(--legend-bg);
            border: 1px solid var(--border);
            border-radius: 8px;
            padding: 10px 12px;
            display: flex;
            align-items: center;
            gap: 10px;
            opacity: 0;
            transform: translateY(8px) scale(0.98);
        }
        .pie-legend-item.visible {
            animation: legendPop 0.38s var(--ease-smooth) forwards;
        }
        .pie-swatch {
            width: 14px;
            height: 14px;
            border-radius: 4px;
            flex-shrink: 0;
        }
        .pie-item-info { flex: 1; min-width: 0; }
        .pie-item-name { font-size: 13px; font-weight: 700; color: var(--text); }
        .pie-item-kg { font-size: 11.5px; color: var(--muted); margin-top: 2px; }
        .pie-item-pct { font-size: 15px; font-weight: 800; flex-shrink: 0; }

        .photo-wrap {
            overflow: hidden;
            border-radius: 7px;
            margin-bottom: 10px;
            border: 1px solid var(--border);
        }
        .photo-banner {
            width: 100%;
            height: 150px;
            object-fit: cover;
            display: block;
            transition: transform 0.45s var(--ease-smooth), filter 0.35s ease;
        }
        .card:hover .photo-banner {
            transform: scale(1.05);
            filter: saturate(1.12);
        }
        .photo-caption { font-size: 12px; color: var(--muted); margin: 0; }

        .kpi-title { font-size: 11.5px; text-transform: uppercase; color: var(--muted); font-weight: 700; }
        .kpi-value {
            font-size: 24px;
            font-weight: 700;
            margin-top: 6px;
            color: var(--card-accent, var(--text));
            transition: transform 0.22s var(--ease-out);
        }
        .card:hover .kpi-value { transform: translateX(3px); }
        .kpi-sub { font-size: 12px; color: var(--muted); margin-top: 4px; }

        h2 {
            margin-top: 0;
            font-size: 17px;
            color: var(--text);
            border-bottom: 2px solid var(--row-line);
            padding-bottom: 8px;
        }
        label { display: block; font-size: 13px; font-weight: 600; margin: 10px 0 4px; color: var(--text); }
        input, select, textarea {
            width: 100%;
            padding: 8px 10px;
            background: var(--bg);
            color: var(--text);
            border: 1px solid var(--border);
            border-radius: 6px;
            font-size: 14px;
            transition: border-color 0.2s ease, box-shadow 0.2s ease, background-color 0.3s ease;
        }
        input:focus, select:focus, textarea:focus {
            outline: none;
            border-color: var(--gold);
            box-shadow: 0 0 0 3px rgba(234, 182, 67, 0.24);
        }

        button[type="submit"] {
            margin-top: 14px;
            width: 100%;
            padding: 10px;
            background: linear-gradient(135deg, var(--primary), var(--accent-emerald));
            color: #ffffff;
            border: none;
            border-radius: 6px;
            font-size: 14px;
            font-weight: 600;
            cursor: pointer;
            transition: transform 0.16s ease, box-shadow 0.2s ease, filter 0.2s ease;
        }
        button[type="submit"]:hover {
            filter: brightness(1.08);
            transform: translateY(-1px);
            box-shadow: 0 6px 16px rgba(46, 139, 87, 0.28);
        }
        button[type="submit"]:active { transform: translateY(0) scale(0.99); }

        table { width: 100%; border-collapse: collapse; font-size: 13px; }
        th, td { text-align: left; padding: 9px 8px; border-bottom: 1px solid var(--row-line); }
        th { background: var(--table-head); color: var(--text); font-weight: 700; }
        tbody tr { transition: background-color 0.18s ease, transform 0.18s ease; }
        tbody tr:hover { background: var(--row-hover); }

        .badge {
            padding: 3px 8px;
            border-radius: 12px;
            font-size: 11px;
            font-weight: 700;
            background: var(--badge-bg);
            color: var(--badge-text);
            display: inline-block;
        }
        .badge-gold { background: var(--badge-gold-bg); color: var(--badge-gold-text); }

        .alert {
            background: var(--alert-bg);
            color: var(--alert-text);
            padding: 10px 14px;
            border-radius: 7px;
            margin-bottom: 16px;
            border: 1px solid var(--alert-border);
            font-size: 14px;
            animation: alertDrop 0.3s var(--ease-smooth) both;
        }

        .spec-list { list-style: none; padding: 0; margin: 0; font-size: 13.5px; }
        .spec-list li {
            padding: 6px 0;
            border-bottom: 1px dashed var(--dash-line);
            display: flex;
            justify-content: space-between;
        }
        .spec-list strong { color: var(--card-accent, var(--text)); }

        footer { text-align: center; padding: 20px; color: var(--muted); font-size: 12px; }

        @media (prefers-reduced-motion: reduce) {
            *, *::before, *::after { animation: none !important; transition: none !important; }
        }
    </style>
</head>
<body>



<header>
    <div class="brand-header">
        <img class="logo-header" src="{{ url_for('static', filename='images/coco_gold_logo.png') }}" alt="Coco Gold Logo">
        <div>
            <h1>COCO GOLD — BUSINESS MANAGEMENT SYSTEM</h1>
            <div class="sub">Owner: W.D. Isuru Nuwan Dhanushka &bull; Kandawala, Melsiripura, Sri Lanka</div>
        </div>
    </div>
    <div class="user-bar">
        <span>Signed in as <strong>{{ current_user.full_name }}</strong> ({{ current_user.role }})</span>
        <button type="button" class="theme-btn" id="themeToggle" onclick="toggleTheme()" aria-label="Toggle dark or light mode">
            <span id="themeIcon">🌙</span>
            <span id="themeLabel">Dark Mode</span>
        </button>

        <a href="/logout" class="logout-btn" id="cgLogoutBtn" onclick="triggerLogoutAnimation(event, this)">
    <span>Log Out</span>
    <span class="cg-exit-stage" aria-hidden="true">
        <svg class="cg-runner" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round">
            <circle cx="14" cy="4.5" r="2" fill="currentColor" stroke="none" />
            <path d="M12 8l-3 4 4 3-2 5" />
            <path d="M12 8l4 2 2-2" />
            <path d="M13 15l4 4" />
        </svg>
        <span class="cg-door-frame">
            <span class="cg-door-leaf"></span>
        </span>
    </a>
    </div>
</header>

<nav>
    <a href="/?tab=dashboard" class="{{ 'active' if tab == 'dashboard' else '' }}">Dashboard & Report Benchmarks</a>
    <a href="/?tab=purchases" class="{{ 'active' if tab == 'purchases' else '' }}">1. Raw Coconut Purchases</a>
    <a href="/?tab=drying" class="{{ 'active' if tab == 'drying' else '' }}">2. Tray Dehydrator & Koppara</a>
    <a href="/?tab=charcoal" class="{{ 'active' if tab == 'charcoal' else '' }}">3. Shell Charcoal</a>
    <a href="/?tab=sales" class="{{ 'active' if tab == 'sales' else '' }}">4. Sales (kg)</a>
    <a href="/?tab=contacts" class="{{ 'active' if tab == 'contacts' else '' }}">Suppliers & Buyers</a>
    <a href="/?tab=expenses" class="{{ 'active' if tab == 'expenses' else '' }}">Expenses</a>
    {% if current_user.role == 'Owner' %}
        <a href="/?tab=users" class="{{ 'active' if tab == 'users' else '' }}">Auth Users</a>
    {% endif %}
</nav>

<div class="container">
    {% if msg %}
        <div class="alert">{{ msg }}</div>
    {% endif %}

    <!-- LIVE STOCK BAR -->
    <div class="grid-4">
        <div class="card">
            <div class="kpi-title">Dehusked Coconut Stock</div>
            <div class="kpi-value">{{ metrics.raw_stock_kg }} kg</div>
            <div class="kpi-sub">Total Bought: {{ metrics.raw_bought }} kg</div>
        </div>
        <div class="card">
            <div class="kpi-title">Koppara Stock</div>
            <div class="kpi-value">{{ metrics.koppara_stock_kg }} kg</div>
            <div class="kpi-sub">Total Produced: {{ metrics.koppara_made }} kg</div>
        </div>
        <div class="card">
            <div class="kpi-title">Coconut Shells Available</div>
            <div class="kpi-value">{{ metrics.shells_stock_kg }} kg</div>
            <div class="kpi-sub">Ready for Charcoal Kiln</div>
        </div>
        <div class="card">
            <div class="kpi-title">Shell Charcoal Stock</div>
            <div class="kpi-value">{{ metrics.charcoal_stock_kg }} kg</div>
            <div class="kpi-sub">Total Produced: {{ metrics.charcoal_made }} kg</div>
        </div>
    </div>

    {% if tab == 'dashboard' %}
        <!-- ONE-BY-ONE PIE CHART -->
        <div class="card pie-card" id="pieChartCard">
            <div class="pie-header-row">
                <h2>Stock Percentage Pie Chart (One-by-One)</h2>
                <button type="button" class="replay-btn" id="replayPieBtn">Replay Pie</button>
            </div>
            <div class="pie-layout">
                <div class="pie-svg-wrap">
                    <svg viewBox="0 0 160 160" id="pieSvg">
                        <circle cx="80" cy="80" r="56" fill="none" stroke="var(--track-bg)" stroke-width="24" />
                        <g id="pieSlicesGroup"></g>
                    </svg>
                    <div class="pie-center-label">
                        <div class="pie-center-val">{{ metrics.total_stock_kg }}</div>
                        <div class="pie-center-sub">Total Stock kg</div>
                    </div>
                </div>
                <div class="pie-legend" id="pieLegend">
                    {% for s in metrics.pie_slices %}
                    <div class="pie-legend-item" data-pct="{{ s.pct }}" data-color="{{ s.color }}">
                        <span class="pie-swatch" style="background: {{ s.color }};"></span>
                        <div class="pie-item-info">
                            <div class="pie-item-name">{{ s.label }}</div>
                            <div class="pie-item-kg">{{ s.value }} {{ s.unit }}</div>
                        </div>
                        <div class="pie-item-pct" style="color: {{ s.color }};">0.0%</div>
                    </div>
                    {% endfor %}
                </div>
            </div>
        </div>

        <div class="grid-3">
            <div class="card">
                <h2>Koppara (Dried Kernel)</h2>
                <div class="photo-wrap">
                    <img class="photo-banner" src="{{ url_for('static', filename='images/koppara.jpg') }}" alt="Koppara dried coconut kernel">
                </div>
                <p class="photo-caption">Primary product dried and weighed by kilogram for wholesalers and traders.</p>
            </div>
            <div class="card">
                <h2>Coconut Shell Charcoal</h2>
                <div class="photo-wrap">
                    <img class="photo-banner" src="{{ url_for('static', filename='images/charcoal.jpg') }}" alt="Coconut shell charcoal">
                </div>
                <p class="photo-caption">Secondary product produced from separated coconut shells in a controlled area.</p>
            </div>
            <div class="card">
                <h2>50 kg Tray Dehydrator</h2>
                <div class="photo-wrap">
                    <img class="photo-banner" src="{{ url_for('static', filename='images/dehydrator.jpg') }}" alt="Tray dehydrator machine">
                </div>
                <p class="photo-caption">NC Engineering Basic Electrical Tray Dehydrator (6 kW, 10 trays, 30–80°C).</p>
            </div>
        </div>

        <div class="grid-4">
            <div class="card">
                <div class="kpi-title">Actual Sales Revenue</div>
                <div class="kpi-value">LKR {{ "{:,.2f}".format(metrics.total_sales_revenue) }}</div>
            </div>
            <div class="card">
                <div class="kpi-title">Actual Purchase Cost</div>
                <div class="kpi-value">LKR {{ "{:,.2f}".format(metrics.total_purchase_cost) }}</div>
            </div>
            <div class="card">
                <div class="kpi-title">Actual Other Expenses</div>
                <div class="kpi-value">LKR {{ "{:,.2f}".format(metrics.total_other_expenses) }}</div>
            </div>
            <div class="card">
                <div class="kpi-title">Actual Net Cashflow</div>
                <div class="kpi-value">LKR {{ "{:,.2f}".format(metrics.net_cashflow) }}</div>
            </div>
        </div>

        <div class="grid-3">
            <div class="card">
                <h2>Project Report Benchmarks</h2>
                <ul class="spec-list">
                    <li><span>Machinery (50kg Dehydrator)</span><strong>LKR {{ "{:,.2f}".format(metrics.machinery_investment) }}</strong></li>
                    <li><span>2-Hr Estimate Balance</span><strong>LKR {{ "{:,.2f}".format(metrics.est_2h_balance) }}</strong></li>
                    <li><span>3-Hr Estimate Balance</span><strong>LKR {{ "{:,.2f}".format(metrics.est_3h_balance) }}</strong></li>
                    <li><span>Sample Sales Line Total</span><strong>LKR 27,125.00</strong></li>
                </ul>
            </div>

            <div class="card">
                <h2>NC Engineering Dehydrator Specs</h2>
                <ul class="spec-list">
                    <li><span>Model & Capacity</span><strong>50 kg (~175 coconuts)</strong></li>
                    <li><span>Trays & Cabin</span><strong>10 Trays (3'x2') / 3'x2'x5'</strong></li>
                    <li><span>Heating & Fan</span><strong>6 kW Heater / 0.37 kW (10")</strong></li>
                    <li><span>Power & Temp</span><strong>230V Single Phase / 30–80°C</strong></li>
                </ul>
            </div>

            <div class="card">
                <h2>Owner & Project Summary</h2>
                <ul class="spec-list">
                    <li><span>Business</span><strong>COCO GOLD</strong></li>
                    <li><span>Owner</span><strong>W.D.I. Nuwan Dhanushka</strong></li>
                    <li><span>Location</span><strong>Kandawala, Melsiripura</strong></li>
                    <li><span>Contact</span><strong>+94 72 888 0405</strong></li>
                </ul>
            </div>
        </div>

        <div class="card">
            <h2>Recent Sales Transactions</h2>
            <table>
                <thead>
                    <tr><th>Date</th><th>Buyer</th><th>Product</th><th>Weight (kg)</th><th>Rate/kg</th><th>Total (LKR)</th><th>Status</th></tr>
                </thead>
                <tbody>
                    {% for s in recent_sales %}
                    <tr>
                        <td>{{ s.sale_date }}</td>
                        <td>{{ s.buyer_name or 'Walk-in Buyer' }}</td>
                        <td><span class="badge {{ 'badge-gold' if s.product == 'Koppara' else '' }}">{{ s.product }}</span></td>
                        <td>{{ s.weight_kg }} kg</td>
                        <td>{{ "{:,.2f}".format(s.rate_per_kg) }}</td>
                        <td><strong>{{ "{:,.2f}".format(s.total_amount) }}</strong></td>
                        <td>{{ s.payment_status }}</td>
                    </tr>
                    {% else %}
                    <tr><td colspan="7">No sales recorded yet.</td></tr>
                    {% endfor %}
                </tbody>
            </table>
        </div>

    {% elif tab == 'purchases' %}
        <div class="grid-2">
            <div class="card">
                <h2>Record Dehusked Coconut Purchase</h2>
                <form method="POST" action="/add_purchase">
                    <label>Purchase Date</label>
                    <input type="date" name="purchase_date" value="{{ today }}" required>
                    <label>Supplier</label>
                    <select name="supplier_id">
                        <option value="">-- Direct Supplier --</option>
                        {% for sup in suppliers %}
                            <option value="{{ sup.id }}">{{ sup.name }}</option>
                        {% endfor %}
                    </select>
                    <label>Dehusked Coconut Weight (kg)</label>
                    <input type="number" step="0.01" name="weight_kg" placeholder="e.g., 150" required>
                    <label>Rate per kg (LKR)</label>
                    <input type="number" step="0.01" name="rate_per_kg" placeholder="e.g., 100" required>
                    <label>Quality Notes</label>
                    <input type="text" name="quality_notes" placeholder="Maturity, husk/shell condition">
                    <button type="submit">Save Purchase</button>
                </form>
            </div>
            <div class="card">
                <h2>Dehusked Coconut Purchase Log</h2>
                <table>
                    <thead>
                        <tr><th>Date</th><th>Supplier</th><th>Weight (kg)</th><th>Rate/kg</th><th>Total (LKR)</th><th>By</th></tr>
                    </thead>
                    <tbody>
                        {% for p in purchases %}
                        <tr>
                            <td>{{ p.purchase_date }}</td>
                            <td>{{ p.supplier_name or 'Direct Supplier' }}</td>
                            <td>{{ p.weight_kg }} kg</td>
                            <td>{{ "{:,.2f}".format(p.rate_per_kg) }}</td>
                            <td><strong>{{ "{:,.2f}".format(p.total_cost) }}</strong></td>
                            <td>{{ p.recorded_by or '-' }}</td>
                        </tr>
                        {% endfor %}
                    </tbody>
                </table>
            </div>
        </div>

    {% elif tab == 'drying' %}
        <div class="grid-2">
            <div class="card">
                <h2>Log Tray Dehydrator & Koppara Batch</h2>
                <div class="photo-wrap">
                    <img class="photo-banner" src="{{ url_for('static', filename='images/dehydrator.jpg') }}" alt="Tray dehydrator machine">
                </div>
                <form method="POST" action="/add_drying">
                    <label>Batch Date</label>
                    <input type="date" name="batch_date" value="{{ today }}" required>
                    <label>Batch Code</label>
                    <input type="text" name="batch_code" value="KOP-{{ today.replace('-', '') }}" required>
                    <label>Machine</label>
                    <input type="text" name="machine_name" value="NC Engineering Tray Dehydrator (50 kg)">
                    <label>Dehusked Coconut Processed (kg)</label>
                    <input type="number" step="0.01" name="raw_coconut_used_kg" required>
                    <label>Koppara Produced (kg)</label>
                    <input type="number" step="0.01" name="koppara_produced_kg" required>
                    <label>Coconut Shells Recovered (kg)</label>
                    <input type="number" step="0.01" name="shells_recovered_kg" required>
                    <label>Drying Hours (e.g., 2 or 3 hours)</label>
                    <input type="number" step="0.5" name="run_hours" value="2">
                    <label>Temperature (°C, 30–80°C)</label>
                    <input type="number" step="1" name="temp_c" value="65">
                    <label>Notes</label>
                    <input type="text" name="notes">
                    <button type="submit">Save Drying Batch</button>
                </form>
            </div>
            <div class="card">
                <h2>Koppara Reference & Drying Batches</h2>
                <div class="photo-wrap">
                    <img class="photo-banner" src="{{ url_for('static', filename='images/koppara.jpg') }}" alt="Koppara dried coconut kernel">
                </div>
                <table>
                    <thead>
                        <tr><th>Date</th><th>Batch</th><th>Raw (kg)</th><th>Koppara (kg)</th><th>Shells (kg)</th><th>Hrs</th></tr>
                    </thead>
                    <tbody>
                        {% for d in drying_batches %}
                        <tr>
                            <td>{{ d.batch_date }}</td>
                            <td><strong>{{ d.batch_code }}</strong></td>
                            <td>{{ d.raw_coconut_used_kg }}</td>
                            <td>{{ d.koppara_produced_kg }}</td>
                            <td>{{ d.shells_recovered_kg }}</td>
                            <td>{{ d.run_hours }}h</td>
                        </tr>
                        {% endfor %}
                    </tbody>
                </table>
            </div>
        </div>

    {% elif tab == 'charcoal' %}
        <div class="grid-2">
            <div class="card">
                <h2>Log Coconut Shell Charcoal Batch</h2>
                <div class="photo-wrap">
                    <img class="photo-banner" src="{{ url_for('static', filename='images/charcoal.jpg') }}" alt="Coconut shell charcoal">
                </div>
                <form method="POST" action="/add_charcoal">
                    <label>Production Date</label>
                    <input type="date" name="batch_date" value="{{ today }}" required>
                    <label>Batch Code</label>
                    <input type="text" name="batch_code" value="CHR-{{ today.replace('-', '') }}" required>
                    <label>Coconut Shells Used (kg)</label>
                    <input type="number" step="0.01" name="shells_used_kg" required>
                    <label>Charcoal Produced (kg)</label>
                    <input type="number" step="0.01" name="charcoal_produced_kg" required>
                    <label>Fire & Environmental Safety Check</label>
                    <select name="safety_checked">
                        <option value="Yes">Yes - Controlled Area & Smoke/Ash Managed</option>
                        <option value="Pending">Pending Check</option>
                    </select>
                    <label>Notes</label>
                    <input type="text" name="notes">
                    <button type="submit">Save Charcoal Batch</button>
                </form>
            </div>
            <div class="card">
                <h2>Charcoal Production Log</h2>
                <table>
                    <thead>
                        <tr><th>Date</th><th>Batch</th><th>Shells (kg)</th><th>Charcoal (kg)</th><th>Safety</th></tr>
                    </thead>
                    <tbody>
                        {% for c in charcoal_batches %}
                        <tr>
                            <td>{{ c.batch_date }}</td>
                            <td><strong>{{ c.batch_code }}</strong></td>
                            <td>{{ c.shells_used_kg }}</td>
                            <td>{{ c.charcoal_produced_kg }}</td>
                            <td><span class="badge">{{ c.safety_checked }}</span></td>
                        </tr>
                        {% endfor %}
                    </tbody>
                </table>
            </div>
        </div>

    {% elif tab == 'sales' %}
        <div class="grid-2">
            <div class="card">
                <h2>Record Product Sale (by kg)</h2>
                <form method="POST" action="/add_sale">
                    <label>Sale Date</label>
                    <input type="date" name="sale_date" value="{{ today }}" required>
                    <label>Buyer</label>
                    <select name="buyer_id">
                        <option value="">-- Walk-in Buyer --</option>
                        {% for b in buyers %}
                            <option value="{{ b.id }}">{{ b.name }} ({{ b.buyer_type }})</option>
                        {% endfor %}
                    </select>
                    <label>Product</label>
                    <select name="product" required>
                        <option value="Koppara">Koppara (Available: {{ metrics.koppara_stock_kg }} kg)</option>
                        <option value="Charcoal">Charcoal (Available: {{ metrics.charcoal_stock_kg }} kg)</option>
                    </select>
                    <label>Weight Sold (kg)</label>
                    <input type="number" step="0.01" name="weight_kg" required>
                    <label>Rate per kg (LKR)</label>
                    <input type="number" step="0.01" name="rate_per_kg" required>
                    <label>Payment Status</label>
                    <select name="payment_status">
                        <option value="Paid">Paid</option>
                        <option value="Credit / Pending">Credit / Pending</option>
                    </select>
                    <button type="submit">Save Sale</button>
                </form>
            </div>
            <div class="card">
                <h2>Sales Ledger</h2>
                <table>
                    <thead>
                        <tr><th>Date</th><th>Buyer</th><th>Product</th><th>kg</th><th>Rate/kg</th><th>Total (LKR)</th><th>Status</th></tr>
                    </thead>
                    <tbody>
                        {% for s in recent_sales %}
                        <tr>
                            <td>{{ s.sale_date }}</td>
                            <td>{{ s.buyer_name or 'Walk-in Buyer' }}</td>
                            <td>{{ s.product }}</td>
                            <td>{{ s.weight_kg }}</td>
                            <td>{{ "{:,.2f}".format(s.rate_per_kg) }}</td>
                            <td><strong>{{ "{:,.2f}".format(s.total_amount) }}</strong></td>
                            <td>{{ s.payment_status }}</td>
                        </tr>
                        {% endfor %}
                    </tbody>
                </table>
            </div>
        </div>

    {% elif tab == 'contacts' %}
        <div class="grid-2">
            <div class="card">
                <h2>Add Supplier</h2>
                <form method="POST" action="/add_supplier">
                    <label>Supplier Name</label>
                    <input type="text" name="name" required>
                    <label>Phone</label>
                    <input type="text" name="phone">
                    <label>Address</label>
                    <input type="text" name="address">
                    <button type="submit">Add Supplier</button>
                </form>

                <h2 style="margin-top:24px;">Add Buyer</h2>
                <form method="POST" action="/add_buyer">
                    <label>Buyer Name</label>
                    <input type="text" name="name" required>
                    <label>Buyer Type</label>
                    <select name="buyer_type">
                        <option value="Wholesaler">Wholesaler</option>
                        <option value="Trader">Trader</option>
                        <option value="Retailer">Retailer</option>
                        <option value="Bulk Buyer">Bulk Buyer</option>
                    </select>
                    <label>Phone</label>
                    <input type="text" name="phone">
                    <label>Address</label>
                    <input type="text" name="address">
                    <button type="submit">Add Buyer</button>
                </form>
            </div>
            <div class="card">
                <h2>Suppliers</h2>
                <table>
                    <thead>
                        <tr><th>Name</th><th>Phone</th><th>Address</th></tr>
                    </thead>
                    <tbody>
                        {% for sup in suppliers %}
                        <tr><td>{{ sup.name }}</td><td>{{ sup.phone }}</td><td>{{ sup.address }}</td></tr>
                        {% endfor %}
                    </tbody>
                </table>

                <h2 style="margin-top:24px;">Buyers</h2>
                <table>
                    <thead>
                        <tr><th>Name</th><th>Type</th><th>Phone</th><th>Address</th></tr>
                    </thead>
                    <tbody>
                        {% for b in buyers %}
                        <tr><td>{{ b.name }}</td><td>{{ b.buyer_type }}</td><td>{{ b.phone }}</td><td>{{ b.address }}</td></tr>
                        {% endfor %}
                    </tbody>
                </table>
            </div>
        </div>

    {% elif tab == 'expenses' %}
        <div class="grid-2">
            <div class="card">
                <h2>Log Expense (Electricity, Labor, Transport, Machinery)</h2>
                <form method="POST" action="/add_expense">
                    <label>Date</label>
                    <input type="date" name="expense_date" value="{{ today }}" required>
                    <label>Category</label>
                    <select name="category">
                        <option value="Electricity (Dehydrator)">Electricity (Dehydrator)</option>
                        <option value="Labor">Labor</option>
                        <option value="Transport & Loading">Transport & Loading</option>
                        <option value="Machinery & Maintenance">Machinery & Maintenance</option>
                        <option value="Packaging & Safety">Packaging & Safety</option>
                    </select>
                    <label>Description</label>
                    <input type="text" name="description">
                    <label>Amount (LKR)</label>
                    <input type="number" step="0.01" name="amount" required>
                    <button type="submit">Save Expense</button>
                </form>
            </div>
            <div class="card">
                <h2>Expenses Log</h2>
                <table>
                    <thead>
                        <tr><th>Date</th><th>Category</th><th>Description</th><th>Amount (LKR)</th></tr>
                    </thead>
                    <tbody>
                        {% for e in expenses %}
                        <tr>
                            <td>{{ e.expense_date }}</td>
                            <td>{{ e.category }}</td>
                            <td>{{ e.description }}</td>
                            <td><strong>{{ "{:,.2f}".format(e.amount) }}</strong></td>
                        </tr>
                        {% endfor %}
                    </tbody>
                </table>
            </div>
        </div>

    {% elif tab == 'users' and current_user.role == 'Owner' %}
        <div class="grid-2">
            <div class="card">
                <h2>Create Staff / User Account</h2>
                <form method="POST" action="/admin/add_user">
                    <label>Full Name</label>
                    <input type="text" name="full_name" required>
                    <label>Username</label>
                    <input type="text" name="username" required>
                    <label>Email</label>
                    <input type="email" name="email" required>
                    <label>Role</label>
                    <select name="role">
                        <option value="Staff">Staff</option>
                        <option value="Owner">Owner</option>
                    </select>
                    <label>Password</label>
                    <input type="password" name="password" minlength="6" required>
                    <button type="submit">Create User</button>
                </form>
            </div>
            <div class="card">
                <h2>Registered System Users</h2>
                <table>
                    <thead>
                        <tr><th>Name</th><th>Username</th><th>Email</th><th>Role</th></tr>
                    </thead>
                    <tbody>
                        {% for u in users %}
                        <tr>
                            <td>{{ u.full_name }}</td>
                            <td>{{ u.username }}</td>
                            <td>{{ u.email }}</td>
                            <td><span class="badge">{{ u.role }}</span></td>
                        </tr>
                        {% endfor %}
                    </tbody>
                </table>
            </div>
        </div>
    {% endif %}
</div>

<footer>
    COCO GOLD &bull; W.D. Isuru Nuwan Dhanushka &bull; SQLite Database: {{ db_name }}
</footer>

<script>
    function syncThemeButton() {
        const isDark = document.documentElement.getAttribute("data-theme") === "dark";
        document.getElementById("themeIcon").textContent = isDark ? "☀️" : "🌙";
        document.getElementById("themeLabel").textContent = isDark ? "Light Mode" : "Dark Mode";
    }
    function toggleTheme() {
        const current = document.documentElement.getAttribute("data-theme") || "light";
        const next = current === "dark" ? "light" : "dark";
        document.documentElement.setAttribute("data-theme", next);
        localStorage.setItem("coco_gold_theme", next);
        syncThemeButton();
    }
    syncThemeButton();

   function triggerLogoutAnimation(e, el) {
        if (el.classList.contains("exiting")) return;
        e.preventDefault();
        const targetUrl = el.getAttribute("href");
        el.classList.add("exiting");
        setTimeout(() => {
            window.location.href = targetUrl;
        }, 420);
    }

    // One-by-one animated Pie Chart slices & percentage counters
    (function() {
        const slicesGroup = document.getElementById("pieSlicesGroup");
        const legendItems = Array.from(document.querySelectorAll("#pieLegend .pie-legend-item"));
        const replayBtn = document.getElementById("replayPieBtn");
        if (!slicesGroup || !legendItems.length) return;

        const radius = 56;
        const circumference = 2 * Math.PI * radius;
        let timers = [];

        function clearTimers() {
            timers.forEach((t) => clearTimeout(t));
            timers = [];
        }

        function runPieOneByOne() {
            clearTimers();
            slicesGroup.innerHTML = "";

            let cumulativePct = 0;
            const data = legendItems.map((item) => {
                const targetPct = parseFloat(item.getAttribute("data-pct")) || 0;
                const color = item.getAttribute("data-color");
                const startPct = cumulativePct;
                cumulativePct += targetPct;

                item.classList.remove("visible");
                const pctLabel = item.querySelector(".pie-item-pct");
                pctLabel.textContent = "0.0%";

                const circle = document.createElementNS("http://www.w3.org/2000/svg", "circle");
                const sliceLength = (targetPct / 100) * circumference;
                const offsetLength = -((startPct / 100) * circumference);

                circle.setAttribute("cx", "80");
                circle.setAttribute("cy", "80");
                circle.setAttribute("r", String(radius));
                circle.setAttribute("fill", "none");
                circle.setAttribute("stroke", color);
                circle.setAttribute("stroke-width", "24");
                circle.setAttribute("stroke-dasharray", `0 ${circumference}`);
                circle.setAttribute("stroke-dashoffset", String(offsetLength));
                circle.style.transition = "stroke-dasharray 0.75s cubic-bezier(0.22, 1, 0.36, 1)";
                slicesGroup.appendChild(circle);

                return { item, pctLabel, targetPct, circle, sliceLength };
            });

            data.forEach((entry, index) => {
                const delay = index * 620;
                const timer = setTimeout(() => {
                    entry.item.classList.add("visible");
                    requestAnimationFrame(() => {
                        entry.circle.setAttribute("stroke-dasharray", `${entry.sliceLength} ${circumference}`);
                    });

                    const duration = 720;
                    const startTime = performance.now();
                    function countUp(now) {
                        const progress = Math.min(1, (now - startTime) / duration);
                        const eased = 1 - Math.pow(1 - progress, 3);
                        entry.pctLabel.textContent = `${(entry.targetPct * eased).toFixed(1)}%`;
                        if (progress < 1) {
                            requestAnimationFrame(countUp);
                        } else {
                            entry.pctLabel.textContent = `${entry.targetPct.toFixed(1)}%`;
                        }
                    }
                    requestAnimationFrame(countUp);
                }, delay);
                timers.push(timer);
            });
        }

        if (replayBtn) {
            replayBtn.addEventListener("click", runPieOneByOne);
        }
        runPieOneByOne();
    })();
</script>
</body>
</html>
"""


# ---------------------------------------------------------
# AUTHENTICATION ROUTES
# ---------------------------------------------------------
@app.route("/login", methods=["GET", "POST"])
def login():
    msg = request.args.get("msg", "")
    if request.method == "POST":
        identifier = request.form["identifier"].strip()
        password = request.form["password"]

        with get_db() as conn:
            user = conn.execute(
                "SELECT * FROM users WHERE username = ? OR email = ?",
                (identifier, identifier),
            ).fetchone()

        if user and check_password_hash(user["password_hash"], password):
            session["user_id"] = user["id"]
            session["role"] = user["role"]
            next_url = request.args.get("next") or url_for("index")
            return redirect(next_url)
        msg = "Invalid username/email or password."

    return render_template_string(AUTH_TEMPLATE, mode="login", msg=msg)


@app.route("/register", methods=["GET", "POST"])
def register():
    msg = ""
    if request.method == "POST":
        full_name = request.form["full_name"].strip()
        username = request.form["username"].strip()
        email = request.form["email"].strip().lower()
        password = request.form["password"]

        try:
            with get_db() as conn:
                conn.execute(
                    """INSERT INTO users (full_name, username, email, role, password_hash, created_at)
                       VALUES (?, ?, ?, 'Staff', ?, ?)""",
                    (
                        full_name,
                        username,
                        email,
                        generate_password_hash(password),
                        datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    ),
                )
            return redirect(url_for("login", msg="Account created. Please sign in."))
        except sqlite3.IntegrityError:
            msg = "Username or email already exists."

    return render_template_string(AUTH_TEMPLATE, mode="register", msg=msg)


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login", msg="You have been logged out."))


# ---------------------------------------------------------
# PROTECTED BUSINESS ROUTES
# ---------------------------------------------------------
@app.route("/")
@login_required
def index():
    current_user = get_current_user()
    if not current_user:
        session.clear()
        return redirect(url_for("login"))

    tab = request.args.get("tab", "dashboard")
    msg = request.args.get("msg", "")
    today = datetime.now().strftime("%Y-%m-%d")
    metrics = get_summary_metrics()

    with get_db() as conn:
        suppliers = conn.execute("SELECT * FROM suppliers ORDER BY name").fetchall()
        buyers = conn.execute("SELECT * FROM buyers ORDER BY name").fetchall()
        purchases = conn.execute("""
            SELECT p.*, s.name AS supplier_name
            FROM purchases p LEFT JOIN suppliers s ON p.supplier_id = s.id
            ORDER BY p.id DESC LIMIT 30
        """).fetchall()
        drying_batches = conn.execute("SELECT * FROM drying_batches ORDER BY id DESC LIMIT 30").fetchall()
        charcoal_batches = conn.execute("SELECT * FROM charcoal_batches ORDER BY id DESC LIMIT 30").fetchall()
        recent_sales = conn.execute("""
            SELECT sa.*, b.name AS buyer_name
            FROM sales sa LEFT JOIN buyers b ON sa.buyer_id = b.id
            ORDER BY sa.id DESC LIMIT 30
        """).fetchall()
        expenses = conn.execute("SELECT * FROM expenses ORDER BY id DESC LIMIT 30").fetchall()
        users = conn.execute("SELECT id, full_name, username, email, role FROM users ORDER BY id").fetchall()

    return render_template_string(
        APP_TEMPLATE,
        current_user=current_user,
        tab=tab,
        msg=msg,
        today=today,
        metrics=metrics,
        suppliers=suppliers,
        buyers=buyers,
        purchases=purchases,
        drying_batches=drying_batches,
        charcoal_batches=charcoal_batches,
        recent_sales=recent_sales,
        expenses=expenses,
        users=users,
        db_name=DB_NAME,
    )


@app.route("/add_purchase", methods=["POST"])
@login_required
def add_purchase():
    user = get_current_user()
    weight = float(request.form["weight_kg"])
    rate = float(request.form["rate_per_kg"])
    total = round(weight * rate, 2)
    supplier_id = request.form.get("supplier_id") or None

    with get_db() as conn:
        conn.execute(
            """INSERT INTO purchases (purchase_date, supplier_id, weight_kg, rate_per_kg, total_cost, quality_notes, recorded_by)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                request.form["purchase_date"],
                supplier_id,
                weight,
                rate,
                total,
                request.form.get("quality_notes", ""),
                user["username"],
            ),
        )
    return redirect(url_for("index", tab="purchases", msg=f"Saved purchase of {weight} kg."))


@app.route("/add_drying", methods=["POST"])
@login_required
def add_drying():
    user = get_current_user()
    with get_db() as conn:
        conn.execute(
            """INSERT INTO drying_batches
               (batch_date, batch_code, machine_name, raw_coconut_used_kg, koppara_produced_kg, shells_recovered_kg, run_hours, temp_c, notes, recorded_by)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                request.form["batch_date"],
                request.form["batch_code"],
                request.form.get("machine_name", "NC Engineering Tray Dehydrator (50 kg)"),
                float(request.form["raw_coconut_used_kg"]),
                float(request.form["koppara_produced_kg"]),
                float(request.form["shells_recovered_kg"]),
                float(request.form.get("run_hours", 2.0)),
                float(request.form.get("temp_c", 65.0)),
                request.form.get("notes", ""),
                user["username"],
            ),
        )
    return redirect(url_for("index", tab="drying", msg="Drying batch recorded."))


@app.route("/add_charcoal", methods=["POST"])
@login_required
def add_charcoal():
    user = get_current_user()
    with get_db() as conn:
        conn.execute(
            """INSERT INTO charcoal_batches
               (batch_date, batch_code, shells_used_kg, charcoal_produced_kg, safety_checked, notes, recorded_by)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                request.form["batch_date"],
                request.form["batch_code"],
                float(request.form["shells_used_kg"]),
                float(request.form["charcoal_produced_kg"]),
                request.form.get("safety_checked", "Yes"),
                request.form.get("notes", ""),
                user["username"],
            ),
        )
    return redirect(url_for("index", tab="charcoal", msg="Charcoal batch recorded."))


@app.route("/add_sale", methods=["POST"])
@login_required
def add_sale():
    user = get_current_user()
    weight = float(request.form["weight_kg"])
    rate = float(request.form["rate_per_kg"])
    total = round(weight * rate, 2)
    buyer_id = request.form.get("buyer_id") or None

    with get_db() as conn:
        conn.execute(
            """INSERT INTO sales
               (sale_date, buyer_id, product, weight_kg, rate_per_kg, total_amount, payment_status, recorded_by)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                request.form["sale_date"],
                buyer_id,
                request.form["product"],
                weight,
                rate,
                total,
                request.form["payment_status"],
                user["username"],
            ),
        )
    return redirect(url_for("index", tab="sales", msg=f"Sale recorded: LKR {total:,.2f}."))


@app.route("/add_supplier", methods=["POST"])
@login_required
def add_supplier():
    with get_db() as conn:
        conn.execute(
            "INSERT INTO suppliers (name, phone, address) VALUES (?, ?, ?)",
            (request.form["name"], request.form.get("phone", ""), request.form.get("address", "")),
        )
    return redirect(url_for("index", tab="contacts", msg="Supplier added."))


@app.route("/add_buyer", methods=["POST"])
@login_required
def add_buyer():
    with get_db() as conn:
        conn.execute(
            "INSERT INTO buyers (name, buyer_type, phone, address) VALUES (?, ?, ?, ?)",
            (
                request.form["name"],
                request.form.get("buyer_type", "Wholesaler"),
                request.form.get("phone", ""),
                request.form.get("address", ""),
            ),
        )
    return redirect(url_for("index", tab="contacts", msg="Buyer added."))


@app.route("/add_expense", methods=["POST"])
@login_required
def add_expense():
    user = get_current_user()
    with get_db() as conn:
        conn.execute(
            "INSERT INTO expenses (expense_date, category, description, amount, recorded_by) VALUES (?, ?, ?, ?, ?)",
            (
                request.form["expense_date"],
                request.form["category"],
                request.form.get("description", ""),
                float(request.form["amount"]),
                user["username"],
            ),
        )
    return redirect(url_for("index", tab="expenses", msg="Expense recorded."))


@app.route("/admin/add_user", methods=["POST"])
@owner_required
def admin_add_user():
    try:
        with get_db() as conn:
            conn.execute(
                """INSERT INTO users (full_name, username, email, role, password_hash, created_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    request.form["full_name"].strip(),
                    request.form["username"].strip(),
                    request.form["email"].strip().lower(),
                    request.form.get("role", "Staff"),
                    generate_password_hash(request.form["password"]),
                    datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                ),
            )
        return redirect(url_for("index", tab="users", msg="New user account created."))
    except sqlite3.IntegrityError:
        return redirect(url_for("index", tab="users", msg="Username or email already exists."))


if __name__ == "__main__":
    init_db()
    app.run(debug=True)