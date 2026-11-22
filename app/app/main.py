"""TicketDesk - IT support ticket tracker (FastAPI)."""
import logging
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, Depends, Form, UploadFile, File, HTTPException
from fastapi.responses import RedirectResponse, FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import select, func, text
from sqlalchemy.orm import Session
from starlette.middleware.sessions import SessionMiddleware

from .config import settings
from .database import Base, engine, get_db, SessionLocal
from .logging_config import setup_logging, log_event
from .models import (User, Ticket, Attachment, StatusHistory, ROLES, USER, ADMIN,
                     STATUSES, TRANSITIONS, PRIORITIES, CATEGORIES, OPEN, CLOSED, RESOLVED)
from .security import (hash_password, verify_password, current_user, require_admin,
                       is_staff, LoginRequired)
from .storage import get_storage, build_key, safe_filename

setup_logging()
log = logging.getLogger("ticketdesk")
BASE_DIR = Path(__file__).parent


def seed_admin():
    """Secrets Manager is the source of truth for the admin password.
    Creates the admin on first start; if the secret was rotated, updates the stored hash."""
    if not settings.ADMIN_PASSWORD:
        log.warning("ADMIN_PASSWORD not set - admin user not seeded")
        return
    with SessionLocal() as db:
        admin = db.scalar(select(User).where(User.username == settings.ADMIN_USERNAME))
        if not admin:
            db.add(User(username=settings.ADMIN_USERNAME,
                        password_hash=hash_password(settings.ADMIN_PASSWORD), role=ADMIN))
            db.commit()
            log_event(log, "admin user seeded", username=settings.ADMIN_USERNAME)
        elif not verify_password(settings.ADMIN_PASSWORD, admin.password_hash):
            admin.password_hash = hash_password(settings.ADMIN_PASSWORD)
            admin.role = ADMIN
            db.commit()
            log_event(log, "admin password synced from secret (rotation)", username=admin.username)


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    seed_admin()
    log_event(log, "startup", env=settings.APP_ENV, storage=settings.STORAGE_BACKEND,
              db=engine.url.get_backend_name())
    yield


app = FastAPI(title="TicketDesk", lifespan=lifespan)
app.add_middleware(
    SessionMiddleware, secret_key=settings.SESSION_SECRET, same_site="lax",
    https_only=False, max_age=8 * 3600,
)
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
templates = Jinja2Templates(directory=BASE_DIR / "templates")


@app.middleware("http")
async def request_log(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    if request.url.path not in ("/health",) and not request.url.path.startswith("/static"):
        log_event(log, "request", method=request.method, path=request.url.path,
                  status=response.status_code,
                  ms=round((time.perf_counter() - start) * 1000, 1))
    return response


@app.exception_handler(LoginRequired)
async def login_required_handler(request: Request, exc: LoginRequired):
    if request.url.path.startswith("/api/"):
        return JSONResponse({"detail": "Not authenticated"}, status_code=401)
    return RedirectResponse("/login", status_code=303)


def render(request, name, user=None, **ctx):
    flash = request.session.pop("flash", None)
    return templates.TemplateResponse(request, name, {"user": user, "flash": flash, **ctx})


def flash(request, message, kind="ok"):
    request.session["flash"] = {"message": message, "kind": kind}


def visible_tickets(user: User):
    q = select(Ticket)
    if not is_staff(user):
        q = q.where(Ticket.created_by_id == user.id)
    return q


def get_ticket_or_404(db, ticket_id, user) -> Ticket:
    ticket = db.get(Ticket, ticket_id)
    if not ticket or (not is_staff(user) and ticket.created_by_id != user.id):
        raise HTTPException(status_code=404, detail="Ticket not found")
    return ticket


def allowed_next(ticket: Ticket, user: User):
    """Staff move tickets through the workflow; the requester may close a resolved ticket."""
    nxt = TRANSITIONS[ticket.status]
    if is_staff(user):
        return list(nxt)
    if ticket.created_by_id == user.id and ticket.status == RESOLVED:
        return [CLOSED]
    return []


# ---------------- Health ----------------
@app.get("/health")
def health(db: Session = Depends(get_db)):
    checks = {}
    try:
        db.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception as e:  # noqa: BLE001
        checks["database"] = f"error: {type(e).__name__}"
    status = 200 if checks["database"] == "ok" else 503
    return JSONResponse({"status": "ok" if status == 200 else "degraded", "checks": checks}, status_code=status)


# ---------------- Auth ----------------
@app.get("/")
def index(request: Request):
    return RedirectResponse("/dashboard" if request.session.get("user_id") else "/login", status_code=303)


@app.get("/login")
def login_page(request: Request):
    return render(request, "login.html")


@app.post("/login")
def login(request: Request, username: str = Form(...), password: str = Form(...), db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.username == username.strip()))
    if not user or not verify_password(password, user.password_hash):
        log_event(log, "login_failed", username=username.strip())
        flash(request, "Invalid username or password", "error")
        return RedirectResponse("/login", status_code=303)
    request.session.clear()
    request.session["user_id"] = user.id
    log_event(log, "login_success", username=user.username, role=user.role)
    return RedirectResponse("/dashboard", status_code=303)


