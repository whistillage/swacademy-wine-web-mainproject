"""와인 상세: 정보, 평점 분포, 맛과 향, 리뷰, 빈티지, 비슷한 와인."""
from __future__ import annotations

import pandas as pd
import streamlit as st
from lingering import db, spike
from lingering.data import AROMA_KO
from lingering.recommender import popular_ids, similar_to
from lingering.settings import LEVELS, MIN_RATINGS_FOR_REC
from lingering.ui import STAR, bar, chips, esc, image_box_html, level_words, price_html, stars
from urllib.parse import quote

from lingering.screens import ctx
from lingering.screens.account import login_dialog
from lingering.screens.cards import render_cards, section_head
from lingering.screens.ctx import LEVEL_KO
from lingering.screens.nav import back_home, back_to_chat, user_entries
from lingering.screens.records import entry_dialog


# ---------- 상세 ----------
def critic_summary(w) -> str | None:
    level = w.get("we_match_level", "none")
    if not isinstance(level, str) or level == "none":
        return None
    parts = []
    for d, col in [("body", "body_text"), ("acidity", "acidity_text"), ("tannin", "tannin_text"), ("sweetness", "sweetness_text")]:
        if pd.notna(w.get(col)):
            parts.append(f"{ {'body': '바디', 'acidity': '산도', 'tannin': '타닌', 'sweetness': '당도'}[d]} {level_words(d, w[col])}")
    aromas = [AROMA_KO.get(a, a) for a in sorted(w["aroma_set"])]
    n = int(w["we_n_reviews"]) if pd.notna(w.get("we_n_reviews")) else 0
    scope = {"wine": f"이 와인의 평론가 리뷰 {n}건",
             "producer_variety": f"같은 생산자의 같은 품종 리뷰 {n}건"}.get(
        level, f"{esc(w.get('we_basis'))} 리뷰 {n}건의 일반적인 특성 (이 와인 자체 리뷰는 없음)")
    body = ", ".join(parts) + (f". 향: {', '.join(aromas)}" if aromas else "")
    return f"<b>평론가 요약 · {scope}</b><br>{body or '맛 표현이 충분하지 않아요.'}"


