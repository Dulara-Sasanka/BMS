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
                role TEXT NOT NULL DEFAULT 'Staff', -- 'Owner' or 'Staff'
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
                product TEXT NOT NULL, -- 'Koppara' or 'Charcoal'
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

        # Seed default Owner account from the Coco Gold Project Report if no users exist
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

    # Report benchmarks:
    # Machinery investment: NC Engineering 50kg Tray Dehydrator = LKR 425,000
    # Estimate 1 (2h): Sales value LKR 41,080 | First deduction LKR 15,000 | Daily electricity (54,017.50 / 30) = LKR 1,800.58 -> Balance LKR 24,279.42
    # Estimate 2 (3h): Sales value LKR 41,080 | First deduction LKR 15,000 | Daily electricity (90,792.50 / 30) = LKR 3,026.14 -> Balance LKR 23,053.86
    machinery_investment = 425000.00
    est_2h_balance = 41080.00 - 15000.00 - round(54017.50 / 30.0, 2)
    est_3h_balance = 41080.00 - 15000.00 - 3026.14

    return {
        "raw_stock_kg": round(raw_bought - raw_used, 2),
        "koppara_stock_kg": round(koppara_made - koppara_sold, 2),
        "shells_stock_kg": round(shells_recovered - shells_used, 2),
        "charcoal_stock_kg": round(charcoal_made - charcoal_sold, 2),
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
    }