@app.get("/register")
def register_page(request: Request):
    return render(request, "register.html")


@app.post("/register")
def register(request: Request, username: str = Form(...), password: str = Form(...),
             db: Session = Depends(get_db)):
    username = username.strip()
    if not (3 <= len(username) <= 50) or not username.replace("_", "").replace(".", "").isalnum():
        flash(request, "Username must be 3-50 letters, numbers, dots or underscores", "error")
        return RedirectResponse("/register", status_code=303)
    if len(password) < 8:
        flash(request, "Password must be at least 8 characters", "error")
        return RedirectResponse("/register", status_code=303)
    if db.scalar(select(User).where(User.username == username)):
        flash(request, "Username already taken", "error")
        return RedirectResponse("/register", status_code=303)
    user = User(username=username, password_hash=hash_password(password), role=USER)
    db.add(user)
    db.commit()
    log_event(log, "user_registered", username=username)
    flash(request, "Account created - please sign in")
    return RedirectResponse("/login", status_code=303)


@app.post("/logout")
def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/login", status_code=303)


# ---------------- Dashboard ----------------
def dashboard_stats(db: Session, user: User) -> dict:
    base = visible_tickets(user).subquery()
    by_status = dict(db.execute(select(base.c.status, func.count()).group_by(base.c.status)).all())
    by_priority = dict(db.execute(select(base.c.priority, func.count()).group_by(base.c.priority)).all())
    return {
        "total": sum(by_status.values()),
        "by_status": {s: by_status.get(s, 0) for s in STATUSES},
        "by_priority": {p: by_priority.get(p, 0) for p in PRIORITIES},
    }


