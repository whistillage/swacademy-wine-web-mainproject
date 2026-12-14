"""SPiKE 추천 서버 부르기 (표준 라이브러리만 사용, 「SPiKE 사이트 호출 안내서」)

설렘의 추천 계산(맛 기반 + 섞기)은 사이트에 그대로 있고, 그 안의 SPiKE 점수만 SPiKE MCP 서버의 score_items 로 받는다.
  1) 내 기록 반영: 좋아한 와인(4점 이상)을 user_items, (점수-3)을 user_item_weights 로 → 후보마다 모델 점수
     (서버가 좋아한 와인 벡터를 가중 평균해 후보와 내적한다: 예전에 앱 안에서 하던 fold-in 과 같은 계산)
  2) 상세 '비슷한 와인': viewing_item = 이 와인 → 후보마다 와인 벡터 내적 (예전 앱 안의 코사인 대신)
  3) 추천 이유 "좋아한 ○○와 닮았어요": 보여 줄 와인과 좋아한 와인 사이의 코사인 (내적과 벡터 길이로 계산)
AI 소믈리에의 취향 추천은 SPiKE 추천 에이전트(A2A)에 묻는다 (AgentClient, agent.py 의 ask_spike).

SPiKE 쪽에 닿지 않으면 점수는 None → 앱은 예전처럼 맛 기반으로만 추천하고 화면에 알린다.

설정 (환경 변수): SPIKE_KEY (사이트 접근 키, git 에 올리지 않음), SPIKE_MCP_URL (기본 http://127.0.0.1:9301/mcp),
SPIKE_AGENT_URL (기본 http://127.0.0.1:9302/). settings.SPIKE_ON = False 면 부르지 않는다.
"""
from __future__ import annotations

import http.client
import json
import math
import os
import socket
import threading
import urllib.error
import urllib.request
import uuid

import pandas as pd

from lingering.settings import SPIKE_ON

KEY = os.getenv("SPIKE_KEY", "").strip()
MCP_URL = os.getenv("SPIKE_MCP_URL", "http://127.0.0.1:9301/mcp")
AGENT_URL = os.getenv("SPIKE_AGENT_URL", "http://127.0.0.1:9302/")
DOMAIN = "wine"
PROTOCOL = "2025-11-25"
MAX_CANDIDATES, MAX_ITEMS = 1000, 500


class SpikeDown(Exception):
    """SPiKE 쪽에 닿지 않음 (꺼짐, 시간 초과, 키 오류)"""


class SpikeToolError(Exception):
    """도구가 돌려준 오류 (한국어 이유)"""


def _json(raw):
    """본문의 JSON. 비었거나 JSON 이 아니면 None (부른 쪽이 SpikeDown 으로 바꾼다)"""
    try:
        return json.loads(raw) if raw else None
    except ValueError:
        return None


def _post(url, body, headers, timeout):
    req = urllib.request.Request(url, data=json.dumps(body, ensure_ascii=False).encode("utf-8"), method="POST",
                                 headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.headers, _json(r.read())
    except urllib.error.HTTPError as e:
        try:
            raw = e.read()
        except (OSError, http.client.HTTPException):
            raw = b""
        return e.code, e.headers, _json(raw)
    except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError, http.client.HTTPException) as e:
        raise SpikeDown(f"{url}: {e}") from e


