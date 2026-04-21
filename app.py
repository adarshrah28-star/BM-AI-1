from flask import Flask, jsonify, request, after_this_request, session, redirect, url_for, render_template_string
import sqlite3
import json
import random
import math
from datetime import datetime, timedelta
import os
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = 'your-secret-key-change-this-in-production'  # Change this in production

@app.after_request
def add_cors(response):
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type"
    response.headers["Access-Control-Allow-Methods"] = "GET,POST,OPTIONS"
    return response

@app.before_request
def handle_options():
    if request.method == "OPTIONS":
        from flask import Response
        r = Response()
        r.headers["Access-Control-Allow-Origin"] = "*"
        r.headers["Access-Control-Allow-Headers"] = "Content-Type"
        r.headers["Access-Control-Allow-Methods"] = "GET,POST,OPTIONS"
        return r

DB_PATH = "business.db"

# ─── Database Setup ───────────────────────────────────────────────
def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    c = conn.cursor()

    c.executescript("""
    CREATE TABLE IF NOT EXISTS sales (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        date TEXT NOT NULL,
        product_id INTEGER,
        product_name TEXT,
        category TEXT,
        quantity INTEGER,
        unit_price REAL,
        revenue REAL,
        customer_id INTEGER,
        region TEXT
    );
    CREATE TABLE IF NOT EXISTS customers (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT,
        email TEXT,
        city TEXT,
        signup_date TEXT,
        total_orders INTEGER DEFAULT 0,
        total_spent REAL DEFAULT 0,
        last_purchase TEXT,
        segment TEXT DEFAULT 'new'
    );
    CREATE TABLE IF NOT EXISTS products (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT,
        category TEXT,
        sku TEXT,
        unit_price REAL,
        stock_quantity INTEGER,
        reorder_level INTEGER,
        supplier TEXT,
        last_restocked TEXT
    );
    CREATE TABLE IF NOT EXISTS forecasts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        date TEXT,
        predicted_revenue REAL,
        lower_bound REAL,
        upper_bound REAL,
        confidence REAL
    );
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        email TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        created_at TEXT NOT NULL,
        profile TEXT
    );
    """)
    conn.commit()

    # Check if already seeded
    row = c.execute("SELECT COUNT(*) FROM sales").fetchone()
    if row[0] > 0:
        conn.close()
        return

    seed_data(c)
    conn.commit()
    conn.close()

