import datetime as dt
import hashlib
import os
import stat
from zoneinfo import ZoneInfo

import pytest
import requests


class FakeResponse:
    def __init__(self, payload, status=200, link=""):
        self._payload = payload
        self.status_code = status
        self.headers = {"Link": link} if link else {}

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code}")


def test_parse_link_header(ct):
    header = (
        '<https://canvas.example.edu/api/v1/x?page=2>; rel="next", '
        '<https://canvas.example.edu/api/v1/x?page=1>; rel="first"'
    )
    assert ct.parse_link_header(header) == {
        "next": "https://canvas.example.edu/api/v1/x?page=2",
        "first": "https://canvas.example.edu/api/v1/x?page=1",
    }
    assert ct.parse_link_header("") == {}
    assert ct.parse_link_header("garbage") == {}


def test_get_all_follows_next_links(ct, monkeypatch):
    calls = []
    pages = [
        FakeResponse([{"id": 1}], link='<https://canvas.example.edu/p2>; rel="next"'),
        FakeResponse([{"id": 2}, {"id": 3}]),
    ]

    def fake_get(url, params=None, timeout=None):
        calls.append((url, params))
        return pages[len(calls) - 1]

    monkeypatch.setattr(ct.S, "get", fake_get)
    out = ct.get_all("https://canvas.example.edu/p1", {"per_page": 100})
    assert [x["id"] for x in out] == [1, 2, 3]
    assert calls == [
        ("https://canvas.example.edu/p1", {"per_page": 100}),
        ("https://canvas.example.edu/p2", {}),
    ]


def test_get_all_unauthorized_does_not_leak_token(ct, monkeypatch):
    monkeypatch.setattr(ct.S, "get", lambda *a, **k: FakeResponse({}, status=401))
    with pytest.raises(SystemExit) as exc:
        ct.get_all("https://canvas.example.edu/api/v1/x", {})
    assert "401" in str(exc.value)
    assert ct.TOKEN not in str(exc.value)


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://canvas.example.edu/api/v1/courses", True),
        ("https://CANVAS.example.edu:443/files/1/download", True),
        ("http://canvas.example.edu/api/v1/courses", False),
        ("https://canvas.example.edu.evil.test/api", False),
        ("https://instructure-uploads.s3.amazonaws.com/file.pdf", False),
        ("https://canvas.example.edu:8443/api", False),
    ],
)
def test_is_canvas_url(ct, url, expected):
    assert ct.is_canvas_url(url) is expected


def test_token_only_sent_to_canvas(ct):
    canvas = ct.S.prepare_request(requests.Request("GET", "https://canvas.example.edu/api/v1/x"))
    other = ct.S.prepare_request(requests.Request("GET", "https://files.example.com/a.pdf"))
    assert canvas.headers["Authorization"] == f"Bearer {ct.TOKEN}"
    assert "Authorization" not in other.headers
    assert "Authorization" not in ct.S.headers


def test_absolute_url_and_sanitize(ct):
    assert ct.absolute_url("/courses/5") == "https://canvas.example.edu/courses/5"
    assert ct.absolute_url("https://x.test/a") == "https://x.test/a"
    assert ct.sanitize('HW 1: a/b?  "c"') == "HW 1_ a_b_ _c_"
    assert ct.sanitize("   ") == "untitled"


def test_rel_time(ct):
    now = dt.datetime.now(ZoneInfo(ct.USER_TZ))
    assert ct.rel_time(now + dt.timedelta(days=2, hours=3, minutes=1)).startswith("in 2d 3h")
    assert ct.rel_time(now - dt.timedelta(hours=5, minutes=10, seconds=5)) == "5h 10m ago"


def test_best_due_prefers_due_at(ct):
    assert ct.best_due({"lock_at": "L", "due_at": "D"}, "assignment") == "D"
    assert ct.best_due({"todo_date": "T"}, "planner_note") == "T"
    assert ct.best_due({}, "assignment") is None


def test_stable_item_key(ct):
    assert ct.stable_item_key(12, 34, "Assignment") == "12:34:assignment"
    assert ct.stable_item_key(None, None, None) == "::"


