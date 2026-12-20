from contextlib import closing, contextmanager
import csv
import datetime as dt
import hashlib
import http.client
import io
import ipaddress
import json
import os
import re
import shutil
import socket
import sqlite3
import ssl
import subprocess
import threading
import time
from urllib.parse import parse_qsl, urlsplit, urlunsplit

TYPES = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp",
         "image/gif": "gif", "video/mp4": "mp4", "video/webm": "webm",
         "audio/mpeg": "mp3", "audio/ogg": "ogg", "audio/mp4": "m4a"}
LIMIT = 4 * 1024**3


def normalize(url):
    if not isinstance(url, str) or len(url) > 8192 or re.search(r'[\s\\\x00-\x1f]', url):
        raise ValueError("Invalid URL")
    u = urlsplit(url)
    if (u.scheme not in ("http", "https") or not u.hostname or u.username is not None
            or not url.isascii() or u.port not in (None, 80, 443)):
        raise ValueError("Use public HTTP(S) links without credentials")
    return urlunsplit((u.scheme, u.netloc.lower(), u.path or "/", u.query, ""))


def extract(text, kind):
    def strings(v):
        if isinstance(v, str):
            yield v
        elif isinstance(v, (list, dict)):
            for item in v.values() if isinstance(v, dict) else v:
                yield from strings(item)
    if kind == "json":
        values = strings(json.loads(text))
    elif kind == "csv":
        values = (v for row in csv.reader(io.StringIO(text)) for v in row)
    else:
        values = text.split()
    for value in values:
        if value.strip().lower().startswith(("https://", "http://")):
            try:
                yield normalize(value.strip())
            except ValueError:
                continue


def expired(url):
    q = dict((k.lower(), v) for k, v in parse_qsl(urlsplit(url).query))
    try:
        for key in ("expires", "exp", "oe"):
            if key in q:
                stamp = int(q[key], 16 if key == "oe" else 10)
                return stamp < time.time()
        for key in ("x-amz-", "x-goog-"):
            if key+"date" in q:
                start = dt.datetime.strptime(q[key+"date"], "%Y%m%dT%H%M%SZ")
                return start.replace(tzinfo=dt.timezone.utc).timestamp()+int(q[key+"expires"]) < time.time()
    except (KeyError, ValueError, OverflowError):
        pass
    return False


def connect(url, headers):
    u = urlsplit(normalize(url))
    if u.scheme != "https" or u.port not in (None, 443):
        raise ValueError("Downloads require HTTPS on port 443")
    address = socket.getaddrinfo(u.hostname, 443, type=socket.SOCK_STREAM)[0][4][0]
    ip = ipaddress.ip_address(address)
    if not ip.is_global or ip.is_multicast or getattr(ip, "ipv4_mapped", None):
        raise ValueError("Private or special network address blocked")
    conn = http.client.HTTPSConnection(u.hostname, timeout=25)
    raw = socket.create_connection((address, 443), timeout=25)
    conn.sock = ssl.create_default_context().wrap_socket(raw, server_hostname=u.hostname)
    try:
        conn.request("GET", urlunsplit(("", "", u.path, u.query, "")), headers=headers)
        response = conn.getresponse()
        return managed_response(conn, response)
    except BaseException:
        conn.close()
        raise


@contextmanager
def managed_response(conn, response):
    try:
        with response:
            yield response
    finally:
        conn.close()


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def transfer(url, part, etag, update):
    if expired(url):
        raise ValueError("Link appears expired. Import a fresh authorized link.")
    offset = part.stat().st_size if part.exists() and etag and etag.startswith('"') else 0
    headers = {"Range": f"bytes={offset}-", "If-Range": etag} if offset else {}
    with connect(url, headers) as response:
        if response.status not in (200, 206):
            if response.status == 416:
                part.unlink(missing_ok=True)
            raise ValueError(f"HTTP {response.status}. Check access or retry later. Redirects disabled.")
        ext = TYPES.get(response.headers.get_content_type())
        if not ext:
            raise ValueError("Unsupported media type. Use a direct image, audio or video link.")
        tag = response.getheader("ETag", "")
        size = int(response.getheader("Content-Length", "0"))
        if response.status == 206:
            if not offset or tag != etag or response.getheader("Content-Range") != f"bytes {offset}-{offset+size-1}/{offset+size}":
                part.unlink(missing_ok=True)
                raise ValueError("Range changed. Retry to restart.")
        else:
            offset = 0
        total = offset + size
        if size < 0 or total > LIMIT:
            raise ValueError("File exceeds 4 GiB")
        with part.open("ab" if offset else "wb") as out:
            update(offset, total, tag)
            last = time.monotonic()
            while chunk := response.read(131072):
                offset += len(chunk)
                if offset > LIMIT:
                    raise ValueError("File exceeds 4 GiB")
                out.write(chunk)
                if time.monotonic() - last > .4:
                    update(offset, total, tag)
                    last = time.monotonic()
        if not offset or (total and offset != total):
            raise ValueError("Incomplete file. Retry to resume.")
        update(offset, offset, tag)
    return ext, digest(part)