def seed_data(c):
    random.seed(42)

    products = [
        (1, "ProDesk Monitor 27\"", "Electronics", "ELC-001", 349.99, 82, 20, "TechSource Inc", "2024-11-01"),
        (2, "ErgoChair Pro", "Furniture", "FRN-002", 499.00, 34, 10, "OfficeWorld", "2024-10-15"),
        (3, "Wireless Keyboard Set", "Electronics", "ELC-003", 89.99, 145, 30, "TechSource Inc", "2024-11-10"),
        (4, "Standing Desk 60\"", "Furniture", "FRN-004", 699.00, 18, 8, "OfficeWorld", "2024-10-20"),
        (5, "Noise-Cancel Headphones", "Electronics", "ELC-005", 179.99, 91, 25, "AudioPro", "2024-11-05"),
        (6, "Laptop Cooling Pad", "Accessories", "ACC-006", 49.99, 200, 50, "GadgetHub", "2024-11-12"),
        (7, "4K Webcam Pro", "Electronics", "ELC-007", 129.99, 67, 20, "TechSource Inc", "2024-11-08"),
        (8, "USB-C Hub 10-in-1", "Accessories", "ACC-008", 59.99, 180, 40, "GadgetHub", "2024-11-14"),
        (9, "LED Desk Lamp Smart", "Accessories", "ACC-009", 79.99, 9, 25, "LightCo", "2024-09-30"),
        (10, "Office Chair Mat", "Furniture", "FRN-010", 39.99, 7, 15, "OfficeWorld", "2024-09-25"),
        (11, "Portable SSD 1TB", "Electronics", "ELC-011", 99.99, 120, 30, "StoragePro", "2024-11-11"),
        (12, "Cable Management Kit", "Accessories", "ACC-012", 24.99, 3, 20, "GadgetHub", "2024-09-10"),
    ]

    c.executemany("""INSERT INTO products (id,name,category,sku,unit_price,stock_quantity,reorder_level,supplier,last_restocked)
                     VALUES (?,?,?,?,?,?,?,?,?)""", products)

    first_names = ["James","Maria","Robert","Jennifer","Michael","Linda","David","Barbara","William","Patricia",
                   "Richard","Susan","Joseph","Jessica","Thomas","Sarah","Charles","Karen","Christopher","Nancy",
                   "Daniel","Lisa","Matthew","Betty","Anthony","Dorothy","Mark","Sandra","Donald","Ashley",
                   "Steven","Emily","Paul","Donna","Andrew","Michelle","Joshua","Carol","Kevin","Amanda"]
    last_names = ["Smith","Johnson","Williams","Brown","Jones","Garcia","Miller","Davis","Wilson","Anderson",
                  "Taylor","Moore","Jackson","Martin","Lee","Thompson","White","Harris","Clark","Lewis"]
    cities = ["New York","Los Angeles","Chicago","Houston","Phoenix","Philadelphia","San Antonio","San Diego","Dallas","San Jose"]
    
    customers = []
    base_signup = datetime(2023, 1, 1)
    for i in range(1, 201):
        name = f"{random.choice(first_names)} {random.choice(last_names)}"
        email = f"{name.lower().replace(' ','.')}{i}@email.com"
        city = random.choice(cities)
        days_since = random.randint(0, 700)
        signup = (base_signup + timedelta(days=days_since)).strftime("%Y-%m-%d")
        customers.append((i, name, email, city, signup, 0, 0.0, signup, "new"))

    c.executemany("""INSERT INTO customers (id,name,email,city,signup_date,total_orders,total_spent,last_purchase,segment)
                     VALUES (?,?,?,?,?,?,?,?,?)""", customers)

    regions = ["Northeast", "Southeast", "Midwest", "West", "Southwest"]
    product_list = [(p[0], p[1], p[2], p[5]) for p in products]  # id, name, category, price index (use unit_price)
    
    sales_rows = []
    customer_stats = {i: {"orders": 0, "spent": 0.0, "last": None} for i in range(1, 201)}
    
    # Generate 18 months of sales
    start_date = datetime(2023, 6, 1)
    for day_offset in range(0, 548):  # ~18 months
        sale_date = start_date + timedelta(days=day_offset)
        date_str = sale_date.strftime("%Y-%m-%d")
        
        # Simulate seasonality: higher sales in Q4
        month = sale_date.month
        base_orders = 8
        if month in [11, 12]: base_orders = 18
        elif month in [9, 10]: base_orders = 12
        elif month in [6, 7, 8]: base_orders = 10
        
        # Slight upward trend
        trend_factor = 1 + (day_offset / 548) * 0.3
        num_orders = max(3, int(base_orders * trend_factor + random.gauss(0, 2)))
        
        for _ in range(num_orders):
            prod = random.choice(products)
            pid, pname, pcat, psku, uprice, _, _, _, _ = prod
            qty = random.choices([1, 2, 3, 4, 5], weights=[50, 25, 12, 8, 5])[0]
            # Add price variation ±10%
            price = round(uprice * random.uniform(0.92, 1.08), 2)
            revenue = round(price * qty, 2)
            cid = random.randint(1, 200)
            region = random.choice(regions)
            
            sales_rows.append((date_str, pid, pname, pcat, qty, price, revenue, cid, region))
            customer_stats[cid]["orders"] += 1
            customer_stats[cid]["spent"] += revenue
            customer_stats[cid]["last"] = date_str

    c.executemany("""INSERT INTO sales (date, product_id, product_name, category, quantity, unit_price, revenue, customer_id, region)
                     VALUES (?,?,?,?,?,?,?,?,?)""", sales_rows)

    # Update customer stats and compute RFM segments
    today = datetime(2024, 12, 1)
    for cid, stats in customer_stats.items():
        if stats["last"] is None:
            continue
        last_dt = datetime.strptime(stats["last"], "%Y-%m-%d")
        recency_days = (today - last_dt).days
        freq = stats["orders"]
        monetary = round(stats["spent"], 2)
        
        # Segment logic
        if recency_days < 60 and freq > 10 and monetary > 1500:
            seg = "Champion"
        elif recency_days < 90 and freq > 6:
            seg = "Loyal"
        elif recency_days > 270 and freq < 4:
            seg = "At Risk"
        elif recency_days > 180 and freq < 3:
            seg = "Churned"
        elif freq <= 2:
            seg = "New"
        else:
            seg = "Potential"

        c.execute("""UPDATE customers SET total_orders=?, total_spent=?, last_purchase=?, segment=?
                     WHERE id=?""", (freq, monetary, stats["last"], seg, cid))

    # Generate forecast data (next 30 days from Dec 1 2024)
    # Simple linear regression-style forecast
    forecast_rows = []
    for i in range(1, 31):
        fdate = (datetime(2024, 12, 1) + timedelta(days=i)).strftime("%Y-%m-%d")
        # Base on recent avg with slight growth
        base = 3200 + (i * 15)
        noise = random.gauss(0, 120)
        predicted = round(base + noise, 2)
        lower = round(predicted * 0.88, 2)
        upper = round(predicted * 1.12, 2)
        conf = round(random.uniform(0.82, 0.94), 3)
        forecast_rows.append((fdate, predicted, lower, upper, conf))
    
    c.executemany("""INSERT INTO forecasts (date, predicted_revenue, lower_bound, upper_bound, confidence)
                     VALUES (?,?,?,?,?)""", forecast_rows)