def test_normalize_items(ct, monkeypatch):
    monkeypatch.setattr(ct, "fetch_course_name", lambda cid: ("BIO 101", "Biology"))
    raw = [
        {
            "course_id": 7,
            "plannable_id": 99,
            "plannable_type": "assignment",
            "html_url": "/courses/7/assignments/99",
            "plannable": {
                "title": "Lab report",
                "due_at": "2030-01-05T04:59:00Z",
                "points_possible": 10,
            },
            "submissions": {"submitted": True, "late": False},
        },
        {
            "course_id": 7,
            "plannable_id": 5,
            "plannable_type": "discussion_topic",
            "html_url": "/courses/7/discussion_topics/5",
            "plannable": {
                "title": "News",
                "is_announcement": True,
                "posted_at": "2030-01-01T12:00:00Z",
            },
        },
    ]
    items = ct.normalize_items(raw)
    by_key = {it["key"]: it for it in items}
    lab = by_key["7:99:assignment"]
    assert lab["course_code"] == "BIO 101"
    assert lab["points"] == 10
    assert lab["status_flags"] == ["submitted"]
    assert lab["url"] == "https://canvas.example.edu/courses/7/assignments/99"
    assert lab["due_at"] == "1/4/2030 23:59"
    assert by_key["7:5:announcement"]["ptype"] == "announcement"
    assert [it["key"] for it in items] == ["7:5:announcement", "7:99:assignment"]


def test_normalize_announcements_newest_first(ct):
    raw = [
        {"id": 1, "context_code": "course_7", "title": "Old", "posted_at": "2030-01-01T12:00:00Z"},
        {"id": 2, "context_code": "course_7", "title": "New", "posted_at": "2030-02-01T12:00:00Z"},
    ]
    out = ct.normalize_announcements(raw, {7: ("BIO 101", "Biology")})
    assert [a["title"] for a in out] == ["New", "Old"]
    assert out[0]["course_code"] == "BIO 101"
    assert out[0]["key"] == "7:2:announcement"


def test_past_filter_drops_old_and_submitted(ct):
    now = dt.datetime.now(dt.UTC)

    def item(ptype, hours, flags=()):
        ts = (now + dt.timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")
        return {"ptype": ptype, "due_iso": ts, "status_flags": list(flags), "raw_plannable": {}}

    keep_future = item("assignment", 24)
    keep_recent_unsubmitted = item("assignment", -1)
    drop_recent_submitted = item("assignment", -1, ["submitted"])
    drop_too_old = item("assignment", -(ct.PAST_HOURS + 5))
    drop_announcement = item("announcement", 24)
    out = ct.CanvasTUI._apply_past_filter_static(
        [
            keep_future,
            keep_recent_unsubmitted,
            drop_recent_submitted,
            drop_too_old,
            drop_announcement,
        ]
    )
    assert out == [keep_future, keep_recent_unsubmitted]


def test_ics_escape_and_stable_uid(ct):
    app = ct.CanvasTUI.__new__(ct.CanvasTUI)
    assert app._ics_escape("a,b;c\\d\ne") == "a\\,b\\;c\\\\d\\ne"
    it = {
        "course_id": 7,
        "plannable_id": 99,
        "title": "Lab, report",
        "due_iso": "2030-01-05T04:59:00Z",
        "course_code": "BIO 101",
        "course_name": "Biology",
        "ptype": "assignment",
        "url": "https://canvas.example.edu/courses/7/assignments/99",
    }
    ev = app._ics_event_for_item(it)
    assert "DTEND:20300105T045900Z" in ev
    assert "SUMMARY:BIO 101 • Lab\\, report [assignment]" in ev
    uid = next(line for line in ev.splitlines() if line.startswith("UID:"))
    # The UID must not depend on Python's per-process hash salt.
    digest = hashlib.sha1(b"Lab, report").hexdigest()[:12]
    assert uid.startswith(f"UID:canvas-7-99-{digest}@")


def test_state_and_dirs_are_private(ct):
    ct._ensure_dirs()
    for d in (ct.EXPORT_DIR, ct.CONFIG_DIR):
        assert stat.S_IMODE(os.stat(d).st_mode) == 0o700
    ct._save_state({"visibility": {"a": 1}})
    assert stat.S_IMODE(os.stat(ct.STATE_PATH).st_mode) == 0o600
    assert ct._load_state() == {"visibility": {"a": 1}}
    assert not os.path.exists(ct.STATE_PATH + ".tmp")


def test_get_download_dir_reads_xdg(ct, monkeypatch, tmp_path):
    monkeypatch.setattr(ct, "DOWNLOAD_DIR", None)
    monkeypatch.setenv("HOME", str(tmp_path))
    cfg = tmp_path / ".config"
    cfg.mkdir()
    (cfg / "user-dirs.dirs").write_text('XDG_DOWNLOAD_DIR="$HOME/Dl"\n')
    assert ct.get_download_dir() == f"{tmp_path}/Dl"
