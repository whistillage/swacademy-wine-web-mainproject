"""로그인: Google 계정 연결, 아이디 로그인 유지 쿠키, 로그인 창, 로그아웃, 계정 관리."""
from __future__ import annotations

import streamlit as st
import streamlit.components.v1 as components
from lingering import db

from lingering.screens.nav import back_home


def google_enabled() -> bool:
    """.streamlit/secrets.toml 에 [auth] client_id 가 있으면 Google 로그인을 쓴다 (없으면 아이디 로그인만)."""
    try:
        auth = st.secrets.get("auth")
        return bool(auth and auth.get("client_id"))
    except Exception:
        return False


def write_session_cookie(token: str, max_age: int) -> None:
    """브라우저에 로그인 유지 쿠키를 쓴다 (max_age=0 이면 지운다). Streamlit 에는 쿠키를 쓰는 함수가 없어서
    보이지 않는 HTML 조각의 스크립트가 앱 페이지(부모 창)의 쿠키를 쓴다. 다음 세션(새로고침)부터 st.context.cookies 에 보인다."""
    components.html(f"<script>window.parent.document.cookie = '{SESSION_COOKIE}={token}; Max-Age={max_age}; "
                    "Path=/; SameSite=Lax';</script>", height=0)


def remember_login(user: dict) -> None:
    """아이디 로그인 성공: 세션에 계정을 넣고, 로그인 유지 키를 만들어 다음 실행 때 쿠키로 쓴다."""
    st.session_state["user"] = user
    token = db.create_session(user["id"])
    st.session_state["session_token"] = token
    st.session_state["cookie_write"] = (token, db.SESSION_DAYS * 24 * 3600)


def logout() -> None:
    was_google = (st.session_state.get("user") or {}).get("provider") == "google"
    token = st.session_state.pop("session_token", None)
    if token:   # 아이디 로그인 유지 키를 지우고 쿠키도 지운다
        db.delete_session(token)
        st.session_state["cookie_write"] = ("", 0)
    st.session_state["user"] = None
    st.session_state["use_history"] = False
    back_home()
    if was_google:
        st.logout()      # 쿠키를 지우고 새 세션으로 시작 (Google 계정 자체 로그인은 브라우저에 남음)
    else:
        st.rerun()


# ---------- 로그인 · 기록 창 ----------
@st.dialog("설렘과 기다림 로그인")
def login_dialog() -> None:
    if google_enabled():
        if st.button("Google로 로그인", type="primary", width="stretch"):
            st.login()
        st.caption("Google 계정이 없으면 아래에서 아이디로 가입해 쓸 수 있어요. 두 방식 모두 기록은 같은 곳에 저장돼요.")
        st.divider()
    else:
        st.caption("Google 로그인은 아직 설정되지 않았어요 (README의 'Google 로그인 설정' 참고). 아이디로 가입해 쓸 수 있어요.")
    t_login, t_join = st.tabs(["아이디로 로그인", "회원가입"])
    with t_login, st.form("login"):
        uid = st.text_input("아이디")
        pw = st.text_input("비밀번호", type="password")
        if st.form_submit_button("로그인", type="primary", width="stretch"):
            user = db.verify_user(uid, pw)
            if user:
                remember_login(user)
                st.rerun()
            st.error("아이디 또는 비밀번호가 맞지 않아요.")
    t_login.caption(f"이 브라우저에서는 {db.SESSION_DAYS}일 동안 로그인이 유지돼요. 공용 PC에서는 다 쓴 뒤 로그아웃해 주세요.")
    with t_join, st.form("join"):
        uid = st.text_input("아이디 (영문·숫자 3~30자)")
        name = st.text_input("이름 (화면에 보일 이름)")
        pw = st.text_input("비밀번호 (8자 이상)", type="password")
        pw2 = st.text_input("비밀번호 확인", type="password")
        if st.form_submit_button("가입하기", type="primary", width="stretch"):
            if pw != pw2:
                st.error("비밀번호가 서로 달라요.")
            else:
                ok, msg = db.create_user(uid, pw, name or uid)
                if ok:
                    remember_login(db.verify_user(uid, pw))
                    st.rerun()
                st.error(msg)


def account_section(user: dict) -> None:
    st.divider()
    with st.expander("계정 관리"):
        st.caption("계정을 지우면 계정 정보와 모든 와인 기록이 바로 삭제되고 되돌릴 수 없어요.")
        with st.popover("계정 삭제"):
            st.markdown("정말 계정과 모든 기록을 지울까요?")
            if st.button("계정 영구 삭제", key="del_account", type="primary"):
                db.delete_user(user["id"])
                logout()


# 아이디 로그인 유지: 새로고침·새 탭은 세션이 새로 시작되므로, 쿠키의 로그인 유지 키로 다시 로그인한다 (db.create_session)
SESSION_COOKIE = "seollem_session"


def restore_login() -> None:
    """돌 때마다 맨 처음: Google 로그인 상태와 아이디 로그인 유지 쿠키로 계정을 되살린다."""
    # Google로 로그인한 상태면(쿠키 30일 유지) lingering.db의 계정과 연결
    if google_enabled() and getattr(st.user, "is_logged_in", False):
        if not st.session_state["user"] or st.session_state["user"].get("provider") != "google":
            sub = st.user.get("sub") or st.user.get("email")
            st.session_state["user"] = db.google_user(sub, st.user.get("email"), st.user.get("name"))

    # 아이디 로그인 유지: 새로고침·새 탭은 세션이 새로 시작되므로, 쿠키의 로그인 유지 키로 다시 로그인한다 (db.create_session)
    if not st.session_state["user"]:
        _token = st.context.cookies.get(SESSION_COOKIE)
        _u = db.session_user(_token)
        if _u:
            st.session_state["user"] = _u
            st.session_state["session_token"] = _token


def flush_cookie() -> None:
    """로그인·로그아웃 직후 한 번만 브라우저 쿠키를 쓴다."""
    cookie = st.session_state.pop("cookie_write", None)
    if cookie:
        write_session_cookie(*cookie)
