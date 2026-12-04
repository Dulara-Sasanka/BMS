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
AUTH_TEMPLATE = """
<!DOCTYPE html>
<html lang="en" data-theme="light">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Coco Gold — {{ mode|title }}</title>
    <script>
        (function() {
            const saved = localStorage.getItem("coco_gold_theme") || "light";
            document.documentElement.setAttribute("data-theme", saved);
        })();
    </script>
    <style>
        :root {
            --bg-grad-start: #eaf2ea;
            --bg-grad-mid: #dce9dc;
            --bg-grad-end: #cfe0cf;
            --dot-color: rgba(45, 90, 39, 0.44);
            --dot-gold: rgba(200, 150, 46, 0.78);
            --dot-alert: rgba(217, 108, 38, 0.85);
            --runner-color: #1d3c19;
            --runner-accent: #c8962e;
            --runner-stress: #d96b27;
            --card-bg: rgba(255, 255, 255, 0.92);
            --card-border: rgba(45, 90, 39, 0.16);
            --card-shadow: 0 22px 50px rgba(20, 46, 17, 0.16);
            --text: #1b281a;
            --muted: #566654;
            --primary: #2d5a27;
            --primary-dark: #1d3c19;
            --gold: #c8962e;
            --gold-bright: #eab643;
            --logo-box-bg: #f7f4e8;
            --logo-box-border: rgba(200, 150, 46, 0.34);
            --input-bg: rgba(255, 255, 255, 0.95);
            --input-border: #c6d3c5;
            --hint-bg: rgba(235, 244, 235, 0.85);
            --hint-border: rgba(45, 90, 39, 0.16);
            --alert-bg: #fff4ce;
            --alert-text: #785506;
            --alert-border: #f5df96;
            --toggle-bg: rgba(255, 255, 255, 0.84);
            --toggle-border: rgba(45, 90, 39, 0.22);
            --ease-out: cubic-bezier(0.22, 1, 0.36, 1);
        }

        [data-theme="dark"] {
            --bg-grad-start: #0b150d;
            --bg-grad-mid: #102114;
            --bg-grad-end: #162b1a;
            --dot-color: rgba(122, 194, 108, 0.38);
            --dot-gold: rgba(234, 182, 67, 0.82);
            --dot-alert: rgba(255, 138, 61, 0.88);
            --runner-color: #eab643;
            --runner-accent: #68c159;
            --runner-stress: #ff8c42;
            --card-bg: rgba(18, 32, 21, 0.90);
            --card-border: rgba(234, 182, 67, 0.24);
            --card-shadow: 0 24px 56px rgba(0, 0, 0, 0.55);
            --text: #eef5ee;
            --muted: #9eb39d;
            --primary: #3e7d36;
            --primary-dark: #2c5e25;
            --gold: #eab643;
            --gold-bright: #ffd066;
            --logo-box-bg: #17271a;
            --logo-box-border: rgba(234, 182, 67, 0.35);
            --input-bg: rgba(11, 21, 13, 0.82);
            --input-border: #2b4430;
            --hint-bg: rgba(25, 45, 29, 0.78);
            --hint-border: rgba(234, 182, 67, 0.18);
            --alert-bg: rgba(88, 63, 10, 0.65);
            --alert-text: #ffe49e;
            --alert-border: rgba(234, 182, 67, 0.35);
            --toggle-bg: rgba(18, 32, 21, 0.85);
            --toggle-border: rgba(234, 182, 67, 0.28);
        }

        @keyframes goldSweep {
            0% { background-position: 0% 50%; }
            50% { background-position: 100% 50%; }
            100% { background-position: 0% 50%; }
        }
        @keyframes coverReveal {
            from { opacity: 0; transform: translateY(20px) scale(0.98); }
            to { opacity: 1; transform: translateY(0) scale(1); }
        }
        @keyframes staggerIn {
            from { opacity: 0; transform: translateY(10px); }
            to { opacity: 1; transform: translateY(0); }
        }
        @keyframes logoFloat {
            0%, 100% { transform: translateY(0px); }
            50% { transform: translateY(-4px); }
        }
        @keyframes legSwingA {
            0%, 100% { transform: rotate(36deg); }
            50% { transform: rotate(-36deg); }
        }
        @keyframes legSwingB {
            0%, 100% { transform: rotate(-36deg); }
            50% { transform: rotate(36deg); }
        }
        @keyframes armSwingA {
            0%, 100% { transform: rotate(-30deg); }
            50% { transform: rotate(30deg); }
        }
        @keyframes armSwingB {
            0%, 100% { transform: rotate(30deg); }
            50% { transform: translateY(-1px) rotate(-30deg); }
        }
        @keyframes bodyBob {
            0%, 100% { transform: translateY(0px) skewX(9deg); }
            50% { transform: translateY(-3px) skewX(11deg); }
        }
        @keyframes uneasyJitter {
            0%, 100% { transform: translate(0, 0) skewX(-12deg) rotate(-6deg); }
            25% { transform: translate(-2px, -2px) skewX(12deg) rotate(5deg); }
            50% { transform: translate(2px, 1px) skewX(-14deg) rotate(-7deg); }
            75% { transform: translate(-1px, 2px) skewX(10deg) rotate(4deg); }
        }
        @keyframes alertPop {
            from { opacity: 0; transform: translateY(-8px) scale(0.98); }
            to { opacity: 1; transform: translateY(0) scale(1); }
        }

        * { box-sizing: border-box; font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; }

        body {
            margin: 0;
            min-height: 100vh;
            background: linear-gradient(135deg, var(--bg-grad-start), var(--bg-grad-mid), var(--bg-grad-end));
            color: var(--text);
            display: flex;
            align-items: center;
            justify-content: center;
            padding: 24px;
            position: relative;
            overflow-x: hidden;
            transition: background 0.45s var(--ease-out), color 0.35s ease;
        }

        #dotsCanvas {
            position: fixed;
            inset: 0;
            width: 100%;
            height: 100%;
            pointer-events: none;
            z-index: 1;
        }

        .corner-badge {
            position: fixed;
            top: 18px;
            left: 18px;
            z-index: 15;
            font-size: 11.5px;
            font-weight: 700;
            letter-spacing: 0.5px;
            padding: 6px 12px;
            border-radius: 999px;
            background: var(--toggle-bg);
            color: var(--muted);
            border: 1px solid var(--toggle-border);
            backdrop-filter: blur(10px);
            pointer-events: none;
        }

        .running-man {
            position: fixed;
            left: 0;
            top: 0;
            width: 48px;
            height: 58px;
            z-index: 25;
            pointer-events: none;
            will-change: transform;
        }
        .running-man svg {
            width: 100%;
            height: 100%;
            overflow: visible;
        }
        .runner-torso {
            transform-origin: 24px 24px;
            animation: bodyBob 0.32s ease-in-out infinite;
        }
        .running-man.uncomfortable .runner-torso {
            animation: uneasyJitter 0.16s linear infinite;
        }
        .running-man.uncomfortable .leg-front,
        .running-man.uncomfortable .leg-back,
        .running-man.uncomfortable .arm-front,
        .running-man.uncomfortable .arm-back {
            animation-duration: 0.15s;
        }
        .stress-mark {
            opacity: 0;
            transition: opacity 0.18s ease;
        }
        .running-man.uncomfortable .stress-mark {
            opacity: 1;
        }
        .leg-front {
            transform-origin: 24px 31px;
            animation: legSwingA 0.32s ease-in-out infinite;
        }
        .leg-back {
            transform-origin: 24px 31px;
            animation: legSwingB 0.32s ease-in-out infinite;
        }
        .arm-front {
            transform-origin: 24px 20px;
            animation: armSwingA 0.32s ease-in-out infinite;
        }
        .arm-back {
            transform-origin: 24px 20px;
            animation: armSwingB 0.32s ease-in-out infinite;
        }

        .theme-switch {
            position: fixed;
            top: 18px;
            right: 18px;
            z-index: 20;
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
            box-shadow: 0 6px 20px rgba(0, 0, 0, 0.12);
            transition: transform 0.2s var(--ease-out), border-color 0.25s ease, background-color 0.3s ease;
        }
        .theme-switch:hover { transform: translateY(-2px); border-color: var(--gold); }
        .theme-switch:active { transform: scale(0.97); }

        .auth-card {
            position: relative;
            z-index: 10;
            background: var(--card-bg);
            backdrop-filter: blur(16px);
            width: 100%;
            max-width: 460px;
            border-radius: 16px;
            padding: 28px 28px;
            box-shadow: var(--card-shadow);
            border: 1px solid var(--card-border);
            overflow: hidden;
            animation: coverReveal 0.65s var(--ease-out) both;
            transition: background-color 0.35s ease, border-color 0.35s ease, box-shadow 0.35s ease;
        }

        .auth-card::before {
            content: "";
            position: absolute;
            top: 0; left: 0; right: 0;
            height: 4px;
            background: linear-gradient(90deg, var(--gold), var(--gold-bright), #68a357, var(--gold));
            background-size: 240% 100%;
            animation: goldSweep 5s linear infinite;
        }

        .brand {
            text-align: center;
            margin-bottom: 20px;
            animation: staggerIn 0.55s var(--ease-out) 0.08s both;
        }
        .logo-hero {
            width: 100%;
            max-height: 148px;
            object-fit: contain;
            background: var(--logo-box-bg);
            border: 1px solid var(--logo-box-border);
            border-radius: 12px;
            padding: 8px;
            margin-bottom: 12px;
            box-shadow: 0 8px 20px rgba(0, 0, 0, 0.08);
            animation: logoFloat 4.2s ease-in-out infinite;
            transition: transform 0.25s var(--ease-out), background-color 0.35s ease, border-color 0.35s ease;
        }
        .logo-hero:hover { transform: scale(1.02); }
        .brand h1 { margin: 0; font-size: 22px; letter-spacing: 0.7px; color: var(--text); }
        .brand p { margin: 4px 0 0; font-size: 12.5px; color: var(--muted); }

        .stagger-form > * {
            animation: staggerIn 0.5s var(--ease-out) both;
        }
        .stagger-form > *:nth-child(1) { animation-delay: 0.12s; }
        .stagger-form > *:nth-child(2) { animation-delay: 0.16s; }
        .stagger-form > *:nth-child(3) { animation-delay: 0.20s; }
        .stagger-form > *:nth-child(4) { animation-delay: 0.24s; }
        .stagger-form > *:nth-child(5) { animation-delay: 0.28s; }
        .stagger-form > *:nth-child(6) { animation-delay: 0.32s; }
        .stagger-form > *:nth-child(7) { animation-delay: 0.36s; }
        .stagger-form > *:nth-child(8) { animation-delay: 0.40s; }

        label { display: block; font-size: 13px; font-weight: 600; margin: 12px 0 5px; color: var(--text); }
        input, select {
            width: 100%;
            padding: 10px 12px;
            background: var(--input-bg);
            color: var(--text);
            border: 1px solid var(--input-border);
            border-radius: 8px;
            font-size: 14px;
            transition: border-color 0.22s ease, box-shadow 0.22s ease, background-color 0.3s ease;
        }
        input:focus, select:focus {
            outline: none;
            border-color: var(--gold);
            box-shadow: 0 0 0 3px rgba(200, 150, 46, 0.22);
        }

        .submit-btn {
            position: relative;
            margin-top: 20px;
            width: 100%;
            padding: 12px;
            background: linear-gradient(135deg, var(--primary), var(--primary-dark));
            color: #ffffff;
            border: none;
            border-radius: 8px;
            font-size: 15px;
            font-weight: 700;
            letter-spacing: 0.3px;
            cursor: pointer;
            overflow: hidden;
            transition: transform 0.2s var(--ease-out), box-shadow 0.25s ease;
        }
        .submit-btn::after {
            content: "";
            position: absolute;
            top: 0; left: -120%;
            width: 65%; height: 100%;
            background: linear-gradient(90deg, transparent, rgba(255, 255, 255, 0.28), transparent);
            transform: skewX(-22deg);
            transition: left 0.55s var(--ease-out);
        }
        .submit-btn:hover {
            transform: translateY(-2px);
            box-shadow: 0 10px 22px rgba(29, 60, 25, 0.32);
        }
        .submit-btn:hover::after { left: 140%; }
        .submit-btn:active { transform: translateY(0) scale(0.99); }

        .alert {
            background: var(--alert-bg);
            color: var(--alert-text);
            border: 1px solid var(--alert-border);
            padding: 10px 12px;
            border-radius: 8px;
            font-size: 13px;
            margin-bottom: 14px;
            animation: alertPop 0.35s var(--ease-out) both;
        }
        .switch-link {
            text-align: center;
            margin-top: 16px;
            font-size: 13px;
            color: var(--muted);
            animation: staggerIn 0.5s var(--ease-out) 0.36s both;
        }
        .switch-link a { color: var(--primary); font-weight: 700; text-decoration: none; transition: color 0.2s ease; }
        [data-theme="dark"] .switch-link a { color: var(--gold-bright); }
        .switch-link a:hover { text-decoration: underline; }

        .hint-box {
            margin-top: 16px;
            background: var(--hint-bg);
            border: 1px solid var(--hint-border);
            padding: 11px 13px;
            border-radius: 8px;
            font-size: 12px;
            color: var(--text);
            animation: staggerIn 0.5s var(--ease-out) 0.42s both;
            transition: background-color 0.35s ease, border-color 0.35s ease;
        }

        @media (prefers-reduced-motion: reduce) {
            *, *::before, *::after { animation: none !important; transition: none !important; }
        }
    </style>
</head>
<body>
<canvas id="dotsCanvas"></canvas>

<div class="corner-badge">COCO GOLD &bull; {{ mode|upper }}</div>

<div class="running-man" id="runningMan" aria-hidden="true">
    <svg viewBox="0 0 48 58">
        <g class="stress-mark">
            <path d="M36 4 L41 1 M39 8 L44 7" stroke="var(--runner-stress)" stroke-width="2.2" stroke-linecap="round" />
            <circle cx="11" cy="7" r="2.2" fill="var(--runner-stress)" />
        </g>
        <g class="runner-torso">
            <circle cx="25" cy="9" r="5.5" fill="var(--runner-color)" />
            <rect x="20" y="7" width="10.5" height="2.2" rx="1" fill="var(--runner-accent)" />
            <line x1="24" y1="15" x2="24" y2="31" stroke="var(--runner-color)" stroke-width="4.2" stroke-linecap="round" />
            <g class="arm-back">
                <line x1="24" y1="20" x2="15" y2="27" stroke="var(--runner-accent)" stroke-width="3.2" stroke-linecap="round" />
            </g>
            <g class="arm-front">
                <line x1="24" y1="20" x2="34" y2="25" stroke="var(--runner-color)" stroke-width="3.2" stroke-linecap="round" />
            </g>
            <g class="leg-back">
                <line x1="24" y1="31" x2="15" y2="45" stroke="var(--runner-accent)" stroke-width="3.6" stroke-linecap="round" />
                <line x1="15" y1="45" x2="10" y2="52" stroke="var(--runner-accent)" stroke-width="3.2" stroke-linecap="round" />
            </g>
            <g class="leg-front">
                <line x1="24" y1="31" x2="33" y2="43" stroke="var(--runner-color)" stroke-width="3.6" stroke-linecap="round" />
                <line x1="33" y1="43" x2="38" y2="51" stroke="var(--runner-color)" stroke-width="3.2" stroke-linecap="round" />
            </g>
        </g>
    </svg>
</div>

<button type="button" class="theme-switch" id="themeToggle" onclick="toggleTheme()" aria-label="Toggle dark or light mode">
    <span id="themeIcon">🌙</span>
    <span id="themeLabel">Dark Mode</span>
</button>

<div class="auth-card" id="authCard">
    <div class="brand">
        <img class="logo-hero" src="{{ url_for('static', filename='images/coco_gold_logo.png') }}" alt="Coco Gold — Pure Value from Nature">
        <h1>COCO GOLD</h1>
        <p>Koppara & Coconut Shell Charcoal Management System</p>
    </div>

    {% if msg %}
        <div class="alert">{{ msg }}</div>
    {% endif %}

    {% if mode == 'login' %}
        <form method="POST" action="/login" class="stagger-form">
            <label>Username or Email</label>
            <input type="text" name="identifier" placeholder="user or user@example.com" required>
            <label>Password</label>
            <input type="password" name="password" placeholder="Enter password" required>
            <button type="submit" class="submit-btn">Sign In</button>
        </form>
        <div class="switch-link">
            Need a staff account? <a href="/register">Register User</a>
        </div>
    {% else %}
        <form method="POST" action="/register" class="stagger-form">
            <label>Full Name</label>
            <input type="text" name="full_name" required>
            <label>Username</label>
            <input type="text" name="username" required>
            <label>Email Address</label>
            <input type="email" name="email" required>
            <label>Password</label>
            <input type="password" name="password" minlength="6" required>
            <button type="submit" class="submit-btn">Create Account</button>
        </form>
        <div class="switch-link">
            Already registered? <a href="/login">Back to Sign In</a>
        </div>
    {% endif %}
</div>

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

    const mouse = { x: -9999, y: -9999, active: false, movingTimer: null };
    window.addEventListener("mousemove", (e) => {
        mouse.x = e.clientX;
        mouse.y = e.clientY;
        mouse.active = true;
        clearTimeout(mouse.movingTimer);
        mouse.movingTimer = setTimeout(() => {
            mouse.active = false;
        }, 420);
    });
    window.addEventListener("mouseleave", () => {
        mouse.active = false;
    });

    (function() {
        const canvas = document.getElementById("dotsCanvas");
        const ctx = canvas.getContext("2d");
        let width = canvas.width = window.innerWidth;
        let height = canvas.height = window.innerHeight;

        window.addEventListener("resize", () => {
            width = canvas.width = window.innerWidth;
            height = canvas.height = window.innerHeight;
            dots.forEach((d) => {
                d.baseX = Math.random() * width;
                d.baseY = Math.random() * height;
            });
        });

        const dotCount = Math.min(150, Math.max(80, Math.floor((width * height) / 11000)));
        const dots = Array.from({ length: dotCount }, (_, i) => {
            const bx = Math.random() * width;
            const by = Math.random() * height;
            return {
                x: bx,
                y: by,
                baseX: bx,
                baseY: by,
                vx: 0,
                vy: 0,
                r: 2.2 + Math.random() * 2.6,
                gold: i % 5 === 0,
                phase: Math.random() * Math.PI * 2
            };
        });

        function animateDots() {
            ctx.clearRect(0, 0, width, height);
            const styles = getComputedStyle(document.documentElement);
            const normalFill = styles.getPropertyValue("--dot-color").trim();
            const goldFill = styles.getPropertyValue("--dot-gold").trim();
            const alertFill = styles.getPropertyValue("--dot-alert").trim();

            for (const d of dots) {
                d.phase += 0.02;
                const targetHomeX = d.baseX + Math.cos(d.phase) * 14;
                const targetHomeY = d.baseY + Math.sin(d.phase) * 14;

                let startled = false;
                if (mouse.active) {
                    const dx = d.x - mouse.x;
                    const dy = d.y - mouse.y;
                    const dist = Math.hypot(dx, dy) || 1;
                    const senseRadius = 125;
                    if (dist < senseRadius) {
                        startled = true;
                        const push = ((senseRadius - dist) / senseRadius) * 1.45;
                        d.vx += (dx / dist) * push;
                        d.vy += (dy / dist) * push;
                    }
                }

                d.vx += (targetHomeX - d.x) * 0.032;
                d.vy += (targetHomeY - d.y) * 0.032;
                d.vx *= 0.87;
                d.vy *= 0.87;

                d.x += d.vx;
                d.y += d.vy;

                ctx.beginPath();
                ctx.arc(d.x, d.y, d.r, 0, Math.PI * 2);
                ctx.fillStyle = startled ? alertFill : (d.gold ? goldFill : normalFill);
                ctx.fill();
            }

            requestAnimationFrame(animateDots);
        }
        animateDots();
    })();

    (function() {
        const runnerEl = document.getElementById("runningMan");
        const cardEl = document.getElementById("authCard");
        let x = 18;
        let y = 20;
        let vx = 0;
        let vy = 0;
        let settled = false;
        let facing = 1;

        function stepRunner() {
            const rect = cardEl.getBoundingClientRect();
            const homeX = Math.max(24, rect.left - 34);
            const homeY = Math.min(window.innerHeight - 84, rect.top + rect.height * 0.65);

            const dxMouse = x - mouse.x;
            const dyMouse = y - mouse.y;
            const distMouse = Math.hypot(dxMouse, dyMouse) || 1;
            const tooClose = mouse.active && distMouse < 155;

            if (tooClose) {
                runnerEl.classList.add("uncomfortable");
                settled = false;
                const fleeStrength = ((155 - distMouse) / 155) * 2.35;
                vx += (dxMouse / distMouse) * fleeStrength;
                vy += (dyMouse / distMouse) * fleeStrength;
            } else {
                runnerEl.classList.remove("uncomfortable");
                const toHomeX = homeX - x;
                const toHomeY = homeY - y;
                const distHome = Math.hypot(toHomeX, toHomeY);

                if (distHome > 6) {
                    settled = false;
                    vx += toHomeX * 0.018;
                    vy += toHomeY * 0.018;
                } else {
                    settled = true;
                }
            }

            vx *= 0.86;
            vy *= 0.86;
            x += vx;
            y += vy;

            x = Math.max(12, Math.min(window.innerWidth - 60, x));
            y = Math.max(12, Math.min(window.innerHeight - 70, y));

            if (Math.abs(vx) > 0.25) {
                facing = vx >= 0 ? 1 : -1;
            }

            const scale = settled && !tooClose ? 0.88 : 1.04;
            const opacity = settled && !tooClose ? 0.72 : 1;
            runnerEl.style.opacity = opacity;
            runnerEl.style.transform = `translate3d(${x}px, ${y}px, 0) scaleX(${facing}) scale(${scale})`;

            requestAnimationFrame(stepRunner);
        }
        requestAnimationFrame(stepRunner);
    })();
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
        .theme-btn, .logout-btn {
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
        .theme-btn:hover, .logout-btn:hover {
            background: rgba(255, 255, 255, 0.28);
            border-color: var(--gold-bright);
            transform: translateY(-1px);
        }

        .logout-overlay {
            position: fixed;
            inset: 0;
            z-index: 999;
            background: rgba(8, 16, 10, 0.78);
            backdrop-filter: blur(6px);
            display: none;
            align-items: center;
            justify-content: center;
            flex-direction: column;
            gap: 14px;
            color: #ffffff;
        }
        .logout-overlay.active { display: flex; }
        .door-stage {
            position: relative;
            width: 150px;
            height: 170px;
            display: flex;
            align-items: center;
            justify-content: center;
        }
        .door-frame {
            width: 84px;
            height: 136px;
            border: 4px solid var(--gold-bright);
            border-radius: 6px 6px 0 0;
            background: rgba(255, 255, 255, 0.08);
            position: relative;
            overflow: visible;
        }
        .door-leaf {
            width: 100%;
            height: 100%;
            background: linear-gradient(135deg, #5c3a18, #8c5824);
            border-radius: 4px 4px 0 0;
            transform-origin: left center;
            animation: doorSwingOpen 0.45s var(--ease-out) forwards;
            box-shadow: inset -2px 0 0 rgba(255, 255, 255, 0.15);
        }
        .falling-man {
            position: absolute;
            top: 22px;
            left: 34px;
            width: 44px;
            height: 54px;
            animation: manFallThroughDoor 1.05s cubic-bezier(0.36, 0, 0.66, -0.56) 0.18s forwards;
        }
        .logout-caption {
            font-size: 14px;
            font-weight: 700;
            letter-spacing: 0.4px;
            color: #f4e4b8;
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

<div class="logout-overlay" id="logoutOverlay" aria-hidden="true">
    <div class="door-stage">
        <div class="door-frame">
            <div class="door-leaf"></div>
        </div>
        <div class="falling-man">
            <svg viewBox="0 0 48 58">
                <circle cx="24" cy="9" r="5.5" fill="#ffd066" />
                <line x1="24" y1="15" x2="24" y2="31" stroke="#ffffff" stroke-width="4" stroke-linecap="round" />
                <line x1="24" y1="20" x2="12" y2="14" stroke="#ffd066" stroke-width="3.2" stroke-linecap="round" />
                <line x1="24" y1="20" x2="36" y2="15" stroke="#ffffff" stroke-width="3.2" stroke-linecap="round" />
                <line x1="24" y1="31" x2="16" y2="46" stroke="#ffffff" stroke-width="3.5" stroke-linecap="round" />
                <line x1="24" y1="31" x2="33" y2="45" stroke="#ffd066" stroke-width="3.5" stroke-linecap="round" />
            </svg>
        </div>
    </div>
    <div class="logout-caption">Signing out...</div>
</div>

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
        <a class="logout-btn" href="/logout" id="logoutBtn" onclick="triggerLogoutAnimation(event, this.href)">Logout</a>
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

    function triggerLogoutAnimation(event, logoutUrl) {
        event.preventDefault();
        const overlay = document.getElementById("logoutOverlay");
        overlay.classList.add("active");
        setTimeout(() => {
            window.location.href = logoutUrl;
        }, 1250);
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