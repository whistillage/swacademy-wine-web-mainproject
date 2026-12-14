"""설렘과 기다림 (코드 이름 Lingering) — 개인 맞춤 와인 추천 (Streamlit)

실행: streamlit run app.py   (lingering 폴더에서)

이 파일은 매번 도는 순서만 둔다: 데이터 읽기 → DB → 로그인 되살리기 → 머리글 → 지금 화면. 화면 하나하나는
lingering/screens/ (home, detail, journal, chat, ...)에 있고, 돌 때마다 달라지는 값은 screens/ctx.py 로 넘긴다.
"""
from __future__ import annotations

import numpy as np
import streamlit as st

from lingering import db, fx
from lingering.data import load_critic_reviews, load_items, load_ratings, load_vintages
from lingering.screens import ctx, header
from lingering.screens.about import guide_view, howto_view, policy_view
from lingering.screens.account import flush_cookie, restore_login
from lingering.screens.chat import chat_view
from lingering.screens.detail import detail_view
from lingering.screens.home import main_view
from lingering.screens.journal import journal_view
from lingering.screens.nav import open_view
from lingering.screens.newsview import news_view
from lingering.settings import BRAND, FX_TTL_SEC, LEVELS, SHOW_REF_PRICE
from lingering.ui import footer, inject_css

st.set_page_config(page_title=BRAND, layout="wide")
inject_css()

items = load_items()


@st.cache_data(ttl=FX_TTL_SEC, show_spinner=False)
def cached_fx() -> dict:
    return fx.usd_krw()


FX = cached_fx() if SHOW_REF_PRICE else None
# 국내 가격이 없는 와인에 보여 줄 해외 참고가(원화). 필터·정렬은 국내 가격만 쓴다 (해외가는 국내 판매가보다 많이 낮음)
items["ref_krw"] = (items["ref_usd"].map(lambda u: fx.to_krw(u, FX["rate"])) if FX else np.nan) \
    if "ref_usd" in items else np.nan
ctx.set_run(items=items, FX=FX, vintages=load_vintages(), ratings=load_ratings(), critic_reviews=load_critic_reviews())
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

restore_login()
flush_cookie()

if "item" not in st.session_state:
    q = st.query_params.get("wine")
    st.session_state["item"] = q if q in items.index else None
if st.query_params.get("view") in ctx.PAGES:   # 바닥글 링크 (?view=policy 등)
    st.session_state["view"] = st.query_params["view"]
    st.session_state["item"] = None

header.render()
ctx.set_beginner(st.session_state.get("level"))

VIEWS = {"journal": journal_view, "howto": howto_view, "guide": guide_view,
         "chat": chat_view, "policy": policy_view, "news": news_view}
if st.session_state.get("item") in items.index:
    detail_view(st.session_state["item"])
else:
    VIEWS.get(st.session_state.get("view"), main_view)()

if st.session_state.get("view") != "chat" or st.session_state.get("item") in items.index:   # 도우미 화면엔 바닥글 없음
    footer()
if st.session_state.get("view") != "chat" or st.session_state.get("item") in items.index:   # 오른쪽 아래 도우미 버튼
    with st.container(key="lg_chatfab"):
        st.button("💬 도우미", key="chatfab_btn", on_click=open_view, args=("chat",))