@app.get("/dashboard")
def dashboard(request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    stats = dashboard_stats(db, user)
    recent = db.scalars(visible_tickets(user).order_by(Ticket.updated_at.desc()).limit(5)).all()
    return render(request, "dashboard.html", user, stats=stats, recent=recent)


# ---------------- Tickets ----------------
@app.get("/tickets")
def list_tickets(request: Request, status: str | None = None, user: User = Depends(current_user),
                 db: Session = Depends(get_db)):
    q = visible_tickets(user)
    if status in STATUSES:
        q = q.where(Ticket.status == status)
    tickets = db.scalars(q.order_by(Ticket.created_at.desc())).all()
    return render(request, "tickets.html", user, tickets=tickets, statuses=STATUSES, current=status)


@app.get("/tickets/new")
def new_ticket_page(request: Request, user: User = Depends(current_user)):
    return render(request, "ticket_new.html", user, priorities=PRIORITIES, categories=CATEGORIES)


@app.post("/tickets/new")
def create_ticket(request: Request, title: str = Form(...), description: str = Form(...),
                  priority: str = Form("Medium"), category: str = Form("Other"),
                  user: User = Depends(current_user), db: Session = Depends(get_db)):
    title, description = title.strip(), description.strip()
    if not title or not description:
        flash(request, "Title and description are required", "error")
        return RedirectResponse("/tickets/new", status_code=303)
    ticket = Ticket(
        title=title[:200], description=description,
        priority=priority if priority in PRIORITIES else "Medium",
        category=category if category in CATEGORIES else "Other",
        status=OPEN, created_by_id=user.id,
    )
    db.add(ticket)
    db.flush()
    db.add(StatusHistory(ticket_id=ticket.id, from_status=None, to_status=OPEN, changed_by_id=user.id))
    db.commit()
    log_event(log, "ticket_created", ticket_id=ticket.id, user=user.username, priority=ticket.priority)
    flash(request, f"Ticket #{ticket.id} created")
    return RedirectResponse(f"/tickets/{ticket.id}", status_code=303)


@app.get("/tickets/{ticket_id}")
def ticket_detail(ticket_id: int, request: Request, user: User = Depends(current_user),
                  db: Session = Depends(get_db)):
    ticket = get_ticket_or_404(db, ticket_id, user)
    return render(request, "ticket_detail.html", user, ticket=ticket,
                  next_statuses=allowed_next(ticket, user), max_mb=settings.MAX_UPLOAD_MB)


@app.post("/tickets/{ticket_id}/status")
def update_status(ticket_id: int, request: Request, new_status: str = Form(...),
                  user: User = Depends(current_user), db: Session = Depends(get_db)):
    ticket = get_ticket_or_404(db, ticket_id, user)
    if new_status not in allowed_next(ticket, user):
        flash(request, f"Cannot move ticket from {ticket.status} to {new_status}", "error")
        return RedirectResponse(f"/tickets/{ticket_id}", status_code=303)
    old = ticket.status
    ticket.status = new_status
    db.add(StatusHistory(ticket_id=ticket.id, from_status=old, to_status=new_status, changed_by_id=user.id))
    db.commit()
    log_event(log, "ticket_status_changed", ticket_id=ticket.id, frm=old, to=new_status, user=user.username)
    flash(request, f"Status changed to {new_status}")
    return RedirectResponse(f"/tickets/{ticket_id}", status_code=303)


@app.post("/tickets/{ticket_id}/attachments")
async def upload_attachment(ticket_id: int, request: Request, file: UploadFile = File(...),
                            user: User = Depends(current_user), db: Session = Depends(get_db)):
    ticket = get_ticket_or_404(db, ticket_id, user)
    content_type = (file.content_type or "").split(";")[0].strip()
    if content_type not in settings.ALLOWED_CONTENT_TYPES:
        flash(request, "Allowed file types: PNG, JPEG, PDF, TXT", "error")
        return RedirectResponse(f"/tickets/{ticket_id}", status_code=303)
    data = await file.read(settings.MAX_UPLOAD_MB * 1024 * 1024 + 1)
    if len(data) > settings.MAX_UPLOAD_MB * 1024 * 1024:
        flash(request, f"File larger than {settings.MAX_UPLOAD_MB} MB", "error")
        return RedirectResponse(f"/tickets/{ticket_id}", status_code=303)
    if not data:
        flash(request, "File is empty", "error")
        return RedirectResponse(f"/tickets/{ticket_id}", status_code=303)

    filename = safe_filename(file.filename)
    key = build_key(ticket.id, filename)
    try:
        get_storage().save(key, data, content_type)
    except Exception:
        log.exception("attachment_upload_failed")
        flash(request, "Upload failed - please try again", "error")
        return RedirectResponse(f"/tickets/{ticket_id}", status_code=303)

    db.add(Attachment(ticket_id=ticket.id, filename=filename, storage_key=key,
                      content_type=content_type, size_bytes=len(data), uploaded_by_id=user.id))
    db.commit()
    log_event(log, "attachment_uploaded", ticket_id=ticket.id, key=key, size=len(data), user=user.username)
    flash(request, f"Uploaded {filename}")
    return RedirectResponse(f"/tickets/{ticket_id}", status_code=303)


@app.get("/attachments/{attachment_id}")
def download_attachment(attachment_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    att = db.get(Attachment, attachment_id)
    if not att:
        raise HTTPException(status_code=404)
    get_ticket_or_404(db, att.ticket_id, user)  # access check
    storage = get_storage()
    url = storage.download_url(att.storage_key, att.filename)
    if url:
        return RedirectResponse(url, status_code=302)
    return FileResponse(storage.path(att.storage_key), media_type=att.content_type, filename=att.filename)


# ---------------- Admin ----------------
@app.get("/admin/users")
def admin_users(request: Request, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    users = db.scalars(select(User).order_by(User.id)).all()
    return render(request, "admin_users.html", user, users=users, roles=ROLES)


@app.post("/admin/users/{user_id}/role")
def admin_set_role(user_id: int, request: Request, role: str = Form(...),
                   user: User = Depends(require_admin), db: Session = Depends(get_db)):
    target = db.get(User, user_id)
    if not target or role not in ROLES:
        raise HTTPException(status_code=400)
    if target.id == user.id:
        flash(request, "You cannot change your own role", "error")
    else:
        target.role = role
        db.commit()
        log_event(log, "role_changed", target=target.username, role=role, by=user.username)
        flash(request, f"{target.username} is now {role}")
    return RedirectResponse("/admin/users", status_code=303)


# ---------------- JSON API (used by automated tests) ----------------
def ticket_json(t: Ticket) -> dict:
    return {"id": t.id, "title": t.title, "status": t.status, "priority": t.priority,
            "category": t.category, "created_by": t.created_by.username,
            "attachments": len(t.attachments), "created_at": t.created_at.isoformat()}


@app.get("/api/tickets")
def api_tickets(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [ticket_json(t) for t in db.scalars(visible_tickets(user).order_by(Ticket.id)).all()]


@app.get("/api/tickets/{ticket_id}")
def api_ticket(ticket_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return ticket_json(get_ticket_or_404(db, ticket_id, user))


@app.get("/api/dashboard")
def api_dashboard(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return dashboard_stats(db, user)
