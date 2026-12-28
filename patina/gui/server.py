"""The page of ``patina gui`` and its data. Only this computer can reach it, and only with the key in its address."""

from __future__ import annotations

import hmac
import json
import os
import secrets
import select
import signal
import socket
import socketserver
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from patina.gui import models as MO
from patina.gui import pages
from patina.gui import session as SE
from patina.gui import settings as S
from patina.gui import updates

WEB = Path(__file__).with_name("web")
FILES = {"/style.css": "text/css", "/app.js": "text/javascript", "/viewer.js": "text/javascript", "/model.js": "text/javascript", "/view.glsl": "text/plain", "/icon.svg": "image/svg+xml"}
PORT, MOST = 7870, 64 << 20
POLICY = "default-src 'self'; img-src 'self' blob: data:; style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'none'; form-action 'none'"


def key_file() -> Path:
    return pages.cache_root() / "gui-key"


def load_key() -> str:
    """The same one every time, so that a bookmarked page keeps working."""
    f = key_file()
    try:
        k = f.read_text(encoding="utf-8").strip()
        if len(k) >= 20:
            return k
    except OSError:
        pass
    k = secrets.token_urlsafe(18)
    try:
        f.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(f, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as h:
            h.write(k)
    except OSError:
        pass
    return k


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server: Server

    def log_message(self, *a) -> None:
        pass

    # ------------------------------------------------------------- answers

    def send(self, body: bytes | list[bytes], kind: str, status: int = 200, **headers) -> None:
        parts = body if isinstance(body, list) else [body]
        self.send_response(status)
        for k, v in {"Content-Type": kind, "Content-Length": str(sum(map(len, parts))), "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
                     "Referrer-Policy": "no-referrer", "Content-Security-Policy": POLICY, **headers}.items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            for p in parts:
                self.wfile.write(p)

    def answer(self, d: dict, status: int = 200) -> None:
        self.send(json.dumps(d).encode("utf-8"), "application/json; charset=utf-8", status)

    def here(self) -> bool:
        return ((self.headers.get("Host") or "").rpartition(":")[0].strip("[]") or self.headers.get("Host")) in ("127.0.0.1", "localhost", "::1")

    def allowed(self, q: dict) -> bool:
        """A page of another site cannot know the key, and cannot pose as this address either."""
        given = self.headers.get("X-Patina-Key") or (q.get("key") or [""])[0]
        return self.here() and hmac.compare_digest(given.encode(), self.server.key.encode())

    def still_there(self) -> bool:
        """Is the other side still waiting for an answer?"""
        try:
            return not select.select([self.connection], [], [], 0)[0] or self.connection.recv(1, socket.MSG_PEEK) != b""
        except (OSError, ValueError):
            return False

    # ------------------------------------------------------------- GET

    def do_GET(self) -> None:
        u = urlsplit(self.path)
        q, s = parse_qs(u.query), self.server.session
        if u.path in FILES:
            return self.send((WEB / u.path[1:]).read_bytes(), FILES[u.path] + ("; charset=utf-8" if "svg" not in FILES[u.path] else ""))
        if u.path == "/api/hello" and self.here():               # `patina look` asks whether it is really Patina who listens here, before it sends the key
            return self.send(pages.proof(self.server.key, (q.get("ask") or [""])[0][:100], self.server.server_address[1]).encode(), "text/plain; charset=utf-8")
        if not self.allowed(q):
            return self.send("This page needs the address that `patina gui` prints in the terminal, with the key at its end.".encode(), "text/plain; charset=utf-8", 403)
        try:
            if u.path == "/":
                return self.send((WEB / "index.html").read_bytes(), "text/html; charset=utf-8")
            if u.path == "/api/state":
                return self.answer(s.state())
            if u.path == "/api/updates":
                return self.answer(updates.news(asked="asked" in q))
            if u.path == "/api/events":
                return self.events()
            if u.path == "/api/light":
                return self.send(self.server.light(), "application/octet-stream")
            if u.path.startswith("/api/frame/"):
                f = s.frames.get(u.path.rpartition("/")[2])
                return self.send(SE.frame_bytes(*f), "application/octet-stream") if f and f[0].get("kind") != "model" else self.answer({"error": "This picture is gone."}, 404)
            if u.path.startswith("/api/drawn/"):
                j = s.picture(SE.Drawn(u.path.rpartition("/")[2], MO.read_view(json.loads(q["view"][0])), int(q["frames"][0])), self.still_there)
                return self.send(j.jpeg, "image/jpeg", **{"X-Patina-Frames": str(j.has)})
            if u.path == "/api/original":
                p = s.original()
                return self.send(SE.original_png(p), "image/png") if p else self.answer({"error": "There is no original."}, 404)
            if u.path.startswith("/api/picture/"):
                n = u.path.rpartition("/")[2]
                p = s.history.picture(int(n)) if s.history and n.isdecimal() else None
                return self.send(p.read_bytes(), "image/jpeg") if p and p.is_file() else self.answer({"error": "There is no picture."}, 404)
            self.answer({"error": "There is nothing here."}, 404)
        except (SE.Refused, KeyError, ValueError, TypeError, IndexError) as e:
            self.answer({"error": str(e) if isinstance(e, SE.Refused) else "Patina does not understand this."}, 409)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            self.close_connection = True

    def events(self) -> None:
        """A line whenever something changes; the page then asks for the state."""
        self.send_response(200)
        for k, v in {"Content-Type": "text/event-stream", "Cache-Control": "no-store", "Connection": "close"}.items():
            self.send_header(k, v)
        self.end_headers()
        self.close_connection = True
        s, at = self.server.session, -1
        s.watching += 1
        try:
            while not s.stopping:
                now = s.wait(at, 5)
                self.wfile.write(f"data: {now}\n\n".encode() if now != at else b": still here\n\n")
                self.wfile.flush()
                at = now
        finally:
            s.watching -= 1

    # ------------------------------------------------------------- POST

    def do_POST(self) -> None:
        u = urlsplit(self.path)
        n = int(self.headers.get("Content-Length") or 0)
        if n > MOST:
            self.close_connection = True
            return self.answer({"error": f"This file is larger than {MOST >> 20} MB."}, 413)
        body = self.rfile.read(n)
        if not self.allowed({}):                                # the key as a header: a form of another site cannot send one
            return self.answer({"error": "The key is missing."}, 403)
        s = self.server.session
        try:
            said = None
            if u.path == "/api/look":
                return self.look(json.loads(body or b"{}"))
            if u.path == "/api/original" and self.headers.get("Content-Type", "").startswith("application/octet-stream"):
                s.set_original(data=body, name=(parse_qs(u.query).get("name") or [""])[0])
            else:
                said = self.act(u.path.removeprefix("/api/"), json.loads(body or b"{}"))
            self.answer({"ok": True, "serial": s.serial} | (said or {}))
        except SE.Elsewhere as e:
            self.answer({"error": str(e), "elsewhere": True}, 409)
        except (SE.Refused, S.CannotChange) as e:
            self.answer({"error": str(e)}, 409)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            self.close_connection = True
        except (ValueError, KeyError, TypeError, AttributeError, IndexError) as e:
            self.answer({"error": f"This request cannot be read ({e})."}, 400)

    def look(self, d: dict) -> None:
        """An agent asks: the answer is a description and the picture. What it was told counts as seen when it has got it."""
        s = self.server.session
        job = s.look(d, self.still_there)
        self.send(SE.frame_bytes(job.said, [job.png]), "application/octet-stream")
        s.agent_has(job)

    def act(self, what: str, d: dict) -> dict | None:
        s = self.server.session
        if what == "change":
            s.change(dict(d["changes"]), bool(d.get("draft")))
        elif what == "layer":
            s.layer(str(d["id"]), bool(d["on"]))
        elif what == "go":
            s.go(int(d["version"]) if "version" in d else None, int(d.get("step", 0)))
        elif what == "open":
            p = s.root / str(d["name"])
            if p not in s.recipes:
                raise SE.Refused(f"There is no recipe {d['name']} in {s.root}.")
            s.open(p)
        elif what == "follow":
            s.follow = bool(d["on"])
            s.changed()
        elif what == "size":
            s.set_size(int(d["size"]))
        elif what == "original":
            s.set_original(path=d.get("path"))
        elif what == "compare":
            s.compare(d.get("with"), d.get("version"))
        elif what == "which":                                    # for `patina look`: what does this page show?
            return {"file": str(s.path) if s.path else None, "root": str(s.root), "follow": s.follow, "watching": s.watching, "seen": s.view_at}
        elif what == "view":
            s.see(d)
        elif what == "under":
            return s.what_is_under(d["view"], [float(v) for v in d["at"]][:2])
        elif what == "spot":
            return s.what_is_at([float(v) for v in d["at"]][:2], float(d.get("near") or 0))
        elif what == "note":
            s.note(str(d["text"]), d.get("at"), d.get("view"), float(d.get("near") or 0))
        elif what == "unnote":
            s.talk.remove(int(d["id"]))
            s.changed()
        elif what == "back":
            s.put_back(str(d["id"]), bool(d["again"]))
        elif what == "updates":
            updates.choose(str(d["choice"]), d.get("version"))
        elif what == "export":
            s.export(int(d["size"]), str(d["profile"]), d.get("normal"), d.get("folder"), d.get("key"))
        else:
            raise SE.Refused("Patina does not know how to do that.")
        return None


class Server(ThreadingHTTPServer):
    daemon_threads, allow_reuse_address = True, os.name != "nt"      # on Windows it would let two servers share a port

    def __init__(self, session: SE.Session, port: int = PORT, key: str | None = None):
        self.entry = None                                # a taken port closes the server before there is one
        self.session, self.key, self._light, self._once = session, key or load_key(), None, threading.Lock()
        for p in ([port] if port != PORT else [*range(PORT, PORT + 20), 0]):
            try:
                super().__init__(("127.0.0.1", p), Handler)
                break
            except OSError:
                if p == 0 or port != PORT:
                    raise
        self.url = f"http://127.0.0.1:{self.server_address[1]}/?key={self.key}"
        self.entry = pages.Entry(self.server_address[1], session.root)          # so that `patina look` finds this page

    def server_bind(self) -> None:
        """Without the name lookup of HTTPServer: on macOS it can take half a minute, and nothing here needs the name."""
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]

    def service_actions(self) -> None:
        self.entry.alive()

    def server_close(self) -> None:
        super().server_close()
        if self.entry is not None:
            self.entry.remove()

    def light(self) -> bytes:
        with self._once:
            self._light = self._light or SE.light_tables()
        return self._light

    def handle_error(self, request, client_address) -> None:
        if not isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError, socket.timeout)):
            super().handle_error(request, client_address)


