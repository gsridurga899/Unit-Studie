import os, re, sqlite3, random
from collections import Counter
from functools import wraps
from flask import Flask, Response, render_template, request, redirect, url_for, session, flash, send_from_directory, abort
from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash

try:
    import fitz  # PyMuPDF
except ImportError:
    fitz = None

ROOT = os.path.abspath(os.path.dirname(__file__))
DB = os.path.join(ROOT, "unit_studie.db")
UPLOADS = os.path.join(ROOT, "uploads")
os.makedirs(UPLOADS, exist_ok=True)
ALLOWED = {"pdf", "txt"}
app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "unit-studie-demo-change-me")
app.config["MAX_CONTENT_LENGTH"] = 15 * 1024 * 1024


def connect():
    db = sqlite3.connect(DB)
    db.row_factory = sqlite3.Row
    return db


def init_db():
    with connect() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS faculty(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            faculty_id TEXT UNIQUE NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS notes(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            course TEXT NOT NULL, department TEXT NOT NULL, regulation TEXT NOT NULL,
            semester TEXT NOT NULL, subject TEXT NOT NULL, unit TEXT NOT NULL,
            filename TEXT NOT NULL, original_name TEXT NOT NULL, extracted_text TEXT NOT NULL,
            uploaded_by TEXT NOT NULL, uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS quiz_results(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student TEXT NOT NULL, note_id INTEGER NOT NULL, score INTEGER NOT NULL,
            total INTEGER NOT NULL, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS downloads(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student TEXT NOT NULL, note_id INTEGER NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """)
        row = db.execute("SELECT id FROM faculty WHERE faculty_id='FAC001'").fetchone()
        if not row:
            db.execute("INSERT INTO faculty(faculty_id,email,password_hash) VALUES(?,?,?)",
                       ("FAC001", "faculty@unitstudie.com", generate_password_hash("Faculty@123")))


# Initialize the database for both `gunicorn app:app` and `gunicorn wsgi:app`.
init_db()


@app.route("/sitemap.xml")
def sitemap():
    base = "https://unit-studie-1.onrender.com"
    pages = ["/", "/explore", "/about"]
    urls = "".join(
        f"<url><loc>{base}{page}</loc></url>" for page in pages
    )
    xml = '<?xml version="1.0" encoding="UTF-8"?>' \
          '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' \
          + urls + '</urlset>'
    return Response(xml, mimetype="application/xml")


@app.route("/google26a110c6fcb12dde.html")
def google_site_verification():
    return send_from_directory(ROOT, "google26a110c6fcb12dde.html", mimetype="text/html")


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("faculty"):
            flash("Please sign in with your faculty account.", "error")
            return redirect(url_for("faculty_login"))
        return fn(*args, **kwargs)
    return wrapper


def extract_text(path):
    ext = path.rsplit(".", 1)[-1].lower()
    if ext == "txt":
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            return f.read()[:100000]
    if ext == "pdf" and fitz:
        doc = fitz.open(path)
        return "\n".join(page.get_text() for page in doc)[:100000]
    return ""


def sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if len(s.strip().split()) >= 5]


def summarize(text, count=5):
    parts = sentences(text)
    if not parts:
        return "There is not enough readable text in this file to create a summary."
    words = re.findall(r"[a-zA-Z]{3,}", text.lower())
    common = Counter(words)
    for w in ("the","and","for","that","with","this","from","are","was","were","has","have","into","which","their","will","can","you","your","about","unit"):
        common.pop(w, None)
    scored = []
    for i, s in enumerate(parts):
        tokens = re.findall(r"[a-zA-Z]{3,}", s.lower())
        score = sum(common.get(w, 0) for w in tokens) / max(len(tokens), 1)
        scored.append((score, i, s))
    chosen = sorted(sorted(scored, reverse=True)[:count], key=lambda x: x[1])
    return "\n".join("• " + s for _, _, s in chosen)


def make_quiz(text, amount=5):
    pool = []
    for s in sentences(text):
        words = re.findall(r"\b[A-Za-z][A-Za-z0-9-]{4,}\b", s)
        if len(words) >= 7 and len(s) <= 260:
            # Prefer a meaningful non-first word as the blank.
            answer = max(words[1:], key=len)
            question = re.sub(r"\b" + re.escape(answer) + r"\b", "________", s, count=1)
            pool.append((question, answer))
    random.shuffle(pool)
    quiz = []
    used = set()
    for q, answer in pool:
        if answer.lower() in used:
            continue
        used.add(answer.lower())
        distractors = [w for _, w in pool if w.lower() != answer.lower()]
        opts = [answer] + random.sample(distractors, min(3, len(set(distractors))))
        opts = list(dict.fromkeys(opts))
        while len(opts) < 4:
            opts.append("None of these")
        random.shuffle(opts)
        quiz.append({"question": q, "answer": answer, "options": opts[:4]})
        if len(quiz) == amount:
            break
    return quiz


@app.route("/")
def home():
    with connect() as db:
        count = db.execute("SELECT COUNT(*) n FROM notes").fetchone()["n"]
        subjects = db.execute("SELECT COUNT(DISTINCT subject) n FROM notes").fetchone()["n"]
    return render_template("home.html", note_count=count, subject_count=subjects)


@app.route("/explore", methods=["GET", "POST"])
def explore():
    keys = ["course", "department", "regulation", "semester", "subject"]
    filters = {k: request.values.get(k, "").strip() for k in keys}
    query = "SELECT * FROM notes WHERE 1=1"
    params = []
    for key, value in filters.items():
        if value:
            query += f" AND {key} LIKE ?"
            params.append(f"%{value}%")
    query += " ORDER BY course, department, semester, subject, unit"
    with connect() as db:
        notes = db.execute(query, params).fetchall()
    return render_template("explore.html", notes=notes, filters=filters)


@app.route("/note/<int:note_id>")
def note_detail(note_id):
    with connect() as db:
        note = db.execute("SELECT * FROM notes WHERE id=?", (note_id,)).fetchone()
    if not note:
        abort(404)
    return render_template("note.html", note=note)


@app.route("/faculty/login", methods=["GET", "POST"])
def faculty_login():
    if request.method == "POST":
        fid = request.form.get("faculty_id", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        with connect() as db:
            user = db.execute("SELECT * FROM faculty WHERE faculty_id=? AND email=?", (fid, email)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session["faculty"] = fid
            flash("Welcome! You are signed in.", "success")
            return redirect(url_for("upload"))
        flash("Login details did not match.", "error")
    return render_template("login.html")


@app.route("/faculty/logout")
def faculty_logout():
    session.pop("faculty", None)
    return redirect(url_for("home"))


@app.route("/faculty/upload", methods=["GET", "POST"])
@login_required
def upload():
    if request.method == "POST":
        fields = ["course", "department", "regulation", "semester", "subject", "unit"]
        data = {k: request.form.get(k, "").strip() for k in fields}
        file = request.files.get("file")
        if not all(data.values()):
            flash("Complete all course and unit details.", "error")
        elif not file or not file.filename:
            flash("Choose a PDF or TXT file.", "error")
        elif "." not in file.filename or file.filename.rsplit(".", 1)[1].lower() not in ALLOWED:
            flash("Only PDF and TXT files are supported in this demo.", "error")
        else:
            original = secure_filename(file.filename)
            stored = os.urandom(7).hex() + "_" + original
            path = os.path.join(UPLOADS, stored)
            file.save(path)
            text = extract_text(path)
            with connect() as db:
                db.execute("""INSERT INTO notes(course,department,regulation,semester,subject,unit,
                    filename,original_name,extracted_text,uploaded_by) VALUES(?,?,?,?,?,?,?,?,?,?)""",
                    (*[data[k] for k in fields], stored, original, text, session["faculty"]))
            flash("Notes uploaded successfully. AI tools are ready if the file contains readable text.", "success")
            return redirect(url_for("upload"))
    return render_template("upload.html")


@app.route("/download/<int:note_id>")
def download(note_id):
    with connect() as db:
        note = db.execute("SELECT * FROM notes WHERE id=?", (note_id,)).fetchone()
        if not note:
            abort(404)
        db.execute("INSERT INTO downloads(student,note_id) VALUES(?,?)", (session.get("student", "Guest"), note_id))
    return send_from_directory(UPLOADS, note["filename"], as_attachment=True, download_name=note["original_name"])


@app.route("/ai/<int:note_id>", methods=["GET", "POST"])
def ai_tools(note_id):
    with connect() as db:
        note = db.execute("SELECT * FROM notes WHERE id=?", (note_id,)).fetchone()
    if not note:
        abort(404)
    summary = None
    answer = None
    quiz = None
    if request.method == "POST":
        action = request.form.get("action")
        if action == "summary":
            summary = summarize(note["extracted_text"])
        elif action == "ask":
            question = request.form.get("question", "").strip()
            terms = set(re.findall(r"[a-zA-Z]{3,}", question.lower()))
            matches = []
            for s in sentences(note["extracted_text"]):
                score = len(terms & set(re.findall(r"[a-zA-Z]{3,}", s.lower())))
                if score:
                    matches.append((score, s))
            answer = "\n".join(s for _, s in sorted(matches, reverse=True)[:4]) or "I couldn't find a matching explanation in this note. Try using keywords from the unit."
        elif action == "quiz":
            quiz = make_quiz(note["extracted_text"], 5)
            session["active_quiz"] = {"note_id": note_id, "questions": quiz}
            if not quiz:
                flash("No suitable text was extracted. Try a text-based PDF or TXT file.", "error")
    return render_template("ai.html", note=note, summary=summary, answer=answer, quiz=quiz)


@app.route("/quiz/submit", methods=["POST"])
def quiz_submit():
    active = session.get("active_quiz")
    if not active:
        return redirect(url_for("explore"))
    questions = active["questions"]
    score = sum(1 for i, q in enumerate(questions) if request.form.get(f"q{i}") == q["answer"])
    student = session.get("student", "Guest")
    with connect() as db:
        db.execute("INSERT INTO quiz_results(student,note_id,score,total) VALUES(?,?,?,?)",
                   (student, active["note_id"], score, len(questions)))
    session.pop("active_quiz", None)
    return render_template("result.html", score=score, total=len(questions))


@app.route("/progress", methods=["GET", "POST"])
def progress():
    if request.method == "POST":
        name = request.form.get("student", "").strip()
        if name:
            session["student"] = name
    student = session.get("student", "Guest")
    with connect() as db:
        results = db.execute("""SELECT quiz_results.*, notes.subject, notes.unit
            FROM quiz_results JOIN notes ON notes.id=quiz_results.note_id
            WHERE student=? ORDER BY created_at DESC""", (student,)).fetchall()
        downloads = db.execute("""SELECT downloads.created_at, notes.subject, notes.unit, notes.original_name
            FROM downloads JOIN notes ON notes.id=downloads.note_id
            WHERE student=? ORDER BY downloads.created_at DESC LIMIT 20""", (student,)).fetchall()
    return render_template("progress.html", student=student, results=results, downloads=downloads)


@app.route("/about")
def about():
    return render_template("about.html")


@app.errorhandler(413)
def too_large(_):
    flash("File is too large. Maximum size is 15 MB.", "error")
    return redirect(url_for("upload"))


if __name__ == "__main__":
    init_db()
    app.run(debug=True)
