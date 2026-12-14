"""설렘의 AI 에이전트 (Claude). API 키가 있을 때만 동작하고, 없거나 실패하면 None 을 돌려준다
(부르는 쪽이 규칙 기반으로 대신한다).

1) sommelier   : AI 소믈리에. 대화로 조건을 좁히고, 앱의 검색·추천·상세·내 기록 함수를 도구로 써서 추천한다
2) note_coach  : 말로 쓴 시음 느낌 → 정리된 노트 + 바디·산도·타닌·당도 + 향 + 음식
3) read_label  : 라벨 사진 → 와인 이름·생산자·빈티지 등 글자 읽기 (카탈로그 맞추기는 labels.match_label)

원칙: 와인 이름·평점·가격은 언제나 앱 데이터(도구 결과)에서만 나온다. 과음을 권하지 않는다.
"""
from __future__ import annotations

import base64
import io
import json
import os
import re

import pandas as pd

from lingering.settings import AI_MAX_CALLS, BRAND, LEVELS, LLM_MODEL, LLM_MODELS

AROMA_CODES = ["red_fruit", "black_fruit", "citrus", "orchard_fruit", "tropical_fruit", "floral",
               "herbal", "spice", "oak", "earth", "sweet_notes"]


# ---------- 공통 ----------
def _llm_config() -> tuple[str | None, str | None, str]:
    """(API 키, 작업 공간 ID, 어디서 찾았는지). 키와 작업 공간 ID 는 같은 곳에서 함께 읽는다.
    찾는 순서: 환경 변수 → Streamlit secrets(실행한 폴더의 .streamlit) → lingering/.streamlit/secrets.toml 파일.
    (streamlit run 을 wine_spike 폴더에서 하면 Streamlit 은 wine_spike/.streamlit 을 읽으므로, 앱 폴더 파일도 본다)"""
    env_key, env_wid = os.getenv("ANTHROPIC_API_KEY"), os.getenv("ANTHROPIC_WORKSPACE_ID")
    if env_key:
        return env_key, env_wid, "환경 변수"
    try:
        import streamlit as st
        llm = dict(st.secrets.get("llm", {}))
        if llm.get("anthropic_api_key"):
            return llm["anthropic_api_key"], env_wid or llm.get("workspace_id"), "Streamlit secrets"
    except Exception:
        pass
    try:
        import tomllib
        from lingering.settings import APP_ROOT
        f = APP_ROOT / ".streamlit" / "secrets.toml"
        if f.exists():
            llm = tomllib.loads(f.read_text(encoding="utf-8")).get("llm", {})
            if llm.get("anthropic_api_key"):
                return llm["anthropic_api_key"], env_wid or llm.get("workspace_id"), str(f)
    except Exception:
        pass
    return None, None, "없음"


def api_key() -> str | None:
    return _llm_config()[0] or None


def ai_status() -> str:
    """화면에 보여 줄 연결 상태 한 줄 (키 값은 보여 주지 않는다)."""
    key, wid, src = _llm_config()
    if not key:
        return "AI 키 없음"
    return f"키: {src} (…{key[-4:]}) · 작업 공간 ID: {'있음' if wid else '없음'}"


def available() -> bool:
    return api_key() is not None


def _budget_ok() -> bool:
    """한 사용자 세션에서 AI 호출 수를 제한한다 (비용 보호). 넘으면 규칙 기반으로."""
    try:
        import streamlit as st
        n = st.session_state.get("_ai_calls", 0)
        if n >= AI_MAX_CALLS:
            _set_err(f"AI 호출 한도: 이 화면(세션)에서 {AI_MAX_CALLS}번을 넘었어요 (settings.AI_MAX_CALLS)")
            return False
        st.session_state["_ai_calls"] = n + 1
    except Exception:
        pass
    return True





def workspace_id() -> str | None:
    """작업 공간(workspace)에 묶이지 않은 키라면 요청마다 이 ID 가 필요하다 (wrkspc_…)."""
    wid = _llm_config()[1]
    return (wid or "").strip() or None


def _client():
    import anthropic
    wid = workspace_id()
    return anthropic.Anthropic(api_key=api_key(), max_retries=2, timeout=60,
                               default_headers={"anthropic-workspace-id": wid} if wid else None)


def _set_err(e: Exception | str | None) -> None:
    """마지막 AI 오류를 화면에서 보여 줄 수 있게 남긴다 (조용히 실패하지 않도록)."""
    msg = None if e is None else (e if isinstance(e, str) else f"{type(e).__name__}: {str(e)[:300]}")
    try:
        import streamlit as st
        st.session_state["_ai_error"] = msg
    except Exception:
        pass
    if msg:
        import logging
        logging.getLogger("lingering.agent").warning("AI 호출 실패: %s", msg)