# ─── Authentication ───────────────────────────────────────────────
from functools import wraps

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return jsonify({'error': 'Authentication required'}), 401
        return f(*args, **kwargs)
    return decorated_function

@app.route('/signup', methods=['POST'])
def signup():
    data = request.json
    username = data.get('username')
    email = data.get('email')
    password = data.get('password')
    
    if not all([username, email, password]):
        return jsonify({'error': 'All fields required'}), 400
    
    conn = get_db()
    c = conn.cursor()
    
    # Check if user exists
    existing = c.execute("SELECT id FROM users WHERE username=? OR email=?", (username, email)).fetchone()
    if existing:
        conn.close()
        return jsonify({'error': 'Username or email already exists'}), 400
    
    # Create user
    password_hash = generate_password_hash(password)
    c.execute("INSERT INTO users (username, email, password_hash, created_at) VALUES (?, ?, ?, ?)",
              (username, email, password_hash, datetime.now().isoformat()))
    user_id = c.lastrowid
    conn.commit()
    conn.close()
    
    session['user_id'] = user_id
    session['username'] = username
    return jsonify({'message': 'Account created successfully', 'user': {'id': user_id, 'username': username}})

@app.route('/login', methods=['POST'])
def login():
    data = request.json
    username = data.get('username')
    password = data.get('password')
    
    if not all([username, password]):
        return jsonify({'error': 'Username and password required'}), 400
    
    conn = get_db()
    c = conn.cursor()
    user = c.execute("SELECT id, username, password_hash FROM users WHERE username=? OR email=?",
                     (username, username)).fetchone()
    conn.close()
    
    if user and check_password_hash(user['password_hash'], password):
        session['user_id'] = user['id']
        session['username'] = user['username']
        return jsonify({'message': 'Login successful', 'user': {'id': user['id'], 'username': user['username']}})
    else:
        return jsonify({'error': 'Invalid credentials'}), 401

@app.route('/logout')
def logout():
    session.clear()
    return jsonify({'message': 'Logged out'})

@app.route('/profile')
@login_required
def get_profile():
    conn = get_db()
    c = conn.cursor()
    user = c.execute("SELECT id, username, email, created_at, profile FROM users WHERE id=?",
                     (session['user_id'],)).fetchone()
    conn.close()
    if user:
        return jsonify(dict(user))
    return jsonify({'error': 'User not found'}), 404

