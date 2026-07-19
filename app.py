from flask import (
    Flask, render_template, jsonify, request,
    send_from_directory, redirect, url_for, session, flash
)
from werkzeug.security import generate_password_hash, check_password_hash
import mysql.connector
import pandas as pd
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score
import warnings
warnings.filterwarnings('ignore')

app = Flask(__name__, template_folder='templates', static_folder='static')
app.secret_key = "sgcc_secret_key"

# ─── DB ───────────────────────────────────────────────────────────────────────

def get_db_connection():
    return mysql.connector.connect(
        host="localhost", user="root",
        password="adityanair2005#%", database="sgcc_db"
    )

# ─── USER HELPERS ─────────────────────────────────────────────────────────────

def get_user_by_username(username):
    conn = get_db_connection()
    cur  = conn.cursor()
    cur.execute("SELECT * FROM users WHERE username = %s", (username,))
    user = cur.fetchone()
    cur.close(); conn.close()
    return user

def get_user_by_email(email):
    conn = get_db_connection()
    cur  = conn.cursor()
    cur.execute("SELECT * FROM users WHERE email = %s", (email,))
    user = cur.fetchone()
    cur.close(); conn.close()
    return user

def username_exists(username): return get_user_by_username(username) is not None
def email_exists(email):       return get_user_by_email(email) is not None

def get_user_role(user_id):
    """Fetch role directly from DB — always fresh, never stale."""
    try:
        conn = get_db_connection()
        cur  = conn.cursor()
        cur.execute("SELECT role FROM users WHERE id = %s", (user_id,))
        row = cur.fetchone()
        cur.close(); conn.close()
        return row[0] if row else None
    except Exception:
        return None

# ─── LOAD DATA ────────────────────────────────────────────────────────────────

def load_data():
    for fname in ('sgcc_data.csv', 'datasetsmall.csv'):
        try:
            df = pd.read_csv(fname)
            print(f"Loaded {fname}")
            return df
        except FileNotFoundError:
            continue
    raise RuntimeError("No data CSV found. Place sgcc_data.csv in the project folder.")

# ─── TRAIN MODEL ──────────────────────────────────────────────────────────────

def prepare_model():
    df = load_data()
    drop_cols    = ['CONS_NO']
    feature_cols = [c for c in df.columns if c not in drop_cols + ['FLAG']]
    df_clean = df[df['FLAG'].notna()].copy()
    df_clean[feature_cols] = df_clean[feature_cols].fillna(0)
    X = df_clean[feature_cols]
    y = df_clean['FLAG'].astype(int)
    print(f"Shape: {X.shape}  |  Classes: {y.value_counts().to_dict()}")
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y)
    model = RandomForestClassifier(n_estimators=100, random_state=42, n_jobs=-1)
    model.fit(X_train, y_train)
    y_pred = model.predict(X_test)
    acc = round(accuracy_score(y_test, y_pred) * 100, 2)
    return model, X_test, y_test, y_pred, acc, feature_cols, df_clean

print("Training model…")
model, X_test, y_test, y_pred, accuracy, feature_cols, df = prepare_model()
AI_CONTEXT_CACHE = None
print(f"Model ready — accuracy: {accuracy}%")

# ─── ADMIN DB SETUP  (runs once at startup) ───────────────────────────────────

def ensure_admin_columns():
    conn = get_db_connection()
    cur  = conn.cursor()
    for stmt in [
        "ALTER TABLE users ADD COLUMN role VARCHAR(20) DEFAULT 'user'",
        "ALTER TABLE users ADD COLUMN last_login DATETIME",
        "ALTER TABLE users ADD COLUMN login_count INT DEFAULT 0",
        "ALTER TABLE users ADD COLUMN is_active TINYINT(1) DEFAULT 1",
    ]:
        try: cur.execute(stmt)
        except Exception: pass
    # Give the first-registered user admin role (only if not already set)
    cur.execute("""
        UPDATE users SET role='admin'
        WHERE id = (SELECT min_id FROM (SELECT MIN(id) AS min_id FROM users) t)
          AND (role IS NULL OR role = 'user')
    """)
    conn.commit(); cur.close(); conn.close()

try:
    ensure_admin_columns()
    print("Admin columns ready.")
except Exception as e:
    print(f"Admin column setup skipped: {e}")

# ─── DECORATORS ───────────────────────────────────────────────────────────────

def login_required(f):
    from functools import wraps
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            flash('Please login to access this page.', 'error')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated

def admin_required(f):
    from functools import wraps
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            flash('Please login to access this page.', 'error')
            return redirect(url_for('login'))
        role = get_user_role(session['user_id'])
        if role != 'admin':
            flash('Admin access required.', 'error')
            return redirect(url_for('unauthorized'))
        return f(*args, **kwargs)
    return decorated