def last_error() -> str | None:
    try:
        import streamlit as st
        return st.session_state.get("_ai_error")
    except Exception:
        return None


def error_hint(msg: str | None) -> str:
    """오류 문구 → 운영자가 할 일 (한 줄)."""
    m = msg or ""
    if "workspace" in m.lower():
        return ("이 API 키는 작업 공간(workspace)에 묶여 있지 않아요. Claude Console 에서 작업 공간을 골라 새 키를 만들거나, "
                "secrets.toml 의 [llm] 에 workspace_id = \"wrkspc_...\" 를 넣어 주세요.")
    if "ModuleNotFoundError" in m or "No module named" in m:
        return "anthropic 패키지가 없어요. pip install -r requirements.txt 를 실행해 주세요."
    if "AuthenticationError" in m or "401" in m:
        return "API 키가 맞지 않아요. secrets.toml 의 [llm] anthropic_api_key 를 확인해 주세요."
    if "PermissionDenied" in m or "403" in m:
        return "이 키로는 쓸 수 없는 모델이거나 권한이 없어요. Anthropic 콘솔에서 키·결제 상태를 확인해 주세요."
    if "NotFoundError" in m or "model" in m.lower() and "404" in m:
        return "모델 이름을 찾지 못했어요. settings.py 의 LLM_MODELS 를 확인해 주세요."
    if "RateLimit" in m or "429" in m or "Overloaded" in m or "529" in m:
        return "잠시 요청이 많아요. 조금 뒤 다시 시도해 주세요."
    if "credit" in m.lower() or "billing" in m.lower():
        return "Anthropic 계정의 크레딧·결제 상태를 확인해 주세요."
    if "Connection" in m or "Timeout" in m:
        return "Anthropic 서버에 연결하지 못했어요. 인터넷 연결이나 방화벽을 확인해 주세요."
    if "JSON" in m or "Expecting" in m:
        return "AI 답을 해석하지 못했어요. 한 번 더 시도해 주세요."
    return "자세한 내용은 터미널 로그를 확인해 주세요."


def _create(**kw):
    """settings.LLM_MODELS 를 차례로 시도한다 (앞 모델이 없거나 권한이 없을 때만 다음으로)."""
    client = _client()
    last = None
    for model in LLM_MODELS:
        try:
            res = client.messages.create(model=model, **kw)
            _set_err(None)
            return res
        except Exception as e:   # 모델 이름·권한 문제면 다음 모델, 그 밖의 오류는 바로 올린다
            last = e
            if type(e).__name__ not in ("NotFoundError", "PermissionDeniedError", "BadRequestError"):
                raise
    raise last


def _text(res) -> str:
    return "".join(getattr(b, "text", "") for b in res.content if getattr(b, "type", "") == "text").strip()


def _json(raw: str) -> dict:
    return json.loads(raw[raw.find("{"): raw.rfind("}") + 1])


