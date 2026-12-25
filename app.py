"""Queue Buddy — one FIFO line and one service desk per business."""

import argparse
import io
import os
import re
import secrets
import socket
import sqlite3
import time
from contextlib import contextmanager
from datetime import timedelta
from pathlib import Path
from urllib.parse import urlsplit

import segno
from flask import Flask, abort, jsonify, request, send_file, session
from werkzeug.exceptions import HTTPException
from werkzeug.security import check_password_hash, generate_password_hash

SCHEMA = """
CREATE TABLE IF NOT EXISTS shops (
    slug TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    password TEXT,
    minutes INTEGER NOT NULL CHECK(minutes BETWEEN 1 AND 240),
    paused INTEGER DEFAULT 0,
    last_number INTEGER DEFAULT 0,
    revision INTEGER DEFAULT 0,
    expires INTEGER
);
CREATE TABLE IF NOT EXISTS tickets (
    shop TEXT REFERENCES shops(slug) ON DELETE CASCADE,
    number INTEGER NOT NULL,
    owner TEXT,
    state TEXT NOT NULL CHECK(state IN ('waiting','serving','done','left','removed')),
    joined INTEGER NOT NULL,
    PRIMARY KEY(shop, number)
);
CREATE UNIQUE INDEX IF NOT EXISTS active_owner ON tickets(shop, owner)
    WHERE state IN ('waiting','serving');
CREATE UNIQUE INDEX IF NOT EXISTS one_serving ON tickets(shop)
    WHERE state = 'serving';
CREATE INDEX IF NOT EXISTS line ON tickets(shop, state, number);
CREATE INDEX IF NOT EXISTS personal ON tickets(shop, owner, number);
CREATE TABLE IF NOT EXISTS limits (
    bucket TEXT, ip TEXT, start INTEGER, hits INTEGER,
    PRIMARY KEY(bucket, ip)
);
"""


