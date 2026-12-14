"""설렘과 기다림 (코드 이름 Lingering) — 개인 맞춤 와인 추천 (Streamlit)

실행: streamlit run app.py   (lingering 폴더에서)
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components
from urllib.parse import quote

from datetime import date

from lingering import db
from lingering.data import AROMA_KO, COUNTRY_KO, load_critic_reviews, load_items, load_ratings, load_vintages
from lingering.personal import DIMS as P_DIMS, build_profile
from lingering.recommender import (DIMS, EASY_TASTES, Preference, popular_ids, preference_from_easy, random_pick,
                                   recommend, search, similar_to)
from lingering.logo import LOGO_STYLES
from lingering.settings import (BRAND, LEVELS, MIN_RATINGS_FOR_REC, NEWS_N, NEWS_TTL_SEC, OPERATOR_EMAIL,
                                OPERATOR_PHONE)
from lingering.ui import (STAR, abv_score, image_box_html, price_html, stars, aroma_bars, bar, taste_radar, bottle_html, brand, chips, esc, footer, inject_css, level_words, wine_card,
                          wine_image)
from lingering import chatbot
from lingering import fx
from lingering import spike
from lingering.settings import FX_TTL_SEC, SHOW_REF_PRICE
from lingering.content import CONTACT_TEXT, GUIDE_ADVANCED, GUIDE_BASIC, HELP_INTRO, HOWTO, POLICY_MD

st.set_page_config(page_title=BRAND, layout="wide")
font_picker = st.query_params.get("fonts") == "1"
inject_css(all_fonts=font_picker)

items = load_items()


@st.cache_data(ttl=FX_TTL_SEC, show_spinner=False)
def cached_fx() -> dict:
    return fx.usd_krw()


FX = cached_fx() if SHOW_REF_PRICE else None
# 국내 가격이 없는 와인에 보여 줄 해외 참고가(원화). 필터·정렬은 국내 가격만 쓴다 (해외가는 국내 판매가보다 많이 낮음)
items["ref_krw"] = (items["ref_usd"].map(lambda u: fx.to_krw(u, FX["rate"])) if FX else np.nan) \
    if "ref_usd" in items else np.nan
vintages = load_vintages()
ratings = load_ratings()
critic_reviews = load_critic_reviews()
try:
    db.init()
except RuntimeError as e:   # Docker 공유 모드인데 DB 주소가 없음
    st.error(str(e))
    st.stop()
except Exception as e:   # 배포 DB 주소가 틀렸거나 DB 서버가 잠든 경우
    st.error("계정·기록 DB에 연결하지 못했어요. secrets 의 [database] url(또는 DATABASE_URL)과 "
             f"DB 서버 상태를 확인해 주세요.\n\n오류: {type(e).__name__}")
    st.stop()
st.session_state.setdefault("user", None)
st.session_state.setdefault("view", "home")
st.session_state.setdefault("level", LEVELS[0])
st.session_state.setdefault("page", "추천")
# '추천 | 검색'이나 상세 화면으로 옮겨 가면 보이지 않는 위젯의 값은 Streamlit이 지운다.
# 매번 같은 값을 다시 넣어 두면 지워지지 않아, 돌아왔을 때 검색어·고른 조건이 그대로 남는다
KEEP_KEYS = ["query", "s_types", "s_sort", "s_country", "s_price", "s_minr", "s_review", "types", "easy", "aromas", "min_r",
             "country", "region", "rec_mode", "use_history", "t_body", "t_acidity", "t_tannin", "t_sweetness"]
# (기본값은 위젯에 default= 로 주지 않고 여기서 넣는다. 둘 다 쓰면 Streamlit 이 경고를 띄운다)
KEEP_DEFAULTS = {"s_review": False, "s_sort": "인기순", "s_country": "전체 국가", "s_price": "전체", "s_minr": "전체",
                 "rec_mode": "취향 맞춤", "easy": ["가볍고 상큼한"], "min_r": "상관없음",
                 "t_body": "상관없음", "t_acidity": "상관없음", "t_tannin": "상관없음", "t_sweetness": "상관없음"}
for _k in KEEP_KEYS:
    if _k in st.session_state:
        st.session_state[_k] = st.session_state[_k]
    elif _k in KEEP_DEFAULTS:
        st.session_state[_k] = KEEP_DEFAULTS[_k]


def google_enabled() -> bool:
    """.streamlit/secrets.toml 에 [auth] client_id 가 있으면 Google 로그인을 쓴다 (없으면 아이디 로그인만)."""
    try:
        auth = st.secrets.get("auth")
        return bool(auth and auth.get("client_id"))
    except Exception:
        return False


# Google로 로그인한 상태면(쿠키 30일 유지) lingering.db의 계정과 연결
if google_enabled() and getattr(st.user, "is_logged_in", False):
    if not st.session_state["user"] or st.session_state["user"].get("provider") != "google":
        sub = st.user.get("sub") or st.user.get("email")
        st.session_state["user"] = db.google_user(sub, st.user.get("email"), st.user.get("name"))

# 아이디 로그인 유지: 새로고침·새 탭은 세션이 새로 시작되므로, 쿠키의 로그인 유지 키로 다시 로그인한다 (db.create_session)
SESSION_COOKIE = "seollem_session"
if not st.session_state["user"]:
    _token = st.context.cookies.get(SESSION_COOKIE)
    _u = db.session_user(_token)
    if _u:
        st.session_state["user"] = _u
        st.session_state["session_token"] = _token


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


_cookie = st.session_state.pop("cookie_write", None)   # 로그인·로그아웃 직후 한 번만
if _cookie:
    write_session_cookie(*_cookie)

LEVEL_KO = {"beginner": LEVELS[0], "intermediate": "중급자", "expert": LEVELS[1]}
TYPE_ORDER = ["레드", "화이트", "로제", "스파클링", "디저트", "포트"]
AROMA_CODES = list(AROMA_KO)


# ---------- 화면 전환 ----------
def open_wine(item_id: str) -> None:
    st.session_state["item"] = item_id
    st.session_state["vintage_pick"] = None
    st.query_params["wine"] = item_id


def back_home() -> None:
    st.session_state["item"] = None
    st.session_state["view"] = "home"
    st.query_params.clear()


def back_to_chat() -> None:
    """도우미의 카드에서 '자세히'로 연 상세 → 도우미 (대화는 그대로 남아 있다)"""
    st.session_state["item"] = None
    st.session_state["view"] = "chat"
    st.query_params.clear()


def set_page(page: str) -> None:
    """추천 화면 / 목록(검색) 화면으로. 상세·기록 같은 다른 화면에서도 그 화면의 처음으로 돌아간다."""
    st.session_state["page"] = page
    back_home()


def set_level(lv: str) -> None:
    """'경험 수준' 메뉴: 입문자 / 애호가. 보던 화면은 그대로 둔다."""
    st.session_state["level"] = lv


PAGES = ("howto", "guide", "chat", "policy", "news")


def open_view(name: str) -> None:
    """사용법·와인 가이드·도우미·처리방침 같은 별도 화면으로."""
    st.session_state["item"] = None
    st.session_state["view"] = name
    st.query_params.clear()


def open_journal() -> None:
    st.session_state["item"] = None
    st.session_state["view"] = "journal"
    st.query_params.clear()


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


def user_entries() -> pd.DataFrame:
    u = st.session_state.get("user")
    return db.list_entries(u["id"]) if u else db.list_entries(-1)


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


RATING_STEPS = [x / 2 for x in range(1, 11)]


ED_KEYS = ("ed_note", "ed_aromas", "ed_food", "ed_open", "ed_coach_msg", "ed_label_pick", "ed_label_res",
           "ed_vintage", "ed_public", "ed_custom", *[f"felt_{d}" for d in P_DIMS])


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
    return match_label(fields, items), fields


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
    sim, why = suggest_similar(fields, items)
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
    if not item_id and not entry and st.session_state.get("ed_label_pick") in items.index:
        item_id = st.session_state["ed_label_pick"]
    if item_id and item_id in items.index:
        w = items.loc[item_id]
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
        hits = search(items, q) if q else items.iloc[0:0]
        options = list(hits.index) + ["__custom__"]
        pick = st.selectbox("와인 선택", options,
                            format_func=lambda i: "목록에 없는 와인 (직접 입력)" if i == "__custom__" else
                            f"{items.at[i, 'wine_name']} · {items.at[i, 'winery']} · {items.at[i, 'country_ko']}")
        if st.session_state.get("ed_custom"):
            pick = "__custom__"
        if pick == "__custom__":
            item_id, wine_name = None, st.text_input("와인 이름 (직접 입력)", value=st.session_state.get("ed_custom") or "")
            st.caption("목록에 없는 와인은 기록만 되고, 추천 반영에는 쓰이지 않아요.")
        else:
            item_id, wine_name = pick, items.at[pick, "wine_name"]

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


if "item" not in st.session_state:
    q = st.query_params.get("wine")
    st.session_state["item"] = q if q in items.index else None
if st.query_params.get("view") in PAGES:   # 바닥글 링크 (?view=policy 등)
    st.session_state["view"] = st.query_params["view"]
    st.session_state["item"] = None


# ---------- 머리글 ----------
logo_font = None
if font_picker:   # 로고 글꼴 고르기: 주소에 ?fonts=1
    with st.sidebar:
        st.markdown("**로고 글꼴 후보**")
        logo_font = st.radio("글꼴", list(LOGO_STYLES), key="logo_font", label_visibility="collapsed")
        st.caption("마음에 드는 후보 이름을 lingering/settings.py 의 LOGO_FONT 에 그대로 적으면 고정돼요.")

# ---------- 머리글 (커머스형): 안내 줄 · 로고+검색창+경험 수준 · 카테고리 탭. 스크롤해도 맨 위에 고정 ----------
NAV_CATS = ["추천", "전체 와인", "레드", "화이트", "로제", "스파클링", "디저트", "포트", "숨은 와인", "와인 소식"]


def go_search() -> None:
    """머리글 검색창: 검색 결과 목록으로 (카테고리 선택은 푼다)."""
    st.session_state["page"] = "검색"
    st.session_state["s_types"] = []
    st.session_state["s_special"] = None
    st.session_state["s_limit"] = 20
    back_home()


def go_cat(cat: str) -> None:
    """카테고리 탭: 추천(메인) / 전체 와인 / 종류별 / 숨은 와인 목록."""
    if cat == "추천":
        set_page("추천")
        return
    if cat == "와인 소식":
        open_view("news")
        return
    st.session_state["page"] = "검색"
    st.session_state["query"] = ""
    st.session_state["hq"] = ""
    st.session_state["s_types"] = [cat] if cat in TYPE_ORDER else []
    st.session_state["s_special"] = "hidden" if cat == "숨은 와인" else None
    st.session_state["s_sort"] = "평점 높은 순" if cat == "숨은 와인" else "인기순"
    st.session_state["s_limit"] = 20
    back_home()


def search_from_header() -> None:
    st.session_state["query"] = st.session_state.get("hq", "")
    go_search()


def keep_level() -> None:
    """경험 수준은 늘 하나가 골라져 있게 (같은 칸을 다시 눌러 풀리면 입문자로)."""
    if not st.session_state.get("level"):
        st.session_state["level"] = LEVELS[0]


def nav_active() -> str | None:
    if st.session_state.get("view") == "news" and not st.session_state.get("item"):
        return "와인 소식"
    if st.session_state.get("item") or st.session_state.get("view") not in (None, "home"):
        return None
    if st.session_state.get("page") != "검색":
        return "추천"
    if (st.session_state.get("query") or "").strip():
        return None
    if st.session_state.get("s_special") == "hidden":
        return "숨은 와인"
    t = st.session_state.get("s_types") or []
    return t[0] if len(t) == 1 else ("전체 와인" if not t else None)


st.session_state.setdefault("s_special", None)
st.session_state.setdefault("s_limit", 20)
with st.container(key="lg_header"):
    u = st.session_state["user"]
    # 1) 맨 위 안내 줄: 왼쪽 안내 · 오른쪽 사용법 · 와인 가이드 · 계정
    with st.container(key="lg_util"):
        cl, cr = st.columns([1, 1], vertical_alignment="center")
        cl.markdown("<div class='lg-util-note'>19세 미만 음주 금지 · 비상업적 와인 정보 서비스</div>", unsafe_allow_html=True)
        with cr, st.container(horizontal=True, horizontal_alignment="right", vertical_alignment="center", gap="small"):
            st.button("사용법", key="m_howto", type="tertiary", on_click=open_view, args=("howto",))
            st.button("와인 가이드", key="m_guide", type="tertiary", on_click=open_view, args=("guide",))
            if u:
                st.markdown(f"<div class='lg-util-user'>· &nbsp;<b>{esc(u['display_name'])}</b>님"
                            + (" (Google)" if u.get("provider") == "google" else "") + "</div>", unsafe_allow_html=True,
                            width="content")
                with st.container(key="acct_menu", width="content"), st.popover("☰"), \
                        st.container(key="acct_items"):
                    st.button("내 와인 기록", key="journal_btn", on_click=open_journal, width="stretch")
                    if st.button("로그아웃", key="logout_btn", width="stretch"):
                        logout()
            else:
                if st.button("로그인 / 가입", key="login_btn", type="tertiary"):
                    login_dialog()
    # 2) 로고 · 검색창 · 경험 수준
    with st.container(key="lg_main"):
        lc, sc, bc, pc, vc = st.columns([2.3, 5.0, 0.75, 0.75, 1.9], vertical_alignment="center", gap="small")
        with lc:
            brand(logo_font)
        with sc:
            st.text_input("와인 검색", key="hq", label_visibility="collapsed", on_change=search_from_header,
                          placeholder="와인 이름, 와이너리, 품종, 산지, 국가 검색 (예: Pinot Noir, 이탈리아)")
        with bc:
            st.button("검색", key="hq_btn", width="stretch", on_click=search_from_header)
        with pc:
            with st.container(key="hq_photo"), st.popover("📷", width="stretch", help="라벨 사진으로 찾기"):
                st.markdown("**라벨 사진으로 찾기**")
                label_panel("h_label")
        with vc:
            with st.container(key="level_seg"):
                st.segmented_control("경험 수준", list(LEVELS), key="level", width="stretch", on_change=keep_level)
    # 3) 카테고리 탭
    active = nav_active()
    with st.container(key="lg_nav", horizontal=True):
        for cat in NAV_CATS:
            st.button(cat, key=f"nav_{cat}", on_click=go_cat, args=(cat,),
                      type="primary" if cat == active else "secondary")
level = st.session_state.get("level") or LEVELS[0]
beginner = (level or LEVELS[0]) == LEVELS[0]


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


# ---------- 목록 (검색 · 카테고리) ----------
PRICE_BANDS = {"전체": None, "3만 원 이하": (0, 30000), "3~6만 원": (30000, 60000),
               "6~10만 원": (60000, 100000), "10만 원 이상": (100000, 10 ** 12)}
SORTS = ["인기순", "평점 높은 순", "가격 낮은 순", "가격 높은 순"]
MINR = {"전체": 0.0, "3.5 이상": 3.5, "4.0 이상": 4.0, "4.5 이상": 4.5}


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
        st.pills("와인 종류", [t for t in TYPE_ORDER if t in set(items["type_ko"])], selection_mode="multi", key="s_types")
        countries = ["전체 국가"] + items["country"].value_counts().index.tolist()
        st.selectbox("국가", countries, key="s_country", format_func=lambda c: c if c == "전체 국가" else COUNTRY_KO.get(c, c))
        st.radio("가격대", list(PRICE_BANDS), key="s_price")
        st.radio("별점", list(MINR), key="s_minr")
        st.checkbox("리뷰 있는 와인만", key="s_review", help="평론가 리뷰나 설렘 사용자 리뷰가 있는 와인만 보여요.")
        st.button("필터 초기화", key="s_reset", on_click=reset_filters, width="stretch")
    types = st.session_state.get("s_types") or []
    if q:
        hits = search(items, q, n=len(items))
        title, crumb = f"'{q}' 검색 결과", f"홈<span class='lg-sep'>›</span>검색<span class='lg-sep'>›</span><b>{esc(q)}</b>"
    else:
        hits = items[items["n_ratings"] >= MIN_RATINGS_FOR_REC]
        if special == "hidden":
            title, crumb = "숨은 와인", "홈<span class='lg-sep'>›</span><b>숨은 와인</b>"
        elif len(types) == 1:
            title, crumb = f"{types[0]} 와인", f"홈<span class='lg-sep'>›</span><b>{esc(types[0])}</b>"
        else:
            title, crumb = "전체 와인", "홈<span class='lg-sep'>›</span><b>전체 와인</b>"
    if special == "hidden" and not q:
        hits = hits[~hits.index.isin(popular_ids(items))].assign(hidden_pick=True)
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
        n_rev = critic_reviews["item_id"].value_counts().add(pd.Series(db.public_review_counts(), dtype=float), fill_value=0)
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
    ok = items[items["n_ratings"] >= MIN_RATINGS_FOR_REC]
    stats = [(f"{len(ok):,}", "추천 와인"), (f"{int(items['n_ratings'].sum()):,}", "평점 기록"),
             (f"{items['country'].nunique()}", "생산 국가")]
    st.markdown(
        f'<div class="lg-hero" style="--lg-cellar:url({_backdrop_data()})"><div>'
        f'<div class="lg-hero-eyebrow">SEOLLEM PICK</div><h1>{head}</h1><p>{sub}</p></div>'
        f'<div class="lg-hero-stats">' + "".join(f'<div class="lg-stat"><b>{a}</b><span>{b}</span></div>' for a, b in stats)
        + '</div></div>', unsafe_allow_html=True)


def curated_rows() -> None:
    """메인 아래 큐레이션 줄: 많이 찾는 · 평점 높은 · 숨은 와인 (· 입문자)."""
    ok = items[items["n_ratings"] >= MIN_RATINGS_FOR_REC]
    pop = ok.sort_values("n_ratings", ascending=False).head(5)
    solid = ok[ok["n_ratings"] >= ok["n_ratings"].median()]
    top = solid.sort_values(["avg_rating", "n_ratings"], ascending=False).head(5)
    gems = ok[~ok.index.isin(popular_ids(items))].sort_values(["avg_rating", "n_ratings"], ascending=False).head(5)
    rows = [("지금 많이 찾는 와인", "평점이 많이 쌓인 순서", pop, "pop", ("전체 와인", "인기순")),
            ("평점 높은 와인", "평점이 충분히 쌓인 와인 중 별점 순서", top, "top", ("전체 와인", "평점 높은 순")),
            ("숨은 와인", "덜 알려졌지만 평이 좋은 와인", gems.assign(hidden_pick=True), "gem", ("숨은 와인", "평점 높은 순"))]
    if beginner and "beginner_friendly" in ok:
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
            prof = build_profile(user_entries(), items)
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
        countries = ["전체 국가"] + items["country"].value_counts().index.tolist()
        country = st.selectbox("국가", countries, key="country", label_visibility="collapsed",
                               format_func=lambda c: c if c == "전체 국가" else COUNTRY_KO.get(c, c))
        region = None
        if not beginner and country != "전체 국가":
            regions = ["전체 산지"] + items.loc[items["country"] == country, "region"].dropna().value_counts().index.tolist()
            r = st.selectbox("세부 산지", regions, key="region")
            region = None if r == "전체 산지" else r

        st.markdown("<div class='lg-facet-h'>와인 종류</div>", unsafe_allow_html=True)
        types = st.pills("와인 종류", [t for t in TYPE_ORDER if t in set(items["type_ko"])],
                         selection_mode="multi", key="types", label_visibility="collapsed")

        easy, targets, aromas = [], {}, []
        if random_on:
            pass   # 랜덤에서는 맛 조건을 쓰지 않음
        elif beginner:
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
    if beginner:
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
                        f'{" · 입문자는 마시기 편한 와인 위주" if beginner else ""}</span></div>', unsafe_allow_html=True)
            if t2.button("다시 뽑기", width="stretch"):
                st.session_state["rand_seed"] += 1
            recs = random_pick(items, types=types or [], country=common["country"], region=common["region"],
                               beginner=beginner, n=3, seed=st.session_state["rand_seed"],
                               exclude=history.tasted if history else None)
            if recs.empty:
                st.warning("이 조건에는 와인이 없어요. 종류나 국가를 바꿔 보세요.")
            else:
                render_cards(recs, "rand", n_cols=3)
        else:
            recs = recommend(items, pref, mode="different" if different else "similar", history=history)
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
    w = items.loc[item_id]
    st.markdown(f'<div class="lg-crumb">홈<span class="lg-sep">›</span>{esc(w["type_ko"])}<span class="lg-sep">›</span><b>{esc(w["wine_name"])}</b></div>',
                unsafe_allow_html=True)
    if st.session_state.get("view") == "chat":   # 도우미의 카드에서 열었으면 도우미로 돌아가는 버튼을 먼저, 한 줄에 붙여서
        with st.container(horizontal=True, gap="small"):
            st.button("← 도우미로 돌아가기", key="pd_back_chat", type="tertiary", on_click=back_to_chat)
            st.button("목록으로", key="pd_back", type="tertiary", on_click=back_home)
    else:
        st.button("← 목록으로", key="pd_back", type="tertiary", on_click=back_home)

    vt = vintages[vintages["item_id"] == item_id].copy()
    vt["is_year"] = vt["vintage"].str.isdigit()
    vt = vt.sort_values(["is_year", "vintage"], ascending=[True, False])
    rt = ratings[ratings["item_id"] == item_id]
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
                   if item_id not in popular_ids(items) and w["n_ratings"] >= MIN_RATINGS_FOR_REC else "")
                + f'<div class="lg-pd-winery">{esc(w["winery"])}</div>'
                f'<div class="lg-pd-name">{esc(w["wine_name"])}</div>'
                f'<div class="lg-pd-rate"><span class="lg-stars">{stars(w["avg_rating"])}</span>'
                f'<b>{w["avg_rating"]:.1f}</b><span class="lg-sub">평점 {int(w["n_ratings"]):,}개</span>{critic}</div>'
                + price_html(w, "lg-pd-price")
                + (f'<div class="lg-sub" style="margin:-2px 0 6px">리뷰 당시 미국 가격 <b>${w["ref_usd"]:g}</b> × '
                   f'{FX["rate"]:,.0f}원/달러 ({esc(FX["source"])}{" · " + esc(FX["date"]) if FX["date"] else ""}). '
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

    crit = critic_reviews[critic_reviews["item_id"] == item_id].sort_values(["vintage", "points"], ascending=False)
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
    sims = similar_to(items, item_id)
    if spike.down():
        st.caption("지금은 SPiKE 추천 서버에 닿지 않아 맛·품종·산지로만 골랐어요.")
    render_cards(sims, "sim")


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

    known = ent[ent["item_id"].isin(items.index)]
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("기록", f"{len(ent)}개")
    m2.metric("평균 점수", f"★ {ent['rating'].mean():.1f}")
    if not known.empty:
        m3.metric("많이 마신 종류", items.loc[known["item_id"], "type_ko"].mode().iat[0])
        m4.metric("많이 마신 국가", items.loc[known["item_id"], "country_ko"].mode().iat[0])

    prof = build_profile(ent, items)
    if prof.targets or prof.aromas:
        mine = {d: prof.targets.get(d) for d in ["body", "acidity", "tannin", "sweetness"]}
        mine["abv"] = abv_score(prof.abv)
        pool = items[items["n_ratings"] >= MIN_RATINGS_FOR_REC]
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
                                                                                 and x.item_id in items.index))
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
            known_item = isinstance(e["item_id"], str) and e["item_id"] in items.index
            with c_img:
                if known_item:
                    wine_image(items.loc[e["item_id"]], height=110)
                else:
                    st.markdown(bottle_html("#B9A6AE", 110), unsafe_allow_html=True)
            with c_txt:
                sub = ""
                if known_item:
                    w = items.loc[e["item_id"]]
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


def account_section(user: dict) -> None:
    st.divider()
    with st.expander("계정 관리"):
        st.caption("계정을 지우면 계정 정보와 모든 와인 기록이 바로 삭제되고 되돌릴 수 없어요.")
        with st.popover("계정 삭제"):
            st.markdown("정말 계정과 모든 기록을 지울까요?")
            if st.button("계정 영구 삭제", key="del_account", type="primary"):
                db.delete_user(user["id"])
                logout()


# ---------- About · 도우미 · 처리방침 ----------
HOWTO_DIR = __import__("pathlib").Path(__file__).resolve().parent / "lingering" / "brand" / "howto"


def back_button(key: str) -> None:
    st.button("← 처음으로", key=key, on_click=back_home)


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


SUGGESTIONS = ["가볍고 달콤한 화이트 추천해 줘", "스테이크에 어울리는 레드", "타닌이 뭐야?", "기록은 어떻게 남겨?", "운영자에게 문의할래요"]


def chat_send(text: str) -> None:
    text = (text or "").strip()
    if not text:
        return
    chat = st.session_state.setdefault("chat", [])
    u = st.session_state.get("user")
    hist, exclude, ent = None, set(), None
    if u:
        ent = user_entries()
        hist = build_profile(ent, items) if len(ent) else None
        exclude = set(hist.tasted) if hist is not None else set()
    r = chatbot.reply(text, chat, items, beginner, exclude, hist if (hist is not None and hist.usable) else None,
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
        w = items.loc[wid]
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
            ids = [w for w in m.get("wines") or [] if w in items.index]
            reasons = m.get("reasons") or {}
            if ids and reasons:
                spike_picks(ids[:5], reasons, m.get("summary"), f"cw{i}")
            elif ids:
                cols = st.columns(min(5, len(ids)))
                for j, wid in enumerate(ids[:5]):
                    w = items.loc[wid]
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


# ---------- 와인 소식 ----------
@st.cache_data(ttl=NEWS_TTL_SEC, show_spinner=False)
def cached_issues(n: int) -> dict:
    from lingering.news import wine_issues
    return wine_issues(n)


@st.cache_data(ttl=NEWS_TTL_SEC, show_spinner=False)
def cached_magazines() -> list[dict]:
    from lingering.news import magazines
    return magazines()


def news_view() -> None:
    from lingering.news import ago
    st.markdown('<div class="lg-crumb">홈<span class="lg-sep">›</span><b>와인 소식</b></div><div class="lg-list-title">와인 소식</div>',
                unsafe_allow_html=True)
    t_news, t_mag = st.tabs(["요즘 와인 이슈", "와인 매거진"])
    with t_news:
        with st.spinner("최근 와인 기사를 모으는 중..."):
            d = cached_issues(NEWS_N)
        if not d["ok"]:
            if d["error"] == "no_key":
                st.info("와인 뉴스는 네이버 검색 API 키가 있을 때 볼 수 있어요. 운영자 설정: secrets.toml 에 "
                        "`[naver]` `client_id`, `client_secret` (가격 수집에 쓰는 개발자센터 키와 같은 것).")
            else:
                st.warning("지금은 뉴스를 가져오지 못했어요. 잠시 뒤 다시 열어 주세요.")
                st.caption(d["error"])
            return
        st.caption(f"최근 기사 {d['n_articles']}건 중 여러 언론이 다룬 와인 이슈 {len(d['issues'])}개 · "
                   f"{ago(d['fetched'])} 기준 · 3시간마다 새로 모아요. 기사는 원문 사이트에서 열려요.")
        for i, it in enumerate(d["issues"], 1):
            head = esc(it["label"]) if it["label"] else esc(it["title"])
            sub = f'<a href="{esc(it["link"])}" target="_blank">{esc(it["title"])}</a>' if it["label"] else ""
            rel = "".join(f'<li><a href="{esc(r["link"])}" target="_blank">{esc(r["title"])}</a> · {esc(r["press"])}</li>'
                          for r in it["related"])
            link_head = (f'<a href="{esc(it["link"])}" target="_blank">{head}</a>' if not it["label"] else head)
            st.markdown(
                f'<div class="lg-news"><div class="lg-news-n">{i}</div><div class="lg-news-b">'
                f'<div class="lg-news-t">{link_head}</div>'
                + (f'<div class="lg-news-s">{sub}</div>' if sub else "")
                + f'<div class="lg-news-d">{esc(it["desc"])}…</div>'
                f'<div class="lg-news-m">{esc(it["press"])} · {ago(it["when"])}'
                + (f' · 관련 기사 {it["count"]}건' if it["count"] > 1 else "") + "</div>"
                + (f'<details><summary>관련 기사 더 보기</summary><ul>{rel}</ul></details>' if rel else "")
                + "</div></div>", unsafe_allow_html=True)
        st.caption("뉴스 제목·요약은 네이버 뉴스 검색 API 결과이며, 저작권은 각 언론사에 있어요.")
    with t_mag:
        st.caption("와인 매거진의 새 글을 모았어요. 글은 각 매거진 사이트에서 읽어요 (일부 유료).")
        mags = cached_magazines()
        cols = st.columns(2, gap="medium")
        for k, m in enumerate(mags):
            with cols[k % 2], st.container(border=True):
                st.markdown(f'<div class="lg-mag-h"><b>{esc(m["name"])}</b> <span class="lg-badge" style="margin:0 0 0 6px">'
                            f'{esc(m["lang"])}</span></div><div class="lg-sub">{esc(m["desc"])}</div>', unsafe_allow_html=True)
                if m["items"]:
                    st.markdown("".join(f'<div class="lg-mag-i"><a href="{esc(x["link"])}" target="_blank">{esc(x["title"])}</a>'
                                        f'<span>{ago(x["when"])}</span></div>' for x in m["items"]), unsafe_allow_html=True)
                st.link_button("사이트에서 보기 ↗", m["url"])
        st.caption("PressReader 같은 구독 서비스의 잡지는 구독자 개인 열람용이라 설렘에 옮겨 올 수 없어요. "
                   "PressReader 앱이나 사이트에서 읽어 주세요.")


VIEWS = {"journal": lambda: journal_view(), "howto": howto_view, "guide": guide_view,
         "chat": chat_view, "policy": policy_view, "news": lambda: news_view()}
if st.session_state.get("item") in items.index:
    detail_view(st.session_state["item"])
else:
    VIEWS.get(st.session_state.get("view"), main_view)()

if st.session_state.get("view") != "chat" or st.session_state.get("item") in items.index:   # 도우미 화면엔 바닥글 없음
    footer()
if st.session_state.get("view") != "chat" or st.session_state.get("item") in items.index:   # 오른쪽 아래 도우미 버튼
    with st.container(key="lg_chatfab"):
        st.button("💬 도우미", key="chatfab_btn", on_click=open_view, args=("chat",))
