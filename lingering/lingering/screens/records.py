"""와인 기록 창: 기록하기·고치기 창, 라벨 사진으로 와인 찾기, 노트 코치."""
from __future__ import annotations

import pandas as pd
import streamlit as st
from datetime import date
from lingering import db
from lingering.data import AROMA_KO
from lingering.personal import DIMS as P_DIMS
from lingering.recommender import search
from lingering.ui import esc

from lingering.screens import ctx
from lingering.screens.ctx import AROMA_CODES
from lingering.screens.nav import open_wine


def entry_dialog(item_id: str | None = None, entry: dict | None = None, vintage: str = "", custom_name: str = "") -> None:
    """기록 창을 새로 연다: 지난번 창에서 남은 입력값을 지우고 시작."""
    for k in ED_KEYS:
        st.session_state.pop(k, None)
    e = entry or {}
    st.session_state["ed_note"] = e.get("note") or ""
    st.session_state["ed_food"] = e.get("food") or ""
    st.session_state["ed_vintage"] = e.get("vintage") or vintage or ""
    st.session_state["ed_aromas"] = [a for a in str(e.get("aromas") or "").split(";") if a in AROMA_KO]
    for d in P_DIMS:
        cur = e.get(d)
        st.session_state[f"felt_{d}"] = int(cur) if cur is not None and not pd.isna(cur) else "모름"
    st.session_state["ed_open"] = bool(entry)
    st.session_state["ed_public"] = bool(e.get("is_public"))
    st.session_state["ed_custom"] = custom_name or ""
    _entry_dialog(item_id, entry)


def coach_fill() -> None:
    """노트 코치: 노트 글 → 맛·향·음식 칸 채우기 (버튼 콜백)."""
    from lingering.notecoach import coach
    text = st.session_state.get("ed_note", "")
    if len(text.strip()) < 4:
        st.session_state["ed_coach_msg"] = ("warn", "느낌을 한두 문장 먼저 적어 주세요. 예: 체리 향, 상큼하고 가벼움, 치킨이랑 먹음")
        return
    r = coach(text)
    filled = []
    for d, lbl in zip(P_DIMS, ["바디", "산도", "타닌", "당도"]):
        if r.get(d) is not None:
            st.session_state[f"felt_{d}"] = int(r[d])
            filled.append(lbl)
    if r.get("aromas"):
        st.session_state["ed_aromas"] = sorted(set(st.session_state.get("ed_aromas") or []) | set(r["aromas"]))
        filled.append("향")
    if r.get("food") and not st.session_state.get("ed_food"):
        st.session_state["ed_food"] = r["food"]
        filled.append("음식")
    if r.get("source") == "ai" and r.get("note"):
        st.session_state["ed_note"] = r["note"]
    st.session_state["ed_open"] = True
    how = "AI가 노트를 다듬고" if r.get("source") == "ai" else "노트에 쓴 말로"
    st.session_state["ed_coach_msg"] = (("ok", f"{how} {'·'.join(filled)}을(를) 채웠어요. 아래에서 확인하고 고쳐 주세요.")
                                        if filled else ("warn", "노트에서 맛·향 표현을 찾지 못했어요. 아래에서 직접 골라 주세요."))