def create_app(directory=None, public_url=None):
    app = Flask(__name__, static_folder="static")
    folder = Path(directory or Path(__file__).parent / "instance")
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    secret = folder / "secret"
    if not secret.exists():
        with secret.open("xb") as f:
            f.write(secrets.token_bytes(32))
    base = (public_url if public_url is not None else os.getenv("PUBLIC_URL", "")).rstrip("/")
    url = urlsplit(base)
    if base and (url.scheme not in ("http", "https") or not url.hostname or url.path
                 or url.username or url.query or url.fragment):
        raise ValueError("PUBLIC_URL must be an origin, e.g. https://line.example.com")
    app.config.update(
        SECRET_KEY=secret.read_bytes(), SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_SECURE=url.scheme == "https",
        PERMANENT_SESSION_LIFETIME=timedelta(days=30),
        SESSION_REFRESH_EACH_REQUEST=False, MAX_CONTENT_LENGTH=4096,
    )

    @contextmanager
    def database(write=False):
        db = sqlite3.connect(folder / "queue.sqlite3", timeout=10)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys=ON")
            with db:
                db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                yield db
        finally:
            db.close()

    with database() as db:
        db.executescript(SCHEMA)

    def now():
        return int(time.time())

    def limit(bucket, maximum, seconds=600):
        # Commit counters independently so failed sign-ins count too.
        stamp = now()
        with database(True) as db:
            db.execute("DELETE FROM limits WHERE start <= ?", (stamp - 3600,))
            db.execute("DELETE FROM shops WHERE expires <= ?", (stamp,))
            key = (bucket, request.remote_addr)
            row = db.execute("SELECT * FROM limits WHERE bucket=? AND ip=?", key).fetchone()
            hits = 1
            if row and row["start"] + seconds > stamp:
                hits, stamp = row["hits"] + 1, row["start"]
            if hits > maximum:
                abort(429, "Too many attempts. Please try again later.")
            db.execute("INSERT OR REPLACE INTO limits VALUES(?,?,?,?)", (*key, stamp, hits))

    @app.before_request
    def check_request():
        if request.method == "POST":
            if not request.is_json or request.headers.get("X-Queue-Buddy") != "1":
                abort(403, "Please use the Queue Buddy app.")
            if not isinstance(request.get_json(), dict):
                abort(400, "Expected a JSON object.")

    @app.after_request
    def headers(response):
        response.headers.update({
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; "
                                       "base-uri 'none'; form-action 'self'; object-src 'none'",
            "Cache-Control": "no-store",
        })
        return response

    @app.errorhandler(HTTPException)
    def error(exc):
        return jsonify(error=exc.description), exc.code

    def field(key):
        value = request.json.get(key)
        if not isinstance(value, str):
            abort(400, "Please check all fields.")
        return value if key == "password" else value.strip()

    def settings():
        name, minutes = field("name"), request.json.get("minutes")
        if not 1 <= len(name) <= 50 or not name.isprintable():
            abort(400, "Enter a business name of 1–50 characters.")
        if type(minutes) is not int or not 1 <= minutes <= 240:
            abort(400, "Choose between 1 and 240 minutes.")
        return name, minutes

    def lookup(db, slug):
        shop = db.execute("SELECT * FROM shops WHERE slug=?", (slug,)).fetchone()
        if not shop or (shop["expires"] and shop["expires"] <= now()):
            abort(404, "Queue unavailable. Check the link or start a new demo.")
        return shop

    def staff_shop(db, mode):
        slug = session.get(mode)
        if mode not in ("staff", "demo") or not slug:
            abort(401, "Please sign in to manage your queue.")
        if mode == "staff" and now() >= session.get("until", 0):
            abort(401, "Your session expired. Please sign in again.")
        return lookup(db, slug)

    def sign_in(slug):
        session.update(staff=slug, until=now() + 12 * 3600)
        session.permanent = True
        return jsonify(slug=slug)

    @app.post("/api/create")
    def create():
        limit("create", 10)
        name, minutes = settings()
        slug, password = field("slug").lower(), field("password")
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,38}[a-z0-9]", slug) or slug.startswith("demo-"):
            abort(400, "Use 3–40 letters, numbers or internal hyphens. Demo IDs are reserved.")
        if not 10 <= len(password) <= 128:
            abort(400, "Use a password of 10–128 characters.")
        hashed = generate_password_hash(password)
        with database(True) as db:
            if db.execute("SELECT 1 FROM shops WHERE slug=?", (slug,)).fetchone():
                abort(409, "That queue ID is taken. Try another.")
            db.execute("INSERT INTO shops(slug,name,password,minutes) VALUES(?,?,?,?)",
                       (slug, name, hashed, minutes))
        return sign_in(slug)

    @app.post("/api/login")
    def login():
        limit("login", 15)
        slug, password = field("slug").lower(), field("password")
        with database() as db:
            row = db.execute("SELECT password FROM shops WHERE slug=?", (slug,)).fetchone()
        if not row or not row[0] or not check_password_hash(row[0], password):
            abort(401, "Check your queue ID and password.")
        return sign_in(slug)

    @app.post("/api/logout")
    def logout():
        session.pop("staff", None)
        session.pop("until", None)
        return jsonify(ok=True)

    @app.post("/api/demo")
    def demo():
        limit("demo", 40)
        with database(True) as db:
            row = db.execute("SELECT slug FROM shops WHERE slug=? AND expires>?",
                             (session.get("demo"), now())).fetchone()
            if row:
                return jsonify(slug=row[0])
            slug = "demo-" + secrets.token_hex(8)
            db.execute("""INSERT INTO shops(slug,name,minutes,last_number,expires)
                          VALUES(?, 'Studio Cuts', 5, 23, ?)""", (slug, now() + 3600))
            for number in (21, 22, 23):
                db.execute("INSERT INTO tickets VALUES(?,?,NULL,?,?)",
                           (slug, number, "serving" if number == 21 else "waiting",
                            now() - (24 - number) * 90))
        session["demo"] = slug
        session.permanent = True
        return jsonify(slug=slug)

    def origin():
        return base or request.host_url.rstrip("/")

    @app.get("/qr/<slug>.png")
    def qr(slug):
        if slug != "_sample":
            with database() as db:
                lookup(db, slug)
        path = "/sample" if slug == "_sample" else "/q/" + slug
        data = io.BytesIO()
        segno.make_qr(origin() + path, error="m").save(data, kind="png", scale=12, border=4)
        data.seek(0)
        return send_file(data, mimetype="image/png", download_name=f"queue-{slug}.png")

    def personal(db, slug):
        return db.execute("""SELECT number,state FROM tickets WHERE shop=? AND owner=?
                             ORDER BY number DESC LIMIT 1""",
                          (slug, session.get("device"))).fetchone()

    def snapshot(db, shop, staff=False):
        slug = shop["slug"]
        rows = db.execute("""SELECT number,joined,state FROM tickets
                             WHERE shop=? AND state IN ('waiting','serving') ORDER BY number""",
                          (slug,)).fetchall()
        waiting = [dict(row) for row in rows if row["state"] == "waiting"]
        serving = next((row["number"] for row in rows if row["state"] == "serving"), None)
        result = dict(name=shop["name"], slug=slug, minutes=shop["minutes"],
                      paused=bool(shop["paused"]), serving=serving, waiting=len(waiting),
                      demo=bool(shop["expires"]), wait=len(rows) * shop["minutes"])
        if staff:
            result.update(line=waiting, revision=shop["revision"],
                          link=origin() + "/q/" + slug, time=now())
        else:
            mine = personal(db, slug)
            result["ticket"] = dict(mine) if mine else None
            if mine and mine["state"] == "waiting":
                ahead = sum(row["number"] < mine["number"] for row in waiting)
                result.update(ahead=ahead, wait=(ahead + int(serving is not None)) * shop["minutes"])
        return jsonify(result)

    def issue(db, shop, owner=None):
        slug = shop["slug"]
        if shop["paused"]:
            abort(409, "This queue is paused.")
        count = db.execute("SELECT COUNT(*) FROM tickets WHERE shop=? AND state='waiting'",
                           (slug,)).fetchone()[0]
        if count >= 300:
            abort(409, "This queue is full. Please try again later.")
        number = shop["last_number"] + 1
        db.execute("INSERT INTO tickets VALUES(?,?,?,'waiting',?)", (slug, number, owner, now()))
        db.execute("UPDATE shops SET last_number=? WHERE slug=?", (number, slug))
        return number

    def changed(db, slug):
        db.execute("UPDATE shops SET revision=revision+1 WHERE slug=?", (slug,))
        # Keep the most recent 500 closed tickets at most, plus all active ones.
        db.execute("""DELETE FROM tickets WHERE shop=? AND state NOT IN ('waiting','serving')
                      AND number <= (SELECT last_number-500 FROM shops WHERE slug=?)""", (slug, slug))
        return lookup(db, slug)

    @app.route("/api/q/<slug>", methods=["GET", "POST"])
    def customer(slug):
        write = request.method == "POST"
        if write:
            limit("ticket", 120)
        if "device" not in session:
            if write:
                abort(403, "Enable cookies and reload the page to keep your ticket.")
            session["device"] = secrets.token_urlsafe(24)
            session.permanent = True
        with database(write) as db:
            shop = lookup(db, slug)
            if write:
                mine, action = personal(db, slug), field("action")
                if action == "join":
                    if not mine or mine["state"] not in ("waiting", "serving"):
                        issue(db, shop, session["device"])
                        shop = changed(db, slug)
                elif action == "leave":
                    if not mine or mine["state"] != "waiting" or request.json.get("number") != mine[0]:
                        abort(409, "This ticket is no longer waiting.")
                    db.execute("UPDATE tickets SET state='left' WHERE shop=? AND number=?",
                               (slug, mine[0]))
                    shop = changed(db, slug)
                else:
                    abort(400, "Unknown action.")
            return snapshot(db, shop)

    @app.route("/api/manage/<mode>", methods=["GET", "POST"])
    def manage(mode):
        write = request.method == "POST"
        with database(write) as db:
            shop = staff_shop(db, mode)
            if not write:
                return snapshot(db, shop, True)
            # Concurrent operators must act on the revision they actually saw.
            if (request.json.get("revision") != shop["revision"]
                    or request.json.get("slug") != shop["slug"]):
                abort(409, "The line changed. Review it and try again.")
            slug, action = shop["slug"], field("action")
            if action == "walkin":
                issue(db, shop)
            elif action in ("pause", "resume"):
                db.execute("UPDATE shops SET paused=? WHERE slug=?", (action == "pause", slug))
            elif action == "settings":
                name, minutes = settings()
                db.execute("UPDATE shops SET name=?, minutes=? WHERE slug=?", (name, minutes, slug))
            elif action == "remove":
                number = request.json.get("number")
                if type(number) is not int or not 1 <= number <= shop["last_number"]:
                    abort(400, "Invalid number.")
                if not db.execute("""UPDATE tickets SET state='removed'
                                     WHERE shop=? AND number=? AND state='waiting'""",
                                  (slug, number)).rowcount:
                    abort(409, "Ticket is no longer waiting.")
            elif action in ("next", "finish"):
                completed = db.execute("UPDATE tickets SET state='done' WHERE shop=? AND state='serving'",
                                       (slug,)).rowcount
                if action == "next":
                    if not db.execute("""UPDATE tickets SET state='serving' WHERE shop=? AND number=(
                                         SELECT MIN(number) FROM tickets WHERE shop=? AND state='waiting')""",
                                      (slug, slug)).rowcount:
                        abort(409, "Nobody is waiting.")
                elif not completed:
                    abort(409, "No ticket in service.")
            else:
                abort(400, "Unknown action.")
            return snapshot(db, changed(db, slug), True)

    @app.get("/")
    @app.get("/login")
    @app.get("/new")
    @app.get("/staff")
    @app.get("/demo")
    @app.get("/sample")
    @app.get("/q/<slug>")
    def page(slug=None):
        return app.send_static_file("index.html")

    return app


if __name__ == "__main__":
    from waitress import serve

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lan", action="store_true",
                        help="Listen on all IPv4 interfaces for trusted Wi-Fi testing")
    args = parser.parse_args()
    host = "0.0.0.0" if args.lan else os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "8000"))
    if args.lan:
        print("Listening on all IPv4 interfaces. Use only on a trusted network.")
        print("Open the Wi-Fi address on the staff computer before sharing the QR code.")
        try:
            addresses = socket.gethostbyname_ex(socket.gethostname())[2]
        except OSError:
            addresses = []
        for ip in sorted(set(addresses)):
            if not ip.startswith("127."):
                print(f"  http://{ip}:{port}")
        print(f"If needed, find your local IPv4 address and use port {port}.", flush=True)
    else:
        print(f"Queue Buddy listening on http://{host}:{port}", flush=True)
    serve(create_app(), host=host, port=port)
