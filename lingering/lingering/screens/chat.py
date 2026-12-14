"""도우미(챗봇) 화면: 대화, SPiKE 추천 카드."""
from __future__ import annotations

import streamlit as st
from lingering import chatbot, db
from lingering.content import CONTACT_TEXT, HELP_INTRO
from lingering.personal import build_profile
from lingering.settings import BRAND, OPERATOR_PHONE
from lingering.ui import esc, image_box_html

from lingering.screens import ctx
from lingering.screens.nav import back_button, open_wine, user_entries
from lingering.screens.records import label_panel


def chat_send(text: str) -> None:
    text = (text or "").strip()
    if not text:
        return
    chat = st.session_state.setdefault("chat", [])
    u = st.session_state.get("user")
    hist, exclude, ent = None, set(), None
    if u:
        ent = user_entries()
        hist = build_profile(ent, ctx.items) if len(ent) else None
        exclude = set(hist.tasted) if hist is not None else set()
    r = chatbot.reply(text, chat, ctx.items, ctx.beginner, exclude, hist if (hist is not None and hist.usable) else None,
                      entries=ent, user=u)
    chat.append({"role": "user", "text": text})
    chat.append({"role": "assistant", "text": r.text, "wines": r.wine_ids, "contact": r.show_contact,
                 "reasons": r.reasons, "summary": r.summary})
    if r.show_contact:
        st.session_state["contact_open"] = True


def _send_suggestion() -> None:
    pick = st.session_state.get("chat_suggest")
    if pick:
        st.session_state["chat_suggest"] = None
        chat_send(pick)


def spike_picks(ids: list[str], reasons: dict, summary: str | None, prefix: str) -> None:
    """소믈리에가 SPiKE 추천 에이전트(ask_spike)에게 받은 와인: 이유 요약 한 줄과, 한 줄에 둘씩 가로 카드
    (라벨 · 이름 · 산지 · 별점과 SPiKE 의 추천 이유 전체). 이유와 요약은 받은 그대로 코드가 붙인다"""
    if summary:
        st.markdown(f"<div class='lg-spike-sum'>🍷 {esc(summary)}</div>", unsafe_allow_html=True)
    def card(n: int, wid: str) -> str:
        w = ctx.items.loc[wid]
        why = reasons.get(wid)
        return (f"<div class='lg-pick'>{image_box_html(w, 96)}<div class='lg-pick-body'>"
                f"<div class='lg-name lg-clamp2' style='font-size:14.5px'><span class='lg-pick-n'>{n}</span>"
                f"{esc(w['wine_name'])}</div>"
                f"<div class='lg-sub lg-clamp1'>{esc(w['type_ko'])} · {esc(w['region'])} · {esc(w['country_ko'])}</div>"
                f"<div class='lg-sub'><span class='lg-stars'>★</span> {w['avg_rating']:.1f} "
                f"(평점 {int(w['n_ratings']):,})</div>"
                + (f"<div class='lg-pick-why'>{esc(why)}</div>" if why else "") + "</div></div>")

    # 한 줄에 둘. 칸마다 카드와 그 '자세히' 버튼을 한 덩어리(st-key-pick_…)로: CSS 가 버튼을 카드의 아랫단으로
    # 붙인다 (ui.py). 휴대폰에서 칸이 위아래로 쌓여도 버튼은 제 카드 밑에 남는다
    for r in range(0, len(ids), 2):
        row = ids[r:r + 2]
        for n, (c, wid) in enumerate(zip(st.columns(2), row), r + 1):
            with c, st.container(key=f"pick_{prefix}_{wid}"):
                st.markdown(card(n, wid), unsafe_allow_html=True)
                st.button("자세히", key=f"{prefix}_{wid}", on_click=open_wine, args=(wid,), width="stretch")


