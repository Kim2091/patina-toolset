"""The page of `patina gui`: reading and changing the values of a recipe, its versions, and the server. The page itself runs in a browser."""

import http.client
import json
import os
import re
import struct
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image

from patina.cli import main
from patina.gui import history, server
from patina.gui import session as SE
from patina.gui import settings as S
from patina.gui import updates
from patina.lang import compile_recipe

ROOT = Path(__file__).resolve().parent.parent
PLATE = '''# a painted plate
paint = "#3f6b5c"
wear = 0.35                      # how much of the paint is gone

grain = fbm(freq=6, octaves=5, seed=3)     # where it wears first
bare = smoothstep(0.62 - 0.3*wear, 0.66 - 0.3*wear, grain)

material(relief=0.01, tile_size=1.0, base=surface(albedo=paint, roughness=0.45, height=0.5 + 0.05*grain), layers=[
    layer("bare steel", surface(albedo="#8d8f92", roughness=0.35, metallic=1.0), mask=bare),
    layer("dirt", surface(albedo="#4a3a2c", roughness=0.9), mask=0.5*fbm(freq=3, seed=9), opacity=0.6),   # settles last
])
'''


@pytest.fixture(autouse=True)
def own_cache(tmp_path_factory, monkeypatch):
    """The pages of the tests must not show up among the pages the user has open."""
    monkeypatch.setenv("PATINA_CACHE_DIR", str(tmp_path_factory.mktemp("cache")))
    monkeypatch.setenv("PATINA_NO_UPDATE_CHECK", "1")


def every(text):
    return {s.id: s for g in S.read(text) for s in g.settings}


# --------------------------------------------------------------------------- the values


def test_values_with_their_own_words():
    groups = {g.id: g for g in S.read(PLATE)}
    assert [g.kind for g in groups.values()] == ["own", "material", "layer", "layer", "step"]
    wear = every(PLATE)["own/wear"]
    assert (wear.value, wear.doc, wear.lo, wear.hi) == (0.35, "how much of the paint is gone", 0.0, 1.0)
    assert wear.json()["lo"] == 0.0, "a lower end of nought is an end too"
    assert groups["layer/dirt"].note == "settles last" and groups["step/grain"].note == "where it wears first"


def test_only_the_value_itself_changes():
    new = S.apply(PLATE, {"own/wear": 0.6, "own/paint": "#a03020"})
    assert new == PLATE.replace("wear = 0.35 ", "wear = 0.6 ").replace("#3f6b5c", "#a03020")
    assert sorted(S.changes(PLATE, new)) == ["Paint: #3f6b5c → #a03020", "Wear: 0.35 → 0.6"]


