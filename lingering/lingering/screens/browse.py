"""목록 화면 (검색 · 카테고리): 조건과 정렬, 더 보기."""
from __future__ import annotations

import numpy as np
import pandas as pd
import streamlit as st
from lingering import db
from lingering.data import COUNTRY_KO
from lingering.recommender import popular_ids, search
from lingering.settings import MIN_RATINGS_FOR_REC
from lingering.ui import esc

from lingering.screens import ctx
from lingering.screens.cards import render_cards
from lingering.screens.ctx import TYPE_ORDER


def reset_filters() -> None:
    st.session_state.update(s_types=[], s_country="전체 국가", s_price="전체", s_minr="전체", s_limit=20, s_review=False)


def show_more() -> None:
    st.session_state["s_limit"] = st.session_state.get("s_limit", 20) + 20


def search_view() -> None:
    """목록 화면 (커머스형): 왼쪽 필터 · 위 개수와 정렬 · 상품 카드 격자 · 더 보기."""
    q = (st.session_state.get("query") or "").strip()
    special = st.session_state.get("s_special")
    left, right = st.columns([1, 3.7], gap="large")
    with left, st.container(key="facets"):
        st.markdown("<div style='font-weight:800;font-size:15px;margin-bottom:4px'>필터</div>", unsafe_allow_html=True)
        st.pills("와인 종류", [t for t in TYPE_ORDER if t in set(ctx.items["type_ko"])], selection_mode="multi", key="s_types")
        countries = ["전체 국가"] + ctx.items["country"].value_counts().index.tolist()
        st.selectbox("국가", countries, key="s_country", format_func=lambda c: c if c == "전체 국가" else COUNTRY_KO.get(c, c))
        st.radio("가격대", list(PRICE_BANDS), key="s_price")
        st.radio("별점", list(MINR), key="s_minr")
        st.checkbox("리뷰 있는 와인만", key="s_review", help="평론가 리뷰나 설렘 사용자 리뷰가 있는 와인만 보여요.")
        st.button("필터 초기화", key="s_reset", on_click=reset_filters, width="stretch")
    types = st.session_state.get("s_types") or []
    if q:
        hits = search(ctx.items, q, n=len(ctx.items))
        title, crumb = f"'{q}' 검색 결과", f"홈<span class='lg-sep'>›</span>검색<span class='lg-sep'>›</span><b>{esc(q)}</b>"
    else:
        hits = ctx.items[ctx.items["n_ratings"] >= MIN_RATINGS_FOR_REC]
        if special == "hidden":
            title, crumb = "숨은 와인", "홈<span class='lg-sep'>›</span><b>숨은 와인</b>"
        elif len(types) == 1:
            title, crumb = f"{types[0]} 와인", f"홈<span class='lg-sep'>›</span><b>{esc(types[0])}</b>"
        else:
            title, crumb = "전체 와인", "홈<span class='lg-sep'>›</span><b>전체 와인</b>"
    if special == "hidden" and not q:
        hits = hits[~hits.index.isin(popular_ids(ctx.items))].assign(hidden_pick=True)
    if types:
        hits = hits[hits["type_ko"].isin(types)]
    if st.session_state.get("s_country", "전체 국가") != "전체 국가":
        hits = hits[hits["country"] == st.session_state["s_country"]]
    band = PRICE_BANDS.get(st.session_state.get("s_price") or "전체")
    if band:
        pr = hits["price_krw"] if "price_krw" in hits else pd.Series(np.nan, index=hits.index)
        hits = hits[pr.notna() & (pr >= band[0]) & (pr < band[1])]
    hits = hits[hits["avg_rating"] >= MINR.get(st.session_state.get("s_minr") or "전체", 0.0)]
    if st.session_state.get("s_review"):
        n_rev = ctx.critic_reviews["item_id"].value_counts().add(pd.Series(db.public_review_counts(), dtype=float), fill_value=0)
        hits = hits[hits.index.isin(n_rev.index)].assign(n_reviews=n_rev.reindex(hits.index).fillna(0))

    with right:
        st.markdown(f'<div class="lg-crumb">{crumb}</div><div class="lg-list-title">{esc(title)}</div>',
                    unsafe_allow_html=True)
        if special == "hidden" and not q:
            st.caption("많이 알려지지 않았지만 평이 좋은 와인이에요 (평점 수 기준 인기 상위 10% 밖, 평점 5건 이상).")
        c1, c2 = st.columns([3, 1.1], vertical_alignment="center")
        c1.markdown(f'<div class="lg-count">총 <b>{len(hits):,}</b>개</div>', unsafe_allow_html=True)
        sort = c2.selectbox("정렬", SORTS, key="s_sort", label_visibility="collapsed")
        if sort == "평점 높은 순":
            hits = hits.sort_values(["avg_rating", "n_ratings"], ascending=False)
        elif sort in ("가격 낮은 순", "가격 높은 순") and "price_krw" in hits:
            hits = hits.sort_values("price_krw", ascending=(sort == "가격 낮은 순"), na_position="last")
        elif "n_reviews" in hits:   # '리뷰 있는 와인만'이면 리뷰 많은 순
            hits = hits.sort_values(["n_reviews", "n_ratings"], ascending=False)
        else:
            hits = hits.sort_values("n_ratings", ascending=False)
        if band and hits.empty:
            st.info("이 가격대에 국내 가격이 있는 와인이 없어요. 가격대 필터와 가격 정렬은 국내 가격만 써요 (해외 참고가 제외).")
            return
        if hits.empty:
            st.info("조건에 맞는 와인이 없어요. 철자나 영문 이름을 확인하거나 필터를 풀어 보세요.")
            st.button("필터 초기화", key="s_reset2", on_click=reset_filters)
            return
        limit = st.session_state.get("s_limit", 20)
        render_cards(hits.head(limit).assign(reason=None), "list", n_cols=4)
        if len(hits) > limit:
            _, mid, _ = st.columns([1.5, 1, 1.5])
            mid.button(f"더 보기 ({min(limit, len(hits))}/{len(hits)})", key="s_more", on_click=show_more, width="stretch")


# ---------- 목록 (검색 · 카테고리) ----------
PRICE_BANDS = {"전체": None, "3만 원 이하": (0, 30000), "3~6만 원": (30000, 60000),
               "6~10만 원": (60000, 100000), "10만 원 이상": (100000, 10 ** 12)}


SORTS = ["인기순", "평점 높은 순", "가격 낮은 순", "가격 높은 순"]


MINR = {"전체": 0.0, "3.5 이상": 3.5, "4.0 이상": 4.0, "4.5 이상": 4.5}