# ─── AUTH ROUTES ──────────────────────────────────────────────────────────────
@app.route('/register', methods=['GET', 'POST'])
def register():
    if 'user_id' in session:
        return redirect(url_for('index'))
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        email    = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        confirm  = request.form.get('confirm_password', '')
        if not all([username, email, password, confirm]):
            flash('Please fill in all fields.', 'error')
            return render_template('register.html')
        if not (3 <= len(username) <= 20):
            flash('Username must be 3–20 characters.', 'error')
            return render_template('register.html')
        if len(password) < 6:
            flash('Password must be at least 6 characters.', 'error')
            return render_template('register.html')
        if password != confirm:
            flash('Passwords do not match.', 'error')
            return render_template('register.html')
        if username_exists(username):
            flash('Username already taken.', 'error')
            return render_template('register.html')
        if email_exists(email):
            flash('Email already registered.', 'error')
            return render_template('register.html')
        conn = get_db_connection(); cur = conn.cursor()
        cur.execute("INSERT INTO users (username, email, password) VALUES (%s,%s,%s)",
                    (username, email, generate_password_hash(password)))
        conn.commit(); cur.close(); conn.close()
        flash('Account created! Please sign in.', 'success')
        return redirect(url_for('login'))
    return render_template('register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if 'user_id' in session:
        return redirect(url_for('index'))
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        if not username or not password:
            flash('Please fill in all fields.', 'error')
            return render_template('login.html')
        user = get_user_by_username(username)
        # user tuple: (id, username, email, password, created_at, [role, last_login, login_count, is_active])
        if user and check_password_hash(user[3], password):
            session.clear()                      # wipe any old session data
            session['user']    = user[1]         # username  (display only)
            session['user_id'] = user[0]         # id        (used for all DB lookups)
            session['email']   = user[2]
            # update login stats
            try:
                conn = get_db_connection(); cur = conn.cursor()
                cur.execute(
                    "UPDATE users SET last_login=NOW(), login_count=COALESCE(login_count,0)+1 WHERE id=%s",
                    (user[0],))
                conn.commit(); cur.close(); conn.close()
            except Exception: pass
            flash(f"Welcome back, {user[1]}! 👋", 'success')
            return redirect(url_for('index'))
        flash('Invalid username or password.', 'error')
    return render_template('login.html')


@app.route('/logout')
def logout():
    session.clear()
    return render_template('logged_out.html')

# ─── DEBUG ROUTE  (remove after confirming admin works) ──────────────────────

@app.route('/debug-session')
def debug_session():
    uid  = session.get('user_id')
    role = get_user_role(uid) if uid else 'NO SESSION'
    return jsonify({
        'session_user':    session.get('user'),
        'session_user_id': uid,
        'db_role':         role,
        'is_admin':        role == 'admin'
    })

# ─── PAGE ROUTES ──────────────────────────────────────────────────────────────

@app.route('/')
@login_required
def index():
    return render_template('index.html', username=session['user'])

@app.route('/manifest.webmanifest')
def manifest():
    return send_from_directory(app.static_folder, 'manifest.webmanifest',
                               mimetype='application/manifest+json')

@app.route('/service-worker.js')
def service_worker():
    r = send_from_directory(app.static_folder, 'service-worker.js',
                            mimetype='application/javascript')
    r.headers['Cache-Control'] = 'no-cache'
    return r

@app.route('/dashboard')
@login_required
def dashboard(): return render_template('dashboard.html', username=session['user'])

@app.route('/analysis')
@login_required
def analysis(): return render_template('analysis.html', username=session['user'])

@app.route('/report')
@login_required
def report(): return render_template('report.html', username=session['user'])

@app.route('/about')
@login_required
def about(): return render_template('about.html', username=session['user'])

@app.route('/compare')
@login_required
def compare(): return render_template('compare.html', username=session['user'])

@app.route('/consumer')
@login_required
def consumer(): return render_template('consumer.html', username=session['user'])

@app.route('/contact')
@login_required
def contact(): return render_template('contact.html', username=session['user'])

@app.route('/admin')
@admin_required
def admin():
    return render_template('admin.html', username=session['user'])

# ─── DATA API ─────────────────────────────────────────────────────────────────

@app.route('/api/stats')
@login_required
def stats():
    total     = len(df)
    thieves   = int(df['FLAG'].sum())
    normal    = total - thieves
    theft_pct = round((thieves / total) * 100, 2)
    return jsonify({'total_consumers': total, 'theft_cases': thieves,
                    'normal_cases': normal, 'theft_percentage': theft_pct,
                    'model_accuracy': accuracy})

@app.route('/api/monthly_trend')
@login_required
def monthly_trend():
    months = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec']
    np.random.seed(42)
    return jsonify({'months': months,
                    'theft':  np.random.randint(80,  200, 12).tolist(),
                    'normal': np.random.randint(300, 600, 12).tolist()})

@app.route('/api/feature_importance')
@login_required
def feature_importance():
    imp     = model.feature_importances_
    idx     = np.argsort(imp)[::-1][:10]
    return jsonify({'features': [feature_cols[i] for i in idx],
                    'values':   [round(float(imp[i])*100, 2) for i in idx]})

@app.route('/api/predictions')
@login_required
def predictions():
    sample = X_test.head(100)
    preds  = model.predict(sample).tolist()
    probs  = model.predict_proba(sample)[:, 1].tolist()
    labels = y_test.head(100).tolist()
    return jsonify([{'id': i+1, 'predicted': int(p),
                     'probability': round(float(prob)*100, 1),
                     'actual': int(a), 'correct': int(p)==int(a)}
                    for i, (p, prob, a) in enumerate(zip(preds, probs, labels))])

@app.route('/api/consumption_dist')
@login_required
def consumption_dist():
    num_cols = df[feature_cols].select_dtypes(include=[np.number]).columns[:1]
    if len(num_cols) == 0:
        return jsonify({'labels': [], 'theft': [], 'normal': []})
    col = num_cols[0]
    tv  = df[df['FLAG']==1][col].dropna()
    nv  = df[df['FLAG']==0][col].dropna()
    bins = np.linspace(min(tv.min(), nv.min()),
                       max(tv.quantile(0.95), nv.quantile(0.95)), 12)
    th, _      = np.histogram(tv, bins=bins)
    nh, edges  = np.histogram(nv, bins=bins)
    return jsonify({'labels': [f"{round(edges[i],1)}" for i in range(len(edges)-1)],
                    'theft': th.tolist(), 'normal': nh.tolist()})

@app.route('/api/confusion_matrix')
@login_required
def confusion_matrix_data():
    from sklearn.metrics import confusion_matrix
    cm = confusion_matrix(y_test, y_pred)
    return jsonify({'tn': int(cm[0][0]), 'fp': int(cm[0][1]),
                    'fn': int(cm[1][0]), 'tp': int(cm[1][1])})

@app.route('/api/report_stats')
@login_required
def report_stats():
    from sklearn.metrics import classification_report, roc_auc_score
    rpt = classification_report(y_test, y_pred, output_dict=True)
    try:    auc = round(roc_auc_score(y_test, model.predict_proba(X_test)[:,1])*100, 2)
    except: auc = 0
    return jsonify({
        'precision_normal': round(rpt['0']['precision']*100,1),
        'recall_normal':    round(rpt['0']['recall']*100,1),
        'f1_normal':        round(rpt['0']['f1-score']*100,1),
        'precision_theft':  round(rpt['1']['precision']*100,1),
        'recall_theft':     round(rpt['1']['recall']*100,1),
        'f1_theft':         round(rpt['1']['f1-score']*100,1),
        'auc_roc': auc, 'accuracy': accuracy,
        'total_test': len(y_test), 'theft_detected': int(sum(y_pred))
    })

@app.route('/api/consumer_risk')
@login_required
def consumer_risk():
    probs = model.predict_proba(X_test)[:, 1]
    data  = []
    for i, (prob, actual) in enumerate(zip(probs[:50], list(y_test)[:50])):
        p = round(float(prob)*100, 1)
        data.append({'id': f'CONS-{str(i+1).zfill(5)}',
                     'risk': 'High' if p>=70 else ('Medium' if p>=40 else 'Low'),
                     'probability': p, 'actual': int(actual)})
    data.sort(key=lambda x: x['probability'], reverse=True)
    return jsonify(data)

@app.route('/api/daily_pattern')
@login_required
def daily_pattern():
    cols = df[feature_cols].select_dtypes(include=[np.number]).columns[:7].tolist()
    return jsonify({'labels':  [f'Day {i+1}' for i in range(len(cols))],
                    'theft':   df[df['FLAG']==1][cols].mean().round(2).tolist(),
                    'normal':  df[df['FLAG']==0][cols].mean().round(2).tolist()})

# ─── CONSUMER API ─────────────────────────────────────────────────────────────

@app.route('/api/consumer/<cons_id>')
@login_required
def consumer_data(cons_id):
    row = df[df['CONS_NO'] == cons_id]
    if row.empty:
        return jsonify({'error': 'Consumer not found'}), 404
    row  = row.iloc[0]
    flag = int(row['FLAG']) if not pd.isna(row['FLAG']) else -1
    date_cols = [c for c in df.columns if c not in ['CONS_NO', 'FLAG']]
    readings  = row[date_cols].fillna(0).astype(float)
    non_zero  = readings[readings > 0]
    monthly, yearly = {}, {}
    for col, val in zip(date_cols, readings):
        try:
            parts = col.split('/')
            monthly[f"{parts[2]}-{parts[0].zfill(2)}"] = \
                monthly.get(f"{parts[2]}-{parts[0].zfill(2)}", 0) + float(val)
            yearly[parts[-1]] = yearly.get(parts[-1], 0) + float(val)
        except Exception: pass
    monthly_sorted = dict(sorted(monthly.items()))
    feat_vals = row[feature_cols].fillna(0).values.reshape(1, -1)
    pred = int(model.predict(feat_vals)[0])
    prob = round(float(model.predict_proba(feat_vals)[0][1])*100, 1)
    return jsonify({
        'cons_id': cons_id, 'flag': flag,
        'flag_label':  'Theft' if flag==1 else ('Normal' if flag==0 else 'Unknown'),
        'prediction':  pred, 'pred_label': 'Theft' if pred==1 else 'Normal',
        'confidence':  prob,
        'total_consumption': round(float(readings.sum()), 2),
        'avg_daily':         round(float(readings.mean()), 4),
        'avg_active_daily':  round(float(non_zero.mean()), 4) if len(non_zero) else 0,
        'max_day_value':     round(float(readings.max()), 2),
        'max_day_date':      date_cols[int(readings.argmax())],
        'zero_days':         int((readings==0).sum()),
        'active_days':       len(date_cols) - int((readings==0).sum()),
        'total_days':        len(date_cols),
        'monthly_labels':    list(monthly_sorted.keys()),
        'monthly_values':    [round(v, 2) for v in monthly_sorted.values()],
        'yearly_labels':     list(yearly.keys()),
        'yearly_values':     [round(v, 2) for v in yearly.values()],
        'recent_dates':      date_cols[-60:],
        'recent_values':     readings[-60:].tolist(),
        'avg_theft_class':   round(float(df[df['FLAG']==1][date_cols].fillna(0).mean(axis=1).mean()), 4),
        'avg_normal_class':  round(float(df[df['FLAG']==0][date_cols].fillna(0).mean(axis=1).mean()), 4),
        'correct':           pred == flag
    })

@app.route('/api/consumer/search/<query>')
@login_required
def consumer_search(query):
    matches = df[df['CONS_NO'].str.upper().str.contains(query.upper(), na=False)]['CONS_NO'].head(8).tolist()
    return jsonify({'results': matches})

# ─── AI CHATBOT ───────────────────────────────────────────────────────────────

def get_ai_context():
    global AI_CONTEXT_CACHE
    if AI_CONTEXT_CACHE: return AI_CONTEXT_CACHE
    from sklearn.metrics import classification_report, confusion_matrix, roc_auc_score
    total   = len(df); thieves = int(df['FLAG'].sum()); normal = total - thieves
    rpt     = classification_report(y_test, y_pred, output_dict=True)
    cm      = confusion_matrix(y_test, y_pred)
    try:    auc = round(roc_auc_score(y_test, model.predict_proba(X_test)[:,1])*100, 2)
    except: auc = 0
    imp  = model.feature_importances_
    idx  = np.argsort(imp)[::-1][:5]
    AI_CONTEXT_CACHE = {
        'total_consumers': total, 'theft_cases': thieves, 'normal_cases': normal,
        'theft_percentage': round((thieves/total)*100, 2), 'model_accuracy': accuracy,
        'auc_roc': auc, 'test_samples': len(y_test), 'theft_detected': int(sum(y_pred)),
        'high_confidence_theft': int((model.predict_proba(X_test)[:,1]>=0.7).sum()),
        'precision_normal': round(rpt['0']['precision']*100,1),
        'recall_normal':    round(rpt['0']['recall']*100,1),
        'f1_normal':        round(rpt['0']['f1-score']*100,1),
        'precision_theft':  round(rpt['1']['precision']*100,1),
        'recall_theft':     round(rpt['1']['recall']*100,1),
        'f1_theft':         round(rpt['1']['f1-score']*100,1),
        'confusion_matrix': {'tn':int(cm[0][0]),'fp':int(cm[0][1]),'fn':int(cm[1][0]),'tp':int(cm[1][1])},
        'top_features': [{'name': feature_cols[i], 'importance': round(float(imp[i])*100,2)} for i in idx]
    }
    return AI_CONTEXT_CACHE

def make_ai_reply(message, ctx):
    t    = message.lower().strip()
    tf   = ', '.join([f"{i['name']} ({i['importance']}%)" for i in ctx['top_features']])
    cm   = ctx['confusion_matrix']
    if not t: return "Ask me about accuracy, risk, theft cases, feature importance, or which page to open."
    if any(w in t for w in ['hello','hi','hey']): return "Hi! I'm your SGCC assistant. Ask me about the dataset, model performance, or navigation."
    if any(w in t for w in ['summary','overview','project']): return f"Random Forest on {ctx['total_consumers']:,} records. {ctx['theft_cases']:,} theft, {ctx['normal_cases']:,} normal. Accuracy: {ctx['model_accuracy']}%."
    if any(w in t for w in ['accuracy','performance','score']): return f"Accuracy: {ctx['model_accuracy']}% on {ctx['test_samples']:,} samples. AUC: {ctx['auc_roc']}%. Theft F1: {ctx['f1_theft']}%."
    if any(w in t for w in ['theft','risk','fraud']): return f"{ctx['theft_cases']:,} theft consumers ({ctx['theft_percentage']}%). Model flagged {ctx['theft_detected']:,} in test set."
    if any(w in t for w in ['feature','importance']): return f"Top signals: {tf}."
    if any(w in t for w in ['confusion','matrix']): return f"TN:{cm['tn']:,} FP:{cm['fp']:,} FN:{cm['fn']:,} TP:{cm['tp']:,}."
    if any(w in t for w in ['dashboard','chart']): return "Dashboard → class distribution, monthly trend, feature importance."
    if any(w in t for w in ['analysis','prediction']): return "Analysis → individual predictions with confidence scores."
    if any(w in t for w in ['report','auc','f1']): return "Report → full evaluation metrics."
    if any(w in t for w in ['compare','pattern']): return "Compare → theft vs normal side by side."
    return "Try: 'model accuracy', 'high-risk consumers', 'top features', 'which page for predictions'."

@app.route('/api/chat', methods=['POST'])
@login_required
def chat():
    payload = request.get_json(silent=True) or {}
    message = str(payload.get('message',''))[:800]
    ctx = get_ai_context()
    return jsonify({'reply': make_ai_reply(message, ctx),
                    'context': {'accuracy': ctx['model_accuracy'],
                                'theft_percentage': ctx['theft_percentage'],
                                'total_consumers':  ctx['total_consumers'],
                                'top_features':     ctx['top_features']},
                    'suggestions': ['Explain model accuracy','What are high-risk consumers?',
                                    'Show important features','Which page for predictions?']})

# ─── CONTACT ──────────────────────────────────────────────────────────────────

@app.route('/api/contact', methods=['POST'])
@login_required
def send_contact_mail():
    import smtplib
    from email.mime.multipart import MIMEMultipart
    from email.mime.text import MIMEText
    payload = request.get_json(silent=True) or {}
    name    = str(payload.get('name','')).strip()[:100]
    email   = str(payload.get('email','')).strip()[:150]
    subject = str(payload.get('subject','')).strip()[:200]
    message = str(payload.get('message','')).strip()[:2000]
    copy_me = bool(payload.get('copy_me', False))
    if not all([name, email, subject, message]):
        return jsonify({'success': False, 'error': 'All fields are required.'}), 400
    SMTP_HOST='smtp.gmail.com'; SMTP_PORT=587
    SMTP_USER='adityanair2005@gmail.com'
    SMTP_PASSWORD='your_app_password_here'   # ← replace with Gmail App Password
    RECIPIENT='adityanair2005@gmail.com'
    try:
        msg = MIMEMultipart('alternative')
        msg['Subject']  = f'[SGCC Contact] {subject} — from {name}'
        msg['From']     = SMTP_USER; msg['To'] = RECIPIENT; msg['Reply-To'] = email
        html = f"""<div style="font-family:Inter,sans-serif;background:#0a0e1a;padding:32px;max-width:600px;margin:auto;">
          <div style="background:#111d30;border:1px solid #1e3a5f;border-radius:12px;padding:28px;">
            <div style="color:#00d4ff;font-size:1.2rem;">⚡ SGCC Theft Detector — Contact</div>
            <hr style="border-color:#1e3a5f;margin:16px 0"/>
            <p style="color:#e0e6f0;"><b>From:</b> {name} &lt;{email}&gt;</p>
            <p style="color:#e0e6f0;"><b>Subject:</b> {subject}</p>
            <hr style="border-color:#1e3a5f;margin:16px 0"/>
            <div style="color:#c0d0e0;white-space:pre-wrap;">{message}</div>
          </div></div>"""
        msg.attach(MIMEText(f"From: {name}\nEmail: {email}\nSubject: {subject}\n\n{message}", 'plain'))
        msg.attach(MIMEText(html, 'html'))
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as srv:
            srv.starttls(); srv.login(SMTP_USER, SMTP_PASSWORD)
            srv.sendmail(SMTP_USER, RECIPIENT, msg.as_string())
            if copy_me:
                cp = MIMEMultipart('alternative')
                cp['Subject'] = f'[SGCC] Copy: {subject}'
                cp['From'] = SMTP_USER; cp['To'] = email
                cp.attach(MIMEText(html, 'html'))
                srv.sendmail(SMTP_USER, email, cp.as_string())
        return jsonify({'success': True})
    except smtplib.SMTPAuthenticationError:
        return jsonify({'success': False, 'error': 'SMTP auth failed. Check App Password.'}), 500
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

# ─── ADMIN API ────────────────────────────────────────────────────────────────

@app.route('/api/admin/stats')
@admin_required
def admin_stats():
    conn = get_db_connection(); cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM users");                                             total  = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM users WHERE role='admin'");                         admins = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM users WHERE is_active=1");                          active = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM users WHERE DATE(created_at)=CURDATE()");           today  = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM users WHERE created_at>=DATE_SUB(NOW(),INTERVAL 7 DAY)");  week   = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM users WHERE last_login>=DATE_SUB(NOW(),INTERVAL 24 HOUR)"); h24   = cur.fetchone()[0]
    cur.close(); conn.close()
    return jsonify({'total_users': total, 'admin_count': admins, 'active_users': active,
                    'new_today': today, 'new_week': week, 'active_24h': h24})

