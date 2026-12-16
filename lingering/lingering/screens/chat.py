"""도우미(챗봇): 오른쪽 아래 버튼을 누르면 화면 위에 뜨는 넓은 창. 대화, SPiKE 추천 카드."""
from __future__ import annotations

import streamlit as st
from lingering import chatbot, db
from lingering.content import CONTACT_TEXT, HELP_INTRO
from lingering.personal import build_profile
from lingering.settings import BRAND, OPERATOR_PHONE
from lingering.ui import esc, image_box_html

from lingering.screens import ctx
from lingering.screens.nav import close_chat, open_chat, open_wine, user_entries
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
    st.session_state["chat_pending"] = st.session_state.get("chat_suggest")      # 보내는 것은 창을 그리면서 (기다리는 표시가 보이게)
    st.session_state["chat_suggest"] = None


def spike_picks(ids: list[str], reasons: dict, summary: str | None, prefix: str) -> None:
    """소믈리에가 SPiKE 추천 에이전트(ask_spike)에게 받은 와인: 이유 요약 한 줄과, 한 줄에 다섯까지 카드
    (라벨 · 이름 · 산지 · 별점, 그 아래 SPiKE 의 추천 이유 전체). 이유와 요약은 받은 그대로 코드가 붙인다"""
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
                f"(평점 {int(w['n_ratings']):,})</div></div></div>"
                + (f"<div class='lg-pick-why'>{esc(why)}</div>" if why else ""))

    # 창이 좁으면 칸이 다음 줄로 넘어간다 (CSS). 칸마다 카드와 그 '자세히' 버튼을 한 덩어리(st-key-pick_…)로: CSS 가 버튼을 카드의 아랫단으로
    # 붙인다 (ui.py). 휴대폰에서 칸이 위아래로 쌓여도 버튼은 제 카드 밑에 남는다
    for n, (c, wid) in enumerate(zip(st.columns(max(3, len(ids)), gap="small"), ids), 1):
        with c, st.container(key=f"pick_{prefix}_{wid}"):
            st.markdown(card(n, wid), unsafe_allow_html=True)
            st.button("자세히", key=f"{prefix}_{wid}", on_click=open_wine, args=(wid,), width="stretch")


def message(i: int, m: dict) -> None:
    """대화 한 줄: 글, 추천 와인 카드"""
    with st.chat_message(m["role"]):
        st.markdown(m["text"])
        ids = [w for w in m.get("wines") or [] if w in ctx.items.index]
        reasons = m.get("reasons") or {}
        if ids and reasons:
            spike_picks(ids[:5], reasons, m.get("summary"), f"cw{i}")
        elif ids:
            for j, (c, wid) in enumerate(zip(st.columns(5), ids)):
                w = ctx.items.loc[wid]
                with c, st.container(border=True):
                    st.markdown(f"<div class='lg-name lg-clamp2' style='font-size:14px'>{esc(w['wine_name'])}</div>"
                                f"<div class='lg-sub lg-clamp1'>{esc(w['type_ko'])} · {esc(w['country_ko'])}</div>"
                                f"<div class='lg-sub'>★ {w['avg_rating']:.1f} (평점 {int(w['n_ratings'])})</div>",
                                unsafe_allow_html=True)
                    st.button("자세히", key=f"cw{i}_{j}", on_click=open_wine, args=(wid,), width="stretch")


def tools() -> None:
    """대화 아래: 라벨 사진으로 찾기, 운영자에게 문의"""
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

def reset_chat() -> None:
    st.session_state.update(chat=[], contact_open=False)


@st.fragment
def chat_popup() -> None:
    """오른쪽 아래 도우미 버튼과, 누르면 뜨는 넓은 창. 따로 도는 조각이라 (fragment) 대화하는 동안 뒤의 화면은 그대로다"""
    if (st.session_state["view"], st.session_state["item"]) != st.session_state["drawn"]:
        st.rerun()      # 카드의 '자세히'로 화면이 바뀌었다 → 조각이 아니라 전체를 다시 그린다
    if not st.session_state.get("chat_open"):
        with st.container(key="lg_chatfab"):
            st.button("💬 도우미", key="chatfab_btn", on_click=open_chat)
        return
    from lingering import agent
    ai = agent.available()
    chat = st.session_state.setdefault("chat", [])
    with st.container(key="lg_chatback"):      # 창 밖의 어두운 곳: 누르면 닫힌다
        st.button("도우미 닫기", key="chatback_btn", on_click=close_chat)
    with st.container(key="lg_chat", gap=None):
        with st.container(key="lg_chat_head", horizontal=True, vertical_alignment="center", gap="small"):
            st.markdown(f"<div class='lg-chat-t'>{BRAND} 도우미" + (" <span class='lg-ai'>AI 소믈리에</span>" if ai else "")
                        + "</div><div class='lg-sub'>와인 추천·검색, 와인 지식, 사용법을 물어보세요."
                        + (" 상황을 말해 주면 되물어 가며 골라 드려요." if ai else "") + "</div>", unsafe_allow_html=True)
            st.button("대화 새로 시작", key="chat_reset", on_click=reset_chat)
            st.button("닫기", key="chat_close", on_click=close_chat, icon=":material/close:")
        body = st.container(key="lg_chat_body", height=560, border=False, autoscroll=True)
        q = st.chat_input("무엇이든 물어보세요 (예: 이번 주말 집들이에 3만 원대 레드)") or st.session_state.pop("chat_pending", None)
    with body:
        with st.chat_message("assistant"):
            st.markdown(HELP_INTRO)
        for i, m in enumerate(chat):
            message(i, m)
        if q:
            message(len(chat), {"role": "user", "text": q})
            with st.spinner("고르는 중..."):
                chat_send(q)
            message(len(chat) - 1, chat[-1])
        if not chat:
            st.pills("예시 질문", SUGGESTIONS, key="chat_suggest", label_visibility="collapsed", on_change=_send_suggestion)
        tools()


SUGGESTIONS = ["가볍고 달콤한 화이트 추천해 줘", "스테이크에 어울리는 레드", "타닌이 뭐야?", "기록은 어떻게 남겨?", "운영자에게 문의할래요"]
