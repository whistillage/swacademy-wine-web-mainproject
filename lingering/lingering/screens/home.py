"""메인 화면 (추천): 배너, 추천 조건, 추천 카드, 큐레이션 줄."""
from __future__ import annotations

import numpy as np
import streamlit as st
from lingering import spike
from lingering.data import AROMA_KO, COUNTRY_KO
from lingering.personal import build_profile
from lingering.recommender import DIMS, EASY_TASTES, Preference, popular_ids, preference_from_easy, random_pick, recommend
from lingering.settings import LEVELS, MIN_RATINGS_FOR_REC
from lingering.ui import esc

from lingering.screens import ctx
from lingering.screens.browse import search_view
from lingering.screens.cards import render_cards, section_head
from lingering.screens.ctx import AROMA_CODES, TYPE_ORDER
from lingering.screens.nav import go_cat, user_entries


# ---------- 메인 (추천) ----------
def hero() -> None:
    from lingering.logo import _backdrop_data
    u = st.session_state.get("user")
    if u:
        n = len(user_entries())
        head = f"{esc(u['display_name'])}님을 위한 오늘의 와인"
        sub = (f"남긴 기록 {n}개로 취향을 읽어요. 왼쪽에서 '내 기록 반영'을 켜 보세요." if n
               else "마신 와인을 기록하면 추천이 점점 내 취향에 가까워져요.")
    else:
        head = "오늘은 어떤 여운을 남길 와인을 찾으세요?"
        sub = "원하는 맛만 고르면 어울리는 와인을 골라 드려요. 로그인하면 내 기록으로도 추천해요."
    ok = ctx.items[ctx.items["n_ratings"] >= MIN_RATINGS_FOR_REC]
    stats = [(f"{len(ok):,}", "추천 와인"), (f"{int(ctx.items['n_ratings'].sum()):,}", "평점 기록"),
             (f"{ctx.items['country'].nunique()}", "생산 국가")]
    st.markdown(
        f'<div class="lg-hero" style="--lg-cellar:url({_backdrop_data()})"><div>'
        f'<div class="lg-hero-eyebrow">SEOLLEM PICK</div><h1>{head}</h1><p>{sub}</p></div>'
        f'<div class="lg-hero-stats">' + "".join(f'<div class="lg-stat"><b>{a}</b><span>{b}</span></div>' for a, b in stats)
        + '</div></div>', unsafe_allow_html=True)


def curated_rows() -> None:
    """메인 아래 큐레이션 줄: 많이 찾는 · 평점 높은 · 숨은 와인 (· 입문자)."""
    ok = ctx.items[ctx.items["n_ratings"] >= MIN_RATINGS_FOR_REC]
    pop = ok.sort_values("n_ratings", ascending=False).head(5)
    solid = ok[ok["n_ratings"] >= ok["n_ratings"].median()]
    top = solid.sort_values(["avg_rating", "n_ratings"], ascending=False).head(5)
    gems = ok[~ok.index.isin(popular_ids(ctx.items))].sort_values(["avg_rating", "n_ratings"], ascending=False).head(5)
    rows = [("지금 많이 찾는 와인", "평점이 많이 쌓인 순서", pop, "pop", ("전체 와인", "인기순")),
            ("평점 높은 와인", "평점이 충분히 쌓인 와인 중 별점 순서", top, "top", ("전체 와인", "평점 높은 순")),
            ("숨은 와인", "덜 알려졌지만 평이 좋은 와인", gems.assign(hidden_pick=True), "gem", ("숨은 와인", "평점 높은 순"))]
    if ctx.beginner and "beginner_friendly" in ok:
        easy = ok[ok["beginner_friendly"].astype(bool)].sort_values("n_ratings", ascending=False).head(5)
        if len(easy):
            rows.insert(1, ("입문자에게 좋은 와인", "무난하고 마시기 편한 와인", easy, "easy", ("전체 와인", "인기순")))
    for title, sub, df, key, (cat, sort) in rows:
        if df.empty:
            continue
        section_head(title, sub, "전체 보기 ›", open_list, (cat, sort), key)
        render_cards(df.assign(reason=None), f"cur{key}", n_cols=5)


def open_list(cat: str, sort: str) -> None:
    go_cat(cat)
    st.session_state["s_sort"] = sort


