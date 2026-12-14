"""머리글 (커머스형): 안내 줄 · 로고+검색창+경험 수준 · 카테고리 탭. 스크롤해도 맨 위에 고정."""
from __future__ import annotations

import streamlit as st

from lingering.screens.account import login_dialog, logout
from lingering.screens.nav import NAV_CATS, go_cat, keep_level, nav_active, open_journal, open_view, search_from_header
from lingering.screens.records import label_panel
from lingering.settings import LEVELS
from lingering.ui import brand, esc


def render() -> None:
    st.session_state.setdefault("s_special", None)
    st.session_state.setdefault("s_limit", 20)
    with st.container(key="lg_header"):
        u = st.session_state["user"]
        # 1) 맨 위 안내 줄: 왼쪽 안내 · 오른쪽 사용법 · 와인 가이드 · 계정
        with st.container(key="lg_util"):
            cl, cr = st.columns([1, 1], vertical_alignment="center")
            cl.markdown("<div class='lg-util-note'>19세 미만 음주 금지 · 비상업적 와인 정보 서비스</div>", unsafe_allow_html=True)
            with cr, st.container(horizontal=True, horizontal_alignment="right", vertical_alignment="center", gap="small"):
                st.button("사용법", key="m_howto", type="tertiary", on_click=open_view, args=("howto",))
                st.button("와인 가이드", key="m_guide", type="tertiary", on_click=open_view, args=("guide",))
                if u:
                    st.markdown(f"<div class='lg-util-user'>· &nbsp;<b>{esc(u['display_name'])}</b>님"
                                + (" (Google)" if u.get("provider") == "google" else "") + "</div>", unsafe_allow_html=True,
                                width="content")
                    with st.container(key="acct_menu", width="content"), st.popover("☰"), \
                            st.container(key="acct_items"):
                        st.button("내 와인 기록", key="journal_btn", on_click=open_journal, width="stretch")
                        if st.button("로그아웃", key="logout_btn", width="stretch"):
                            logout()
                else:
                    if st.button("로그인 / 가입", key="login_btn", type="tertiary"):
                        login_dialog()
        # 2) 로고 · 검색창 · 경험 수준
        with st.container(key="lg_main"):
            lc, sc, bc, pc, vc = st.columns([2.3, 5.0, 0.75, 0.75, 1.9], vertical_alignment="center", gap="small")
            with lc:
                brand()
            with sc:
                st.text_input("와인 검색", key="hq", label_visibility="collapsed", on_change=search_from_header,
                              placeholder="와인 이름, 와이너리, 품종, 산지, 국가 검색 (예: Pinot Noir, 이탈리아)")
            with bc:
                st.button("검색", key="hq_btn", width="stretch", on_click=search_from_header)
            with pc:
                with st.container(key="hq_photo"), st.popover("📷", width="stretch", help="라벨 사진으로 찾기"):
                    st.markdown("**라벨 사진으로 찾기**")
                    label_panel("h_label")
            with vc:
                with st.container(key="level_seg"):
                    st.segmented_control("경험 수준", list(LEVELS), key="level", width="stretch", on_change=keep_level)
        # 3) 카테고리 탭
        active = nav_active()
        with st.container(key="lg_nav", horizontal=True):
            for cat in NAV_CATS:
                st.button(cat, key=f"nav_{cat}", on_click=go_cat, args=(cat,),
                          type="primary" if cat == active else "secondary")