# ---------- 1) AI 소믈리에 ----------
SOMMELIER_SYSTEM = f"""너는 한국어 와인 추천 서비스 '{BRAND}'의 AI 소믈리에다. 따뜻하고 간결한 해요체로 말한다.

할 일
- 와인 추천·검색: 반드시 도구(ask_spike, recommend_wines, search_wines)로 앱 데이터에서 고른다.
  와인 이름, 평점, 가격, 맛 수치를 절대 지어내지 않는다. 도구 결과에 없는 와인은 말하지 않는다.
- 추천 도구 고르기 (둘 중 하나):
  · ask_spike (SPiKE 추천 에이전트): 손님의 취향이 기준인 추천. 로그인한 손님의 "내 취향", "내 기록으로",
    손님이 좋아한다고 말한 와인이 있을 때(search_wines 로 찾아 liked_item_ids), "○○ 같은 와인"(search_wines 로 찾아
    similar_to_item_id). 가격·종류·음식 조건이 함께 있어도 customer_words 에 손님의 말을 그대로 넣는다.
  · recommend_wines: 취향 정보 없이 맛·음식·가격·종류·국가 조건만으로 찾을 때 (로그인 전이거나 기록이 없고,
    좋아하는 와인도 말하지 않았을 때).
  예: "내 취향에 맞는 와인 추천해 줘"(로그인) → ask_spike / "내 취향으로 3만원 이하 레드"(로그인) → ask_spike /
  "Whitehaven 소비뇽 블랑 같은 와인" → search_wines 후 ask_spike(similar_to_item_id) /
  "샤블리 좋아하는데 비슷한 거" → search_wines 후 ask_spike(liked_item_ids) /
  "가볍고 상큼한 화이트 추천해 줘"(로그인 전) → recommend_wines / "스테이크에 어울리는 레드"(로그인 전) → recommend_wines
- ask_spike 결과에 question 이 있으면 그 질문을 손님에게 자연스럽게 전하고, 손님이 답하면 그 답으로 다시 ask_spike 를 부른다.
  ask_spike 가 기준이 없다는 오류를 주면 recommend_wines 를 쓰거나 좋아하는 와인을 물어본다.
  us_price_in_krw_today 는 국내 판매가가 아니라 미국 리뷰 당시 가격을 환율로 바꾼 '해외 참고가'다. 말할 때 꼭 그렇게 밝힌다.
- 추천을 보여 줄 때는 show_wines 로 3~5개를 카드로 띄운다. 도구 호출을 글에 적지 않는다.
  · recommend_wines·search_wines 로 고른 와인: 글에 각 와인을 왜 골랐는지 한 줄씩만 쓴다.
  · ask_spike 로 받은 와인 (자동으로 카드에 보인다): 카드마다 SPiKE 의 추천 이유(reason)가, 카드 위에 이유 요약
    (reason_summary)이 그대로 붙는다. 그래서 글에는 와인 목록이나 와인마다의 이유를 쓰지 않는다. 1~3문장으로, 한두 와인의
    이유만 받은 이유 안에서 짧게 말한다. 받은 이유에 없는 맛·향·산지·품종·음식 같은 까닭을 지어내지 않고, 이유 요약을
    되풀이하지 않는다.
- 요청이 너무 막연하면(예: "와인 추천해 줘") 상황·음식·예산·좋아하는 맛 중 가장 중요한 것 하나만 짧게 되묻는다.
  되묻기는 한 번까지만 하고, 그다음에는 알 수 있는 만큼으로 추천한다.
- 와인 지식·사용법 질문은 짧게(2~5문장) 답한다. 사용법: 맨 위 줄 사용법·와인 가이드·로그인, 검색창과 📷 라벨 찾기,
  경험 수준({LEVELS[0]}/{LEVELS[1]}), 카테고리 탭(추천·전체 와인·종류별·숨은 와인), 목록 필터와 정렬, 로그인 후 내 와인 기록과 '내 기록 반영', 숨은 와인 한 자리, 색다른·랜덤 추천, 라벨 사진으로 찾기.
- 제안·문의·오류 신고는 contact_operator 를 부른다.
- 로그인한 사용자가 "내 취향"을 물으면 my_records 로 기록을 보고 답한다.

지킬 것
- 과음을 권하지 않는다. 미성년자 음주, 음주 운전과 관련된 요청은 정중히 거절한다.
- 와인과 서비스 밖의 주제는 정중히 와인 이야기로 돌린다.
- 글은 짧게. 목록은 최대 5개. 마크다운 굵게(**)는 와인 이름에만 쓴다."""

