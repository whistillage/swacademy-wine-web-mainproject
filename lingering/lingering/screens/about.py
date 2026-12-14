"""사용법 · 와인 가이드 · 처리방침 화면."""
from __future__ import annotations

from pathlib import Path

import streamlit as st

from lingering.content import GUIDE_ADVANCED, GUIDE_BASIC, HOWTO, POLICY_MD
from lingering.settings import BRAND, LEVELS
from lingering.ui import esc

from lingering.screens.nav import back_button


def howto_view() -> None:
    back_button("hb_top")
    st.markdown(f"## {BRAND} 사용법")
    st.caption("처음 오셨다면 아래 순서대로 따라 해 보세요.")
    for i, (title, img, text) in enumerate(HOWTO, 1):
        st.markdown(f"### {i}. {title}")
        c1, c2 = st.columns([1.35, 1], gap="large", vertical_alignment="center")
        with c1:
            p = HOWTO_DIR / img
            if p.exists():
                from PIL import Image as _Im
                iw, ih = _Im.open(p).size
                st.image(str(p), width=300 if ih > iw else "stretch")   # 세로로 긴 그림은 작게
            else:
                st.info("그림 준비 중")
        with c2:
            st.markdown(text)
        if i < len(HOWTO):
            st.divider()


def guide_view() -> None:
    back_button("gb_top")
    st.markdown("## 와인에 대해")
    st.caption(f"{LEVELS[0]}에게 필요한 기초부터 {LEVELS[1]}를 위한 한 걸음 더까지, 자주 쓰는 와인 용어와 지식을 모았어요.")
    t1, t2 = st.tabs([f"{LEVELS[0]}를 위한 기초", f"{LEVELS[1]}를 위한 한 걸음 더"])
    for tab, sections in ((t1, GUIDE_BASIC), (t2, GUIDE_ADVANCED)):
        with tab:
            for title, rows in sections:
                st.markdown(f"#### {title}")
                cols = st.columns(2, gap="medium")
                for j, (name, desc) in enumerate(rows):
                    with cols[j % 2], st.container(border=True):
                        st.markdown(f"**{name}**")
                        st.markdown(f"<div class='lg-sub' style='font-size:14.5px;line-height:1.65'>{esc(desc)}</div>",
                                    unsafe_allow_html=True)
    st.caption("궁금한 용어는 오른쪽 아래 도우미에게 물어봐도 돼요.")


def policy_view() -> None:
    back_button("pb_top")
    st.markdown("## 개인정보처리방침 · 이용약관")
    st.markdown(POLICY_MD)


# ---------- About · 도우미 · 처리방침 ----------
HOWTO_DIR = Path(__file__).resolve().parents[1] / "brand" / "howto"          # lingering/brand/howto