@app.route('/api/admin/users')
@admin_required
def admin_users():
    conn = get_db_connection(); cur = conn.cursor()
    cur.execute("""SELECT id, username, email, role, is_active,
                          DATE_FORMAT(created_at,'%d %b %Y, %H:%i'),
                          DATE_FORMAT(last_login, '%d %b %Y, %H:%i'),
                          login_count
                   FROM users ORDER BY created_at DESC""")
    rows = cur.fetchall(); cur.close(); conn.close()
    return jsonify([{'id':r[0],'username':r[1],'email':r[2],'role':r[3] or 'user',
                     'is_active': bool(r[4]) if r[4] is not None else True,
                     'created_at':r[5] or '—','last_login':r[6] or 'Never',
                     'login_count':r[7] or 0} for r in rows])

@app.route('/api/admin/user/<int:uid>/toggle', methods=['POST'])
@admin_required
def admin_toggle_user(uid):
    if uid == session.get('user_id'):
        return jsonify({'success': False, 'error': "Can't deactivate yourself."}), 400
    conn = get_db_connection(); cur = conn.cursor()
    cur.execute("SELECT is_active FROM users WHERE id=%s", (uid,))
    row = cur.fetchone()
    if not row: cur.close(); conn.close(); return jsonify({'success':False,'error':'Not found.'}),404
    new = 0 if row[0] else 1
    cur.execute("UPDATE users SET is_active=%s WHERE id=%s", (new, uid))
    conn.commit(); cur.close(); conn.close()
    return jsonify({'success': True, 'is_active': bool(new)})

