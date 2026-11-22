import os
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
import wayland_clipboard  # noqa: E402


def test_write_requires_wayland(monkeypatch):
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    with pytest.raises(OSError, match="WAYLAND_DISPLAY"):
        wayland_clipboard.write(b"x", "text/plain")


def test_load_lib_missing(mocker):
    mocker.patch.object(wayland_clipboard.ctypes, "CDLL", side_effect=OSError)
    with pytest.raises(OSError, match="libwayland-client"):
        wayland_clipboard._load_lib()


def test_setup_requires_display():
    lib = type("Lib", (), {"wl_display_connect": lambda *_: None})()
    with pytest.raises(OSError, match="display"):
        wayland_clipboard._setup(lib, b"x", "text/plain")


def test_send_data():
    read, write = os.pipe()
    wayland_clipboard._send_data(write, b"hello")
    assert os.read(read, 10) == b"hello"
    os.close(read)


def test_notify_and_read_status():
    read, write = os.pipe()
    wayland_clipboard._notify(write, b"OK")
    assert wayland_clipboard._read_status(read) == b"OK"


def test_serve_stops_when_dispatch_fails():
    calls = []

    class Lib:
        @staticmethod
        def wl_display_dispatch(display):
            calls.append(display)
            return 0 if len(calls) == 1 else -1

    wayland_clipboard._serve(Lib(), object())
    assert len(calls) == 2


def test_add_listener_failure(mocker):
    lib = type("Lib", (), {"wl_proxy_add_listener": lambda *_: -1})()
    with pytest.raises(OSError, match="listener"):
        wayland_clipboard._add_listener(lib, object(), [])