@app.route('/profile', methods=['PUT'])
@login_required
def update_profile():
    data = request.json
    profile = data.get('profile', '')
    conn = get_db()
    c = conn.cursor()
    c.execute("UPDATE users SET profile=? WHERE id=?", (profile, session['user_id']))
    conn.commit()
    conn.close()
    return jsonify({'message': 'Profile updated'})

@app.route('/')
def index():
    if 'user_id' in session:
        return render_template_string(open('index.html').read())
    else:
        return render_template_string("""
<!DOCTYPE html>
<html>
<head>
    <title>Login - BizIQ</title>
    <style>
        body { font-family: Arial, sans-serif; background: #f0f0f0; display: flex; justify-content: center; align-items: center; height: 100vh; margin: 0; }
        .container { background: white; padding: 40px; border-radius: 8px; box-shadow: 0 0 10px rgba(0,0,0,0.1); width: 300px; }
        .tab { display: none; }
        .tab.active { display: block; }
        .tabs { display: flex; margin-bottom: 20px; }
        .tab-btn { flex: 1; padding: 10px; background: #eee; border: none; cursor: pointer; }
        .tab-btn.active { background: #00d4ff; color: white; }
        input { width: 100%; padding: 10px; margin: 10px 0; border: 1px solid #ddd; border-radius: 4px; }
        button { width: 100%; padding: 10px; background: #00d4ff; color: white; border: none; border-radius: 4px; cursor: pointer; }
        button:hover { background: #0099cc; }
        .error { color: red; margin-top: 10px; }
    </style>
</head>
<body>
    <div class="container">
        <div class="tabs">
            <button class="tab-btn active" onclick="showTab('login')">Login</button>
            <button class="tab-btn" onclick="showTab('signup')">Sign Up</button>
        </div>
        <div id="login-tab" class="tab active">
            <h2>Login</h2>
            <input type="text" id="login-username" placeholder="Username or Email">
            <input type="password" id="login-password" placeholder="Password">
            <button onclick="login()">Login</button>
            <div id="login-error" class="error"></div>
        </div>
        <div id="signup-tab" class="tab">
            <h2>Sign Up</h2>
            <input type="text" id="signup-username" placeholder="Username">
            <input type="email" id="signup-email" placeholder="Email">
            <input type="password" id="signup-password" placeholder="Password">
            <button onclick="signup()">Sign Up</button>
            <div id="signup-error" class="error"></div>
        </div>
    </div>
    <script>
        function showTab(tab) {
            document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
            document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
            document.getElementById(tab + '-tab').classList.add('active');
            document.querySelector(`[onclick="showTab('${tab}')"]`).classList.add('active');
        }
        
        async function login() {
            const username = document.getElementById('login-username').value;
            const password = document.getElementById('login-password').value;
            const response = await fetch('/login', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ username, password })
            });
            const data = await response.json();
            if (response.ok) {
                window.location.reload();
            } else {
                document.getElementById('login-error').textContent = data.error;
            }
        }
        
        async function signup() {
            const username = document.getElementById('signup-username').value;
            const email = document.getElementById('signup-email').value;
            const password = document.getElementById('signup-password').value;
            const response = await fetch('/signup', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ username, email, password })
            });
            const data = await response.json();
            if (response.ok) {
                window.location.reload();
            } else {
                document.getElementById('signup-error').textContent = data.error;
            }
        }
    </script>
</body>
</html>
        """)

# ─── Helper ───────────────────────────────────────────────────────
def rows_to_list(rows):
    return [dict(r) for r in rows]