@pytest.mark.parametrize("name", ["old_brick_wall", "denim", "tread_plate", "rocky_ground", "peeling_paint"])
def test_every_value_of_a_real_recipe(name):
    text = (ROOT / "presets" / f"{name}.pat").read_text(encoding="utf-8")
    before = every(text)
    assert len(before) > 20
    changes = {}
    for s in before.values():
        assert S.apply(text, {s.id: s.value}) == text or s.span is None, f"{s.id}: the same value again leaves the file alone"
        changes[s.id] = ({"colour": "#123456", "switch": not s.value}.get(s.kind) if s.kind in ("colour", "switch") else
                         next((c for c in s.choices if c != s.value), s.value) if s.kind == "choice" else s.lo if s.value != s.lo and s.lo is not None else s.hi)
    for k in list(changes)[:: max(1, len(changes) // 25)]:
        after = every(S.apply(text, {k: changes[k]}))
        assert after[k].value == pytest.approx(changes[k]) if before[k].kind in ("number", "whole") else after[k].value == changes[k]
        assert {i: v.value for i, v in after.items() if i != k} == {i: v.value for i, v in before.items() if i != k}, k


def test_a_setting_that_is_not_written_yet():
    s = every(PLATE)["layer/bare steel/opacity"]
    assert s.span is None and s.value == 1.0
    new = S.apply(PLATE, {s.id: 0.5})
    assert "mask=bare, opacity=0.5)," in new and compile_recipe(new, "x.pat").ok


def test_line_ends_of_windows_stay():
    text = PLATE.replace("\n", "\r\n")
    assert {k: v.value for k, v in every(text).items()} == {k: v.value for k, v in every(PLATE).items()}
    new = S.apply(text, {"own/wear": 0.8, "layer/bare steel/opacity": 0.5})
    assert new == S.apply(PLATE, {"own/wear": 0.8, "layer/bare steel/opacity": 0.5}).replace("\n", "\r\n")


def test_wrong_wishes_are_refused():
    for change in ({"own/nothing": 1}, {"own/paint": "red; import os"}, {"own/wear": "1)"}, {"own/wear": float("nan")}):
        with pytest.raises(S.CannotChange):
            S.apply(PLATE, change)


# --------------------------------------------------------------------------- the versions


def test_history(tmp_path):
    h = history.History(tmp_path / "plate.pat")
    assert h.add("a", "start", ["as it was opened"]) == 1 and h.add("a", "file", []) == 1
    assert h.add("b", "you", ["Wear: 0.1 → 0.2"], "own/wear") == 2
    assert h.add("c", "you", ["Wear: 0.2 → 0.3"], "own/wear") == 2, "turned on: still the same version"
    assert h.get(2)["what"] == ["Wear: 0.1 → 0.3"]
    assert h.add("d", "file", ["1 line rewritten"]) == 3
    h.broken(3), h.remember(original="/x.png")
    again = history.History(tmp_path / "plate.pat")
    assert [v["text"] for v in again.versions] == ["a", "c", "d"] and again.versions[2]["broken"] and again.info == {"original": "/x.png"}
    assert (tmp_path / ".patina" / ".gitignore").read_text() == "*\n"
    again.file.write_text(again.file.read_text(encoding="utf-8") + '{"id": 4, "te', encoding="utf-8")
    assert len(history.History(tmp_path / "plate.pat").versions) == 3, "a line cut off by a crash is left out"


def test_a_material_and_a_model_of_the_same_name(tmp_path):
    a, b = history.History(tmp_path / "plate.pat"), history.History(tmp_path / "plate.asset")
    a.add("a", "start", []), b.add("b", "start", [])
    assert [[v["text"] for v in history.History(tmp_path / n).versions] for n in ("plate.pat", "plate.asset")] == [["a"], ["b"]]
    assert history.folder(tmp_path / "plate.pat") != history.folder(tmp_path / "plate.asset")


# --------------------------------------------------------------------------- the open recipe


def test_a_file_that_is_just_being_saved(tmp_path, monkeypatch):
    """Most programs empty a file and then write it. The page must not take the emptiness for the recipe, nor miss the text that follows."""
    f, new = tmp_path / "plate.pat", PLATE.replace("0.35 ", "0.5 ", 1)
    f.write_bytes(PLATE.encode())
    s = SE.Session(tmp_path, f, None, 512)
    s.open(f)
    read = s._read

    def read_too_early():
        f.write_bytes(b"")
        text = read()
        f.write_bytes(new.encode())                             # the text comes right after the page has looked
        return text

    monkeypatch.setattr(s, "_read", read_too_early)
    f.write_bytes(b"\n")
    assert not s.refresh() and s.text == PLATE
    monkeypatch.setattr(s, "_read", read)
    assert s.refresh() and s.text == new and not s.refresh()

    f.write_bytes(b"")                                          # and one that stays empty
    assert not s.refresh() and s.text == new and s.status["kind"] != "error"
    s.empty -= 2
    assert not s.refresh() and "is empty" in s.status["text"]
    assert [v["text"] for v in s.history.versions] == [PLATE, new]
    s.go(2)
    assert f.read_bytes() == new.encode() and not s.refresh()


def test_somebody_writes_right_after_the_page(tmp_path, monkeypatch):
    f, theirs = tmp_path / "plate.pat", PLATE.replace("freq=6", "freq=9")
    f.write_bytes(PLATE.encode())
    s = SE.Session(tmp_path, f, None, 512)
    s.open(f)
    write = s._write

    def write_and_lose(text):
        state = write(text)
        f.write_bytes(theirs.encode())
        return state

    monkeypatch.setattr(s, "_write", write_and_lose)
    s.change({"own/wear": 0.8})
    assert s.refresh() and s.text == theirs


@pytest.fixture
def page(tmp_path):
    f = tmp_path / "plate.pat"
    f.write_text(PLATE, encoding="utf-8", newline="\n")
    s = SE.Session(tmp_path, f, None, 512)
    s.start()
    srv = server.Server(s, 0, "a-key-for-the-tests-only")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield Page(f, s, srv)
    s.stop(), srv.shutdown(), srv.server_close()


class Page:
    def __init__(self, file, session, srv):
        self.file, self.session, self.port, self.key = file, session, srv.server_address[1], srv.key

    def ask(self, method, path, body=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        c.request(method, path, body, headers if headers is not None else {"X-Patina-Key": self.key})
        r = c.getresponse()
        data = r.read()
        c.close()
        return r.status, data

    def post(self, what, **d):
        status, data = self.ask("POST", f"/api/{what}", json.dumps(d))
        return status, json.loads(data)

    def state(self):
        return json.loads(self.ask("GET", "/api/state")[1])

    def until(self, what, seconds=60):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            s = self.state()
            if what(s):
                return s
            time.sleep(0.05)
        raise AssertionError(f"waited in vain; status {s['status']}, version {s['current']}, problems {s['problems']}")

    def ready(self, version=None):
        return self.until(lambda s: s["status"]["kind"] == "ok" and s["frame"] and not s["frame"]["draft"] and version in (None, s["frame"]["version"]))


def test_change_undo_and_layers(page):
    s = page.ready(1)
    status, data = page.ask("GET", f"/api/frame/{s['frame']['id']}")
    n = struct.unpack("<I", data[:4])[0]
    assert status == 200 and json.loads(data[4:4 + n])["size"] == 512 and len(data) == 4 + n + 512 * 512 * (4 + 8 + 4)

    assert page.post("change", changes={"own/wear": 0.8}, draft=True)[0] == 200
    s = page.until(lambda s: s["frame"]["draft"])
    assert page.file.read_text(encoding="utf-8") == PLATE and s["current"] == 1, "a slider that still moves changes nothing in the file"
    page.post("change", changes={"own/wear": 0.8})
    s = page.ready(2)
    assert page.file.read_text(encoding="utf-8") == PLATE.replace("0.35 ", "0.8 ", 1)
    assert s["versions"][-1]["what"] == ["Wear: 0.35 → 0.8"] and s["versions"][-1]["who"] == "you" and s["before"] == PLATE

    page.post("go", step=-1), page.post("go", step=1)
    page.post("layer", id="layer/dirt", on=False)
    page.ready(3)
    assert "opacity=0)" in page.file.read_text(encoding="utf-8")
    page.post("layer", id="layer/dirt", on=True)
    page.ready(4)
    assert "opacity=0.6)" in page.file.read_text(encoding="utf-8"), "with the strength it had"
    page.post("go", step=-1)
    page.ready(3)                                               # not version 1: the text of 4 and 2 is the same

    page.post("go", version=1)
    page.ready(1)
    assert page.file.read_text(encoding="utf-8") == PLATE
    status, d = page.post("go", step=-1)
    assert status == 409 and d["error"] == "This is the oldest version."
    assert len(page.state()["versions"]) == 4, "going back loses nothing"


def test_the_file_is_changed_outside(page):
    page.ready(1)
    page.file.write_text(PLATE.replace("freq=6", "freq="), encoding="utf-8")
    s = page.until(lambda s: s["status"]["kind"] == "error")
    assert s["frame"] and s["problems"][0]["line"] == 5 and s["versions"][-1]["broken"], "the last good picture stays"
    page.file.write_text(PLATE.replace("freq=6", "freq=9"), encoding="utf-8")
    s = page.ready(3)
    assert not s["problems"] and s["versions"][-1]["who"] == "file"
    # a change on the page and one in the file at the same moment: both are in it
    page.file.write_text(PLATE.replace("freq=6", "freq=4"), encoding="utf-8")
    page.post("change", changes={"own/wear": 0.5})
    assert "freq=4" in (now := page.file.read_text(encoding="utf-8")) and "wear = 0.5 " in now

    other = page.file.with_name("other.pat")
    other.write_text(PLATE.replace("3f6b5c", "a03020"), encoding="utf-8")
    assert page.until(lambda s: s["file"]["name"] == "other.pat")
    page.post("follow", on=False), page.post("open", name="plate.pat")
    other.write_text(PLATE, encoding="utf-8")
    time.sleep(1.6)
    assert page.state()["file"]["name"] == "plate.pat"
    assert page.post("open", name="../secret.pat")[0] == 409


def test_compare_and_export(page):
    page.ready(1)
    assert page.post("compare", **{"with": "original"})[0] == 409
    f = page.file.with_name("o.png")
    Image.fromarray(np.full((8, 8, 3), (200, 10, 10), np.uint8)).save(f)
    status, _ = page.ask("POST", "/api/original?name=mine.png", f.read_bytes(), {"X-Patina-Key": page.key, "Content-Type": "application/octet-stream"})
    s = page.state()
    assert status == 200 and s["versus"]["kind"] == "original" and page.ask("GET", "/api/original")[1][:4] == b"\x89PNG"
    status, d = page.ask("POST", "/api/original?name=mine.png", b"no picture", {"X-Patina-Key": page.key, "Content-Type": "application/octet-stream"})
    assert status == 409 and b"cannot be read as a picture" in d
    page.post("change", changes={"own/wear": 0.7})
    page.ready(2)
    page.post("compare", **{"with": "version"})
    s = page.until(lambda s: (s["versus"] or {}).get("frame"))
    assert s["versus"]["version"] == 1 and page.ask("GET", f"/api/frame/{s['versus']['frame']}")[0] == 200
    page.post("export", size=512, profile="png", normal="gl")
    s = page.until(lambda s: s["exported"]["state"] in ("done", "failed"))
    assert s["exported"]["state"] == "done" and len(list(Path(s["exported"]["folder"]).glob("*.png"))) >= 4
    # a Remix export names the material of the game, and says so when it has none
    assert page.post("export", size=512, profile="remix", key="mat_12")[0] == 409
    for key, said in ((None, True), ("mat_0123456789abcdef", False)):
        page.post("export", size=512, profile="remix", key=key, folder=f"mod{said}")
        s = page.until(lambda s: s["exported"]["state"] in ("done", "failed") and s["exported"].get("folder", "").endswith(f"mod{said}"))
        assert any("Nothing in the game" in n for n in s["exported"]["notes"]) == said
        assert ("mat_0123456789ABCDEF" in (Path(s["exported"]["folder"]) / "mod.usda").read_text(encoding="utf-8")) != said


# --------------------------------------------------------------------------- who may ask


def test_only_with_the_key(page):
    k = page.key
    assert page.ask("GET", f"/?key={k}", headers={})[0] == 200
    for path, headers in (("/", {}), ("/api/state", {}), (f"/api/state?key={k}x", {}), ("/api/state", {"X-Patina-Key": k, "Host": "evil.example:80"})):
        assert page.ask("GET", path, headers=headers)[0] == 403, (path, headers)
    assert page.ask("POST", f"/api/change?key={k}", b'{"changes": {"own/wear": 0.9}}', {})[0] == 403, "a form of another site knows no headers"
    assert page.file.read_text(encoding="utf-8") == PLATE
    for path in ("/../server.py", "/session.py", "/api/picture/../../plate.pat", "/api/frame/none"):
        assert page.ask("GET", path)[0] == 404, path
    assert page.post("change", changes=3)[0] == 400


def test_the_page_is_complete():
    web = server.WEB
    html, js = (web / "index.html").read_text(encoding="utf-8"), (web / "app.js").read_text(encoding="utf-8")
    ids = set(re.findall(r'id="([\w-]+)"', html)) | {"hints"}
    assert not {i for i in re.findall(r"""\$\(["'`]#([\w-]+)(?![\w$-])""", js)} - ids
    assert not {i for i in re.findall(r'(?:for|aria-controls|aria-labelledby)="([\w-]+)"', html)} - ids
    support = [f'<a href="{to}" target="_blank" rel="noopener noreferrer"' for to in ("https://ko-fi.com/kim20913944", "https://www.patreon.com/c/sparkles1/membership")]
    assert all(html.count(a) == 2 for a in support), "the two links that ask for support, at the top and in the window with the news"
    for f in web.iterdir():
        text = f.read_text(encoding="utf-8")
        for a in support:
            text = text.replace(a, "")                       # links load nothing until somebody clicks them
        assert not re.search(r"https?://(?!www\.w3\.org)", text), f"{f.name}: the page works without the internet"


def test_command(tmp_path, capsys):
    assert main(["gui", str(tmp_path / "none.pat"), "--no-browser"]) != 0
    assert "no such file or folder" in "".join(capsys.readouterr())
    (tmp_path / "x.txt").write_text("")
    assert main(["gui", str(tmp_path / "x.txt"), "--no-browser"]) != 0


def test_the_key_stays_the_same(tmp_path, monkeypatch):
    monkeypatch.setenv("PATINA_CACHE_DIR", str(tmp_path / "cache"))
    k = server.load_key()
    assert len(k) >= 20 and server.load_key() == k and server.key_file().is_relative_to(tmp_path)
    if os.name != "nt":
        assert server.key_file().stat().st_mode & 0o077 == 0, "only for the user"


# --------------------------------------------------------------------------- new versions

@pytest.fixture
def github(monkeypatch):
    """Two newer versions, and how often GitHub was asked."""
    monkeypatch.delenv("PATINA_NO_UPDATE_CHECK")
    monkeypatch.setattr(updates.patina, "__version__", "1.1.0")
    asked = []
    monkeypatch.setattr(updates, "fetch", lambda: asked.append(1) or [{"version": v, "date": "2027-01-01", "notes": "- new"} for v in ("1.0.0", "1.2.0", "1.10.0", "1.1.0")])
    return asked


def test_a_newer_version_is_shown_once_a_day(github):
    n = updates.news()
    assert n["show"] and n["newer"] == ["1.10.0", "1.2.0"] and [r["version"] for r in n["releases"]][0] == "1.10.0"
    updates.news()
    assert len(github) == 1, "asked once a day"
    updates.choose("later")
    assert not updates.news()["show"]


def test_a_version_can_be_skipped(github, monkeypatch):
    updates.news()
    updates.choose("skip", "1.10.0")
    assert not updates.news()["show"]
    d = updates._read()
    d["releases"].append({"version": "1.11.0", "date": "", "notes": ""})
    updates._write(d)
    assert updates.news()["show"], "the next version is told again"


def test_never_again(github):
    updates.choose("off")
    n = updates.news()
    assert not n["show"] and not n["daily"] and not github, "switched off: GitHub is not asked"
    assert updates.news(asked=True)["releases"] and len(github) == 1, "the person opened the window"
    updates.choose("on")
    assert updates.news()["show"]


def test_no_internet(github, monkeypatch):
    def none():
        raise OSError("no internet")
    monkeypatch.setattr(updates, "fetch", none)
    n = updates.news()
    assert n["failed"] and not n["show"] and n["releases"] == []


def test_what_github_answers(monkeypatch):
    import io
    said = [{"tag_name": "v1.2.0", "published_at": "2027-01-02T03:04:05Z", "body": "hello"}, {"tag_name": "v2.0.0", "draft": True}, {"tag_name": "v3.0.0", "prerelease": True}, {"tag_name": "nightly"}]
    monkeypatch.setattr(updates.urllib.request, "urlopen", lambda q, timeout: io.BytesIO(json.dumps(said).encode()))
    assert updates.fetch() == [{"version": "1.2.0", "date": "2027-01-02", "notes": "hello"}]


def test_the_page_asks_for_news(page, github):
    status, data = page.ask("GET", "/api/updates")
    assert status == 200 and json.loads(data)["show"]
    assert page.post("updates", choice="skip", version="1.10.0")[0] == 200
    assert not json.loads(page.ask("GET", "/api/updates")[1])["show"]
    assert page.post("updates", choice="nonsense")[0] == 400


def test_a_taken_port_goes_on_to_the_next(tmp_path, monkeypatch):
    import socket

    with socket.socket() as a:
        a.bind(("127.0.0.1", 0))
        a.listen()
        taken = a.getsockname()[1]
        with pytest.raises(OSError):                                                 # asked for by number: said plainly
            server.Server(SimpleNamespace(root=tmp_path), taken, "k")
        monkeypatch.setattr(server, "PORT", taken)
        srv = server.Server(SimpleNamespace(root=tmp_path), taken, "k")
        assert srv.server_address[1] != taken
        srv.server_close()