def label_finder(key: str) -> tuple[pd.DataFrame, dict] | None:
    """라벨 사진(업로드 또는 카메라) → 앱 와인 후보. AI 연결이 없으면 안내만 한다.
    읽기에 실패하면 원인(키·모델·한도·연결)을 보여 주고, 같은 사진으로 다시 시도할 수 있게 실패 결과는 저장하지 않는다."""
    from lingering import agent
    from lingering.labels import match_label
    if not agent.available():
        st.info("라벨 사진 인식은 AI 연결(운영자 설정)이 있을 때 쓸 수 있어요. 지금은 라벨에 적힌 이름이나 와이너리로 검색해 주세요.")
        return None
    src = st.segmented_control("사진", ["사진 올리기", "카메라로 찍기"], default="사진 올리기", key=f"{key}_src",
                               label_visibility="collapsed")
    if src == "카메라로 찍기":
        f = st.camera_input("라벨이 화면에 꽉 차게 찍어 주세요", key=f"{key}_cam")
    else:
        f = st.file_uploader("라벨 사진 (jpg, jpeg, png, webp)", type=["jpg", "jpeg", "jpe", "jfif", "png", "webp"],
                             key=f"{key}_up")
    st.caption("사진은 라벨 글자를 읽는 데만 쓰고 저장하지 않아요 (AI 처리를 위해 Anthropic에 전송).")
    if f is None:
        return None
    data = f.getvalue()
    cache = st.session_state.setdefault("_label_cache", {})
    sig = (len(data), hash(data[:4096]), hash(data[-4096:]))
    if sig not in cache:
        with st.spinner("라벨을 읽는 중..."):
            fields = agent.read_label(data)
        if fields:
            cache[sig] = fields
    fields = cache.get(sig)
    if not fields:
        err = agent.last_error()
        st.warning("라벨을 읽지 못했어요.")
        if err:
            st.caption(f"원인: {esc(err)}")
            st.caption(f"해결: {agent.error_hint(err)}")
        else:
            st.caption("사진이 흐리거나 라벨이 작게 찍혔을 수 있어요. 라벨이 화면에 꽉 차게 다시 찍거나 이름으로 검색해 주세요.")
        st.caption(f"연결 상태: {esc(agent.ai_status())}")
        st.button("다시 시도", key=f"{key}_retry")
        return None
    if fields.get("is_wine_label") is False:
        st.warning("와인 라벨로 보이지 않아요. 라벨 앞면을 다시 찍어 주세요.")
        return None
    seen = " · ".join(x for x in [fields.get("producer"), fields.get("wine_name"), fields.get("grape"),
                                  fields.get("vintage"), fields.get("region"), fields.get("country")] if x)
    st.markdown(f"**읽은 라벨:** {esc(seen) or '-'}")
    return match_label(fields, ctx.items), fields


def label_name(fields: dict) -> str:
    """목록에 없는 와인으로 기록할 때 쓸 이름 (생산자 + 와인 이름 + 품종, 겹치는 말은 한 번만)."""
    parts = []
    for x in [fields.get("producer"), fields.get("wine_name"), fields.get("grape")]:
        if x and x.lower() not in " ".join(parts).lower():
            parts.append(x.strip())
    return " ".join(parts)


def label_panel(key: str) -> None:
    """검색·도우미 화면의 '라벨 사진으로 찾기': 후보 와인 → 자세히 / 기록하기.
    목록에 없으면 '이 이름으로 기록하기'와 비슷한 와인(같은 생산자·같은 품종)을 보여 준다."""
    from lingering.labels import suggest_similar
    res = label_finder(key)
    if res is None:
        return
    cands, fields = res

    def row(iid, w, tag):
        with st.container(border=True):
            c1, c2, c3 = st.columns([4, 1, 1], vertical_alignment="center")
            c1.markdown(f"**{esc(w['wine_name'])}** · {esc(w['winery'])}<br>"
                        f"<span class='lg-sub'>{esc(w['type_ko'])} · {esc(w['region'])}, {esc(w['country_ko'])} · "
                        f"★ {w['avg_rating']:.1f}</span>", unsafe_allow_html=True)
            c2.button("자세히", key=f"{key}_{tag}d_{iid}", on_click=open_wine, args=(iid,), width="stretch")
            if c3.button("기록하기", key=f"{key}_{tag}r_{iid}", width="stretch"):
                if st.session_state.get("user"):
                    entry_dialog(item_id=iid, vintage=fields.get("vintage") or "")
                else:
                    st.warning("기록하려면 먼저 로그인해 주세요.")

    if not cands.empty:
        st.markdown("**이 와인인가요?**")
        for iid, w in cands.iterrows():
            row(iid, w, "m")
        return
    st.info("설렘 와인 목록에는 아직 없는 와인이에요. 그래도 내 기록으로 남길 수 있어요.")
    name = label_name(fields)
    if name and st.button(f"'{name}' 으로 기록하기", key=f"{key}_custom", type="primary"):
        if st.session_state.get("user"):
            entry_dialog(custom_name=name, vintage=fields.get("vintage") or "")
        else:
            st.warning("기록하려면 먼저 로그인해 주세요.")
    sim, why = suggest_similar(fields, ctx.items)
    if not sim.empty:
        st.markdown(f"**대신 이런 와인은 어때요?** <span class='lg-sub'>{why}</span>", unsafe_allow_html=True)
        for iid, w in sim.iterrows():
            row(iid, w, "s")