class McpClient:
    """MCP 서버 (Streamable HTTP). 세션을 한 번 열어 두고 다시 쓴다. 서버를 다시 켜서 세션을 모르면 한 번 다시 연다"""

    def __init__(self, url=MCP_URL, key=KEY, timeout=2.0):
        self.url, self.key, self.timeout = url, key, timeout
        self.session = None
        self.lock = threading.Lock()

    def _headers(self, session=None):
        h = {"Authorization": f"Bearer {self.key}", "Content-Type": "application/json",
             "Accept": "application/json, text/event-stream"}
        if session:
            h.update({"Mcp-Session-Id": session, "MCP-Protocol-Version": PROTOCOL})
        return h

    def _start(self):
        status, headers, _ = _post(self.url, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": PROTOCOL, "capabilities": {}, "clientInfo": {"name": "wine-web", "version": "1"}}},
            self._headers(), self.timeout)
        session = headers.get("mcp-session-id") if status == 200 else None
        if not session:
            raise SpikeDown(f"MCP 서버가 세션을 열지 않음 (HTTP {status})")
        _post(self.url, {"jsonrpc": "2.0", "method": "notifications/initialized"}, self._headers(session), self.timeout)
        return session

    def call(self, name, arguments):
        """도구의 결과(structuredContent). 도구 오류는 SpikeToolError, 닿지 않으면 SpikeDown"""
        for attempt in range(2):
            with self.lock:
                if self.session is None:
                    self.session = self._start()
                session = self.session
            status, _, out = _post(self.url, {"jsonrpc": "2.0", "id": str(uuid.uuid4()), "method": "tools/call",
                                              "params": {"name": name, "arguments": arguments}},
                                   self._headers(session), self.timeout)
            if status in (400, 404) and attempt == 0:      # 세션을 모름 (서버를 다시 켬): 다시 연다
                with self.lock:
                    if self.session == session:
                        self.session = None
                continue
            out = out if isinstance(out, dict) else {}
            result = out.get("result")
            if status != 200 or not isinstance(result, dict):
                raise SpikeDown(f"MCP 서버 HTTP {status}: {out.get('error')}")
            if result.get("isError"):
                raise SpikeToolError(" ".join(c.get("text", "") for c in result.get("content") or []
                                              if isinstance(c, dict)))
            if not isinstance(result.get("structuredContent"), dict):
                raise SpikeDown("MCP 서버의 답에 structuredContent 가 없음")
            return result["structuredContent"]
        raise SpikeDown("MCP 서버의 세션을 열 수 없음")


_mcp = McpClient()
_norms: dict[str, float] = {}        # 와인 벡터의 길이 (코사인용, 한 번 구하면 둔다)
_state = {"down": False}             # 마지막 호출이 닿지 않았는지 (화면 안내용)


def enabled() -> bool:
    return SPIKE_ON


def down() -> bool:
    """마지막 SPiKE 호출이 닿지 않았으면 True (화면에 '맛 조건으로만 골랐어요' 안내)"""
    return _state["down"]


def _score_items(basis: dict, ids) -> pd.Series:
    """후보마다 모델 점수 (score_items, 1,000개씩). 모델이 모르는 와인은 NaN. 닿지 않으면 SpikeDown"""
    idx = pd.Index(list(ids))
    out = pd.Series(float("nan"), index=idx)
    for s in range(0, len(idx), MAX_CANDIDATES):
        res = _mcp.call("score_items", {"domain": DOMAIN, **basis, "candidates": list(idx[s:s + MAX_CANDIDATES])})
        if not isinstance(res.get("items"), list):
            raise SpikeDown("score_items 의 답에 items 가 없음")
        for x in res["items"]:
            # 받은 후보 안의 와인만 (모양이 다른 칸은 건너뛴다: 후보 밖 id 로 Series 가 늘지 않게)
            if isinstance(x, dict) and isinstance(x.get("score"), (int, float)) and x.get("item_id") in idx:
                out.loc[x["item_id"]] = float(x["score"])
    return out


def _guarded(fn):
    """SPiKE 를 쓸 수 없으면 None (앱은 맛 기반으로만)"""
    if not SPIKE_ON:
        return None
    try:
        value = fn()
    except (SpikeDown, SpikeToolError):
        _state["down"] = True
        return None
    _state["down"] = False
    return value


def history_scores(liked: dict[str, float], ids) -> pd.Series | None:
    """내 기록 반영: 좋아한 와인(가중치 = 점수-3)에 가까운 정도. None: SPiKE 를 쓸 수 없음"""
    liked = {i: w for i, w in liked.items() if w > 0}
    if not liked:
        return None
    top = sorted(liked, key=lambda i: -liked[i])[:MAX_ITEMS]
    return _guarded(lambda: _score_items({"user_items": top, "user_item_weights": [liked[i] for i in top]}, ids))


def similar_scores(item_id: str, ids) -> pd.Series | None:
    """상세 '비슷한 와인': 이 와인 벡터와 후보 벡터의 내적. None: SPiKE 를 쓸 수 없거나 모델이 모르는 와인"""
    def go():
        try:
            return _score_items({"viewing_item": item_id}, ids)
        except SpikeToolError:           # 모델이 모르는 와인
            return None
    return _guarded(go)


def _norm(item_id: str) -> float | None:
    if item_id not in _norms:
        s = _score_items({"viewing_item": item_id}, [item_id]).iloc[0]
        _norms[item_id] = math.sqrt(s) if s == s and s > 0 else 0.0
    return _norms[item_id] or None