# ─── Dashboard KPIs ───────────────────────────────────────────────
@app.route("/api/dashboard/kpis")
@login_required
def dashboard_kpis():
    conn = get_db()
    c = conn.cursor()

    # Total revenue all time
    total_rev = c.execute("SELECT SUM(revenue) FROM sales").fetchone()[0] or 0
    # This month (Nov 2024)
    this_month_rev = c.execute("SELECT SUM(revenue) FROM sales WHERE date LIKE '2024-11%'").fetchone()[0] or 0
    # Last month
    last_month_rev = c.execute("SELECT SUM(revenue) FROM sales WHERE date LIKE '2024-10%'").fetchone()[0] or 0
    # Orders this month
    orders_this_month = c.execute("SELECT COUNT(*) FROM sales WHERE date LIKE '2024-11%'").fetchone()[0] or 0
    # Total customers
    total_customers = c.execute("SELECT COUNT(*) FROM customers WHERE total_orders > 0").fetchone()[0] or 0
    # New customers (last 30 days approx)
    new_customers = c.execute("SELECT COUNT(*) FROM customers WHERE signup_date >= '2024-11-01'").fetchone()[0] or 0
    # Avg order value
    avg_order = c.execute("SELECT AVG(revenue) FROM sales WHERE date LIKE '2024-11%'").fetchone()[0] or 0
    # Low stock items
    low_stock = c.execute("SELECT COUNT(*) FROM products WHERE stock_quantity <= reorder_level").fetchone()[0] or 0

    growth = 0
    if last_month_rev > 0:
        growth = round(((this_month_rev - last_month_rev) / last_month_rev) * 100, 1)

    conn.close()
    return jsonify({
        "total_revenue": round(total_rev, 2),
        "this_month_revenue": round(this_month_rev, 2),
        "last_month_revenue": round(last_month_rev, 2),
        "revenue_growth": growth,
        "orders_this_month": orders_this_month,
        "total_customers": total_customers,
        "new_customers": new_customers,
        "avg_order_value": round(avg_order, 2),
        "low_stock_items": low_stock
    })


# ─── Sales Trend (daily, last 90 days) ────────────────────────────
@app.route("/api/sales/trend")
@login_required
def sales_trend():
    conn = get_db()
    c = conn.cursor()
    rows = c.execute("""
        SELECT date, SUM(revenue) as revenue, COUNT(*) as orders
        FROM sales
        WHERE date >= '2024-09-01'
        GROUP BY date ORDER BY date
    """).fetchall()
    conn.close()
    return jsonify(rows_to_list(rows))


# ─── Sales by Category ─────────────────────────────────────────────
@app.route("/api/sales/by-category")
@login_required
def sales_by_category():
    conn = get_db()
    c = conn.cursor()
    rows = c.execute("""
        SELECT category, SUM(revenue) as revenue, COUNT(*) as orders
        FROM sales GROUP BY category ORDER BY revenue DESC
    """).fetchall()
    conn.close()
    return jsonify(rows_to_list(rows))


# ─── Top Products ──────────────────────────────────────────────────
@app.route("/api/sales/top-products")
@login_required
def top_products():
    conn = get_db()
    c = conn.cursor()
    rows = c.execute("""
        SELECT product_name, SUM(revenue) as total_revenue,
               SUM(quantity) as units_sold, COUNT(*) as orders
        FROM sales GROUP BY product_name
        ORDER BY total_revenue DESC LIMIT 10
    """).fetchall()
    conn.close()
    return jsonify(rows_to_list(rows))


# ─── Sales by Region ──────────────────────────────────────────────
@app.route("/api/sales/by-region")
@login_required
def sales_by_region():
    conn = get_db()
    c = conn.cursor()
    rows = c.execute("""
        SELECT region, SUM(revenue) as revenue, COUNT(*) as orders
        FROM sales GROUP BY region ORDER BY revenue DESC
    """).fetchall()
    conn.close()
    return jsonify(rows_to_list(rows))


# ─── Monthly Revenue (full history) ───────────────────────────────
@app.route("/api/sales/monthly")
@login_required
def sales_monthly():
    conn = get_db()
    c = conn.cursor()
    rows = c.execute("""
        SELECT substr(date,1,7) as month,
               SUM(revenue) as revenue,
               COUNT(*) as orders
        FROM sales GROUP BY month ORDER BY month
    """).fetchall()
    conn.close()
    return jsonify(rows_to_list(rows))


