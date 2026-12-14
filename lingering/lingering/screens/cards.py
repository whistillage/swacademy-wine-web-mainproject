"""와인 카드 줄과 목록 제목 (여러 화면이 같이 씀)."""
from __future__ import annotations

import pandas as pd
import streamlit as st
from lingering.ui import esc, wine_card

from lingering.screens.nav import open_wine


def render_cards(df: pd.DataFrame, prefix: str, n_cols: int = 5) -> None:
    show_reason = "reason" in df and df["reason"].notna().any()   # 이유가 하나도 없으면(목록) 이유 칸을 뺀다
    rows = list(df.iterrows())
    for start in range(0, len(rows), n_cols):   # 줄마다 새로 나눠서 카드 높이가 줄 단위로 맞게
        cols = st.columns(n_cols, gap="small")
        for j, (_, w) in enumerate(rows[start:start + n_cols]):
            with cols[j]:
                wine_card(w, key=f"{prefix}-{w['item_id']}", reason=w.get("reason"), on_open=open_wine,
                          show_reason=show_reason)


def section_head(title: str, sub: str = "", more: str | None = None, on_more=None, args=(), key: str = "") -> None:
    c1, c2 = st.columns([5, 1], vertical_alignment="bottom")
    c1.markdown(f'<div class="lg-section-h"><div class="lg-sh-t">{esc(title)}</div><span>{esc(sub)}</span></div>', unsafe_allow_html=True)
    if more:
        c2.button(more, key=f"more_{key}", type="tertiary", on_click=on_more, args=args)
