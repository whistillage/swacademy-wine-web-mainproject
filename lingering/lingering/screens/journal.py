"""내 와인 기록 화면."""
from __future__ import annotations

import pandas as pd
import streamlit as st
from lingering import db
from lingering.personal import build_profile
from lingering.settings import MIN_RATINGS_FOR_REC
from lingering.ui import abv_score, aroma_bars, bottle_html, chips, esc, level_words, taste_radar, wine_image

from lingering.screens import ctx
from lingering.screens.account import account_section, login_dialog
from lingering.screens.nav import back_home, open_wine, user_entries
from lingering.screens.records import entry_dialog


# ---------- 내 와인 기록 ----------
def journal_view() -> None:
    user = st.session_state["user"]
    st.button("← 추천으로", on_click=back_home)
    if not user:
        st.info("내 와인 기록은 로그인 후 쓸 수 있어요.")
        if st.button("로그인 / 가입", type="primary"):
            login_dialog()
        return
    top1, top2 = st.columns([3, 1], vertical_alignment="bottom")
    top1.markdown("## 내 와인 기록")
    if top2.button("＋ 새 기록", type="primary", width="stretch"):
        entry_dialog()
    ent = user_entries()
    if ent.empty:
        st.info("아직 기록이 없어요. 마신 와인의 점수와 노트를 남기면, 추천에 내 취향을 반영할 수 있어요.")
        account_section(user)
        return

    known = ent[ent["item_id"].isin(ctx.items.index)]
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("기록", f"{len(ent)}개")
    m2.metric("평균 점수", f"★ {ent['rating'].mean():.1f}")
    if not known.empty:
        m3.metric("많이 마신 종류", ctx.items.loc[known["item_id"], "type_ko"].mode().iat[0])
        m4.metric("많이 마신 국가", ctx.items.loc[known["item_id"], "country_ko"].mode().iat[0])

    prof = build_profile(ent, ctx.items)
    if prof.targets or prof.aromas:
        mine = {d: prof.targets.get(d) for d in ["body", "acidity", "tannin", "sweetness"]}
        mine["abv"] = abv_score(prof.abv)
        pool = ctx.items[ctx.items["n_ratings"] >= MIN_RATINGS_FOR_REC]
        ref = {d: float(pool[f"f_{d}"].mean()) for d in ["body", "acidity", "tannin", "sweetness"]}
        ref["abv"] = abv_score(pool["abv"].mean()) if "abv" in pool else None
        with st.container(border=True, key="taste_card"):
            g1, g2 = st.columns([1.1, 1], vertical_alignment="center")
            with g1:
                st.markdown(f"<div style='text-align:center'>{taste_radar(mine, ref)}</div>"
                            "<div class='lg-taste-legend' style='text-align:center'>"
                            "<span style='color:#7B1E3A'>■</span> 내 취향 &nbsp; "
                            "<span style='color:#9a8f8a'>┅</span> 전체 와인 평균</div>", unsafe_allow_html=True)
            with g2:
                n_like = len(prof.liked) + sum(1 for x in ent.itertuples()
                                               if float(x.rating) >= 4 and not (isinstance(x.item_id, str)
                                                                                 and x.item_id in ctx.items.index))
                st.markdown(f"**내 취향** <span class='lg-sub'>· 4점 이상 준 와인 {n_like}개 기준</span>",
                            unsafe_allow_html=True)
                taste = " · ".join(f"{lbl} {level_words(d, prof.targets[d])}" for d, lbl in
                                   [("body", "바디"), ("acidity", "산도"), ("tannin", "타닌"), ("sweetness", "당도")]
                                   if d in prof.targets)
                if taste:
                    st.markdown(f"<div class='lg-sub' style='margin:2px 0 10px'>{taste}</div>", unsafe_allow_html=True)
                bars = aroma_bars(prof.aroma_weights)
                if bars:
                    st.markdown("**좋아하는 향**" + bars, unsafe_allow_html=True)

    order = st.segmented_control("정렬", ["최신순", "점수 높은 순"], default="최신순", key="j_sort")
    if order == "점수 높은 순":
        ent = ent.sort_values(["rating", "tasted_on"], ascending=False)
    for e in ent.to_dict("records"):
        with st.container(border=True):
            c_img, c_txt, c_btn = st.columns([1, 5, 1.2])
            known_item = isinstance(e["item_id"], str) and e["item_id"] in ctx.items.index
            with c_img:
                if known_item:
                    wine_image(ctx.items.loc[e["item_id"]], height=110)
                else:
                    st.markdown(bottle_html("#B9A6AE", 110), unsafe_allow_html=True)
            with c_txt:
                sub = ""
                if known_item:
                    w = ctx.items.loc[e["item_id"]]
                    sub = f'{esc(w["winery"])} · {esc(w["region"])} · {esc(w["country_ko"])}'
                vint = f" · {esc(e['vintage'])}" if e["vintage"] else ""
                felt = " · ".join(f"{lbl} {int(e[d])}" for d, lbl in
                                  [("body", "바디"), ("acidity", "산도"), ("tannin", "타닌"), ("sweetness", "당도")]
                                  if e[d] is not None and not pd.isna(e[d]))
                aro = [a for a in str(e["aromas"] or "").split(";") if a]
                st.markdown(
                    f'<div class="lg-name" style="height:auto">{esc(e["wine_name"])}{vint}</div>'
                    f'<div class="lg-sub">{sub}</div>'
                    f'<div style="margin:4px 0;font-size:14px"><span class="lg-star">★ {e["rating"]:g}</span>'
                    f' <span class="lg-sub">· {esc(e["tasted_on"])}</span>'
                    + (' <span class="lg-badge" style="margin:0 0 0 6px">리뷰 공개</span>' if e.get("is_public") else "")
                    + '</div>'
                    + (f'<div style="font-size:14px;margin:6px 0">{esc(e["note"])}</div>' if e["note"] else "")
                    + (f'<div class="lg-sub">내가 느낀 맛: {felt}</div>' if felt else "")
                    + (f'<div class="lg-sub">함께 먹은 음식: {esc(e["food"])}</div>' if e["food"] else "")
                    + (f'<div style="margin-top:6px">{chips(aro)}</div>' if aro else ""),
                    unsafe_allow_html=True)
            with c_btn:
                if known_item:
                    st.button("와인 보기", key=f"jv{e['id']}", on_click=open_wine, args=(e["item_id"],), width="stretch")
                if st.button("수정", key=f"je{e['id']}", width="stretch"):
                    entry_dialog(entry=e)
                with st.popover("삭제", width="stretch"):
                    st.caption("이 기록을 지울까요?")
                    if st.button("지우기", key=f"jd{e['id']}", type="primary"):
                        db.delete_entry(user["id"], int(e["id"]))
                        st.rerun()

    account_section(user)