@app.route('/api/admin/user/<int:uid>/role', methods=['POST'])
@admin_required
def admin_change_role(uid):
    payload  = request.get_json(silent=True) or {}
    new_role = payload.get('role','user')
    if new_role not in ('user','admin'):
        return jsonify({'success':False,'error':'Invalid role.'}),400
    conn = get_db_connection(); cur = conn.cursor()
    cur.execute("UPDATE users SET role=%s WHERE id=%s", (new_role, uid))
    conn.commit(); cur.close(); conn.close()
    return jsonify({'success': True})

@app.route('/api/admin/user/<int:uid>/delete', methods=['POST'])
@admin_required
def admin_delete_user(uid):
    if uid == session.get('user_id'):
        return jsonify({'success':False,'error':"Can't delete yourself."}),400
    conn = get_db_connection(); cur = conn.cursor()
    cur.execute("DELETE FROM users WHERE id=%s", (uid,))
    conn.commit(); cur.close(); conn.close()
    return jsonify({'success': True})

@app.route('/unauthorized')
@login_required
def unauthorized():
    return render_template('unauthorized.html', username=session['user'])

@app.route('/api/admin/registrations')
@admin_required
def admin_registrations():
    conn = get_db_connection(); cur = conn.cursor()
    cur.execute("""SELECT DATE_FORMAT(created_at,'%d %b'), COUNT(*)
                   FROM users WHERE created_at>=DATE_SUB(NOW(),INTERVAL 30 DAY)
                   GROUP BY DATE(created_at) ORDER BY DATE(created_at)""")
    rows = cur.fetchall(); cur.close(); conn.close()
    return jsonify({'labels':[r[0] for r in rows],'values':[r[1] for r in rows]})

