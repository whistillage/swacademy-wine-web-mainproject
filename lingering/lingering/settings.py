"""경로 설정. 기본값은 wine_spike 프로젝트 안에 lingering 폴더를 둔 구조를 가정한다.

    wine_spike/
      data/spike/meta/        ← build_dataset.py 결과 (items_meta.csv 등)
      data/source/xwines/labels/   ← XWines_Slim_1K_labels.zip 압축 해제
      lingering/              ← 이 앱

다른 위치에 두었다면 환경 변수 LINGERING_DATA_DIR 로 data 폴더를 지정한다.

배포(서버)에서는 wine_spike/data 가 없으므로, tools/prepare_deploy.py 가 앱에 필요한 파일만
lingering/deploy_data/ 에 복사해 둔다. 순서: LINGERING_DATA_DIR → ../data → deploy_data
"""
from __future__ import annotations

import os
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parents[1]
DEPLOY_DATA_DIR = APP_ROOT / "deploy_data"


def _data_dir() -> Path:
    if os.getenv("LINGERING_DATA_DIR"):
        return Path(os.environ["LINGERING_DATA_DIR"])
    local = APP_ROOT.parent / "data"
    if (local / "spike" / "meta" / "items_meta.csv").exists() or not DEPLOY_DATA_DIR.exists():
        return local
    return DEPLOY_DATA_DIR


DATA_DIR = _data_dir()
META_DIR = DATA_DIR / "spike" / "meta"
LABELS_DIR = Path(os.getenv("LINGERING_LABELS_DIR", DATA_DIR / "source" / "xwines" / "labels"))
# 계정과 와인 기록 저장 파일 (SQLite). DATABASE_URL 이 있으면 PostgreSQL 을 쓰고 이 파일은 쓰지 않는다
DB_PATH = Path(os.getenv("LINGERING_DB", DATA_DIR / "app" / "lingering.db"))

# 추천에 넣을 와인의 최소 평점 수 (평점이 너무 적은 와인의 평균은 믿기 어려움)
MIN_RATINGS_FOR_REC = 5
N_RECS = 5

# '숨은 와인' 한 자리: 비슷한 와인 추천 5개 중 최소 1개는 인기 상위 10% 밖의 와인으로 채워 인기 쏠림을 줄인다.
# 원래 상위 5개에 이미 숨은 와인이 있으면 그대로 두고, 없으면 5번째 자리를 순위 HIDDEN_MAX_RANK 안의
# 가장 높은 숨은 와인으로 바꾼다 (취향과 너무 먼 와인이 끼지 않게). 끄려면 HIDDEN_SLOT = False
HIDDEN_SLOT = True
HIDDEN_POP_TOP = 0.10      # 평점 수 기준 상위 몇 %를 '인기 와인'으로 볼지
HIDDEN_MAX_RANK = 20       # 숨은 와인을 찾을 범위 (원래 순위 기준)

# 로고. 후보: lingering/logo.py 의 LOGO_STYLES (A~F: 예전 Lingering 글꼴, G: 설렘과 기다림)
# 주소 끝에 ?fonts=1 을 붙이면 사이드바에서 후보를 바꿔 가며 볼 수 있다.
LOGO_FONT = "G · 설렘과 기다림 (Cinzel + Noto Serif KR)"   # 예전 Lingering 로고는 "B · Fraunces 굵은 이탤릭"

# 로고 뒤 흑백 와인 셀러 사진(lingering/brand/cellar.jpg)의 진하기 (0 이면 사진 없음). 0.08 ~ 0.16 사이를 권장
BACKDROP_OPACITY = 0.12

# ---------- 서비스 정보 ----------
BRAND = "설렘"
BRAND_EN = "SEOLLEM"
# 상단 메뉴의 경험 수준 이름. 두 번째 이름을 바꾸면 화면 전체에서 바뀐다 (후보: 애호가, 탐험가, 마니아, 숙련자)
LEVELS = ("입문자", "애호가")
# 시연용 연락처: 실제로 닿지 않는 주소·번호 (문의 양식은 DB 에 저장되고 메일로 보내지 않는다). .example 은 예시용 도메인
OPERATOR_EMAIL = "support@seollem.example"
OPERATOR_PHONE = "02-000-0000"
# 외부에 개인정보처리방침·이용약관 페이지가 따로 있으면 주소를 넣는다. None 이면 앱 안의 화면을 쓴다
PRIVACY_URL: str | None = None
POLICY_DATE = "2026-12-11"

