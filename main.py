from fastapi import FastAPI, Request, Form, UploadFile, File, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from datetime import datetime, timedelta
from pathlib import Path
import sqlite3, hashlib, shutil, uuid, html

BASE_DIR = Path(__file__).parent
DB_PATH = BASE_DIR / "maze.db"
UPLOAD_DIR = BASE_DIR / "static" / "uploads"
BAD_WORDS_PATH = BASE_DIR / "bad_words.txt"

app = FastAPI(title="MAZE")
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def now_iso():
    return datetime.now().isoformat(timespec="seconds")


def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def load_bad_words():
    if not BAD_WORDS_PATH.exists():
        return []
    return [line.strip().lower() for line in BAD_WORDS_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]


def has_bad_words(text: str) -> bool:
    lowered = text.lower()
    return any(word in lowered for word in load_bad_words())


def init_db():
    with db() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            blocked_until TEXT
        );
        CREATE TABLE IF NOT EXISTS friends (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            friend_id INTEGER NOT NULL,
            UNIQUE(user_id, friend_id)
        );
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sender_id INTEGER NOT NULL,
            receiver_id INTEGER NOT NULL,
            text TEXT,
            media_url TEXT,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS music (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            file_url TEXT,
            comment TEXT,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS videos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            file_url TEXT,
            comment TEXT,
            created_at TEXT NOT NULL
        );
        """)


init_db()


def current_user(request: Request):
    email = request.cookies.get("maze_email")
    if not email:
        return None
    with db() as conn:
        return conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()


@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    user = current_user(request)
    if not user:
        return templates.TemplateResponse("login.html", {"request": request, "error": None})
    return templates.TemplateResponse("app.html", {"request": request, "user": user})


@app.post("/register")
def register(email: str = Form(...), name: str = Form(...), password: str = Form(...)):
    try:
        with db() as conn:
            conn.execute(
                "INSERT INTO users(email, name, password_hash) VALUES(?,?,?)",
                (email.lower().strip(), name.strip(), hash_password(password)),
            )
    except sqlite3.IntegrityError:
        return templates.TemplateResponse("login.html", {"request": {}, "error": "Такой Email уже зарегистрирован"})
    response = RedirectResponse("/", status_code=303)
    response.set_cookie("maze_email", email.lower().strip(), httponly=True)
    return response


@app.post("/login")
def login(email: str = Form(...), password: str = Form(...)):
    with db() as conn:
        user = conn.execute("SELECT * FROM users WHERE email=?", (email.lower().strip(),)).fetchone()
    if not user or user["password_hash"] != hash_password(password):
        return templates.TemplateResponse("login.html", {"request": {}, "error": "Неверный Email или пароль"})
    response = RedirectResponse("/", status_code=303)
    response.set_cookie("maze_email", email.lower().strip(), httponly=True)
    return response


@app.get("/logout")
def logout():
    response = RedirectResponse("/", status_code=303)
    response.delete_cookie("maze_email")
    return response


@app.get("/api/me")
def me(request: Request):
    user = current_user(request)
    if not user:
        raise HTTPException(401, "Войдите в аккаунт")
    return {"id": user["id"], "email": user["email"], "name": user["name"], "blocked_until": user["blocked_until"]}


@app.get("/api/users")
def users(request: Request):
    user = current_user(request)
    if not user:
        raise HTTPException(401, "Войдите в аккаунт")
    with db() as conn:
        rows = conn.execute("SELECT id, email, name FROM users WHERE id != ? ORDER BY name", (user["id"],)).fetchall()
    return [dict(r) for r in rows]


@app.post("/api/friends/add")
def add_friend(request: Request, friend_email: str = Form(...)):
    user = current_user(request)
    if not user:
        raise HTTPException(401, "Войдите в аккаунт")
    with db() as conn:
        friend = conn.execute("SELECT * FROM users WHERE email=?", (friend_email.lower().strip(),)).fetchone()
        if not friend:
            raise HTTPException(404, "Пользователь не найден")
        conn.execute("INSERT OR IGNORE INTO friends(user_id, friend_id) VALUES(?,?)", (user["id"], friend["id"]))
        conn.execute("INSERT OR IGNORE INTO friends(user_id, friend_id) VALUES(?,?)", (friend["id"], user["id"]))
    return {"ok": True, "message": "Друг добавлен"}


@app.get("/api/friends")
def get_friends(request: Request):
    user = current_user(request)
    if not user:
        raise HTTPException(401, "Войдите в аккаунт")
    with db() as conn:
        rows = conn.execute("""
            SELECT u.id, u.email, u.name FROM friends f
            JOIN users u ON u.id = f.friend_id
            WHERE f.user_id = ? ORDER BY u.name
        """, (user["id"],)).fetchall()
    return [dict(r) for r in rows]


@app.post("/api/messages/send")
async def send_message(request: Request, receiver_id: int = Form(...), text: str = Form(""), media: UploadFile | None = File(None)):
    user = current_user(request)
    if not user:
        raise HTTPException(401, "Войдите в аккаунт")

    if user["blocked_until"]:
        until = datetime.fromisoformat(user["blocked_until"])
        if datetime.now() < until:
            seconds = int((until - datetime.now()).total_seconds())
            raise HTTPException(403, f"Вы временно заблокированы. Осталось {seconds} секунд")

    if has_bad_words(text):
        blocked_until = (datetime.now() + timedelta(minutes=5)).isoformat(timespec="seconds")
        with db() as conn:
            conn.execute("UPDATE users SET blocked_until=? WHERE id=?", (blocked_until, user["id"]))
        raise HTTPException(403, "Нельзя писать запрещённые слова. Блокировка на 5 минут")

    media_url = None
    if media and media.filename:
        safe_name = f"{uuid.uuid4().hex}_{media.filename}"
        path = UPLOAD_DIR / safe_name
        with path.open("wb") as f:
            shutil.copyfileobj(media.file, f)
        media_url = f"/static/uploads/{safe_name}"

    clean_text = html.escape(text.strip())
    with db() as conn:
        conn.execute(
            "INSERT INTO messages(sender_id, receiver_id, text, media_url, created_at) VALUES(?,?,?,?,?)",
            (user["id"], receiver_id, clean_text, media_url, now_iso()),
        )
    return {"ok": True}


@app.get("/api/messages/{friend_id}")
def get_messages(request: Request, friend_id: int):
    user = current_user(request)
    if not user:
        raise HTTPException(401, "Войдите в аккаунт")
    with db() as conn:
        rows = conn.execute("""
            SELECT m.*, su.name AS sender_name FROM messages m
            JOIN users su ON su.id = m.sender_id
            WHERE (m.sender_id=? AND m.receiver_id=?) OR (m.sender_id=? AND m.receiver_id=?)
            ORDER BY m.id ASC
        """, (user["id"], friend_id, friend_id, user["id"])).fetchall()
    return [dict(r) for r in rows]


def save_media_file(file: UploadFile | None):
    if not file or not file.filename:
        return None
    safe_name = f"{uuid.uuid4().hex}_{file.filename}"
    path = UPLOAD_DIR / safe_name
    with path.open("wb") as f:
        shutil.copyfileobj(file.file, f)
    return f"/static/uploads/{safe_name}"


@app.post("/api/music/add")
async def add_music(request: Request, title: str = Form(...), comment: str = Form(""), file: UploadFile | None = File(None)):
    user = current_user(request)
    if not user:
        raise HTTPException(401, "Войдите в аккаунт")
    file_url = save_media_file(file)
    with db() as conn:
        conn.execute("INSERT INTO music(user_id,title,file_url,comment,created_at) VALUES(?,?,?,?,?)", (user["id"], title, file_url, html.escape(comment), now_iso()))
    return {"ok": True}


@app.get("/api/music")
def get_music(request: Request):
    user = current_user(request)
    if not user:
        raise HTTPException(401, "Войдите в аккаунт")
    with db() as conn:
        rows = conn.execute("SELECT music.*, users.name FROM music JOIN users ON users.id=music.user_id ORDER BY music.id DESC").fetchall()
    return [dict(r) for r in rows]


@app.post("/api/videos/add")
async def add_video(request: Request, title: str = Form(...), comment: str = Form(""), file: UploadFile | None = File(None)):
    user = current_user(request)
    if not user:
        raise HTTPException(401, "Войдите в аккаунт")
    file_url = save_media_file(file)
    with db() as conn:
        conn.execute("INSERT INTO videos(user_id,title,file_url,comment,created_at) VALUES(?,?,?,?,?)", (user["id"], title, file_url, html.escape(comment), now_iso()))
    return {"ok": True}


@app.get("/api/videos")
def get_videos(request: Request):
    user = current_user(request)
    if not user:
        raise HTTPException(401, "Войдите в аккаунт")
    with db() as conn:
        rows = conn.execute("SELECT videos.*, users.name FROM videos JOIN users ON users.id=videos.user_id ORDER BY videos.id DESC").fetchall()
    return [dict(r) for r in rows]
