import os
import sqlite3
import uuid
from flask import Flask, render_template, request, jsonify, g, session, redirect, url_for
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "super-secret-key")
DATABASE = 'database.db'

# Role Constants
ROLE_USER = 'USER'
ROLE_AGENT = 'AGENT'
ROLE_ADMIN = 'ADMIN'
ROLE_SUPA_ADMIN = 'SUPA_ADMIN'

# Category Constants
CAT_PROSPECT = 'PROSPECT'
CAT_CLIENT = 'CLIENT'

def get_db():
    db = getattr(g, '_database', None)
    if db is None:
        db = g._database = sqlite3.connect(DATABASE)
        db.row_factory = sqlite3.Row
    return db

@app.teardown_appcontext
def close_connection(exception):
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()

def init_db():
    with app.app_context():
        db = get_db()
        # Users Table
        db.execute('''
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'USER',
                referred_by INTEGER,
                category TEXT DEFAULT 'PROSPECT',
                FOREIGN KEY(referred_by) REFERENCES users(id)
            )
        ''')
        # Properties Table
        db.execute('''
            CREATE TABLE IF NOT EXISTS properties (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                price TEXT NOT NULL,
                location TEXT NOT NULL,
                image_url TEXT
            )
        ''')
        # Bookings Table
        db.execute('''
            CREATE TABLE IF NOT EXISTS bookings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                property_id INTEGER,
                status TEXT DEFAULT 'PENDING',
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(user_id) REFERENCES users(id),
                FOREIGN KEY(property_id) REFERENCES properties(id)
            )
        ''')
        
        # Seed Mock Data
        if not db.execute('SELECT count(*) FROM users WHERE role=?', (ROLE_ADMIN,)).fetchone()[0]:
            db.execute('INSERT INTO users (username, password, role) VALUES (?, ?, ?)',
                       ('admin', generate_password_hash('admin123'), ROLE_ADMIN))
            db.execute('INSERT INTO users (username, password, role) VALUES (?, ?, ?)',
                       ('supa', generate_password_hash('B3rn@rd'), ROLE_SUPA_ADMIN))
            db.execute('INSERT INTO users (username, password, role) VALUES (?, ?, ?)',
                       ('agent1', generate_password_hash('agent123'), ROLE_AGENT))
        
        if not db.execute('SELECT count(*) FROM properties').fetchone()[0]:
            db.execute('INSERT INTO properties (title, price, location, image_url) VALUES (?, ?, ?, ?)',
                       ("Michael's Court", "150,000,000", "Lagos, NG", "michaels_court.png"))
            db.execute('INSERT INTO properties (title, price, location, image_url) VALUES (?, ?, ?, ?)',
                       ("David Mega City", "85,000,000", "Abuja, NG", "david_mega_city.png"))
            db.execute('INSERT INTO properties (title, price, location, image_url) VALUES (?, ?, ?, ?)',
                       ("Royal Princess Estate", "250,000,000", "Lekki, NG", "royal_princess.png"))
        
        db.commit()

# --- Auth Decorators ---
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

def role_required(roles):
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if session.get('role') not in roles:
                return "Unauthorized", 403
            return f(*args, **kwargs)
        return decorated_function
    return decorator

# --- Routes ---
@app.route('/')
def index():
    properties = [
        {"id": 1, "title": "Michael's Court", "price": "150,000,000", "location": "Lagos, NG", "image_url": "michaels_court.png"},
        {"id": 2, "title": "David Mega City", "price": "85,000,000", "location": "Abuja, NG", "image_url": "david_mega_city.png"},
        {"id": 3, "title": "Royal Princess Estate", "price": "250,000,000", "location": "Lekki, NG", "image_url": "royal_princess.png"}
    ]
    return render_template('index.html', properties=properties)

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        db = get_db()
        user = db.execute('SELECT * FROM users WHERE username = ?', (username,)).fetchone()
        if user and check_password_hash(user['password'], password):
            session['user_id'] = user['id']
            session['username'] = user['username']
            session['role'] = user['role']
            return redirect(url_for('dashboard'))
        return "Invalid Credentials", 401
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    ref = request.args.get('ref')
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        referred_by = request.form.get('referred_by')
        db = get_db()
        try:
            db.execute('INSERT INTO users (username, password, role, referred_by) VALUES (?, ?, ?, ?)',
                       (username, generate_password_hash(password), ROLE_USER, referred_by))
            db.commit()
            return redirect(url_for('login'))
        except sqlite3.IntegrityError:
            return "Username already exists", 400
    return render_template('register.html', ref=ref)

@app.route('/dashboard')
@login_required
def dashboard():
    db = get_db()
    role = session['role']
    user_id = session['user_id']
    
    if role in [ROLE_ADMIN, ROLE_SUPA_ADMIN]:
        # Admin Stats
        agent_stats = db.execute('''
            SELECT u.username, COUNT(l.id) as lead_count
            FROM users u
            LEFT JOIN users l ON l.referred_by = u.id
            WHERE u.role = 'AGENT'
            GROUP BY u.id
            ORDER BY lead_count DESC
        ''').fetchall()
        
        total_bookings = db.execute('SELECT COUNT(*) FROM bookings').fetchone()[0]
        total_clients = db.execute("SELECT COUNT(*) FROM users WHERE category = 'CLIENT'").fetchone()[0]
        
        return render_template('dashboard.html', agent_stats=agent_stats, total_bookings=total_bookings, total_clients=total_clients)
    
    elif role == ROLE_AGENT:
        # Agent Stats
        leads = db.execute('SELECT * FROM users WHERE referred_by = ?', (user_id,)).fetchall()
        return render_template('dashboard.html', leads=leads)
        
    return render_template('dashboard.html')

@app.route('/book/<int:property_id>', methods=['POST'])
@login_required
def book_inspection(property_id):
    db = get_db()
    user_id = session['user_id']
    db.execute('INSERT INTO bookings (user_id, property_id) VALUES (?, ?)', (user_id, property_id))
    # Upgrade user to CLIENT
    db.execute("UPDATE users SET category = 'CLIENT' WHERE id = ?", (user_id,))
    db.commit()
    return redirect(url_for('dashboard'))

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('index'))

if __name__ == '__main__':
    if not os.path.exists(DATABASE):
        init_db()
    app.run(debug=True, port=5000)