# ---------- 도우미(챗봇) ----------
# 규칙 기반으로 늘 동작한다. secrets.toml 의 [llm] anthropic_api_key (또는 환경 변수 ANTHROPIC_API_KEY)가 있으면
# 문장 이해와 와인 지식 답변에 Claude 를 함께 쓴다. 와인 목록과 추천 결과는 언제나 앱 데이터에서만 나온다
LLM_MODEL = "claude-haiku-5-5"
# 앞 모델을 쓸 수 없을 때(이름 없음·권한 없음) 차례로 시도할 모델
LLM_MODELS = [LLM_MODEL, "claude-sonnet-5-5"]
# 한 사용자 세션(브라우저 탭)에서 AI 호출 최대 횟수 (비용 보호). 넘으면 규칙 기반으로 답한다
AI_MAX_CALLS = 40

# 해외 참고가: WineEnthusiast 리뷰 당시 미국 가격(달러)을 오늘 환율로 원화로 바꿔 보여 준다 (국내 가격이 없을 때만)
SHOW_REF_PRICE = True
FX_TTL_SEC = 12 * 3600           # 환율을 다시 가져오는 간격
FX_FALLBACK_USD_KRW = 1400.0     # 환율 API에 못 닿을 때 쓰는 값. secrets.toml [fx] usd_krw 로 고정할 수도 있음

# ---------- SPiKE (추천 서버) ----------
# SPiKE 점수는 SPiKE MCP 서버에서 받는다 (spike.py, 환경 변수 SPIKE_KEY, SPIKE_MCP_URL, SPIKE_AGENT_URL).
# 닿지 않거나 끄면(False) 맛 기반 추천만 쓴다
SPIKE_ON = True
SPIKE_WEIGHT = 0.55        # 내 기록 반영 추천에서 SPiKE 개인화 점수의 비중 (나머지는 지금 고른 맛 조건)
SPIKE_SIMILAR_WEIGHT = 0.5  # 상세 화면 '비슷한 와인'에서 SPiKE 와인-와인 유사도의 비중

# ---------- 와인 소식 (news.py) ----------
NEWS_TTL_SEC = 3 * 3600     # 뉴스를 다시 가져오는 간격 (네이버 검색 API 하루 25,000회 한도 안에서 넉넉히)
NEWS_N = 10                 # 보여 줄 이슈 수
# 최신 기사를 모을 검색어. 셀럽·브랜드 이슈가 잘 잡히도록 몇 가지를 섞는다
NEWS_QUERIES = ["와인", "와인 출시", "와인 브랜드", "셀럽 와인", "와인 협업", "와인 수상", "와인 시장"]
# 제목에 이런 말이 있으면 와인 이슈가 아니라고 보고 뺀다 (정규식)
NEWS_EXCLUDE = [r"와인색", r"와인빛", r"와인\s?컬러", r"와인잔\s?세트", r"쿠폰", r"특가", r"최저가", r"할인\s?행사",
                r"부고", r"인사\]", r"\[인사", r"운세"]
# 와인 매거진: 링크는 늘 보여 주고, feed(RSS 주소)가 있으면 최신 글 제목 5개를 붙인다. 본문은 가져오지 않는다
MAGAZINES = [
    {"name": "Decanter", "lang": "영문", "url": "https://www.decanter.com/wine-news/",
     "desc": "영국 와인 매거진. 산지·빈티지·시장 뉴스와 테이스팅", "feed": "https://www.decanter.com/feeds/articletype/news/"},
    {"name": "Wine Enthusiast", "lang": "영문", "url": "https://www.wineenthusiast.com/",
     "desc": "미국 와인 매거진. 평점·구매 가이드·푸드 페어링", "feed": None},
    {"name": "Wine Spectator", "lang": "영문", "url": "https://www.winespectator.com/",
     "desc": "미국 와인 매거진. 평점과 업계 뉴스 (일부 유료)", "feed": None},
    {"name": "JancisRobinson.com", "lang": "영문", "url": "https://www.jancisrobinson.com/",
     "desc": "마스터 오브 와인 잰시스 로빈슨의 와인 사이트 (대부분 유료)", "feed": None},
    {"name": "와인21", "lang": "국문", "url": "https://www.wine21.com/11_news/news_list.html",
     "desc": "국내 와인 전문 미디어. 신규 와인·업계 뉴스·칼럼", "feed": None},
]
