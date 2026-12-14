"""Test setup, made before the app's modules are imported (settings, db and spike read the environment at import):

    DB        a new SQLite file (no DATABASE_URL: the app's own SQLite mode), dropped after the run
    data      the wine data in the repository (deploy_data)
    FAKE      a fake SPiKE MCP server: score_items for every candidate (viewing_item: 1.0 for the wine itself, 0.5 for
              the others; otherwise candidates later in the list score higher). FAKE.mode "down" answers 503, "html"
              a page that is not JSON. FAKE.calls records the arguments
    no Claude, no Google login, no network: the keys are removed from the environment, and run_tests.sh hides
              .streamlit/secrets.toml and turns the network off (the exchange rate and the news then fall back)
"""
import json
import os
import socket
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))      # wine-web/lingering (app.py)
sys.path.insert(0, ROOT)


class FakeSpike:
    def __init__(self):
        self.reset()

    def reset(self):
        self.mode = "ok"
        self.calls = []

    def score_items(self, args):
        self.calls.append(args)
        cands, view = args["candidates"], args.get("viewing_item")
        if view:
            scores = [1.0 if c == view else 0.5 for c in cands]
        else:
            scores = [float(k + 1) for k in range(len(cands))]
        return {"domain": "wine", "items": [{"item_id": c, "score": s} for c, s in zip(cands, scores)]}


FAKE = FakeSpike()


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if FAKE.mode == "down":
            return self.reply(503, b"")
        if FAKE.mode == "html":
            return self.reply(200, b"<html>proxy error</html>")
        if body.get("method") == "initialize":
            return self.reply(200, {"jsonrpc": "2.0", "id": body["id"], "result": {}}, {"mcp-session-id": "s1"})
        if body.get("method") == "notifications/initialized":
            return self.reply(202, b"")
        out = FAKE.score_items(body["params"]["arguments"])
        return self.reply(200, {"jsonrpc": "2.0", "id": body["id"],
                                "result": {"isError": False, "content": [], "structuredContent": out}})

    def reply(self, status, out, headers=None):
        raw = out if isinstance(out, bytes) else json.dumps(out).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *args):
        pass


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


SERVER = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
threading.Thread(target=SERVER.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{SERVER.server_address[1]}"
CLOSED = f"http://127.0.0.1:{free_port()}"

TMP = tempfile.mkdtemp(prefix="wine-test-")
os.environ.update(LINGERING_DB=os.path.join(TMP, "test.db"), SPIKE_KEY="spk_wine_test", SPIKE_MCP_URL=BASE + "/mcp",
                  SPIKE_AGENT_URL=CLOSED + "/")
for name in ("DATABASE_URL", "LINGERING_REQUIRE_DB", "LINGERING_DATA_DIR", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN",
             "ANTHROPIC_WORKSPACE_ID", "NAVER_API_HUB_CLIENT_ID", "NAVER_API_HUB_CLIENT_SECRET"):
    os.environ.pop(name, None)

import pytest  # noqa: E402

from lingering import db  # noqa: E402

db.init()


@pytest.fixture(autouse=True)
def fake():
    FAKE.reset()
    yield FAKE
    FAKE.reset()


@pytest.fixture(scope="session")
def items():
    from lingering.data import load_items
    return load_items()


RATINGS = (5.0, 4.5, 4.0, 5.0, 4.5, 2.0, 3.0, 4.0)       # 8 records (MIN_RATINGS_FOR_REC is 5): six liked, two not


@pytest.fixture
def member(items):
    """A member with eight wine records, enough for '내 기록 반영': their user dict."""
    import uuid
    name = "t_" + uuid.uuid4().hex[:10]
    ok, msg = db.create_user(name, "password123")
    assert ok, msg
    user = db.verify_user(name, "password123")
    for wid, score in zip(items.index[:len(RATINGS)], RATINGS):
        db.add_entry(user["id"], item_id=wid, wine_name=items.loc[wid, "wine_name"], rating=score,
                     tasted_on="2026-12-01", note="")
    return user