# ─── EXPORT ROUTES ────────────────────────────────────────────────────────────

from io import BytesIO
from flask import send_file
import openpyxl
from openpyxl.styles import PatternFill, Font, Alignment, Border, Side
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, HRFlowable
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_LEFT

# Colour palette matching the dark sci-fi UI
DARK_BG    = colors.HexColor('#0a0e1a')
CARD_BG    = colors.HexColor('#111d30')
CYAN       = colors.HexColor('#00d4ff')
GREEN      = colors.HexColor('#00ff88')
RED        = colors.HexColor('#ff4757')
YELLOW     = colors.HexColor('#ffd700')
WHITE      = colors.HexColor('#e0e6f0')
MUTED      = colors.HexColor('#8899aa')
BORDER_COL = colors.HexColor('#1e3a5f')

def _pdf_styles():
    styles = getSampleStyleSheet()
    return {
        'title': ParagraphStyle('title', fontSize=18, textColor=CYAN,
                                fontName='Helvetica-Bold', alignment=TA_CENTER, spaceAfter=4),
        'sub':   ParagraphStyle('sub',   fontSize=9,  textColor=MUTED,
                                fontName='Helvetica',    alignment=TA_CENTER, spaceAfter=12),
        'label': ParagraphStyle('label', fontSize=10, textColor=WHITE,
                                fontName='Helvetica-Bold', spaceAfter=6),
        'body':  ParagraphStyle('body',  fontSize=9,  textColor=WHITE,
                                fontName='Helvetica',    spaceAfter=4),
    }

# ── Individual Consumer — PDF ──────────────────────────────────────────────────
@app.route('/export/consumer/<cons_id>/pdf')
@login_required
def export_consumer_pdf(cons_id):
    row = df[df['CONS_NO'] == cons_id]
    if row.empty:
        return jsonify({'error': 'Consumer not found'}), 404
    row = row.iloc[0]
    flag = int(row['FLAG']) if not pd.isna(row['FLAG']) else -1
    date_cols = [c for c in df.columns if c not in ['CONS_NO', 'FLAG']]
    readings  = row[date_cols].fillna(0).astype(float)
    feat_vals = row[feature_cols].fillna(0).values.reshape(1, -1)
    pred  = int(model.predict(feat_vals)[0])
    prob  = round(float(model.predict_proba(feat_vals)[0][1]) * 100, 1)
    non_zero = readings[readings > 0]

    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4,
                            leftMargin=15*mm, rightMargin=15*mm,
                            topMargin=15*mm,  bottomMargin=15*mm)
    S = _pdf_styles()
    story = []

    story.append(Paragraph("SGCC Electricity Theft Detection", S['title']))
    story.append(Paragraph("Consumer Analysis Report", S['sub']))
    story.append(HRFlowable(width="100%", thickness=1, color=CYAN, spaceAfter=10))

    status_color = RED if pred == 1 else GREEN
    summary_data = [
        ['Consumer ID', cons_id,           'Prediction',   'THEFT' if pred==1 else 'NORMAL'],
        ['Actual Flag', 'Theft' if flag==1 else ('Normal' if flag==0 else 'Unknown'),
                                           'Confidence',   f'{prob}%'],
        ['Total Consumption', f"{round(float(readings.sum()),2)} kWh",
                                           'Avg Daily',    f"{round(float(readings.mean()),4)} kWh"],
        ['Active Days', f"{len(date_cols) - int((readings==0).sum())} / {len(date_cols)}",
                                           'Max Day',      f"{round(float(readings.max()),2)} kWh"],
        ['Zero-Reading Days', str(int((readings==0).sum())),
                                           'Avg (active)', f"{round(float(non_zero.mean()),4) if len(non_zero) else 0} kWh"],
    ]
    tbl = Table(summary_data, colWidths=[42*mm, 48*mm, 42*mm, 38*mm])
    tbl.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), CARD_BG),
        ('BACKGROUND', (0,0), (0,-1), DARK_BG),
        ('BACKGROUND', (2,0), (2,-1), DARK_BG),
        ('TEXTCOLOR',  (0,0), (-1,-1), WHITE),
        ('TEXTCOLOR',  (0,0), (0,-1), CYAN),
        ('TEXTCOLOR',  (2,0), (2,-1), CYAN),
        ('TEXTCOLOR',  (3,0), (3,0), status_color),
        ('FONTNAME',   (0,0), (-1,-1), 'Helvetica'),
        ('FONTNAME',   (0,0), (0,-1), 'Helvetica-Bold'),
        ('FONTNAME',   (2,0), (2,-1), 'Helvetica-Bold'),
        ('FONTSIZE',   (0,0), (-1,-1), 9),
        ('FONTNAME',   (3,0), (3,0), 'Helvetica-Bold'),
        ('FONTSIZE',   (3,0), (3,0), 10),
        ('GRID',       (0,0), (-1,-1), 0.5, BORDER_COL),
        ('ROWBACKGROUNDS', (0,0), (-1,-1), [CARD_BG, colors.HexColor('#0d1525')]),
        ('PADDING',    (0,0), (-1,-1), 6),
        ('VALIGN',     (0,0), (-1,-1), 'MIDDLE'),
    ]))
    story.append(tbl)
    story.append(Spacer(1, 8*mm))

    # Monthly data table (last 12 months)
    monthly = {}
    for col, val in zip(date_cols, readings):
        try:
            parts = col.split('/')
            key   = f"{parts[2]}-{parts[0].zfill(2)}"
            monthly[key] = monthly.get(key, 0) + float(val)
        except Exception:
            pass
    monthly_sorted = dict(sorted(monthly.items()))
    recent_months  = list(monthly_sorted.items())[-12:]

    story.append(Paragraph("Monthly Consumption (Last 12 Months)", S['label']))
    m_header = [['Month', 'Consumption (kWh)']]
    m_rows   = [[k, round(v, 2)] for k, v in recent_months]
    m_tbl    = Table(m_header + m_rows, colWidths=[80*mm, 80*mm])
    m_tbl.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), CYAN),
        ('TEXTCOLOR',  (0,0), (-1,0), DARK_BG),
        ('FONTNAME',   (0,0), (-1,0), 'Helvetica-Bold'),
        ('BACKGROUND', (0,1), (-1,-1), CARD_BG),
        ('TEXTCOLOR',  (0,1), (-1,-1), WHITE),
        ('ROWBACKGROUNDS', (0,1), (-1,-1), [CARD_BG, colors.HexColor('#0d1525')]),
        ('GRID',       (0,0), (-1,-1), 0.5, BORDER_COL),
        ('FONTSIZE',   (0,0), (-1,-1), 9),
        ('PADDING',    (0,0), (-1,-1), 6),
        ('ALIGN',      (1,0), (1,-1), 'RIGHT'),
    ]))
    story.append(m_tbl)

    story.append(Spacer(1, 6*mm))
    story.append(HRFlowable(width="100%", thickness=0.5, color=BORDER_COL))
    from datetime import datetime
    story.append(Paragraph(
        f"Generated by SGCC AI Theft Detection System  |  {datetime.now().strftime('%d %b %Y, %H:%M')}  |  User: {session['user']}",
        S['sub']))

    doc.build(story)
    buf.seek(0)
    return send_file(buf, mimetype='application/pdf',
                     as_attachment=True,
                     download_name=f'SGCC_Consumer_{cons_id}.pdf')