class Store:
    def __init__(self, folder):
        self.folder = folder
        self.path = folder / "vault.sqlite"
        self.busy = threading.Lock()
        with closing(self.db()) as db, db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS links(
            id INTEGER PRIMARY KEY AUTOINCREMENT, url TEXT UNIQUE, album TEXT,
            status TEXT DEFAULT 'Saved', done INTEGER DEFAULT 0, size INTEGER DEFAULT 0,
            etag TEXT DEFAULT '', sha TEXT DEFAULT '', file TEXT DEFAULT '', note TEXT DEFAULT '');
            CREATE TABLE IF NOT EXISTS events(created TEXT DEFAULT CURRENT_TIMESTAMP, message TEXT);
            UPDATE links SET status='Failed',note='Interrupted. Retry to resume.' WHERE status='Working';
            """)

    def db(self):
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        return db

    def log(self, db, message):
        db.execute("INSERT INTO events(message) VALUES(?)", (message,))

    def download(self, row):
        key = row["id"]
        part = self.folder / f"{key}.part"
        def update(done, size, tag):
            with closing(self.db()) as db, db:
                db.execute("UPDATE links SET done=?,size=?,etag=? WHERE id=?", (done, size, tag, key))
        try:
            ext, sha = transfer(row["url"], part, row["etag"], update)
            with closing(self.db()) as db, db:
                match = db.execute("SELECT file FROM links WHERE sha=? LIMIT 1", (sha,)).fetchone()
                name = match[0] if match else sha+"."+ext
                path = self.folder / name
                if path.exists() and digest(path) == sha:
                    part.unlink()
                    note = "Duplicate content • shared file"
                else:
                    part.replace(path)
                    note = "SHA-256 recorded"
                db.execute("UPDATE links SET status='Ready',sha=?,file=?,note=? WHERE id=?", (sha, name, note, key))
                self.log(db, f"#{key} {note}")
        except Exception as e:
            note = str(e) if type(e) is ValueError and str(e).startswith(("Link appears", "HTTP ", "Downloads require", "Private or", "Unsupported media", "Range changed", "File exceeds", "Incomplete file")) else "Network or disk error. Check storage and connection."
            with closing(self.db()) as db, db:
                db.execute("UPDATE links SET status='Failed',note=? WHERE id=?", (note[:150], key))
                self.log(db, f"#{key} download failed")
        finally:
            self.busy.release()

    def call(self, req):
        op = req["op"]
        with closing(self.db()) as db, db:
            if op in ("import", "move"):
                album = req["album"].strip()
                if not 0 < len(album) <= 60:
                    raise ValueError("Enter a collection name (1–60 characters)")
                if op == "import":
                    urls = list(extract(req["text"].lstrip("\ufeff"), req["kind"]))
                    if not urls:
                        raise ValueError("No valid HTTP(S) links found. Check your file format.")
                    db.executemany("INSERT OR IGNORE INTO links(url,album) VALUES(?,?)", ((u, album) for u in urls))
                    added = db.total_changes
                    self.log(db, f"Added {added} • skipped {len(urls)-added} duplicates")
                else:
                    db.execute("UPDATE links SET album=? WHERE id=?", (album, req["id"]))
            elif op == "folder":
                if os.name == "nt":
                    os.startfile(self.folder)
                else:
                    raise ValueError("Open ~/.local/share/MediaVault")
            elif op != "list":
                key = req["id"]
                row = db.execute("SELECT * FROM links WHERE id=?", (key,)).fetchone()
                if not row or row["status"] == "Working":
                    raise ValueError("Refresh and retry")
                if op == "download" and req.get("authorized") is True:
                    if row["status"] == "Ready" or not self.busy.acquire(False):
                        raise ValueError("Wait for the current download to finish")
                    db.execute("UPDATE links SET status='Working',note='' WHERE id=?", (key,))
                    db.commit()
                    threading.Thread(target=self.download, args=(row,), daemon=True).start()
                elif op == "remove":
                    db.execute("DELETE FROM links WHERE id=?", (key,))
                    (self.folder / f"{row['id']}.part").unlink(missing_ok=True)
                elif op in ("verify", "inspect") and row["file"]:
                    path = self.folder / row["file"]
                    if not re.fullmatch(r"[0-9a-f]{64}\.[a-z0-9]+", row["file"]):
                        raise ValueError("Invalid filename")
                    good = path.is_file() and digest(path) == row["sha"]
                    note = "Verified SHA-256" if good else "Missing or changed file"
                    if good and op == "inspect":
                        exe = shutil.which("ffprobe")
                        if not exe:
                            raise ValueError("Install FFmpeg with ffprobe on PATH")
                        with path.open('rb') as stream:
                            result = subprocess.run([exe, "-v", "error", "-protocol_whitelist", "pipe",
                            "-format_whitelist", "mov,matroska,webm,mp3,ogg,gif,image2pipe,png_pipe,jpeg_pipe,webp_pipe",
                            "-show_entries", "stream=codec_name", "-of", "csv=p=0", "pipe:0"],
                            stdin=stream, capture_output=True, timeout=20)
                        note = result.stdout.decode().strip().replace("\n", ", ")[:100] or "Codec unavailable"
                    db.execute("UPDATE links SET note=?,status=? WHERE id=?", (note, "Ready" if good else "Failed", key))
                    self.log(db, f"#{key} {note}")
                else:
                    raise ValueError("Action unavailable. Confirm permission first.")
            items = [dict(r) for r in db.execute("SELECT id,url,album,status,done,size,sha,file,note FROM links ORDER BY id DESC")]
            for item in items:
                item["expired"] = expired(item["url"])
            return dict(items=items, events=[list(r) for r in db.execute("SELECT * FROM events ORDER BY rowid DESC LIMIT 30")])