@st.dialog("와인 기록", width="large")
def _entry_dialog(item_id: str | None = None, entry: dict | None = None) -> None:
    """새 기록(item_id로 와인 지정 가능) 또는 기존 기록(entry) 수정."""
    user = st.session_state["user"]
    e = entry or {}
    item_id = e.get("item_id") or item_id
    wine_name = e.get("wine_name")
    if not item_id and not entry and st.session_state.get("ed_label_pick") in ctx.items.index:
        item_id = st.session_state["ed_label_pick"]
    if item_id and item_id in ctx.items.index:
        w = ctx.items.loc[item_id]
        st.markdown(f"**{w['wine_name']}** · {w['winery']} · {w['region']}, {w['country_ko']}")
        wine_name = w["wine_name"]
        if not entry and st.session_state.get("ed_label_pick") == item_id:
            def _clear():
                st.session_state["ed_label_pick"] = None
            st.button("다른 와인 고르기", key="ed_label_clear", on_click=_clear)
    elif entry and not e.get("item_id"):
        wine_name = st.text_input("와인 이름", value=wine_name or "")
    else:
        with st.expander("📷 라벨 사진으로 찾기"):
            res = label_finder("ed_label")
            if res is not None and not res[0].empty:
                cands, fields = res
                for iid, w in cands.iterrows():
                    c1, c2 = st.columns([4, 1], vertical_alignment="center")
                    c1.markdown(f"**{esc(w['wine_name'])}** · {esc(w['winery'])} · {esc(w['country_ko'])}")
                    if c2.button("이 와인", key=f"ed_lp_{iid}", width="stretch"):
                        st.session_state["ed_label_pick"] = iid
                        if fields.get("vintage") and not st.session_state.get("ed_vintage"):
                            st.session_state["ed_vintage"] = fields["vintage"]
                        st.rerun(scope="fragment")
            elif res is not None:
                _, fields = res
                name = label_name(fields)
                st.caption("설렘 와인 목록에 없는 와인이에요. 읽은 이름으로 직접 기록할 수 있어요.")
                if name and st.button(f"'{name}' 으로 기록", key="ed_lab_custom"):
                    st.session_state["ed_custom"] = name
                    if fields.get("vintage") and not st.session_state.get("ed_vintage"):
                        st.session_state["ed_vintage"] = fields["vintage"]
                    st.rerun(scope="fragment")
        q = st.text_input("와인 찾기", placeholder="이름, 와이너리, 품종 (예: Santenay, Moscato)")
        hits = search(ctx.items, q) if q else ctx.items.iloc[0:0]
        options = list(hits.index) + ["__custom__"]
        pick = st.selectbox("와인 선택", options,
                            format_func=lambda i: "목록에 없는 와인 (직접 입력)" if i == "__custom__" else
                            f"{ctx.items.at[i, 'wine_name']} · {ctx.items.at[i, 'winery']} · {ctx.items.at[i, 'country_ko']}")
        if st.session_state.get("ed_custom"):
            pick = "__custom__"
        if pick == "__custom__":
            item_id, wine_name = None, st.text_input("와인 이름 (직접 입력)", value=st.session_state.get("ed_custom") or "")
            st.caption("목록에 없는 와인은 기록만 되고, 추천 반영에는 쓰이지 않아요.")
        else:
            item_id, wine_name = pick, ctx.items.at[pick, "wine_name"]

    c1, c2, c3 = st.columns(3)
    rating = c1.select_slider("내 점수", RATING_STEPS, value=float(e.get("rating") or 4.0),
                              format_func=lambda v: f"★ {v:g}")
    vintage = c2.text_input("빈티지", key="ed_vintage", placeholder="예: 2018 (모르면 비워 두기)")
    tasted = c3.date_input("마신 날", value=date.fromisoformat(e["tasted_on"]) if e.get("tasted_on") else date.today())
    note = st.text_area("테이스팅 노트", key="ed_note", height=110,
                        placeholder="느낀 대로 편하게 적어 주세요. 예: 체리 향이 나고 상큼했어요. 생각보다 가벼워서 치킨이랑 잘 맞았어요.")
    from lingering import agent
    cb, cm = st.columns([1.3, 3], vertical_alignment="center")
    cb.button("✨ 노트로 맛·향 채우기", key="ed_coach", on_click=coach_fill, width="stretch",
              help="노트에 쓴 말을 읽고 아래 바디·산도·타닌·당도, 향, 음식을 채워요." +
                   (" AI가 노트 문장도 다듬어 줘요." if agent.available() else ""))
    msg = st.session_state.get("ed_coach_msg")
    if msg:
        (cm.success if msg[0] == "ok" else cm.warning)(msg[1])
    with st.expander("내가 느낀 맛과 향 (선택)", expanded=bool(st.session_state.get("ed_open"))):
        cols = st.columns(4)
        felt = {}
        for col, d, lbl in zip(cols, P_DIMS, ["바디", "산도", "타닌", "당도"]):
            v = col.select_slider(lbl, ["모름", 1, 2, 3, 4, 5], key=f"felt_{d}")
            felt[d] = None if v == "모름" else int(v)
        aromas = st.pills("느낀 향", AROMA_CODES, format_func=lambda c: AROMA_KO[c], selection_mode="multi",
                          key="ed_aromas")
        food = st.text_input("함께 먹은 음식", key="ed_food")
    public = st.checkbox("이 노트를 와인 상세 화면에 리뷰로 공개", key="ed_public", disabled=not item_id,
                         help="공개하면 다른 사람이 이 와인의 '설렘 사용자 리뷰'에서 내 별점·노트·느낀 맛을 볼 수 있어요. "
                              "이름은 앞 글자만 보여요 (예: 김**). 언제든 수정에서 끌 수 있어요."
                              + ("" if item_id else " 목록에 없는 와인은 공개할 수 없어요."))
    if public and not (note or "").strip():
        st.caption("공개하려면 테스팅 노트를 적어 주세요. 노트가 없으면 공개되지 않아요.")
    st.caption("4.0점 이상은 '좋아한 와인', 2.5점 이하는 '싫어한 와인'으로 추천에 반영돼요 (내 기록 반영을 켰을 때).")
    if st.button("저장", type="primary", width="stretch", disabled=not wine_name):
        data = dict(item_id=item_id, wine_name=wine_name, vintage=vintage.strip() or None, rating=float(rating),
                    tasted_on=tasted.isoformat(), note=note.strip() or None, aromas=";".join(aromas or []) or None,
                    food=food.strip() or None, is_public=bool(public and item_id and note.strip()), **felt)
        if entry:
            db.update_entry(user["id"], int(e["id"]), **data)
        else:
            db.add_entry(user["id"], **data)
        st.rerun()


RATING_STEPS = [x / 2 for x in range(1, 11)]


ED_KEYS = ("ed_note", "ed_aromas", "ed_food", "ed_open", "ed_coach_msg", "ed_label_pick", "ed_label_res",
           "ed_vintage", "ed_public", "ed_custom", *[f"felt_{d}" for d in P_DIMS])
