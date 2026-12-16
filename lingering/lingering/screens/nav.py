"""화면 이동 (세션 상태만 바꾸는 단추 동작), 머리글의 검색·카테고리 이동."""
from __future__ import annotations

import pandas as pd
import streamlit as st
from lingering import db
from lingering.settings import LEVELS

from lingering.screens.ctx import TYPE_ORDER


# ---------- 화면 전환 ----------
def open_wine(item_id: str) -> None:
    st.session_state["from_chat"] = st.session_state.get("chat_open", False)   # 도우미 창의 카드에서 열었나 (상세의 돌아가기 버튼)
    st.session_state["chat_open"] = False
    st.session_state["item"] = item_id
    st.session_state["vintage_pick"] = None
    st.query_params["wine"] = item_id


def back_home() -> None:
    st.session_state["item"] = None
    st.session_state["view"] = "home"
    st.query_params.clear()


def open_chat() -> None:
    """도우미 창을 지금 화면 위에 연다 (대화는 그대로 남아 있다)"""
    st.session_state["chat_open"] = True


def close_chat() -> None:
    st.session_state["chat_open"] = False


def set_page(page: str) -> None:
    """추천 화면 / 목록(검색) 화면으로. 상세·기록 같은 다른 화면에서도 그 화면의 처음으로 돌아간다."""
    st.session_state["page"] = page
    back_home()


def open_view(name: str) -> None:
    """사용법·와인 가이드·처리방침 같은 별도 화면으로."""
    st.session_state["item"] = None
    st.session_state["view"] = name
    st.query_params.clear()


def open_journal() -> None:
    st.session_state["item"] = None
    st.session_state["view"] = "journal"
    st.query_params.clear()


def user_entries() -> pd.DataFrame:
    u = st.session_state.get("user")
    return db.list_entries(u["id"]) if u else db.list_entries(-1)


def back_button(key: str) -> None:
    st.button("← 처음으로", key=key, on_click=back_home)


def go_search() -> None:
    """머리글 검색창: 검색 결과 목록으로 (카테고리 선택은 푼다)."""
    st.session_state["page"] = "검색"
    st.session_state["s_types"] = []
    st.session_state["s_special"] = None
    st.session_state["s_limit"] = 20
    back_home()


def go_cat(cat: str) -> None:
    """카테고리 탭: 추천(메인) / 전체 와인 / 종류별 / 숨은 와인 목록."""
    if cat == "추천":
        set_page("추천")
        return
    if cat == "와인 소식":
        open_view("news")
        return
    st.session_state["page"] = "검색"
    st.session_state["query"] = ""
    st.session_state["hq"] = ""
    st.session_state["s_types"] = [cat] if cat in TYPE_ORDER else []
    st.session_state["s_special"] = "hidden" if cat == "숨은 와인" else None
    st.session_state["s_sort"] = "평점 높은 순" if cat == "숨은 와인" else "인기순"
    st.session_state["s_limit"] = 20
    back_home()


def search_from_header() -> None:
    st.session_state["query"] = st.session_state.get("hq", "")
    go_search()


def keep_level() -> None:
    """경험 수준은 늘 하나가 골라져 있게 (같은 칸을 다시 눌러 풀리면 입문자로)."""
    if not st.session_state.get("level"):
        st.session_state["level"] = LEVELS[0]


def nav_active() -> str | None:
    if st.session_state.get("view") == "news" and not st.session_state.get("item"):
        return "와인 소식"
    if st.session_state.get("item") or st.session_state.get("view") not in (None, "home"):
        return None
    if st.session_state.get("page") != "검색":
        return "추천"
    if (st.session_state.get("query") or "").strip():
        return None
    if st.session_state.get("s_special") == "hidden":
        return "숨은 와인"
    t = st.session_state.get("s_types") or []
    return t[0] if len(t) == 1 else ("전체 와인" if not t else None)


# ---------- 머리글 (커머스형): 안내 줄 · 로고+검색창+경험 수준 · 카테고리 탭. 스크롤해도 맨 위에 고정 ----------
NAV_CATS = ["추천", "전체 와인", "레드", "화이트", "로제", "스파클링", "디저트", "포트", "숨은 와인", "와인 소식"]