# ── Individual Consumer — Excel ────────────────────────────────────────────────
@app.route('/export/consumer/<cons_id>/excel')
@login_required
def export_consumer_excel(cons_id):
    row = df[df['CONS_NO'] == cons_id]
    if row.empty:
        return jsonify({'error': 'Consumer not found'}), 404
    row = row.iloc[0]
    flag = int(row['FLAG']) if not pd.isna(row['FLAG']) else -1
    date_cols = [c for c in df.columns if c not in ['CONS_NO', 'FLAG']]
    readings  = row[date_cols].fillna(0).astype(float)
    feat_vals = row[feature_cols].fillna(0).values.reshape(1, -1)
    pred  = int(model.predict(feat_vals)[0])
    prob  = round(float(model.predict_proba(feat_vals)[0][1]) * 100, 1)

    wb = openpyxl.Workbook()

    hdr_fill   = PatternFill("solid", fgColor="00D4FF")
    dark_fill  = PatternFill("solid", fgColor="0A0E1A")
    card_fill  = PatternFill("solid", fgColor="111D30")
    alt_fill   = PatternFill("solid", fgColor="0D1525")
    theft_fill = PatternFill("solid", fgColor="FF4757")
    ok_fill    = PatternFill("solid", fgColor="00FF88")
    hdr_font   = Font(bold=True, color="0A0E1A", name="Calibri", size=11)
    white_font = Font(color="E0E6F0", name="Calibri", size=10)
    cyan_font  = Font(bold=True, color="00D4FF", name="Calibri", size=10)
    thin       = Side(style='thin', color="1E3A5F")
    border     = Border(left=thin, right=thin, top=thin, bottom=thin)

    def style_cell(cell, fill, font, align='left', bold=False):
        cell.fill      = fill
        cell.font      = Font(bold=bold, color=font.color, name=font.name, size=font.size)
        cell.alignment = Alignment(horizontal=align, vertical='center')
        cell.border    = border

    # Sheet 1: Summary
    ws = wb.active
    ws.title = "Summary"
    ws.sheet_view.showGridLines = False

    ws.merge_cells('A1:D1')
    ws['A1'] = 'SGCC Consumer Report'
    ws['A1'].fill      = dark_fill
    ws['A1'].font      = Font(bold=True, color="00D4FF", name="Calibri", size=14)
    ws['A1'].alignment = Alignment(horizontal='center', vertical='center')
    ws.row_dimensions[1].height = 30

    for ci, h in enumerate(['Field', 'Value', 'Field', 'Value'], 1):
        c = ws.cell(row=2, column=ci, value=h)
        style_cell(c, hdr_fill, hdr_font, 'center', True)
    ws.row_dimensions[2].height = 20

    summary = [
        ('Consumer ID', cons_id,                     'Prediction',    'THEFT' if pred==1 else 'NORMAL'),
        ('Actual Flag', 'Theft' if flag==1 else ('Normal' if flag==0 else 'Unknown'),
                                                      'Confidence',    f'{prob}%'),
        ('Total kWh',   round(float(readings.sum()),2),'Avg Daily kWh', round(float(readings.mean()),4)),
        ('Active Days', len(date_cols)-int((readings==0).sum()), 'Total Days', len(date_cols)),
        ('Zero Days',   int((readings==0).sum()),     'Max Day kWh',   round(float(readings.max()),2)),
        ('Model Acc.',  f'{accuracy}%',               'Risk Score',    f'{prob}%'),
    ]
    for ri, (f1,v1,f2,v2) in enumerate(summary, 3):
        fill = card_fill if ri % 2 == 1 else alt_fill
        for ci, val in enumerate([f1,v1,f2,v2], 1):
            c = ws.cell(row=ri, column=ci, value=val)
            if ci in (1,3):
                style_cell(c, fill, cyan_font, 'left', True)
            elif ci == 4 and ri == 3:
                p_fill = theft_fill if pred==1 else ok_fill
                p_font = Font(bold=True, color="0A0E1A", name="Calibri", size=10)
                style_cell(c, p_fill, p_font, 'center', True)
            else:
                style_cell(c, fill, white_font)
        ws.row_dimensions[ri].height = 18

    for col, width in zip('ABCD', [22,22,22,22]):
        ws.column_dimensions[col].width = width

    # Sheet 2: Daily Readings
    ws2 = wb.create_sheet("Daily Readings")
    ws2.sheet_view.showGridLines = False
    for ci, h in enumerate(['Date', 'Consumption (kWh)'], 1):
        c = ws2.cell(row=1, column=ci, value=h)
        style_cell(c, hdr_fill, hdr_font, 'center', True)
    ws2.row_dimensions[1].height = 20
    for ri, (d, v) in enumerate(zip(date_cols, readings), 2):
        fill = card_fill if ri % 2 == 0 else alt_fill
        c1 = ws2.cell(row=ri, column=1, value=d)
        c2 = ws2.cell(row=ri, column=2, value=round(float(v), 4))
        style_cell(c1, fill, white_font)
        style_cell(c2, fill, white_font, 'right')
    ws2.column_dimensions['A'].width = 20
    ws2.column_dimensions['B'].width = 22

    # Sheet 3: Monthly Summary
    ws3 = wb.create_sheet("Monthly Summary")
    ws3.sheet_view.showGridLines = False
    monthly = {}
    for col, val in zip(date_cols, readings):
        try:
            parts = col.split('/')
            key   = f"{parts[2]}-{parts[0].zfill(2)}"
            monthly[key] = monthly.get(key, 0) + float(val)
        except Exception:
            pass
    monthly_sorted = dict(sorted(monthly.items()))
    for ci, h in enumerate(['Month', 'Total Consumption (kWh)'], 1):
        c = ws3.cell(row=1, column=ci, value=h)
        style_cell(c, hdr_fill, hdr_font, 'center', True)
    ws3.row_dimensions[1].height = 20
    for ri, (k, v) in enumerate(monthly_sorted.items(), 2):
        fill = card_fill if ri % 2 == 0 else alt_fill
        c1 = ws3.cell(row=ri, column=1, value=k)
        c2 = ws3.cell(row=ri, column=2, value=round(v, 2))
        style_cell(c1, fill, white_font)
        style_cell(c2, fill, white_font, 'right')
    ws3.column_dimensions['A'].width = 18
    ws3.column_dimensions['B'].width = 25

    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    return send_file(buf,
                     mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                     as_attachment=True,
                     download_name=f'SGCC_Consumer_{cons_id}.xlsx')