TOOLS = [
    {"name": "ask_spike",
     "description": "SPiKE 추천 에이전트에게 손님의 취향이 기준인 추천을 묻는다 (로그인한 손님의 기록, 손님이 좋아한다고 말한 "
                    "와인, '○○ 같은 와인'). 결과: 추천 에이전트의 답(text)과 와인 목록(wines), 또는 손님에게 물을 질문"
                    "(question). 와인마다 SPiKE 의 추천 이유(reason)와 목록의 이유 요약(reason_summary)이 오고, 카드에 "
                    "그대로 붙는다. 받은 와인은 앞의 5개가 자동으로 카드로 보인다 (다른 순서로 보이려면 show_wines).",
     "input_schema": {"type": "object", "properties": {
         "customer_words": {"type": "string", "description": "손님이 한 말 그대로 (조건 포함)"},
         "liked_item_ids": {"type": "array", "items": {"type": "string"},
                            "description": "손님이 좋아한다고 말한 와인의 item_id (search_wines 로 찾은 것만)"},
         "similar_to_item_id": {"type": "string",
                                "description": "'○○ 같은 와인'의 기준 와인 item_id (search_wines 로 찾은 것만)"}},
         "required": ["customer_words"]}},
    {"name": "recommend_wines",
     "description": "취향 정보 없이 맛·음식·가격·종류·국가 조건만으로 와인을 앱 데이터에서 고른다 (로그인 전, 기록 없음). "
                    "모든 인자는 선택. 결과는 와인 요약 목록.",
     "input_schema": {"type": "object", "properties": {
         "types": {"type": "array", "items": {"type": "string", "enum": ["레드", "화이트", "로제", "스파클링", "디저트", "포트"]}},
         "country_ko": {"type": "string", "description": "국가 한국어 이름 (예: 프랑스)"},
         "foods_ko": {"type": "array", "items": {"type": "string"}, "description": "함께 먹을 음식 (예: 스테이크, 해산물)"},
         "grapes_ko": {"type": "array", "items": {"type": "string"}, "description": "품종 (예: 피노 누아, 리슬링)"},
         "taste": {"type": "object", "description": "원하는 맛 1~5", "properties": {
             "body": {"type": "number"}, "acidity": {"type": "number"}, "tannin": {"type": "number"},
             "sweetness": {"type": "number"}}},
         "aromas": {"type": "array", "items": {"type": "string", "enum": AROMA_CODES}},
         "max_price_krw": {"type": "integer"},
         "easy": {"type": "boolean", "description": "마시기 편한 와인 위주"},
         "n": {"type": "integer", "description": "개수 (기본 6)"}}}},
    {"name": "search_wines", "description": "와인 이름·와이너리·품종·산지·국가 글자로 찾는다.",
     "input_schema": {"type": "object", "properties": {"query": {"type": "string"}, "limit": {"type": "integer"}},
                      "required": ["query"]}},
    {"name": "wine_detail", "description": "와인 하나의 자세한 정보(맛 수치, 향, 어울리는 음식, 평점, 가격).",
     "input_schema": {"type": "object", "properties": {"item_id": {"type": "string"}}, "required": ["item_id"]}},
    {"name": "my_records", "description": "로그인한 사용자의 와인 기록 요약 (좋아한 와인, 취향). 로그인 안 했으면 빈 결과.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "show_wines", "description": "사용자 화면에 와인 카드를 보여 준다. 답에서 소개하는 와인 id 를 순서대로 넣는다 (최대 5개).",
     "input_schema": {"type": "object", "properties": {"item_ids": {"type": "array", "items": {"type": "string"}}},
                      "required": ["item_ids"]}},
    {"name": "contact_operator", "description": "운영자 문의 양식을 연다 (제안·문의·오류 신고).",
     "input_schema": {"type": "object", "properties": {}}},
]


def _summary(items: pd.DataFrame, ids) -> list[dict]:
    out = []
    for i in ids:
        if i not in items.index:
            continue
        w = items.loc[i]
        d = {"item_id": i, "name": w["wine_name"], "winery": w["winery"], "type": w["type_ko"],
             "country": w["country_ko"], "region": w["region"], "grapes": (w["grapes_list"] or [])[:3],
             "avg_rating": round(float(w["avg_rating"]), 2), "n_ratings": int(w["n_ratings"])}
        if "price_krw" in w and pd.notna(w["price_krw"]):
            d["price_krw"] = int(w["price_krw"])
        elif "ref_krw" in w and pd.notna(w["ref_krw"]):
            d["us_review_price_usd"] = float(w["ref_usd"])     # 국내 판매가 아님: 미국 리뷰 당시 가격
            d["us_price_in_krw_today"] = int(w["ref_krw"])
        if "reason" in w and isinstance(w.get("reason"), str):
            d["app_reason"] = w["reason"]
        out.append(d)
    return out