# ─── Forecast ─────────────────────────────────────────────────────
@app.route("/api/forecast")
@login_required
def forecast():
    conn = get_db()
    c = conn.cursor()
    rows = c.execute("SELECT * FROM forecasts ORDER BY date").fetchall()
    conn.close()
    return jsonify(rows_to_list(rows))


# ─── Customers List ───────────────────────────────────────────────
@app.route("/api/customers")
@login_required
def customers():
    conn = get_db()
    c = conn.cursor()
    rows = c.execute("""
        SELECT * FROM customers WHERE total_orders > 0
        ORDER BY total_spent DESC LIMIT 100
    """).fetchall()
    conn.close()
    return jsonify(rows_to_list(rows))


# ─── Customer Segments ────────────────────────────────────────────
@app.route("/api/customers/segments")
@login_required
def customer_segments():
    conn = get_db()
    c = conn.cursor()
    rows = c.execute("""
        SELECT segment, COUNT(*) as count,
               AVG(total_spent) as avg_spent,
               SUM(total_spent) as total_revenue
        FROM customers WHERE total_orders > 0
        GROUP BY segment ORDER BY total_revenue DESC
    """).fetchall()
    conn.close()
    return jsonify(rows_to_list(rows))


# ─── RFM Analysis ─────────────────────────────────────────────────
@app.route("/api/customers/rfm")
@login_required
def rfm_analysis():
    conn = get_db()
    c = conn.cursor()
    rows = c.execute("""
        SELECT c.id, c.name, c.segment, c.total_orders as frequency,
               c.total_spent as monetary, c.last_purchase,
               julianday('2024-12-01') - julianday(c.last_purchase) as recency_days
        FROM customers c WHERE c.total_orders > 0
        ORDER BY monetary DESC LIMIT 50
    """).fetchall()
    conn.close()
    return jsonify(rows_to_list(rows))


# ─── Inventory ────────────────────────────────────────────────────
@app.route("/api/inventory")
@login_required
def inventory():
    conn = get_db()
    c = conn.cursor()
    rows = c.execute("SELECT * FROM products ORDER BY stock_quantity ASC").fetchall()
    result = []
    for r in rows:
        d = dict(r)
        d["status"] = "Critical" if d["stock_quantity"] <= d["reorder_level"] // 2 else \
                      ("Low" if d["stock_quantity"] <= d["reorder_level"] else "OK")
        # Suggest restock: 2x reorder level
        d["suggested_restock"] = max(0, d["reorder_level"] * 3 - d["stock_quantity"])
        result.append(d)
    conn.close()
    return jsonify(result)


# ─── Inventory Alerts ─────────────────────────────────────────────
@app.route("/api/inventory/alerts")
@login_required
def inventory_alerts():
    conn = get_db()
    c = conn.cursor()
    rows = c.execute("""
        SELECT * FROM products WHERE stock_quantity <= reorder_level
        ORDER BY stock_quantity ASC
    """).fetchall()
    conn.close()
    result = []
    for r in rows:
        d = dict(r)
        d["status"] = "Critical" if d["stock_quantity"] <= d["reorder_level"] // 2 else "Low"
        d["suggested_restock"] = max(0, d["reorder_level"] * 3 - d["stock_quantity"])
        result.append(d)
    return jsonify(result)


# ─── Reports ──────────────────────────────────────────────────────
@app.route("/api/reports/weekly")
@login_required
def weekly_report():
    conn = get_db()
    c = conn.cursor()
    # Last 7 days of data
    rows = c.execute("""
        SELECT date, SUM(revenue) as revenue, COUNT(*) as orders
        FROM sales WHERE date >= '2024-11-24'
        GROUP BY date ORDER BY date
    """).fetchall()
    total = sum(r["revenue"] for r in rows)
    orders = sum(r["orders"] for r in rows)
    
    top = c.execute("""
        SELECT product_name, SUM(revenue) as rev
        FROM sales WHERE date >= '2024-11-24'
        GROUP BY product_name ORDER BY rev DESC LIMIT 3
    """).fetchall()
    
    conn.close()
    return jsonify({
        "period": "Nov 24 – Nov 30, 2024",
        "total_revenue": round(total, 2),
        "total_orders": orders,
        "avg_daily_revenue": round(total / max(len(rows), 1), 2),
        "top_products": rows_to_list(top),
        "daily_breakdown": rows_to_list(rows)
    })