def nearest_liked(liked: dict[str, float], ids, k: int = 10) -> tuple[pd.Series, pd.Series] | None:
    """추천 이유용: 후보마다 가장 닮은(코사인) 좋아한 와인 id 와 그 코사인. 좋아한 와인은 가중치가 큰 k개까지.
    보여 줄 와인 몇 개에만 쓴다 (좋아한 와인마다 한 번 부른다)."""
    idx = pd.Index(list(ids))

    def go():
        best_id, best = pd.Series("", index=idx), pd.Series(-1.0, index=idx)
        for lid in sorted(liked, key=lambda i: -liked[i])[:k]:
            try:
                dots = _score_items({"viewing_item": lid}, idx)
                ln = _norm(lid)
            except SpikeToolError:
                continue
            if not ln:
                continue
            for i in idx:
                n = _norm(i) if dots.get(i) == dots.get(i) else None
                if n:
                    c = dots[i] / (ln * n)
                    if c > best[i]:
                        best[i], best_id[i] = c, lid
        return best_id, best
    return _guarded(go)


def pct(s: pd.Series) -> pd.Series:
    """후보 안에서의 백분위 0~1 (점수 크기가 다른 신호를 섞기 위해)."""
    return s.rank(pct=True, method="average")


# ---------- A2A 추천 에이전트 (AI 소믈리에의 ask_spike) ----------
def _ints(value):
    """A2A 의 데이터 조각은 수를 모두 실수로 보낸다 (1 → 1.0): 정수였던 것은 정수로"""
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, list):
        return [_ints(v) for v in value]
    if isinstance(value, dict):
        return {k: _ints(v) for k, v in value.items()}
    return value


class AgentReply:
    def __init__(self, state, text, data, context_id, task_id):
        self.state, self.text, self.data = state, text, data      # state: completed / input_required / ...
        self.context_id, self.task_id = context_id, task_id


class AgentClient:
    """A2A 추천 에이전트 (명세 1.0, JSON-RPC SendMessage)"""

    STATES = {"TASK_STATE_COMPLETED": "completed", "TASK_STATE_INPUT_REQUIRED": "input_required",
              "TASK_STATE_FAILED": "failed", "TASK_STATE_REJECTED": "rejected"}

    def __init__(self, url=AGENT_URL, key=KEY, timeout=35.0):
        self.url, self.key, self.timeout = url.rstrip("/") + "/", key, timeout

    def send(self, text, data=None, context_id=None, task_id=None) -> AgentReply:
        """손님의 말(text)과 참고 데이터(data)를 보낸다. 닿지 않으면 SpikeDown"""
        parts = [{"text": text}] + ([{"data": data}] if data else [])
        message = {"messageId": str(uuid.uuid4()), "role": "ROLE_USER", "parts": parts}
        if context_id:
            message["contextId"] = context_id
        if task_id:
            message["taskId"] = task_id
        status, _, out = _post(self.url, {"jsonrpc": "2.0", "id": str(uuid.uuid4()), "method": "SendMessage",
                                          "params": {"message": message}},
                               {"Authorization": f"Bearer {self.key}", "Content-Type": "application/json",
                                "A2A-Version": "1.0"}, self.timeout)
        out = out if isinstance(out, dict) else {}
        if status != 200 or "result" not in out:
            raise SpikeDown(f"추천 에이전트 HTTP {status}: {out.get('error')}")
        try:                                        # 모양이 다른 답 (칸이 없음 등)도 닿지 않은 것으로 본다
            task = out["result"]["task"]
            state = self.STATES.get(task["status"]["state"], task["status"]["state"])
            parts = (task["artifacts"][0]["parts"] if state == "completed" and task.get("artifacts")
                     else task["status"].get("message", {}).get("parts", []))
            reply_text = " ".join(p["text"] for p in parts if "text" in p)
            reply_data = next((_ints(p["data"]) for p in parts if "data" in p), {})
            if not isinstance(reply_data, dict):
                reply_data = {}
            return AgentReply(state, reply_text, reply_data, task["contextId"], task["id"])
        except (KeyError, IndexError, TypeError, AttributeError) as e:
            raise SpikeDown(f"추천 에이전트의 답을 읽을 수 없음: {type(e).__name__}: {e}") from e