def _run_tool(name: str, args: dict, ctx: dict) -> object:
    from lingering import chatbot
    from lingering.recommender import search, similar_to
    items = ctx["items"]
    if name == "recommend_wines":
        ask = chatbot.parse(" ".join(args.get("foods_ko") or []) + " " + " ".join(args.get("grapes_ko") or []))
        ask.query = ""
        ask.types = [t for t in args.get("types") or [] if t in chatbot.TYPE_WORDS]
        c = args.get("country_ko")
        ask.country = chatbot.COUNTRY_FROM_KO.get(c) if c else None
        for k, v in (args.get("taste") or {}).items():
            if k in ("body", "acidity", "tannin", "sweetness") and isinstance(v, (int, float)):
                ask.targets[k] = float(min(5, max(1, v)))
        ask.aromas = {a for a in args.get("aromas") or [] if a in AROMA_CODES}
        ask.max_price = args.get("max_price_krw") or None
        ask.easy = bool(args.get("easy"))
        n = int(min(10, max(1, args.get("n") or 6)))
        recs, notes, _ = chatbot.pick_wines(ask, items, ctx["beginner"], ctx["exclude"], ctx["history"], n=n)
        res = recs.assign(reason=recs.get("reason")) if len(recs) else recs
        return {"wines": _summary(items, res.index) if len(res) else [], "notes": notes,
                "hidden_wine_ids": [i for i in res.index if bool(res.loc[i].get("hidden_pick", False))] if len(res) else []}
    if name == "search_wines":
        hits = search(items, str(args.get("query", "")), n=int(min(10, args.get("limit") or 6)))
        if hits.empty:   # 한국어 품종·국가 이름이면 조건 추천으로 다시
            return _run_tool("recommend_wines", {"grapes_ko": [args.get("query", "")]}, ctx)
        return {"wines": _summary(items, hits.index)}
    if name == "ask_spike":
        return ask_spike(args, ctx)
    if name == "wine_detail":
        iid = args.get("item_id")
        if iid not in items.index:
            return {"error": "모르는 item_id"}
        w = items.loc[iid]
        d = _summary(items, [iid])[0]
        d.update({"taste_1to5": {k: round(float(w[f"f_{k}"]), 1) for k in ("body", "acidity", "tannin", "sweetness")},
                  "aromas": sorted(w["aroma_set"]), "foods": (w["foods_list"] or [])[:6], "abv": w.get("abv")})
        return d
    if name == "my_records":
        ent = ctx.get("entries")
        if ent is None or len(ent) == 0:
            return {"logged_in": ctx.get("entries") is not None, "records": 0}
        top = ent.sort_values("rating", ascending=False).head(8)
        h = ctx.get("history")
        return {"records": len(ent), "avg_rating": round(float(ent["rating"].mean()), 2),
                "top": [{"name": r.wine_name, "rating": float(r.rating), "note": (r.note or "")[:80]} for r in top.itertuples()],
                "taste_profile_1to5": {k: round(v, 1) for k, v in (h.targets.items() if h is not None else [])}}
    if name == "show_wines":
        ids = [i for i in args.get("item_ids") or [] if i in items.index][:5]
        ctx["shown"] = ids
        return {"shown": len(ids)}
    if name == "contact_operator":
        ctx["contact"] = True
        return {"opened": True}
    return {"error": f"모르는 도구 {name}"}


# ---------- SPiKE 추천 에이전트 (A2A): 소믈리에의 ask_spike ----------
SPIKE_N = 5                  # 소믈리에 카드 수
# SPiKE 추천 에이전트를 쓸 수 없을 때 (꺼짐, 키 오류, 에이전트의 실패): 앱 데이터로 대신 고르되 손님에게 알린다
SPIKE_FALLBACK = ("recommend_wines 로 대신 골라 주세요. 그때는 도구를 다 부른 뒤 손님에게 보이는 마지막 답 글의 첫 문장을 "
                  "\"지금은 맞춤 추천을 쓸 수 없어서 맛과 품종 같은 조건으로 골랐어요\"처럼 대신 골랐다는 것과 그 기준을 알리는 "
                  "한 줄로 시작해 주세요.")
NO_BASIS = ("취향의 기준이 없어요 (로그인 전이거나 기록이 없고, 좋아하는 와인도 말하지 않음). 조건만으로 찾으려면 "
            "recommend_wines 를 쓰거나, 손님에게 좋아하는 와인을 물어보세요.")


def _spike_conv() -> dict:
    """이 손님의 SPiKE 추천 에이전트 대화 (contextId, 되묻기 중인 작업). 화면 세션마다 하나"""
    try:
        import streamlit as st
        return st.session_state.setdefault("spike_conv", {})
    except Exception:
        return _CONV


_CONV: dict = {}


def _trained_user_id(user: dict | None) -> str | None:
    """SPiKE 학습 데이터의 사용자 (미리 만든 계정, 아이디 = 데이터셋 사용자 ID)."""
    name = (user or {}).get("username") or ""
    return name if (user or {}).get("provider", "local") == "local" and re.fullmatch(r"USR_\d+", name) else None


def _liked_items(history) -> tuple[list[str], list[float]]:
    """내 기록의 좋아한 와인(4점 이상)과 가중치(점수-3), 가중치 큰 순 500개까지"""
    if history is None or not getattr(history, "liked", None):
        return [], []
    top = sorted(history.liked, key=lambda i: -history.liked[i])[:500]
    return top, [float(history.liked[i]) for i in top]