def run(target: str | None = None, original: str | None = None, port: int = PORT, size: int = 1024, show: bool = True, follow: bool = True) -> int:
    from patina.cli import RecipeErrors
    from patina.core.diagnostics import Diagnostic

    t = Path(target or ".")
    if not t.exists():
        raise RecipeErrors([Diagnostic("E601", f"no such file or folder: {t}", "give a recipe (.pat or .asset) or a folder with recipes")])
    if t.is_file() and t.suffix not in (".pat", ".asset"):
        raise RecipeErrors([Diagnostic("E100", f"{t} is not a recipe", "patina gui shows a material (.pat) or a model (.asset)")])
    if MO.is_model(t) and t.is_file() and "mesh(" in t.read_text(encoding="utf-8", errors="replace") and not MO.has_model(t):
        raise RecipeErrors([Diagnostic("E100", f"{t} builds a mesh with an atlas", "patina gui shows models, model([...]); for this one use patina sheet")])
    if original and not Path(original).is_file():
        raise RecipeErrors([Diagnostic("E601", f"no such file: {original}")])
    recipe = Path(os.path.abspath(t)) if t.is_file() else None
    root = recipe.parent if recipe else Path(os.path.abspath(t))
    try:
        s = SE.Session(root, recipe, Path(original) if original else None, size, follow)
    except SE.Refused as e:
        raise RecipeErrors([Diagnostic("E601", str(e))]) from None
    try:
        srv = Server(s, port)
    except OSError as e:
        raise RecipeErrors([Diagnostic("E601", f"port {port} cannot be used: {e.strerror or e}", "leave --port out: then it takes the next free one")]) from None
    s.start()
    inside = os.environ.get("TERM_PROGRAM") == "vscode"
    print(f"Patina shows {recipe or root}\n\n  {srv.url}\n")
    print("As a tab in VS Code: Ctrl+Shift+P, \"Simple Browser: Show\", and paste the address." if inside else "Opening it in the browser. In VS Code: Ctrl+Shift+P, "
          "\"Simple Browser: Show\", and paste the address." if show else "Open this address in a browser.")
    print("Ctrl+C ends it.", flush=True)
    if show and not inside:
        threading.Thread(target=webbrowser.open, args=(srv.url,), daemon=True).start()
    for name in ("SIGTERM", "SIGHUP"):                          # a closed terminal ends it as well as Ctrl+C does
        if hasattr(signal, name) and threading.current_thread() is threading.main_thread():
            signal.signal(getattr(signal, name), signal.default_int_handler)
    try:
        srv.serve_forever(poll_interval=0.3)
    except KeyboardInterrupt:
        print("\nPatina gui has ended.")
    finally:
        for name in ("SIGTERM", "SIGHUP", "SIGINT"):            # it is ending: a second signal has nothing more to say
            if hasattr(signal, name) and threading.current_thread() is threading.main_thread():
                signal.signal(getattr(signal, name), signal.SIG_IGN)
        s.stop()
        srv.server_close()
    return 0