@app.route("/api/reports/monthly-summary")
@login_required
def monthly_summary():
    conn = get_db()
    c = conn.cursor()
    rows = c.execute("""
        SELECT substr(date,1,7) as month,
               SUM(revenue) as revenue, COUNT(*) as orders,
               COUNT(DISTINCT customer_id) as unique_customers
        FROM sales GROUP BY month ORDER BY month DESC LIMIT 6
    """).fetchall()
    conn.close()
    return jsonify(rows_to_list(rows))


# ─── Chatbot ──────────────────────────────────────────────────────
@app.route("/api/chat", methods=["POST"])
@login_required
def chat():
    data = request.json
    message = data.get("message", "").lower().strip()
    conn = get_db()
    c = conn.cursor()

    response = ""

    if any(k in message for k in ["top product", "best product", "best selling"]):
        rows = c.execute("""
            SELECT product_name, SUM(revenue) as revenue, SUM(quantity) as units
            FROM sales GROUP BY product_name ORDER BY revenue DESC LIMIT 5
        """).fetchall()
        lines = "\n".join([f"  {i+1}. {r['product_name']}: ${r['revenue']:,.0f} ({r['units']} units)" 
                           for i, r in enumerate(rows)])
        response = f"📦 **Top 5 Products by Revenue:**\n{lines}\n\nYour #1 product is **{rows[0]['product_name']}** — driving the most revenue consistently."

    elif any(k in message for k in ["predict", "forecast", "next month", "future"]):
        rows = c.execute("SELECT AVG(predicted_revenue) as avg, SUM(predicted_revenue) as total FROM forecasts").fetchone()
        growth = c.execute("""
            SELECT SUM(revenue) as rev FROM sales WHERE date LIKE '2024-11%'
        """).fetchone()
        total_forecast = rows["total"]
        response = f"📈 **Sales Forecast — Next 30 Days:**\n\n  • Projected Total: **${total_forecast:,.0f}**\n  • Avg Daily Revenue: **${rows['avg']:,.0f}**\n  • vs Last Month: **+{round(((total_forecast - growth['rev'])/growth['rev'])*100, 1)}%** growth expected\n\nThe model shows a strong upward trend driven by seasonal demand. Electronics category leads the projection."

    elif any(k in message for k in ["churn", "at risk", "risk", "losing"]):
        rows = c.execute("""
            SELECT COUNT(*) as cnt, AVG(total_spent) as avg_spent
            FROM customers WHERE segment IN ('At Risk', 'Churned')
        """).fetchone()
        sample = c.execute("""
            SELECT name, total_spent, last_purchase FROM customers
            WHERE segment = 'At Risk' ORDER BY total_spent DESC LIMIT 3
        """).fetchall()
        lines = "\n".join([f"  • {r['name']}: ${r['total_spent']:,.0f} (last purchase: {r['last_purchase']})"
                           for r in sample])
        response = f"⚠️ **At-Risk & Churned Customers:**\n\n  • **{rows['cnt']} customers** flagged (avg value: ${rows['avg_spent']:,.0f})\n\nTop at-risk customers:\n{lines}\n\n💡 **Recommendation:** Launch a win-back campaign with a 15% discount for customers inactive >90 days."

    elif any(k in message for k in ["revenue", "total revenue", "how much", "earnings"]):
        total = c.execute("SELECT SUM(revenue) FROM sales").fetchone()[0]
        this_m = c.execute("SELECT SUM(revenue) FROM sales WHERE date LIKE '2024-11%'").fetchone()[0] or 0
        last_m = c.execute("SELECT SUM(revenue) FROM sales WHERE date LIKE '2024-10%'").fetchone()[0] or 0
        growth = round(((this_m - last_m) / last_m) * 100, 1) if last_m else 0
        response = f"💰 **Revenue Summary:**\n\n  • All-time Total: **${total:,.0f}**\n  • November 2024: **${this_m:,.0f}**\n  • October 2024: **${last_m:,.0f}**\n  • Month-over-Month Growth: **{growth}%**\n\nBusiness is trending {'upward 📈' if growth > 0 else 'downward 📉'}."

    elif any(k in message for k in ["customer", "segment", "champion", "loyal"]):
        rows = c.execute("""
            SELECT segment, COUNT(*) as cnt FROM customers
            WHERE total_orders > 0 GROUP BY segment ORDER BY cnt DESC
        """).fetchall()
        lines = "\n".join([f"  • {r['segment']}: {r['cnt']} customers" for r in rows])
        response = f"👥 **Customer Segments:**\n\n{lines}\n\n💡 Focus retention efforts on 'Loyal' customers to convert them to Champions. Reactivate 'At Risk' accounts before they churn."

    elif any(k in message for k in ["inventory", "stock", "low stock", "restock"]):
        rows = c.execute("""
            SELECT name, stock_quantity, reorder_level FROM products
            WHERE stock_quantity <= reorder_level ORDER BY stock_quantity ASC
        """).fetchall()
        if rows:
            lines = "\n".join([f"  • {r['name']}: {r['stock_quantity']} units (threshold: {r['reorder_level']})"
                               for r in rows])
            response = f"🚨 **Low Stock Alerts ({len(rows)} items):**\n\n{lines}\n\n⚡ Immediate restocking recommended to avoid stockouts during peak season."
        else:
            response = "✅ All inventory levels are healthy. No restocking required at this time."

    elif any(k in message for k in ["region", "location", "geographic", "area"]):
        rows = c.execute("""
            SELECT region, SUM(revenue) as rev FROM sales
            GROUP BY region ORDER BY rev DESC
        """).fetchall()
        lines = "\n".join([f"  {i+1}. {r['region']}: ${r['rev']:,.0f}" for i, r in enumerate(rows)])
        response = f"🗺️ **Sales by Region:**\n\n{lines}\n\n{rows[0]['region']} is your top-performing region. Consider increasing marketing spend there."

    elif any(k in message for k in ["average order", "aov", "order value"]):
        aov = c.execute("SELECT AVG(revenue) FROM sales WHERE date LIKE '2024-11%'").fetchone()[0] or 0
        aov_prev = c.execute("SELECT AVG(revenue) FROM sales WHERE date LIKE '2024-10%'").fetchone()[0] or 0
        change = round(((aov - aov_prev) / aov_prev) * 100, 1) if aov_prev else 0
        response = f"🛒 **Average Order Value:**\n\n  • November 2024: **${aov:.2f}**\n  • October 2024: **${aov_prev:.2f}**\n  • Change: **{'+' if change > 0 else ''}{change}%**\n\n💡 Upselling bundles could increase your AOV by 15-20%."

    elif any(k in message for k in ["help", "what can you", "commands", "menu"]):
        response = "🤖 **I can answer questions like:**\n\n  • \"What are my top products?\"\n  • \"Predict next month's sales\"\n  • \"Which customers are at risk?\"\n  • \"What's our total revenue?\"\n  • \"Show customer segments\"\n  • \"Are there any inventory issues?\"\n  • \"How are regions performing?\"\n  • \"What's the average order value?\"\n\nJust type naturally — I understand business context!"

    else:
        response = f"🤔 I'm not sure about that specific query. Try asking about:\n\n  • **Sales** (revenue, top products, trends)\n  • **Forecasts** (predict next month)\n  • **Customers** (segments, churn risk)\n  • **Inventory** (stock levels, alerts)\n  • **Regions** (geographic performance)\n\nType **'help'** to see all available insights."

    conn.close()
    return jsonify({"response": response, "timestamp": datetime.now().isoformat()})


if __name__ == "__main__":
    print("🚀 Initializing BizIQ database...")
    init_db()
    print("✅ Database ready. Starting server on http://localhost:5000")
    app.run(debug=False, port=5000, host="0.0.0.0")
