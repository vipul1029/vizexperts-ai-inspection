"""Executes app.py end to end (no test is skipped).

* If Streamlit is installed, Streamlit's own headless harness (streamlit.testing.v1.AppTest)
  is used for the sample-dataset test.
* Otherwise app.py is executed against tests/streamlit_stub.py, which runs every line of the
  script but renders nothing.
Neither mode is a browser test.
"""
import importlib.util
import runpy
import sys

from conftest import ROOT

HAS_STREAMLIT = importlib.util.find_spec("streamlit") is not None
APP = str(ROOT / "app.py")
D = ROOT / "dataset"


def _run_with_stub(monkeypatch, radio_index=0, uploads=None):
    import streamlit_stub as stub
    stub._reset()
    stub._RADIO_INDEX = radio_index
    stub._UPLOADS = uploads or {}
    monkeypatch.setitem(sys.modules, "streamlit", stub)
    monkeypatch.chdir(ROOT)
    try:
        runpy.run_path(APP, run_name="__main__")
    except SystemExit:
        pass
    return stub


def _uploads(real_name="BG_00_TestImage.png", real_bytes=None, json_bytes=None):
    return {"CAD image": ("FG_00.png", (D / "FG_00.png").read_bytes()),
            "Real photograph": (real_name, real_bytes if real_bytes is not None else (D / real_name).read_bytes()),
            "CAD segmentation mask": ("Mask_00_00.bmp", (D / "Mask_00_00.bmp").read_bytes()),
            "JSON component mapping": ("0000.json",
                                       json_bytes if json_bytes is not None else (D / "0000.json").read_bytes())}


def test_app_sample_mode(monkeypatch):
    if HAS_STREAMLIT:
        from streamlit.testing.v1 import AppTest
        at = AppTest.from_file(APP, default_timeout=600).run()
        assert not at.exception
        at.button[0].click().run()
        assert not at.exception
        res = at.session_state["result"]
    else:
        stub = _run_with_stub(monkeypatch, 0)
        res = stub.session_state.get("result")
        assert len([c for c in stub.CALLS if c[0] == "download_button"]) >= 10
        assert not [c for c in stub.CALLS if c[0] == "exception"]
    assert res is not None and res.registration.reliable and len(res.components) == 32


def test_app_upload_mode(monkeypatch):
    stub = _run_with_stub(monkeypatch, 1, _uploads())
    res = stub.session_state.get("result")
    assert res is not None and res.counts()["ABSENT"] == 2


def test_app_rejects_invalid_upload(monkeypatch):
    stub = _run_with_stub(monkeypatch, 1, _uploads("BG_00.png", b"not an image", b"{broken"))
    assert stub.session_state.get("result") is None
    errors = [c[1][0] for c in stub.CALLS if c[0] == "error"]
    assert any("Real photograph" in e for e in errors) and any("JSON" in e for e in errors)
    run_btn = [c for c in stub.CALLS if c[0] == "button"][0]
    assert run_btn[2]["disabled"] is True


def test_app_missing_upload_disables_run(monkeypatch):
    up = _uploads()
    up["CAD segmentation mask"] = None
    stub = _run_with_stub(monkeypatch, 1, up)
    assert stub.session_state.get("result") is None
    assert any("Missing: mask" in str(c[1]) for c in stub.CALLS if c[0] == "info")
