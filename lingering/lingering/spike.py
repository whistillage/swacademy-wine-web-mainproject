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

부르는 법 자체는 spike_client.py (mySPiKE-serving 의 원본을 그대로 복사한 것, 고치지 않는다). 여기는 이
사이트의 설정(주소, 키, 시간 제한)과 점수를 쓰는 법.
"""
from __future__ import annotations

import math
import os

import pandas as pd

from lingering import spike_client
from lingering.settings import SPIKE_ON
from lingering.spike_client import AgentReply, SpikeDown, SpikeToolError  # noqa: F401  (this site's names for them)
from lingering.spike_client import ints as _ints  # noqa: F401

KEY = os.getenv("SPIKE_KEY", "").strip()
MCP_URL = os.getenv("SPIKE_MCP_URL", "http://127.0.0.1:9301/mcp")
AGENT_URL = os.getenv("SPIKE_AGENT_URL", "http://127.0.0.1:9302/")
DOMAIN = "wine"
MAX_CANDIDATES, MAX_ITEMS = 1000, 500


class McpClient(spike_client.McpClient):
    """MCP 서버. 화면을 그리는 중에 부르므로 2초 안에 못 받으면 맛 기반으로 (SpikeDown)"""

    def __init__(self, url=MCP_URL, key=KEY, timeout=2.0):
        super().__init__(url, key, timeout, client_name="wine-web")


class AgentClient(spike_client.AgentClient):
    """A2A 추천 에이전트 (AI 소믈리에의 ask_spike)"""

    def __init__(self, url=AGENT_URL, key=KEY, timeout=35.0):
        super().__init__(url, key, timeout)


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