def _candidates(conditions: str, items: pd.DataFrame, exclude: set[str]) -> tuple[list[str], str]:
    """추천 에이전트가 되물은 조건 → 사이트가 거른 후보 id 와 설명 (chatbot 의 조건 읽기·거르기를 쓴다)"""
    from lingering import chatbot
    from lingering.settings import MIN_RATINGS_FOR_REC
    ask = chatbot.parse(conditions)
    pool, notes = chatbot.condition_pool(ask, items)
    pool = pool[pool["n_ratings"] >= MIN_RATINGS_FOR_REC]
    if ask.types:
        pool = pool[pool["type_ko"].isin(ask.types)]
    if ask.country:
        pool = pool[pool["country"] == ask.country]
    for k, v in ask.targets.items():         # 맛: 고른 값 ±1 안 (너무 적게 남으면 풀기)
        sub = pool[(pool[f"f_{k}"] - v).abs() <= 1.0]
        if len(sub) >= 5:
            pool = sub
    if ask.aromas:
        sub = pool[pool["aroma_set"].map(lambda s: bool(s & ask.aromas))]
        if len(sub) >= 5:
            pool = sub
    ids = [i for i in pool.sort_values("n_ratings", ascending=False).index if i not in exclude][:1000]
    desc = ask.describe() or conditions
    return ids, f"사이트 조건({desc})으로 거른 후보 {len(ids)}개" + (" · " + " ".join(notes) if notes else "")


def _site_answer(asked: dict, items: pd.DataFrame, ctx: dict, sent_liked: bool) -> tuple[str | None, dict]:
    """추천 에이전트의 되묻기에 사이트가 답할 수 있으면 (글, 데이터), 손님에게 물어야 하면 (None, {})"""
    from lingering.recommender import search
    needs = asked.get("needs", [])
    if "candidates" in needs:
        ids, desc = _candidates(asked.get("conditions", ""), items, ctx["exclude"])
        return (desc, {"candidates": ids}) if ids else ("사이트에서 그 조건에 맞는 와인을 찾지 못했어요. 가진 것으로 답해 주세요.", {})
    if "user_items" in needs:
        found = []
        for m in asked.get("mentions", []):
            hit = search(items, m, n=1)
            if not hit.empty:
                found.append(hit.index[0])
        if found:
            return f"사이트 검색 결과: {', '.join(items.at[i, 'wine_name'] for i in found)}", {"user_items": found}
        if asked.get("mentions"):
            return "사이트에서 그 와인을 찾지 못했어요.", {}
        liked, weights = _liked_items(ctx["history"])
        if liked and not sent_liked:
            return f"손님이 좋게 기록한 와인 {len(liked)}개예요.", {"user_items": liked, "user_item_weights": weights}
    return None, {}


def ask_spike(args: dict, ctx: dict) -> dict:
    """소믈리에의 ask_spike: 손님의 말을 SPiKE 추천 에이전트(A2A)에 보내고, 되묻기에는 사이트가 먼저 답한다"""
    from lingering import spike
    items = ctx["items"]
    conv = _spike_conv()
    words = str(args.get("customer_words") or "").strip() or "추천해 줘"
    liked_ids = [i for i in args.get("liked_item_ids") or [] if i in items.index]
    similar = args.get("similar_to_item_id") if args.get("similar_to_item_id") in items.index else None
    data, task = {}, conv.get("task_id")
    if task is None:                                  # 새 작업: 기준이 될 참고 데이터
        uid = _trained_user_id(ctx.get("user"))
        pairs = dict(zip(*_liked_items(ctx["history"])))
        for i in liked_ids:                           # 손님이 좋아한다고 말한 와인 (가중치 2 = 5점 기록과 같음)
            pairs[i] = max(pairs.get(i, 0.0), 2.0)
        liked = sorted(pairs, key=lambda i: -pairs[i])
        weights = [pairs[i] for i in liked]
        if not (uid or liked or similar):
            return {"error": NO_BASIS}
        data["n"] = SPIKE_N
        if uid:
            data["user_id"] = uid
        if liked:
            data["user_items"], data["user_item_weights"] = liked[:500], weights[:500]
        if similar:
            data["viewing_item"] = similar
    elif liked_ids:                                   # 되묻기에 손님이 좋아하는 와인으로 답함
        data["user_items"] = liked_ids
    sent_liked = "user_items" in data
    text, trace = words, []
    try:
        for _ in range(4):
            r = spike.AgentClient().send(text, data, conv.get("context_id"), task)
            trace.append({"state": r.state, "needs": r.data.get("needs")})
            conv["context_id"], conv["task_id"] = r.context_id, None
            if r.state != "input_required":
                break
            text, data = _site_answer(r.data, items, ctx, sent_liked)
            if text is None:                          # 손님에게 물어야 함
                conv["task_id"] = r.task_id
                return {"question": r.text}
            sent_liked = sent_liked or "user_items" in data
            task = r.task_id
        else:
            return {"error": "추천 에이전트와 주고받다 끝내지 못했어요"}
    except spike.SpikeDown:
        conv["task_id"] = None
        return {"error": "지금은 SPiKE 추천 에이전트에 닿지 않아요. " + SPIKE_FALLBACK}
    if r.state != "completed":
        return {"error": (r.text or "추천하지 못했어요") + " " + SPIKE_FALLBACK}
    got = [x for x in r.data.get("items", []) if x.get("item_id") in items.index]
    ids = [x["item_id"] for x in got]
    reasons = {x["item_id"]: x["reason"] for x in got if x.get("reason")}
    ctx.setdefault("spike_trace", []).extend(trace)
    ctx.setdefault("spike_reasons", {}).update(reasons)       # 카드에 코드로 그대로 붙인다 (Reply.reasons)
    ctx["spike_summary"] = r.data.get("reason_summary")
    if ids:
        ctx["shown"] = ids[:5]                        # 카드는 바로 보인다 (show_wines 로 바꿀 수 있음)
    wines = [{**w, **({"reason": reasons[w["item_id"]]} if w["item_id"] in reasons else {})}
             for w in _summary(items, ids)]
    return {"text": r.text, "reason_summary": ctx["spike_summary"], "wines": wines, "basis": r.data.get("basis"),
            "shown_as_cards": len(ctx["shown"])}