def chat_view() -> None:
    back_button("cb_top")
    from lingering import agent
    st.markdown(f"## {BRAND} 도우미" + (" <span class='lg-ai'>AI 소믈리에</span>" if agent.available() else ""),
                unsafe_allow_html=True)
    st.caption("와인 추천·검색, 와인 지식, 사용법을 물어보세요. 상황을 말해 주면 되물어 가며 골라 드려요. "
               "제안이나 문의도 여기서 운영자에게 보낼 수 있어요." if agent.available() else
               "와인 추천·검색, 와인 지식, 사용법을 물어보세요. 제안이나 문의도 여기서 운영자에게 보낼 수 있어요.")
    chat = st.session_state.setdefault("chat", [])
    with st.chat_message("assistant"):
        st.markdown(HELP_INTRO)
    for i, m in enumerate(chat):
        with st.chat_message(m["role"]):
            st.markdown(m["text"])
            ids = [w for w in m.get("wines") or [] if w in ctx.items.index]
            reasons = m.get("reasons") or {}
            if ids and reasons:
                spike_picks(ids[:5], reasons, m.get("summary"), f"cw{i}")
            elif ids:
                cols = st.columns(min(5, len(ids)))
                for j, wid in enumerate(ids[:5]):
                    w = ctx.items.loc[wid]
                    with cols[j], st.container(border=True):
                        st.markdown(f"<div class='lg-name lg-clamp2' style='font-size:14px'>{esc(w['wine_name'])}</div>"
                                    f"<div class='lg-sub lg-clamp1'>{esc(w['type_ko'])} · {esc(w['country_ko'])}</div>"
                                    f"<div class='lg-sub'>★ {w['avg_rating']:.1f} (평점 {int(w['n_ratings'])})</div>",
                                    unsafe_allow_html=True)
                        st.button("자세히", key=f"cw{i}_{j}", on_click=open_wine, args=(wid,), width="stretch")
    if not chat:
        # 고른 예시 질문은 콜백에서 보낸다 (그린 뒤에는 위젯 값을 바꿀 수 없음: Streamlit 1.68)
        st.pills("예시 질문", SUGGESTIONS, key="chat_suggest", label_visibility="collapsed", on_change=_send_suggestion)
    with st.expander("📷 라벨 사진으로 와인 찾기"):
        label_panel("c_label")
    with st.expander("운영자에게 문의하기", expanded=st.session_state.get("contact_open", False)):
        st.markdown(CONTACT_TEXT)
        u = st.session_state.get("user")
        with st.form("contact_form", clear_on_submit=True):
            c1, c2 = st.columns(2)
            name = c1.text_input("이름 (선택)", value=u["display_name"] if u else "")
            email = c2.text_input("답변 받을 이메일", value=(u or {}).get("email") or "")
            kind = st.segmented_control("종류", ["제안", "문의", "오류 신고", "기타"], default="문의")
            msg = st.text_area("내용", height=120, max_chars=4000)
            agree = st.checkbox("답변을 위해 이름·이메일·내용을 수집하는 데 동의해요 (답변 후 1년 보관 뒤 삭제)")
            if st.form_submit_button("보내기", type="primary"):
                import re as _re
                if not _re.match(r"[^@\s]+@[^@\s]+\.[^@\s]+$", email.strip()):
                    st.error("답변 받을 이메일 주소를 확인해 주세요.")
                elif len(msg.strip()) < 5:
                    st.error("내용을 조금 더 적어 주세요.")
                elif not agree:
                    st.error("개인정보 수집에 동의해야 보낼 수 있어요.")
                else:
                    db.add_inquiry(email, kind or "기타", msg, name=name, user_id=u["id"] if u else None)
                    st.success(f"보냈어요. 운영자가 확인하고 {email}로 답변드릴게요. 급한 일은 {OPERATOR_PHONE}로 연락해 주세요.")
    if chat:
        st.button("대화 새로 시작", key="chat_reset", on_click=lambda: st.session_state.update(chat=[], contact_open=False))
    q = st.chat_input("무엇이든 물어보세요 (예: 이번 주말 집들이에 3만 원대 레드)")
    if q:
        with st.spinner("고르는 중..."):
            chat_send(q)
        st.rerun()


SUGGESTIONS = ["가볍고 달콤한 화이트 추천해 줘", "스테이크에 어울리는 레드", "타닌이 뭐야?", "기록은 어떻게 남겨?", "운영자에게 문의할래요"]
