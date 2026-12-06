"""Minimal stand-in for the `streamlit` module.

Used by tests/test_app.py ONLY when Streamlit is not installed, so that every
line of app.py can still be executed. It does not render anything and is not a
substitute for testing in a browser."""

CALLS = []
session_state = {}
_UPLOADS = {}          # label -> (name, bytes) or None
_RADIO_INDEX = 0


class _Stub:
    def __init__(self, name="st"):
        self._n = name

    def __getattr__(self, n):
        return _Stub(f"{self._n}.{n}")

    def __call__(self, *a, **k):
        CALLS.append((self._n.split(".")[-1], a[:1], k))
        return _Stub(self._n + "()")

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def __bool__(self):
        return False


class _Upload:
    def __init__(self, name, data):
        self.name, self._d = name, data

    def getvalue(self):
        return self._d


def radio(label, options, index=0, **k):
    return options[_RADIO_INDEX]


def selectbox(label, options, **k):
    options = list(options)
    return options[-1]


def slider(label, lo, hi, value, step=None, **k):
    return value


def button(*a, **k):
    CALLS.append(("button", a[:1], k))
    return not k.get("disabled", False)


def toggle(*a, value=False, **k):
    return value


def file_uploader(label, **k):
    v = _UPLOADS.get(label)
    return None if v is None else _Upload(*v)


def columns(spec, **k):
    n = spec if isinstance(spec, int) else len(spec)
    return [_Stub("col") for _ in range(n)]


def tabs(names):
    return [_Stub("tab") for _ in names]


def stop():
    raise SystemExit("st.stop")


def _reset():
    CALLS.clear()
    session_state.clear()


def __getattr__(name):
    return _Stub(name)