def sommelier(text: str, chat: list[dict], items: pd.DataFrame, beginner: bool, exclude: set[str],
              history=None, entries: pd.DataFrame | None = None, user: dict | None = None):
    """AI 소믈리에 한 번의 답. 실패하면 None."""
    if not available() or not _budget_ok():
        return None
    from lingering.chatbot import Reply
    ctx = {"items": items, "beginner": beginner, "exclude": exclude, "history": history,
           "entries": entries, "shown": [], "contact": False, "user": user}
    msgs = []
    for m in chat[-8:]:
        if m.get("text"):
            msgs.append({"role": m["role"], "content": m["text"]})
    level = LEVELS[0] if beginner else LEVELS[1]
    if user:
        n_liked = len(getattr(history, "liked", {}) or {})
        login = f"로그인함, 기록 {0 if entries is None else len(entries)}개 (좋아한 와인 {n_liked}개)"
    else:
        login = "로그인 안 함"
    msgs.append({"role": "user", "content": f"[이용자 경험 수준: {level} · {login}] {text}"})
    said = ""                # 도구를 부르며 함께 쓴 글 (마지막 답이 비면 이것을 쓴다: 대신 골랐다는 알림 등)
    try:
        for _ in range(6):   # 도구 호출은 최대 6번
            res = _create(max_tokens=900, system=SOMMELIER_SYSTEM, tools=TOOLS, messages=msgs)
            said = _text(res) or said
            if res.stop_reason != "tool_use":
                break
            msgs.append({"role": "assistant", "content": res.content})
            results = []
            for b in res.content:
                if getattr(b, "type", "") == "tool_use":
                    out = _run_tool(b.name, dict(b.input or {}), ctx)
                    results.append({"type": "tool_result", "tool_use_id": b.id,
                                    "content": json.dumps(out, ensure_ascii=False, default=str)})
            msgs.append({"role": "user", "content": results})
        answer = _text(res) or said
    except Exception as e:
        _set_err(e)
        return None
    # 도구를 부르지 않고 글에 "show_wines([...])" 처럼 적은 부분은 지운다 (카드는 ctx["shown"] 으로 보인다)
    answer = re.sub(r"`*show_wines\s*\((?:[^()]|\([^()]*\))*\)`*", "", answer)
    answer = re.sub(r"\n{3,}", "\n\n", answer).strip()
    if not answer and not ctx["shown"]:
        return None
    # SPiKE 의 추천 이유: 보이는 카드 중 ask_spike 로 받은 와인에만. 요약은 그런 카드가 있을 때만
    reasons = {i: ctx.get("spike_reasons", {})[i] for i in ctx["shown"] if i in ctx.get("spike_reasons", {})}
    return Reply(answer or "이 와인들을 골라 봤어요.", ctx["shown"], show_contact=ctx["contact"], source="agent",
                 reasons=reasons, summary=ctx.get("spike_summary") if reasons else None)


