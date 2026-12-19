"""Load canvas-tui.py as a module with a throwaway HOME and a fake token.

Nothing here talks to a real Canvas instance: every test that would hit the
network replaces the HTTP session's get() with a stub.
"""

import importlib.util
import os
import pathlib
import sys
import tempfile

import pytest

_HOME = tempfile.mkdtemp(prefix="canvas-tui-test-home-")
os.environ["HOME"] = _HOME
os.environ["CANVAS_TOKEN"] = "test-token-not-real"
os.environ["CANVAS_BASE_URL"] = "https://canvas.example.edu"
os.environ["TZ"] = "America/New_York"
os.environ["AUTO_REFRESH_SEC"] = "0"
for var in ("EXPORT_DIR", "DOWNLOAD_DIR", "XDG_CONFIG_HOME"):
    os.environ.pop(var, None)

_SRC = pathlib.Path(__file__).resolve().parent.parent / "canvas-tui.py"
_spec = importlib.util.spec_from_file_location("canvas_tui", _SRC)
canvas_tui = importlib.util.module_from_spec(_spec)
sys.modules["canvas_tui"] = canvas_tui
_spec.loader.exec_module(canvas_tui)


@pytest.fixture
def ct():
    return canvas_tui


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    def refuse(*_a, **_k):
        raise AssertionError("tests must not make real HTTP requests")

    monkeypatch.setattr(canvas_tui.S, "get", refuse)
    monkeypatch.setattr(canvas_tui.S, "send", refuse)
