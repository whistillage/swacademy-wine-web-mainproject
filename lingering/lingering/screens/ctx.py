"""화면들이 같이 쓰는 것.

Streamlit 은 app.py 를 매번 다시 돌리지만 가져온 모듈은 한 번만 읽는다. 그래서 돌 때마다 달라지는 값(데이터, 환율,
고른 경험 수준)은 모듈 변수로 두지 않고, app.py 가 매번 여기에 넣는다 (set_run). 화면은 ctx.items 처럼 읽는다.
"""
from lingering.data import AROMA_KO
from lingering.settings import LEVELS

# 돌 때마다 app.py 가 넣는 값
items = None            # 와인 목록 (국내 가격이 없는 와인의 해외 참고가 ref_krw 가 들어 있음)
FX = None               # 환율 (SHOW_REF_PRICE 가 꺼져 있으면 None)
vintages = None
ratings = None
critic_reviews = None
beginner = True         # 고른 경험 수준이 첫 번째(입문자)인가


def set_run(*, items, FX, vintages, ratings, critic_reviews):
    g = globals()
    g.update(items=items, FX=FX, vintages=vintages, ratings=ratings, critic_reviews=critic_reviews)


def set_beginner(level):
    globals()["beginner"] = (level or LEVELS[0]) == LEVELS[0]


# 바뀌지 않는 것
LEVEL_KO = {"beginner": LEVELS[0], "intermediate": "중급자", "expert": LEVELS[1]}
TYPE_ORDER = ["레드", "화이트", "로제", "스파클링", "디저트", "포트"]
AROMA_CODES = list(AROMA_KO)
PAGES = ("howto", "guide", "chat", "policy", "news")