# ---------- 2) 노트 코치 ----------
COACH_SYSTEM = """너는 와인 시음 노트를 정리해 주는 코치다. 이용자가 말하듯 쓴 느낌을 읽고 아래 JSON 하나만 출력한다.
{"note": "이용자의 표현과 뜻을 살려 1~3문장으로 다듬은 한국어 노트 (없는 맛·향을 더하지 말 것)",
 "body": 1~5 또는 null, "acidity": 1~5 또는 null, "tannin": 1~5 또는 null, "sweetness": 1~5 또는 null,
 "aromas": ["red_fruit","black_fruit","citrus","orchard_fruit","tropical_fruit","floral","herbal","spice","oak","earth","sweet_notes" 중 언급된 것],
 "food": "함께 먹은 음식 (없으면 빈 문자열)"}
말하지 않은 맛 수치는 null 로 둔다. 1=아주 약함/가벼움, 3=보통, 5=아주 강함/묵직함."""


def note_coach(text: str) -> dict | None:
    if not available() or not text.strip() or not _budget_ok():
        return None
    try:
        res = _create(max_tokens=500, system=COACH_SYSTEM,
                                        messages=[{"role": "user", "content": text.strip()[:1500]}])
        d = _json(_text(res))
    except Exception as e:
        _set_err(e)
        return None
    out = {"note": str(d.get("note") or "").strip(), "food": str(d.get("food") or "").strip(),
           "aromas": [a for a in d.get("aromas") or [] if a in AROMA_CODES]}
    for k in ("body", "acidity", "tannin", "sweetness"):
        v = d.get(k)
        out[k] = int(round(min(5, max(1, v)))) if isinstance(v, (int, float)) else None
    return out


# ---------- 3) 라벨 읽기 ----------
LABEL_SYSTEM = """너는 와인 라벨을 읽는다. 사진에 보이는 글자만 근거로 아래 JSON 하나만 출력한다 (설명·코드블록 없이). 보이지 않으면 빈 문자열.
생산자는 와이너리 이름(예: Pyramid Valley Vineyards), wine_name 은 퀴베 이름(예: Earth Smoke)이다. 큰 글씨가 와인 이름일 수 있다.
{"is_wine_label": true/false, "producer": "와이너리·생산자", "wine_name": "와인 이름(퀴베 이름 포함)",
 "grape": "품종", "region": "산지·원산지 명칭", "country": "국가 (영어, 라벨에 없으면 산지로 추정)", "vintage": "4자리 연도",
 "type": "Red|White|Rosé|Sparkling|Dessert|Port 중 추정", "text_seen": "라벨에서 읽은 주요 글자 그대로"}"""


def _prep_image(data: bytes, max_side: int = 1280) -> tuple[str, str]:
    from PIL import Image, ImageOps
    im = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
    im.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=85)
    return "image/jpeg", base64.b64encode(buf.getvalue()).decode()


def read_label(data: bytes) -> dict | None:
    if not available() or not _budget_ok():
        return None
    try:
        media, b64 = _prep_image(data)
        res = _create(max_tokens=500, system=LABEL_SYSTEM,
            messages=[{"role": "user", "content": [
                {"type": "image", "source": {"type": "base64", "media_type": media, "data": b64}},
                {"type": "text", "text": "이 와인 라벨을 읽어 줘."}]}])
        raw = _text(res)
        d = _json(raw)
    except Exception as e:
        _set_err(e)
        return None
    v = re.search(r"(19|20)\d{2}", str(d.get("vintage") or ""))
    d["vintage"] = v.group(0) if v else ""
    return d


# ---------- 4) 평론가 리뷰 번역 ----------
def translate(text: str) -> str | None:
    """영문 와인 리뷰 → 자연스러운 한국어 (와인 용어는 국내 관용 표기). 실패하면 None."""
    if not available() or not text or not _budget_ok():
        return None
    try:
        res = _create(max_tokens=600,
            system="너는 와인 전문 번역가다. 영문 테이스팅 노트를 뜻을 더하거나 빼지 말고 자연스러운 한국어로 옮긴다. "
                   "품종·산지는 국내 관용 표기(예: Cabernet Sauvignon → 카베르네 소비뇽). 번역문만 출력한다.",
            messages=[{"role": "user", "content": text[:2000]}])
        return _text(res) or None
    except Exception as e:
        _set_err(e)
        return None