# ── Batch Predictions — PDF ────────────────────────────────────────────────────
@app.route('/export/batch/pdf')
@login_required
def export_batch_pdf():
    sample    = X_test.head(200)
    preds     = model.predict(sample).tolist()
    probs     = model.predict_proba(sample)[:, 1].tolist()
    actuals   = y_test.head(200).tolist()

    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4,
                            leftMargin=12*mm, rightMargin=12*mm,
                            topMargin=12*mm,  bottomMargin=12*mm)
    S = _pdf_styles()
    story = []

    story.append(Paragraph("SGCC Electricity Theft Detection", S['title']))
    story.append(Paragraph("Batch Prediction Report — Top 200 Test Consumers", S['sub']))
    story.append(HRFlowable(width="100%", thickness=1, color=CYAN, spaceAfter=8))

    total_theft = sum(preds)
    correct     = sum(1 for p,a in zip(preds,actuals) if p==int(a))
    stats_data  = [
        ['Total Consumers', str(len(preds)),  'Theft Detected',  str(total_theft)],
        ['Normal Consumers', str(len(preds)-total_theft), 'Correct Predictions', f'{correct}/{len(preds)}'],
        ['Theft Rate', f'{round(total_theft/len(preds)*100,1)}%', 'Accuracy (batch)', f'{round(correct/len(preds)*100,1)}%'],
    ]
    stbl = Table(stats_data, colWidths=[45*mm, 40*mm, 50*mm, 40*mm])
    stbl.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), CARD_BG),
        ('BACKGROUND', (0,0), (0,-1), DARK_BG),
        ('BACKGROUND', (2,0), (2,-1), DARK_BG),
        ('TEXTCOLOR',  (0,0), (-1,-1), WHITE),
        ('TEXTCOLOR',  (0,0), (0,-1), CYAN),
        ('TEXTCOLOR',  (2,0), (2,-1), CYAN),
        ('GRID',       (0,0), (-1,-1), 0.5, BORDER_COL),
        ('FONTNAME',   (0,0), (0,-1), 'Helvetica-Bold'),
        ('FONTNAME',   (2,0), (2,-1), 'Helvetica-Bold'),
        ('FONTSIZE',   (0,0), (-1,-1), 9),
        ('PADDING',    (0,0), (-1,-1), 6),
    ]))
    story.append(stbl)
    story.append(Spacer(1, 6*mm))

    story.append(Paragraph("Individual Predictions", S['label']))
    tbl_header = [['#', 'Consumer ID', 'Predicted', 'Confidence', 'Actual', 'Correct?']]
    tbl_rows   = []
    for i, (p, prob, a) in enumerate(zip(preds, probs, actuals)):
        tbl_rows.append([
            str(i+1),
            f'CONS-{str(i+1).zfill(5)}',
            'THEFT' if p==1 else 'NORMAL',
            f'{round(prob*100,1)}%',
            'Theft' if int(a)==1 else 'Normal',
            'YES' if p==int(a) else 'NO'
        ])
    full_tbl = Table(tbl_header + tbl_rows,
                     colWidths=[10*mm, 38*mm, 28*mm, 28*mm, 28*mm, 18*mm],
                     repeatRows=1)
    row_styles = [
        ('BACKGROUND', (0,0), (-1,0), CYAN),
        ('TEXTCOLOR',  (0,0), (-1,0), DARK_BG),
        ('FONTNAME',   (0,0), (-1,0), 'Helvetica-Bold'),
        ('FONTSIZE',   (0,0), (-1,-1), 8),
        ('GRID',       (0,0), (-1,-1), 0.3, BORDER_COL),
        ('PADDING',    (0,0), (-1,-1), 4),
        ('ALIGN',      (0,0), (-1,-1), 'CENTER'),
        ('VALIGN',     (0,0), (-1,-1), 'MIDDLE'),
    ]
    for ri, (p, a) in enumerate(zip(preds, actuals), 1):
        bg = colors.HexColor('#0d1525') if ri%2==0 else CARD_BG
        row_styles.append(('BACKGROUND', (0,ri), (-1,ri), bg))
        row_styles.append(('TEXTCOLOR',  (0,ri), (-1,ri), WHITE))
        row_styles.append(('TEXTCOLOR', (2,ri), (2,ri), RED if p==1 else GREEN))
        row_styles.append(('TEXTCOLOR', (5,ri), (5,ri), GREEN if p==int(a) else RED))
    full_tbl.setStyle(TableStyle(row_styles))
    story.append(full_tbl)

    story.append(Spacer(1, 5*mm))
    story.append(HRFlowable(width="100%", thickness=0.5, color=BORDER_COL))
    from datetime import datetime
    story.append(Paragraph(
        f"Generated by SGCC AI Theft Detection System  |  {datetime.now().strftime('%d %b %Y, %H:%M')}  |  User: {session['user']}",
        S['sub']))

    doc.build(story)
    buf.seek(0)
    return send_file(buf, mimetype='application/pdf',
                     as_attachment=True,
                     download_name='SGCC_Batch_Predictions.pdf')


