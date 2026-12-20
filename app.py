import os, re, secrets, sqlite3, uuid
from datetime import datetime, timedelta, timezone
from functools import wraps
from pathlib import Path
from flask import Flask, render_template, request, redirect, url_for, session, flash, abort, send_file
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

BASE = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("TYRISBON_DATA_DIR", BASE / "private_data"))
AUDIO_DIR = DATA_DIR / "audio"
DB_PATH = Path(os.environ.get("TYRISBON_DB_PATH", BASE / "instance" / "tyrisbon.sqlite3"))
AUDIO_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH.parent.mkdir(parents=True, exist_ok=True)

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "CHANGE-THIS-TO-A-LONG-RANDOM-SECRET-BEFORE-DEPLOYING")
app.config["MAX_CONTENT_LENGTH"] = 50 * 1024 * 1024  # 50 MB per upload
ALLOWED_EXTENSIONS = {"webm", "wav", "mp3", "m4a", "ogg", "oga", "mp4"}
ALLOWED_MIMES = {"audio/webm", "audio/wav", "audio/x-wav", "audio/mpeg", "audio/mp3",
                 "audio/mp4", "audio/x-m4a", "audio/ogg", "application/octet-stream"}

def db():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con

def init_db():
    with db() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS links (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            owner_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            token TEXT NOT NULL UNIQUE,
            title TEXT NOT NULL,
            max_submissions INTEGER NOT NULL DEFAULT 0,
            expires_at TEXT,
            active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS recordings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            link_id INTEGER NOT NULL REFERENCES links(id) ON DELETE CASCADE,
            sender_name TEXT NOT NULL,
            original_name TEXT NOT NULL,
            stored_name TEXT NOT NULL UNIQUE,
            mime_type TEXT NOT NULL,
            size_bytes INTEGER NOT NULL,
            created_at TEXT NOT NULL
        );
        """)
        user_columns = {row["name"] for row in con.execute("PRAGMA table_info(users)").fetchall()}
        if "privacy_accepted_at" not in user_columns:
            con.execute("ALTER TABLE users ADD COLUMN privacy_accepted_at TEXT")
        if "privacy_version" not in user_columns:
            con.execute("ALTER TABLE users ADD COLUMN privacy_version TEXT")
init_db()

def now_iso():
    return datetime.now(timezone.utc).isoformat()

def csrf_token():
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_urlsafe(32)
    return session["_csrf"]

@app.context_processor
def inject_csrf():
    return {"csrf_token": csrf_token}

@app.before_request
def check_csrf():
    if request.method == "POST":
        sent = request.form.get("_csrf") or request.headers.get("X-CSRF-Token")
        expected = session.get("_csrf", "")
        if not sent or not secrets.compare_digest(sent, expected):
            abort(400, "Güvenlik doğrulaması başarısız. Sayfayı yenileyip tekrar deneyin.")

def login_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            return redirect(url_for("login", next=request.path))
        return fn(*args, **kwargs)
    return wrapped

def current_user():
    if not session.get("user_id"):
        return None
    with db() as con:
        return con.execute("SELECT id,email FROM users WHERE id=?", (session["user_id"],)).fetchone()

@app.get("/gizlilik")
def privacy():
    return render_template("privacy.html")

@app.get("/")
def home():
    return render_template("home.html", user=current_user())

@app.route("/kayit-ol", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        consent = request.form.get("privacy_consent") == "yes"
        if not consent:
            flash("Hesap oluşturmak için gizlilik metnini kabul etmelisiniz.", "error")
        elif not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            flash("Geçerli bir e-posta adresi girin.", "error")
        elif len(password) < 10:
            flash("Şifre en az 10 karakter olmalı.", "error")
        else:
            try:
                with db() as con:
                    con.execute("INSERT INTO users(email,password_hash,created_at,privacy_accepted_at,privacy_version) VALUES(?,?,?,?,?)",
                                (email, generate_password_hash(password), now_iso(), now_iso(), "1.0"))
                flash("Hesabınız oluşturuldu. Şimdi giriş yapabilirsiniz.", "success")
                return redirect(url_for("login"))
            except sqlite3.IntegrityError:
                flash("Bu e-posta adresi zaten kayıtlı.", "error")
    return render_template("auth.html", mode="register")

@app.route("/giris", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        with db() as con:
            user = con.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session["user_id"] = user["id"]
            session["_csrf"] = secrets.token_urlsafe(32)
            return redirect(url_for("dashboard"))
        flash("E-posta veya şifre hatalı.", "error")
    return render_template("auth.html", mode="login")

@app.post("/cikis")
@login_required
def logout():
    session.clear()
    return redirect(url_for("home"))

@app.get("/panel")
@login_required
def dashboard():
    user = current_user()
    with db() as con:
        links = con.execute("""
          SELECT l.*, COUNT(r.id) AS recording_count
          FROM links l LEFT JOIN recordings r ON r.link_id=l.id
          WHERE l.owner_id=? GROUP BY l.id ORDER BY l.id DESC
        """, (user["id"],)).fetchall()
        recordings = con.execute("""
          SELECT r.*, l.title AS link_title FROM recordings r
          JOIN links l ON l.id=r.link_id WHERE l.owner_id=?
          ORDER BY r.id DESC LIMIT 50
        """, (user["id"],)).fetchall()
    return render_template("dashboard.html", user=user, links=links, recordings=recordings)

@app.post("/baglanti-olustur")
@login_required
def create_link():
    title = request.form.get("title", "").strip()[:80] or "Ses kaydı"
    try:
        max_submissions = max(0, min(1000, int(request.form.get("max_submissions", "0"))))
    except ValueError:
        max_submissions = 0
    expiry_days = request.form.get("expiry_days", "0")
    try:
        days = max(0, min(365, int(expiry_days)))
    except ValueError:
        days = 0
    expires = (datetime.now(timezone.utc) + timedelta(days=days)).isoformat() if days else None
    token = secrets.token_urlsafe(24)
    with db() as con:
        con.execute("""INSERT INTO links(owner_id,token,title,max_submissions,expires_at,created_at)
                       VALUES(?,?,?,?,?,?)""",
                    (session["user_id"], token, title, max_submissions, expires, now_iso()))
    flash("Özel bağlantınız oluşturuldu.", "success")
    return redirect(url_for("dashboard"))

@app.post("/baglanti/<int:link_id>/durum")
@login_required
def toggle_link(link_id):
    with db() as con:
        link = con.execute("SELECT * FROM links WHERE id=? AND owner_id=?",
                           (link_id, session["user_id"])).fetchone()
        if not link: abort(404)
        con.execute("UPDATE links SET active=? WHERE id=?", (0 if link["active"] else 1, link_id))
    return redirect(url_for("dashboard"))

@app.post("/kayit/<int:recording_id>/sil")
@login_required
def delete_recording(recording_id):
    with db() as con:
        rec = con.execute("""SELECT r.* FROM recordings r JOIN links l ON l.id=r.link_id
                             WHERE r.id=? AND l.owner_id=?""",
                          (recording_id, session["user_id"])).fetchone()
        if not rec: abort(404)
        path = AUDIO_DIR / rec["stored_name"]
        con.execute("DELETE FROM recordings WHERE id=?", (recording_id,))
    path.unlink(missing_ok=True)
    flash("Kayıt silindi.", "success")
    return redirect(url_for("dashboard"))

@app.get("/dinle/<int:recording_id>")
@login_required
def play_recording(recording_id):
    with db() as con:
        rec = con.execute("""SELECT r.* FROM recordings r JOIN links l ON l.id=r.link_id
                             WHERE r.id=? AND l.owner_id=?""",
                          (recording_id, session["user_id"])).fetchone()
    if not rec: abort(404)
    return send_file(AUDIO_DIR / rec["stored_name"], mimetype=rec["mime_type"], as_attachment=False,
                     download_name=secure_filename(rec["original_name"]))

@app.get("/indir/<int:recording_id>")
@login_required
def download_recording(recording_id):
    with db() as con:
        rec = con.execute("""SELECT r.* FROM recordings r JOIN links l ON l.id=r.link_id
                             WHERE r.id=? AND l.owner_id=?""",
                          (recording_id, session["user_id"])).fetchone()
    if not rec: abort(404)
    return send_file(AUDIO_DIR / rec["stored_name"], mimetype=rec["mime_type"], as_attachment=True,
                     download_name=secure_filename(rec["original_name"]))

def get_public_link(token):
    with db() as con:
        return con.execute("SELECT * FROM links WHERE token=?", (token,)).fetchone()

def link_status(link):
    if not link or not link["active"]:
        return "Bu ses kayıt bağlantısı kapatılmış."
    if link["expires_at"] and datetime.fromisoformat(link["expires_at"]) < datetime.now(timezone.utc):
        return "Bu bağlantının kullanım süresi dolmuş."
    if link["max_submissions"]:
        with db() as con:
            count = con.execute("SELECT COUNT(*) FROM recordings WHERE link_id=?", (link["id"],)).fetchone()[0]
        if count >= link["max_submissions"]:
            return "Bu bağlantının kayıt limiti dolmuş."
    return None

@app.route("/gonder/<token>", methods=["GET", "POST"])
def send_audio(token):
    link = get_public_link(token)
    if not link:
        abort(404)
    problem = link_status(link)
    if request.method == "POST":
        if problem:
            return render_template("send.html", link=link, problem=problem, sent=False), 410
        sender = request.form.get("sender_name", "").strip()[:80] or "İsimsiz gönderici"
        audio = request.files.get("audio")
        if not audio or not audio.filename:
            flash("Önce bir ses kaydı seçin.", "error")
        else:
            ext = Path(audio.filename).suffix.lower().lstrip(".")
            mime = (audio.mimetype or "application/octet-stream").lower()
            if ext not in ALLOWED_EXTENSIONS or mime not in ALLOWED_MIMES:
                flash("Desteklenmeyen ses biçimi. WebM, WAV, MP3, M4A veya OGG deneyin.", "error")
            else:
                stored = f"{uuid.uuid4().hex}.{ext}"
                target = AUDIO_DIR / stored
                audio.save(target)
                size = target.stat().st_size
                if size == 0 or size > 50 * 1024 * 1024:
                    target.unlink(missing_ok=True)
                    flash("Dosya boş veya 50 MB sınırını aşıyor.", "error")
                else:
                    with db() as con:
                        # Recheck link and cap immediately before insert.
                        fresh = con.execute("SELECT * FROM links WHERE id=?", (link["id"],)).fetchone()
                        issue = link_status(fresh)
                        if issue:
                            target.unlink(missing_ok=True)
                            return render_template("send.html", link=link, problem=issue, sent=False), 410
                        con.execute("""INSERT INTO recordings(link_id,sender_name,original_name,stored_name,mime_type,size_bytes,created_at)
                                       VALUES(?,?,?,?,?,?,?)""",
                                    (link["id"], sender, secure_filename(audio.filename) or f"ses.{ext}",
                                     stored, mime, size, now_iso()))
                    return render_template("send.html", link=link, problem=None, sent=True)
    return render_template("send.html", link=link, problem=problem, sent=False)

@app.errorhandler(413)
def too_large(_):
    return "Dosya boyutu 50 MB sınırını aşıyor.", 413

@app.errorhandler(400)
def bad_request(e):
    return render_template("error.html", code=400, message=str(e)), 400

@app.errorhandler(404)
def not_found(_):
    return render_template("error.html", code=404, message="Aradığınız sayfa bulunamadı."), 404

if __name__ == "__main__":
    # Local development only. For public deployment use a production WSGI server.
    app.run(host="127.0.0.1", port=5000, debug=False)