# ---------------------------------------------------------
# AUTHENTICATION TEMPLATES
# ---------------------------------------------------------
AUTH_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Coco Gold — {{ mode|title }}</title>
    <style>
        * { box-sizing: border-box; font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; }
        body {
            margin: 0; min-height: 100vh;
            background: linear-gradient(135deg, #163013, #2d5a27);
            display: flex; align-items: center; justify-content: center; padding: 20px;
        }
        .auth-card {
            background: #ffffff; width: 100%; max-width: 440px; border-radius: 10px;
            padding: 28px; box-shadow: 0 12px 30px rgba(0,0,0,0.25); border-top: 5px solid #c8962e;
        }
        .brand { text-align: center; margin-bottom: 20px; }
        .brand h1 { margin: 0; font-size: 22px; color: #1f401b; }
        .brand p { margin: 4px 0 0; font-size: 12px; color: #666; }
        label { display: block; font-size: 13px; font-weight: 600; margin: 12px 0 5px; color: #222; }
        input, select {
            width: 100%; padding: 10px; border: 1px solid #ccc; border-radius: 6px; font-size: 14px;
        }
        button {
            margin-top: 18px; width: 100%; padding: 11px; background: #2d5a27; color: #fff;
            border: none; border-radius: 6px; font-size: 15px; font-weight: 600; cursor: pointer;
        }
        button:hover { background: #1f401b; }
        .alert {
            background: #fff3cd; color: #856404; border: 1px solid #ffeeba;
            padding: 10px 12px; border-radius: 6px; font-size: 13px; margin-bottom: 14px;
        }
        .switch-link { text-align: center; margin-top: 16px; font-size: 13px; color: #555; }
        .switch-link a { color: #2d5a27; font-weight: 700; text-decoration: none; }
        .hint-box {
            margin-top: 16px; background: #f5f8f5; border: 1px solid #dce6dc;
            padding: 10px 12px; border-radius: 6px; font-size: 12px; color: #333;
        }
    </style>
</head>
<body>
<div class="auth-card">
    <div class="brand">
        <h1>COCO GOLD</h1>
        <p>Koppara & Coconut Shell Charcoal Management System</p>
    </div>

    {% if msg %}
        <div class="alert">{{ msg }}</div>
    {% endif %}

    {% if mode == 'login' %}
        <form method="POST" action="/login">
            <label>Username or Email</label>
            <input type="text" name="identifier" placeholder="admin or nd8888934@gmail.com" required>
            <label>Password</label>
            <input type="password" name="password" placeholder="Enter password" required>
            <button type="submit">Sign In</button>
        </form>
        <div class="switch-link">
            Need a staff account? <a href="/register">Register User</a>
        </div>
        <div class="hint-box">
            <strong>Owner Demo Account:</strong><br>
            Login: <code>nd8888934@gmail.com</code> (or <code>admin</code>)<br>
            Password: <code>CocoGold@2026</code>
        </div>
    {% else %}
        <form method="POST" action="/register">
            <label>Full Name</label>
            <input type="text" name="full_name" required>
            <label>Username</label>
            <input type="text" name="username" required>
            <label>Email Address</label>
            <input type="email" name="email" required>
            <label>Password</label>
            <input type="password" name="password" minlength="6" required>
            <button type="submit">Create Account</button>
        </form>
        <div class="switch-link">
            Already registered? <a href="/login">Back to Sign In</a>
        </div>
    {% endif %}
</div>
</body>
</html>
"""


# ---------------------------------------------------------
# MAIN SYSTEM TEMPLATE
# ---------------------------------------------------------
APP_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Coco Gold — Business Management System</title>
    <style>
        :root {
            --primary: #2d5a27;
            --primary-dark: #1f401b;
            --gold: #c8962e;
            --bg: #f4f6f4;
            --card: #ffffff;
            --text: #222222;
            --muted: #666666;
            --border: #dcdcdc;
        }
        * { box-sizing: border-box; font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; }
        body { margin: 0; background: var(--bg); color: var(--text); }
        header {
            background: linear-gradient(135deg, var(--primary-dark), var(--primary));
            color: white; padding: 16px 28px; display: flex; justify-content: space-between;
            align-items: center; flex-wrap: wrap; gap: 12px; border-bottom: 4px solid var(--gold);
        }
        header h1 { margin: 0; font-size: 21px; }
        header .sub { font-size: 12px; color: #e8d8b0; margin-top: 2px; }
        .user-bar { display: flex; align-items: center; gap: 12px; font-size: 13px; }
        .logout-btn {
            background: rgba(255,255,255,0.16); color: #fff; border: 1px solid rgba(255,255,255,0.35);
            padding: 6px 12px; border-radius: 5px; text-decoration: none; font-weight: 600;
        }
        .logout-btn:hover { background: rgba(255,255,255,0.28); }
        nav {
            background: #ffffff; padding: 10px 28px; border-bottom: 1px solid var(--border);
            display: flex; flex-wrap: wrap; gap: 8px;
        }
        nav a {
            text-decoration: none; color: var(--primary-dark); font-weight: 600; font-size: 13.5px;
            padding: 7px 13px; border-radius: 6px;
        }
        nav a:hover, nav a.active { background: var(--primary); color: white; }
        .container { max-width: 1220px; margin: 22px auto; padding: 0 20px; }
        .grid-4 { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 16px; margin-bottom: 20px; }
        .grid-3 { display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 16px; margin-bottom: 20px; }
        .grid-2 { display: grid; grid-template-columns: 1fr 1.6fr; gap: 20px; align-items: start; }
        @media (max-width: 900px) { .grid-2 { grid-template-columns: 1fr; } }
        .card {
            background: var(--card); border-radius: 8px; padding: 18px;
            box-shadow: 0 2px 6px rgba(0,0,0,0.06); border: 1px solid #e7ece7;
        }
        .kpi-title { font-size: 11.5px; text-transform: uppercase; color: var(--muted); font-weight: 700; }
        .kpi-value { font-size: 24px; font-weight: 700; margin-top: 6px; color: var(--primary-dark); }
        .kpi-sub { font-size: 12px; color: var(--muted); margin-top: 4px; }
        h2 { margin-top: 0; font-size: 17px; color: var(--primary-dark); border-bottom: 2px solid #efefef; padding-bottom: 8px; }
        label { display: block; font-size: 13px; font-weight: 600; margin: 10px 0 4px; }
        input, select, textarea {
            width: 100%; padding: 8px 10px; border: 1px solid var(--border); border-radius: 5px; font-size: 14px;
        }
        button {
            margin-top: 14px; width: 100%; padding: 10px; background: var(--primary); color: white;
            border: none; border-radius: 5px; font-size: 14px; font-weight: 600; cursor: pointer;
        }
        button:hover { background: var(--primary-dark); }
        table { width: 100%; border-collapse: collapse; font-size: 13px; }
        th, td { text-align: left; padding: 9px 8px; border-bottom: 1px solid #eee; }
        th { background: #f7faf7; color: var(--primary-dark); font-weight: 700; }
        .badge {
            padding: 3px 8px; border-radius: 12px; font-size: 11px; font-weight: 700;
            background: #e7f2e7; color: var(--primary-dark);
        }
        .badge-gold { background: #fdf2d6; color: #875d06; }
        .alert {
            background: #fff3cd; color: #856404; padding: 10px 14px; border-radius: 6px;
            margin-bottom: 16px; border: 1px solid #ffeeba; font-size: 14px;
        }
        .spec-list { list-style: none; padding: 0; margin: 0; font-size: 13.5px; }
        .spec-list li { padding: 6px 0; border-bottom: 1px dashed #e5e5e5; display: flex; justify-content: space-between; }
        footer { text-align: center; padding: 20px; color: var(--muted); font-size: 12px; }
    </style>
</head>
<body>

<header>
    <div>
        <h1>COCO GOLD — BUSINESS MANAGEMENT SYSTEM</h1>
        <div class="sub">Owner: W.D. Isuru Nuwan Dhanushka &bull; Kandawala, Melsiripura, Sri Lanka</div>
    </div>
    <div class="user-bar">
        <span>Signed in as <strong>{{ current_user.full_name }}</strong> ({{ current_user.role }})</span>
        <a class="logout-btn" href="/logout">Logout</a>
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
                    <li><span>Sample Sales Line Total</span><strong>LKR 41,080.00</strong></li>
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
                <tr><th>Date</th><th>Buyer</th><th>Product</th><th>Weight (kg)</th><th>Rate/kg</th><th>Total (LKR)</th><th>Status</th></tr>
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
                    <tr><th>Date</th><th>Supplier</th><th>Weight (kg)</th><th>Rate/kg</th><th>Total (LKR)</th><th>By</th></tr>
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
                </table>
            </div>
        </div>

    {% elif tab == 'drying' %}
        <div class="grid-2">
            <div class="card">
                <h2>Log Tray Dehydrator & Koppara Batch</h2>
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
                <h2>Drying & Koppara Batches</h2>
                <table>
                    <tr><th>Date</th><th>Batch</th><th>Raw (kg)</th><th>Koppara (kg)</th><th>Shells (kg)</th><th>Hrs</th></tr>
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
                </table>
            </div>
        </div>

    {% elif tab == 'charcoal' %}
        <div class="grid-2">
            <div class="card">
                <h2>Log Coconut Shell Charcoal Batch</h2>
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
                    <tr><th>Date</th><th>Batch</th><th>Shells (kg)</th><th>Charcoal (kg)</th><th>Safety</th></tr>
                    {% for c in charcoal_batches %}
                    <tr>
                        <td>{{ c.batch_date }}</td>
                        <td><strong>{{ c.batch_code }}</strong></td>
                        <td>{{ c.shells_used_kg }}</td>
                        <td>{{ c.charcoal_produced_kg }}</td>
                        <td><span class="badge">{{ c.safety_checked }}</span></td>
                    </tr>
                    {% endfor %}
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
                    <tr><th>Date</th><th>Buyer</th><th>Product</th><th>kg</th><th>Rate/kg</th><th>Total (LKR)</th><th>Status</th></tr>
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
                    <tr><th>Name</th><th>Phone</th><th>Address</th></tr>
                    {% for sup in suppliers %}
                    <tr><td>{{ sup.name }}</td><td>{{ sup.phone }}</td><td>{{ sup.address }}</td></tr>
                    {% endfor %}
                </table>

                <h2 style="margin-top:24px;">Buyers</h2>
                <table>
                    <tr><th>Name</th><th>Type</th><th>Phone</th><th>Address</th></tr>
                    {% for b in buyers %}
                    <tr><td>{{ b.name }}</td><td>{{ b.buyer_type }}</td><td>{{ b.phone }}</td><td>{{ b.address }}</td></tr>
                    {% endfor %}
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
                    <tr><th>Date</th><th>Category</th><th>Description</th><th>Amount (LKR)</th></tr>
                    {% for e in expenses %}
                    <tr>
                        <td>{{ e.expense_date }}</td>
                        <td>{{ e.category }}</td>
                        <td>{{ e.description }}</td>
                        <td><strong>{{ "{:,.2f}".format(e.amount) }}</strong></td>
                    </tr>
                    {% endfor %}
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
                    <tr><th>Name</th><th>Username</th><th>Email</th><th>Role</th></tr>
                    {% for u in users %}
                    <tr>
                        <td>{{ u.full_name }}</td>
                        <td>{{ u.username }}</td>
                        <td>{{ u.email }}</td>
                        <td><span class="badge">{{ u.role }}</span></td>
                    </tr>
                    {% endfor %}
                </table>
            </div>
        </div>
    {% endif %}
</div>

<footer>
    COCO GOLD &bull; W.D. Isuru Nuwan Dhanushka &bull; SQLite Database: {{ db_name }}
</footer>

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