def main_view() -> None:
    if st.session_state.get("page") == "검색":
        search_view()
        return
    hero()
    left, right = st.columns([1, 3.7], gap="large")
    with left, st.container(key="facets"):
        st.markdown("<div style='font-weight:800;font-size:15px;margin-bottom:4px'>추천 조건</div>", unsafe_allow_html=True)
        mode = st.selectbox("추천 방식", ["취향 맞춤", "색다른", "랜덤 3"], key="rec_mode",
                            help="취향 맞춤: 고른 맛과 가까운 와인 · 색다른: 취향과 거리가 있지만 평이 좋은 와인 · "
                                 "랜덤 3: 조건 없이 무작위 3개")
        random_on = mode == "랜덤 3"
        different = mode == "색다른"

        history = None
        if st.session_state["user"]:
            prof = build_profile(user_entries(), ctx.items)
            use_hist = st.toggle("내 기록 반영", key="use_history", disabled=not prof.usable,
                                 help="내가 기록한 점수·노트로 취향을 계산해 추천에 반영하고, 이미 마신 와인은 빼요.")
            if prof.usable:
                st.caption(f"기록 {prof.n_entries}개 · 좋아한 와인 {len(prof.liked)}개 · 싫어한 와인 {len(prof.disliked)}개")
                history = prof if use_hist else None
            else:
                st.caption("4.0점 이상 또는 2.5점 이하로 남긴 기록이 생기면 켤 수 있어요.")
        else:
            st.caption("로그인하면 내가 마신 와인 기록을 추천에 반영할 수 있어요.")

        st.markdown("<div class='lg-facet-h'>생산 국가</div>", unsafe_allow_html=True)
        countries = ["전체 국가"] + ctx.items["country"].value_counts().index.tolist()
        country = st.selectbox("국가", countries, key="country", label_visibility="collapsed",
                               format_func=lambda c: c if c == "전체 국가" else COUNTRY_KO.get(c, c))
        region = None
        if not ctx.beginner and country != "전체 국가":
            regions = ["전체 산지"] + ctx.items.loc[ctx.items["country"] == country, "region"].dropna().value_counts().index.tolist()
            r = st.selectbox("세부 산지", regions, key="region")
            region = None if r == "전체 산지" else r

        st.markdown("<div class='lg-facet-h'>와인 종류</div>", unsafe_allow_html=True)
        types = st.pills("와인 종류", [t for t in TYPE_ORDER if t in set(ctx.items["type_ko"])],
                         selection_mode="multi", key="types", label_visibility="collapsed")

        easy, targets, aromas = [], {}, []
        if random_on:
            pass   # 랜덤에서는 맛 조건을 쓰지 않음
        elif ctx.beginner:
            st.markdown("<div class='lg-facet-h'>원하는 맛</div>", unsafe_allow_html=True)
            easy = st.pills("원하는 맛", list(EASY_TASTES), selection_mode="multi", key="easy",
                            label_visibility="collapsed")
            st.caption(f"{LEVELS[1]}로 바꾸면 바디·산도·타닌·당도를 직접 조절할 수 있어요.")
        else:
            st.markdown("<div class='lg-facet-h'>맛 특색 (1 낮음 ~ 5 높음)</div>", unsafe_allow_html=True)
            ends = {"body": "바디 (가벼움 → 묵직함)", "acidity": "산도 (부드러움 → 상큼함)",
                    "tannin": "타닌 (부드러움 → 떫음)", "sweetness": "당도 (드라이 → 달콤함)"}
            for d in DIMS:
                v = st.select_slider(ends[d], ["상관없음", "1", "2", "3", "4", "5"], key=f"t_{d}")
                if v != "상관없음":
                    targets[d] = float(v)
            aromas = st.pills("향", AROMA_CODES, format_func=lambda c: AROMA_KO[c],
                              selection_mode="multi", key="aromas")

        min_r = None
        if not random_on:
            st.markdown("<div class='lg-facet-h'>최소 별점</div>", unsafe_allow_html=True)
            min_r = st.selectbox("최소 별점", ["상관없음", "3.5+", "4.0+", "4.5+"], key="min_r",
                                 label_visibility="collapsed")
    common = dict(types=types or [], min_rating=0.0 if min_r in (None, "상관없음") else float(min_r[:-1]),
                  country=None if country == "전체 국가" else country, region=region)
    if ctx.beginner:
        pref = preference_from_easy(easy or [], **common)
    else:
        pref = Preference(targets=targets, aromas=set(aromas or []), beginner=False, **common)

    with right:
        if random_on:
            if "rand_seed" not in st.session_state:
                st.session_state["rand_seed"] = int(np.random.default_rng().integers(1_000_000))
            scope = [", ".join(types) if types else None,
                     COUNTRY_KO.get(common["country"], common["country"]) if common["country"] else None, common["region"]]
            scope = " · ".join(x for x in scope if x)
            t1, t2 = st.columns([4, 1], vertical_alignment="bottom")
            t1.markdown(f'<div class="lg-section-h" style="margin-top:0"><div class="lg-sh-t">랜덤 추천 3</div><span>'
                        f'{esc(scope + " 안에서" if scope else "전체 와인에서")} 무작위로'
                        f'{" · 입문자는 마시기 편한 와인 위주" if ctx.beginner else ""}</span></div>', unsafe_allow_html=True)
            if t2.button("다시 뽑기", width="stretch"):
                st.session_state["rand_seed"] += 1
            recs = random_pick(ctx.items, types=types or [], country=common["country"], region=common["region"],
                               beginner=ctx.beginner, n=3, seed=st.session_state["rand_seed"],
                               exclude=history.tasted if history else None)
            if recs.empty:
                st.warning("이 조건에는 와인이 없어요. 종류나 국가를 바꿔 보세요.")
            else:
                render_cards(recs, "rand", n_cols=3)
        else:
            recs = recommend(ctx.items, pref, mode="different" if different else "similar", history=history)
            title = ("색다른 와인 5" if different else "취향에 맞는 와인 5") + (" · 내 기록 반영" if history else "")
            sub = "익숙한 맛에서 한 걸음 벗어난 추천" if different else "고른 조건과 가까운 순서 · 조건을 바꾸면 바로 바뀌어요"
            st.markdown(f'<div class="lg-section-h" style="margin-top:0"><div class="lg-sh-t">{esc(title)}</div><span>{esc(sub)}</span></div>',
                        unsafe_allow_html=True)
            if history and spike.down():
                st.caption("지금은 SPiKE 추천 서버에 닿지 않아 내 기록의 맛 취향으로만 골랐어요.")
            if recs.empty:
                st.warning("조건에 맞는 와인이 없어요. 별점이나 산지 조건을 넓혀 보세요.")
            else:
                render_cards(recs, "rec")
    curated_rows()