# ── Batch Predictions — Excel ──────────────────────────────────────────────────
@app.route('/export/batch/excel')
@login_required
def export_batch_excel():
    sample  = X_test.head(200)
    preds   = model.predict(sample).tolist()
    probs   = model.predict_proba(sample)[:, 1].tolist()
    actuals = y_test.head(200).tolist()

    wb = openpyxl.Workbook()

    hdr_fill  = PatternFill("solid", fgColor="00D4FF")
    dark_fill = PatternFill("solid", fgColor="0A0E1A")
    card_fill = PatternFill("solid", fgColor="111D30")
    alt_fill  = PatternFill("solid", fgColor="0D1525")
    theft_fill= PatternFill("solid", fgColor="FF4757")
    ok_fill   = PatternFill("solid", fgColor="00FF88")
    hdr_font  = Font(bold=True, color="0A0E1A", name="Calibri", size=11)
    white_font= Font(color="E0E6F0", name="Calibri", size=10)
    cyan_font = Font(bold=True, color="00D4FF", name="Calibri", size=10)
    thin      = Side(style='thin', color="1E3A5F")
    border    = Border(left=thin, right=thin, top=thin, bottom=thin)

    # Sheet 1: Summary
    ws = wb.active
    ws.title = "Summary"
    ws.sheet_view.showGridLines = False

    ws.merge_cells('A1:B1')
    ws['A1'] = 'SGCC Batch Prediction Report'
    ws['A1'].fill      = dark_fill
    ws['A1'].font      = Font(bold=True, color="00D4FF", name="Calibri", size=14)
    ws['A1'].alignment = Alignment(horizontal='center', vertical='center')
    ws.row_dimensions[1].height = 30

    total_theft = sum(preds)
    correct     = sum(1 for p,a in zip(preds,actuals) if p==int(a))
    summary = [
        ('Metric', 'Value'),
        ('Total Consumers', len(preds)),
        ('Theft Detected',  total_theft),
        ('Normal Consumers', len(preds)-total_theft),
        ('Correct Predictions', f'{correct}/{len(preds)}'),
        ('Batch Accuracy', f'{round(correct/len(preds)*100,1)}%'),
        ('Theft Rate', f'{round(total_theft/len(preds)*100,1)}%'),
        ('Model Accuracy', f'{accuracy}%'),
    ]
    for ri, (f, v) in enumerate(summary, 2):
        fill = hdr_fill if ri==2 else (card_fill if ri%2==0 else alt_fill)
        font = hdr_font if ri==2 else white_font
        c1 = ws.cell(row=ri, column=1, value=f)
        c2 = ws.cell(row=ri, column=2, value=v)
        for c in [c1, c2]:
            c.fill = fill; c.font = font
            c.alignment = Alignment(horizontal='center', vertical='center')
            c.border = border
        ws.row_dimensions[ri].height = 18
    ws.column_dimensions['A'].width = 25
    ws.column_dimensions['B'].width = 20

    # Sheet 2: All Predictions
    ws2 = wb.create_sheet("Predictions")
    ws2.sheet_view.showGridLines = False
    headers = ['#', 'Consumer ID', 'Predicted Label', 'Confidence (%)', 'Actual Label', 'Correct?']
    for ci, h in enumerate(headers, 1):
        c = ws2.cell(row=1, column=ci, value=h)
        c.fill = hdr_fill; c.font = hdr_font
        c.alignment = Alignment(horizontal='center', vertical='center')
        c.border = border
    ws2.row_dimensions[1].height = 20

    for ri, (p, prob, a) in enumerate(zip(preds, probs, actuals), 2):
        fill  = card_fill if ri%2==0 else alt_fill
        correct_val = p == int(a)
        row_data = [
            ri-1,
            f'CONS-{str(ri-1).zfill(5)}',
            'THEFT' if p==1 else 'NORMAL',
            round(prob*100, 1),
            'Theft' if int(a)==1 else 'Normal',
            'Yes' if correct_val else 'No'
        ]
        for ci, val in enumerate(row_data, 1):
            c = ws2.cell(row=ri, column=ci, value=val)
            c.fill = fill; c.border = border
            c.alignment = Alignment(horizontal='center', vertical='center')
            if ci == 3:
                c.font = Font(bold=True, color="FF4757" if p==1 else "00FF88", name="Calibri", size=10)
            elif ci == 6:
                c.font = Font(bold=True, color="00FF88" if correct_val else "FF4757", name="Calibri", size=10)
            else:
                c.font = white_font
        ws2.row_dimensions[ri].height = 16

    ws2.column_dimensions['A'].width = 8
    ws2.column_dimensions['B'].width = 20
    ws2.column_dimensions['C'].width = 18
    ws2.column_dimensions['D'].width = 18
    ws2.column_dimensions['E'].width = 16
    ws2.column_dimensions['F'].width = 12

    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    return send_file(buf,
                     mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                     as_attachment=True,
                     download_name='SGCC_Batch_Predictions.xlsx')

# ─── RUN ──────────────────────────────────────────────────────────────────────

if __name__ == '__main__':
    app.run(debug=True, use_reloader=False)