def detail_view(item_id: str) -> None:
    """상품 상세 (커머스형): 경로 · 큰 사진 | 이름·별점·가격·정보·버튼 | 점수 분포 → 탭(맛과 향 · 리뷰 · 빈티지) → 비슷한 와인."""
    w = ctx.items.loc[item_id]
    st.markdown(f'<div class="lg-crumb">홈<span class="lg-sep">›</span>{esc(w["type_ko"])}<span class="lg-sep">›</span><b>{esc(w["wine_name"])}</b></div>',
                unsafe_allow_html=True)
    if st.session_state.get("view") == "chat":   # 도우미의 카드에서 열었으면 도우미로 돌아가는 버튼을 먼저, 한 줄에 붙여서
        with st.container(horizontal=True, gap="small"):
            st.button("← 도우미로 돌아가기", key="pd_back_chat", type="tertiary", on_click=back_to_chat)
            st.button("목록으로", key="pd_back", type="tertiary", on_click=back_home)
    else:
        st.button("← 목록으로", key="pd_back", type="tertiary", on_click=back_home)

    vt = ctx.vintages[ctx.vintages["item_id"] == item_id].copy()
    vt["is_year"] = vt["vintage"].str.isdigit()
    vt = vt.sort_values(["is_year", "vintage"], ascending=[True, False])
    rt = ctx.ratings[ctx.ratings["item_id"] == item_id]
    pick = st.session_state.get("vintage_pick")
    if pick is not None and pick not in set(vt["vintage"]):
        pick = None

    with st.container(key="pd_box"):
        c_img, c_info, c_score = st.columns([1.05, 1.55, 1.1], gap="large")
        with c_img:
            st.markdown(f'<div class="lg-pd-img">{image_box_html(w, 380)}</div>', unsafe_allow_html=True)
        with c_info:
            kind = "단일 품종" if w["style_kind"] == "Varietal" else "블렌드"
            critic = (f' · <span class="lg-sub">평론가 <b style="color:#7B1E3A">{w["critic_points"]:.0f}</b>/100</span>'
                      if pd.notna(w.get("critic_points")) else "")
            info = [("국가", w["country_ko"]), ("산지", w["region"]), ("품종", ", ".join(w["grapes_list"]) or "-"),
                    ("도수", f"{w['abv']:g}%" if pd.notna(w["abv"]) else "-"), ("스타일", w["easy_label_ko"])]
            st.markdown(
                f'<span class="lg-badge" style="margin-top:0">{esc(w["type_ko"])} · {kind}</span>'
                + ('<span class="lg-badge" style="margin-left:6px;background:#5E1630;color:#fff">숨은 와인</span>'
                   if item_id not in popular_ids(ctx.items) and w["n_ratings"] >= MIN_RATINGS_FOR_REC else "")
                + f'<div class="lg-pd-winery">{esc(w["winery"])}</div>'
                f'<div class="lg-pd-name">{esc(w["wine_name"])}</div>'
                f'<div class="lg-pd-rate"><span class="lg-stars">{stars(w["avg_rating"])}</span>'
                f'<b>{w["avg_rating"]:.1f}</b><span class="lg-sub">평점 {int(w["n_ratings"]):,}개</span>{critic}</div>'
                + price_html(w, "lg-pd-price")
                + (f'<div class="lg-sub" style="margin:-2px 0 6px">리뷰 당시 미국 가격 <b>${w["ref_usd"]:g}</b> × '
                   f'{ctx.FX["rate"]:,.0f}원/달러 ({esc(ctx.FX["source"])}{" · " + esc(ctx.FX["date"]) if ctx.FX["date"] else ""}). '
                   f'국내 판매가는 세금·유통비로 보통 더 비싸요.</div>'
                   if pd.isna(w.get("price_krw")) and pd.notna(w.get("ref_krw")) else "")
                + ("" if pd.notna(w.get("price_krw")) else
                   f'<a class="lg-shop" href="https://search.shopping.naver.com/search/all?query='
                   f'{quote(str(w["winery"]) + " " + str(w["wine_name"]))}" target="_blank">네이버 쇼핑에서 가격 찾아보기 ↗</a>')
                + '<div class="lg-spec">' + "".join(f"<span>{k}</span><span>{esc(v)}</span>" for k, v in info) + "</div>",
                unsafe_allow_html=True)
            if st.session_state["user"]:
                mine = user_entries()
                mine = mine[mine["item_id"] == item_id]
                if st.button("이 와인 기록하기", key="pd_record", type="primary", width="stretch"):
                    entry_dialog(item_id=item_id)
                if not mine.empty:
                    last = mine.iloc[0]
                    st.caption(f"내 기록 {len(mine)}개 · 최근 {last['tasted_on']} ★ {last['rating']:g}"
                               + (f" · “{last['note'][:50]}”" if isinstance(last['note'], str) and last['note'] else ""))
            else:
                if st.button("로그인하고 기록하기", key="pd_login", type="primary", width="stretch"):
                    login_dialog()
            st.caption("설렘은 판매하지 않아요. 가격은 조사 시점의 참고 가격이라 실제 판매가와 다를 수 있어요."
                       if pd.notna(w.get("price_krw")) or pd.notna(w.get("ref_krw"))
                       else "설렘은 판매하지 않는 와인 정보 서비스예요.")
        with c_score, st.container(key="pd_score"):
            rsel = rt[rt["vintage"] == pick] if pick else rt
            avg = rsel["rating"].mean() if len(rsel) else w["avg_rating"]
            st.markdown(f'<div class="lg-sub" style="font-weight:700;color:#221A1E">사용자 평점{f" · {pick}" if pick else ""}</div>'
                        f'<div class="lg-big" style="margin-top:6px">{avg:.1f}</div>'
                        f'<div class="lg-sub" style="margin:4px 0 10px"><span class="lg-star">{stars(avg)}</span> '
                        f'{len(rsel):,}개 평가</div>', unsafe_allow_html=True)
            if len(rsel):
                bins = (rsel["rating"] + 0.5).astype(int).clip(1, 5)
                share = bins.value_counts(normalize=True)
                st.markdown("".join(bar(f"{s}★", share.get(s, 0) * 5, f"{share.get(s, 0):.0%}", STAR) for s in [5, 4, 3, 2, 1]),
                            unsafe_allow_html=True)

    crit = ctx.critic_reviews[ctx.critic_reviews["item_id"] == item_id].sort_values(["vintage", "points"], ascending=False)
    mine_pub = db.public_reviews(item_id)
    t_taste, t_review, t_rate, t_vint = st.tabs(["맛과 향", f"리뷰 ({len(mine_pub) + len(crit)})",
                                                 f"사용자 평점 ({len(rt):,})", f"빈티지 ({len(vt)})"])
    with t_taste:
        a1, a2 = st.columns(2, gap="large")
        with a1:
            st.markdown("#### 맛 특색")
            st.markdown("".join(bar(lbl, w[f"f_{d}"], level_words(d, w[f"f_{d}"]))
                                for d, lbl in [("body", "바디"), ("acidity", "산도"), ("tannin", "타닌"), ("sweetness", "당도")]),
                        unsafe_allow_html=True)
        with a2:
            if w["aroma_set"]:
                st.markdown("#### 향")
                st.markdown(chips(sorted(w["aroma_set"])), unsafe_allow_html=True)
            if w["foods_list"]:
                st.markdown("#### 어울리는 음식")
                st.markdown(" · ".join(w["foods_list"]))
        summary = critic_summary(w)
        if summary:
            st.markdown(f'<div class="lg-note" style="margin-top:10px">{summary}</div>', unsafe_allow_html=True)
    with t_review:
        # 1) 설렘 사용자 리뷰 (본인이 공개를 고른 노트)
        h1, h2 = st.columns([4, 1.2], vertical_alignment="center")
        h1.markdown(f'<div class="lg-sh-t" style="font-size:19px">설렘 사용자 리뷰 <span class="lg-sub">{len(mine_pub)}</span></div>',
                    unsafe_allow_html=True)
        if st.session_state["user"]:
            if h2.button("리뷰 쓰기", key="rv_write", width="stretch"):
                entry_dialog(item_id=item_id)
        elif h2.button("로그인하고 리뷰 쓰기", key="rv_login", width="stretch"):
            login_dialog()
        if mine_pub.empty:
            st.caption("아직 공개된 리뷰가 없어요. 이 와인을 기록할 때 '리뷰로 공개'를 고르면 여기에 보여요.")
        else:
            avg = mine_pub["rating"].mean()
            st.markdown(f'<div class="lg-sub" style="margin:-4px 0 6px">평균 <span class="lg-star">{stars(avg)}</span> '
                        f'<b>{avg:.1f}</b> · {len(mine_pub)}명</div>', unsafe_allow_html=True)
            me = (st.session_state["user"] or {}).get("id")
            for r in mine_pub.itertuples():
                felt = " · ".join(f"{lbl} {int(getattr(r, d))}" for d, lbl in
                                  [("body", "바디"), ("acidity", "산도"), ("tannin", "타닌"), ("sweetness", "당도")]
                                  if getattr(r, d) is not None and not pd.isna(getattr(r, d)))
                aro = [AROMA_KO.get(a, a) for a in str(r.aromas or "").split(";") if a]
                extra = " · ".join(x for x in [felt, ("향: " + ", ".join(aro)) if aro else "",
                                                ("음식: " + r.food) if r.food else ""] if x)
                vint = f" · {esc(r.vintage)} 빈티지" if r.vintage else ""
                st.markdown(
                    f'<div class="lg-rev"><div class="lg-rev-h"><span class="lg-rev-pt" style="font-size:20px">'
                    f'<span class="lg-star">★</span> {r.rating:g}</span><div><b>{esc(r.author)}</b>'
                    + (' <span class="lg-badge" style="margin:0 0 0 4px">내 리뷰</span>' if me and r.user_id == me else "")
                    + f'<div class="lg-sub">{esc(str(r.tasted_on))}{vint}</div></div></div>'
                    f'<div class="lg-rev-t" style="font-family:inherit">{esc(r.note)}</div>'
                    + (f'<div class="lg-sub" style="margin:6px 0 0 78px">{esc(extra)}</div>' if extra else "")
                    + "</div>", unsafe_allow_html=True)
            st.caption("설렘 사용자가 공개를 고른 노트예요. 부적절한 리뷰는 도우미의 '운영자에게 문의하기'로 알려 주세요.")

        # 2) 평론가 리뷰 (WineEnthusiast 원문)
        st.markdown(f'<div class="lg-sh-t" style="font-size:19px;margin-top:26px">평론가 리뷰 '
                    f'<span class="lg-sub">{len(crit)}</span></div>', unsafe_allow_html=True)
        if crit.empty:
            st.caption("이 와인으로 확인된 평론가 리뷰가 없어요. 평론가 리뷰는 WineEnthusiast 리뷰 중 이 와인과 "
                       "이름·생산자·품종이 맞는 것만 보여 줘요."
                       + (" '맛과 향' 탭의 평론가 요약은 같은 생산자나 같은 산지·품종 리뷰에서 뽑은 일반적인 특성이에요."
                          if critic_summary(w) else ""))
        else:
            from lingering import agent
            for k, r in enumerate(crit.itertuples()):
                vint = f"{r.vintage} 빈티지" if isinstance(r.vintage, str) and r.vintage[:2] in ("19", "20") else (
                    "논빈티지" if r.vintage == "N.V." else "빈티지 정보 없음")
                who = f" · {esc(r.taster)}" if isinstance(r.taster, str) and r.taster else ""
                st.markdown(
                    f'<div class="lg-rev"><div class="lg-rev-h"><span class="lg-rev-pt">{int(r.points)}<small>/100</small></span>'
                    f'<div><b>{esc(r.we_title)}</b><div class="lg-sub">{vint}{who} · WineEnthusiast</div></div></div>'
                    f'<div class="lg-rev-t">“{esc(r.description)}”</div></div>', unsafe_allow_html=True)
                tkey = f"tr_{item_id}_{k}"
                if st.session_state.get(tkey):
                    st.markdown(f'<div class="lg-rev-ko">{esc(st.session_state[tkey])}</div>', unsafe_allow_html=True)
                elif agent.available() and st.columns([0.06, 1])[1].button("한국어로 보기 ›", key=f"btn_{tkey}", type="tertiary"):
                    with st.spinner("번역하는 중..."):
                        st.session_state[tkey] = agent.translate(r.description) or "번역하지 못했어요."
                    st.rerun()
            st.caption("출처: Kaggle 'Wine Reviews' (Zack Thoutt, WineEnthusiast 리뷰 수집), CC BY-NC-SA 4.0. "
                       "비상업적 이용 조건으로 원문을 보여 줘요. 점수는 100점 만점 평론가 점수예요.")
    with t_rate:
        tab = st.segmented_control("평점 보기", ["전체", *LEVELS], default="전체", key=f"tab_{item_id}")
        rows = rt if tab in (None, "전체") else rt[rt["experience_level"] == {LEVELS[0]: "beginner", LEVELS[1]: "expert"}[tab]]
        rows = rows.sort_values("timestamp", ascending=False).head(10)
        if rows.empty:
            st.caption("이 조건의 평점 기록이 아직 없어요.")
        for r in rows.itertuples():
            vint = f"{r.vintage} 빈티지" if str(r.vintage).isdigit() else "빈티지 정보 없음"
            st.markdown(f'<div style="border-top:1px solid #EFE6EA;padding:10px 0;font-size:14px">'
                        f'<span class="lg-star">{stars(r.rating)}</span> <b>{r.rating:g}</b> · <b>{esc(r.user_id)}</b> · '
                        f'<span class="lg-sub">{LEVEL_KO.get(r.experience_level, "")} · {vint} · {str(r.timestamp)[:10]}</span></div>',
                        unsafe_allow_html=True)
        st.caption("X-Wines 데이터셋의 실제 사용자 별점 기록이에요 (최근 10건). 이 데이터에는 별점만 있고 리뷰 글은 없어요.")
    with t_vint:
        if vt.empty:
            st.caption("빈티지 정보가 없어요.")
        else:
            opts = vt["vintage"].tolist()
            best = set(vt.loc[vt["is_best_vintage"] == True, "vintage"])  # noqa: E712
            pick = st.pills("빈티지 선택", opts, selection_mode="single", key="vintage_pick",
                            format_func=lambda v: f"{v} · 최고" if v in best else v, label_visibility="collapsed")
            if pick:
                v = vt[vt["vintage"] == pick].iloc[0]
                note = f"{pick} · 평점 {int(v['n_ratings'])}건"
                if v["n_ratings"] > 0 and pd.notna(v["diff_vs_wine"]):
                    d = v["diff_vs_wine"]
                    note += (" · 이 와인 평균과 비슷해요" if abs(d) < 0.05 else
                             f" · 이 와인 평균보다 {abs(d):.2f}점 {'높아요' if d > 0 else '낮아요'}")
                if not v["reliable"]:
                    note += " · 평점이 적어 참고만 하세요"
                if pd.notna(v.get("critic_n_reviews")):
                    note += f"<br>평론가 1인 의견 기준 그해 특징: {esc(v.get('critic_aromas_ko')) or '향 정보 없음'}"
                st.markdown(f'<div class="lg-note">{note}</div>', unsafe_allow_html=True)
                st.caption("위 사용자 평점이 이 빈티지 기준으로 바뀌어요.")
            else:
                st.caption("빈티지를 고르면 그해 평점을 볼 수 있어요.")

    section_head("이 와인과 비슷한 와인", "맛·품종·산지와 함께 좋아한 패턴이 가까운 순서")
    sims = similar_to(ctx.items, item_id)
    if spike.down():
        st.caption("지금은 SPiKE 추천 서버에 닿지 않아 맛·품종·산지로만 골랐어요.")
    render_cards(sims, "sim")
