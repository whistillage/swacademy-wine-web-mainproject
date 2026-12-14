"""와인 소식: 네이버 뉴스 검색 API로 최근 와인 이슈를 모아 10개 정도 고르고, 와인 매거진 새 글(RSS)을 보여 준다.

키 (먼저 찾은 것을 쓴다)
  - 네이버 클라우드 API HUB: NAVER_API_HUB_CLIENT_ID / NAVER_API_HUB_CLIENT_SECRET
  - 네이버 개발자센터:        NAVER_CLIENT_ID / NAVER_CLIENT_SECRET  (기존 키, 2027-06-30까지)
  환경 변수, secrets.toml(맨 위 줄 또는 [naver]), wine_spike/.env 어디에 두어도 된다.

이슈 고르기 (규칙 기반, AI 없이 동작)
  1) 여러 검색어(settings.NEWS_QUERIES)로 최신 기사를 모은다
  2) 제목에 '와인'이 없거나 광고·무관한 기사(와인색, 와인잔 세트 판매 등)는 뺀다
  3) 제목 낱말이 많이 겹치는 기사끼리 묶어 '이슈' 하나로 본다
  4) 많이 보도된 이슈(묶음 크기) → 최근 순으로 상위 10개. 묶음마다 대표 기사 1개와 관련 기사 수를 보여 준다
  Claude 키가 있으면 후보 제목만 보내 '와인 이슈다운 것'을 다시 고르고 한 줄 요약 제목을 붙인다 (실패하면 규칙 결과 그대로).

기사 본문은 가져오지 않는다. 화면에는 API가 주는 제목·요약 일부·언론사·시각과 원문 링크만 보여 준다.
"""
from __future__ import annotations

import html
import os
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urlparse

from lingering.settings import MAGAZINES, NEWS_EXCLUDE, NEWS_QUERIES

OPENAPI = "https://openapi.naver.com/v1/search/news.json"
HUB = "https://naverapihub.apigw.ntruss.com/search/v1/news"

PRESS = {   # 원문 주소 도메인 → 언론사 이름 (없으면 도메인을 그대로 보여 준다)
    "yna.co.kr": "연합뉴스", "chosun.com": "조선일보", "joongang.co.kr": "중앙일보", "donga.com": "동아일보",
    "hani.co.kr": "한겨레", "khan.co.kr": "경향신문", "mk.co.kr": "매일경제", "hankyung.com": "한국경제",
    "sedaily.com": "서울경제", "edaily.co.kr": "이데일리", "mt.co.kr": "머니투데이", "news1.kr": "뉴스1",
    "newsis.com": "뉴시스", "heraldcorp.com": "헤럴드경제", "asiae.co.kr": "아시아경제", "fnnews.com": "파이낸셜뉴스",
    "sbs.co.kr": "SBS", "kbs.co.kr": "KBS", "imbc.com": "MBC", "jtbc.co.kr": "JTBC", "ytn.co.kr": "YTN",
    "osen.co.kr": "OSEN", "sportschosun.com": "스포츠조선", "xportsnews.com": "엑스포츠뉴스", "starnewskorea.com": "스타뉴스",
    "wine21.com": "와인21", "dt.co.kr": "디지털타임스", "etnews.com": "전자신문", "kmib.co.kr": "국민일보",
    "seoul.co.kr": "서울신문", "segye.com": "세계일보", "munhwa.com": "문화일보", "nocutnews.co.kr": "노컷뉴스",
}


def _dotenv() -> dict[str, str]:
    """wine_spike/.env 또는 lingering/.env 의 KEY=VALUE (따옴표 제거). python-dotenv 없이 읽는다."""
    from lingering.settings import APP_ROOT
    out: dict[str, str] = {}
    for p in (APP_ROOT.parent / ".env", APP_ROOT / ".env"):
        try:
            for line in p.read_text(encoding="utf-8-sig").splitlines():
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    out.setdefault(k.strip(), v.strip().strip("'\""))
        except OSError:
            pass
    return out


def naver_keys() -> tuple[str, str, bool] | None:
    """(client_id, client_secret, hub 여부). 찾는 순서:
    1) NAVER_API_HUB_CLIENT_ID / NAVER_API_HUB_CLIENT_SECRET  → 네이버 클라우드 API HUB
    2) NAVER_CLIENT_ID / NAVER_CLIENT_SECRET                  → 네이버 개발자센터
    각각 환경 변수 → secrets.toml(맨 위 또는 [naver]) → wine_spike/.env 순서로 찾는다."""
    env = dict(os.environ)
    sec: dict = {}
    try:
        import streamlit as st
        sec = {k: v for k, v in st.secrets.items() if isinstance(v, str)}
        alias = {"client_id": "CLIENT_ID", "client_secret": "CLIENT_SECRET",
                 "hub_client_id": "NAVER_API_HUB_CLIENT_ID", "hub_client_secret": "NAVER_API_HUB_CLIENT_SECRET"}
        sec.update({alias.get(k, k): v for k, v in st.secrets.get("naver", {}).items()})
    except Exception:
        pass
    dot = _dotenv()

    def get(k):
        return env.get(k) or sec.get(k) or dot.get(k)

    if get("NAVER_API_HUB_CLIENT_ID") and get("NAVER_API_HUB_CLIENT_SECRET"):
        return get("NAVER_API_HUB_CLIENT_ID"), get("NAVER_API_HUB_CLIENT_SECRET"), True
    cid = get("NAVER_CLIENT_ID") or sec.get("CLIENT_ID")
    csec = get("NAVER_CLIENT_SECRET") or sec.get("CLIENT_SECRET")
    if cid and csec:
        hub = str(get("NAVER_API_HUB") or sec.get("hub") or "").lower() in ("1", "true")
        return cid, csec, hub
    return None


def _clean(s: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", s or "")).strip()


def _press(url: str) -> str:
    host = urlparse(url or "").netloc.lower().removeprefix("www.").removeprefix("m.")
    for dom, name in PRESS.items():
        if host == dom or host.endswith("." + dom):
            return name
    return host or "네이버 뉴스"


def _fetch(query: str, keys, display: int = 50) -> list[dict]:
    import requests
    cid, sec, hub = keys
    if hub:
        url, headers = HUB, {"X-NCP-APIGW-API-KEY-ID": cid, "X-NCP-APIGW-API-KEY": sec}
    else:
        url, headers = OPENAPI, {"X-Naver-Client-Id": cid, "X-Naver-Client-Secret": sec}
    r = requests.get(url, headers=headers, params={"query": query, "display": display, "sort": "date"}, timeout=10)
    r.raise_for_status()
    out = []
    for it in r.json().get("items", []):
        try:
            when = parsedate_to_datetime(it.get("pubDate"))
        except Exception:
            when = datetime.now(timezone.utc)
        out.append({"title": _clean(it.get("title")), "desc": _clean(it.get("description")),
                    "link": it.get("link") or it.get("originallink"), "orig": it.get("originallink") or it.get("link"),
                    "when": when, "query": query})
    return out


STOP = {"와인", "와인을", "와인의", "와인이", "와인과", "와인도", "와인으로", "출시", "선보여", "선봬", "공개", "기념", "한정",
        "단독", "포토", "종합", "속보", "the", "and"}


def _tokens(title: str) -> set[str]:
    t = re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", title)          # [단독], (종합) 같은 머리표 빼기
    words = re.findall(r"[가-힣A-Za-z0-9]{2,}", t)
    return {w.lower() for w in words if w.lower() not in STOP}


def _relevant(a: dict) -> bool:
    t = a["title"]
    if "와인" not in t and "wine" not in t.lower():
        return False
    return not any(re.search(p, t) for p in NEWS_EXCLUDE)


def cluster(articles: list[dict], thr: float = 0.34) -> list[list[dict]]:
    """제목 낱말이 많이 겹치는 기사끼리 묶는다 (먼저 온 기사 = 최신 기사가 대표)."""
    groups: list[tuple[set[str], list[dict]]] = []
    for a in sorted(articles, key=lambda x: x["when"], reverse=True):
        tk = _tokens(a["title"])
        best, score = None, 0.0
        for g in groups:
            inter = len(tk & g[0])
            s = inter / max(1, min(len(tk), len(g[0])))
            if inter >= 2 and s > score:
                best, score = g, s
        if best is not None and score >= thr:
            best[1].append(a)
            best[0].update(tk)
        else:
            groups.append((set(tk), [a]))
    return [g[1] for g in groups]


def _llm_pick(groups: list[list[dict]], n: int) -> list[tuple[list[dict], str]] | None:
    """Claude 로 '와인 이슈'다운 묶음을 고르고 한 줄 제목을 붙인다. 제목만 보낸다. 실패하면 None."""
    from lingering import agent
    if not agent.available() or not agent._budget_ok():
        return None
    cand = groups[:40]
    lines = "\n".join(f"{i}. ({len(g)}건) {g[0]['title']}" for i, g in enumerate(cand))
    prompt = (f"아래는 최근 한국 뉴스 제목 묶음이다 (괄호 = 같은 이슈 기사 수). 와인 애호가에게 의미 있는 와인 관련 이슈 {n}개를 "
              "골라라. 셀럽·브랜드 와인 출시, 업계·시장 소식, 수상, 트렌드를 우선하고, 단순 판촉·쿠폰·무관한 기사는 뺀다. "
              'JSON 하나만 출력: {"picks": [{"i": 번호, "label": "20자 안팎 한국어 한 줄 제목 (사실만, 과장 없이)"}]}\n\n' + lines)
    try:
        res = agent._create(max_tokens=700, messages=[{"role": "user", "content": prompt}])
        d = agent._json(agent._text(res))
        out = []
        for p in d.get("picks", [])[:n]:
            i = int(p.get("i", -1))
            if 0 <= i < len(cand):
                out.append((cand[i], str(p.get("label") or "").strip()))
        return out or None
    except Exception:
        return None


def wine_issues(n: int = 10) -> dict:
    """최근 와인 이슈 n개. 반환 {"ok", "issues":[{title,label,desc,link,press,when,count,related}], "error"}"""
    keys = naver_keys()
    if keys is None:
        return {"ok": False, "error": "no_key", "issues": []}
    arts, seen = [], set()
    try:
        for q in NEWS_QUERIES:
            for a in _fetch(q, keys):
                key = a["orig"] or a["title"]
                if key in seen or not _relevant(a):
                    continue
                seen.add(key)
                arts.append(a)
    except Exception as e:   # 키 오류, 한도 초과, 네트워크
        return {"ok": False, "error": f"{type(e).__name__}: {e}"[:200], "issues": []}
    groups = cluster(arts)
    # 많이 보도된 이슈 먼저, 같으면 최신
    groups.sort(key=lambda g: (len(g), g[0]["when"]), reverse=True)
    picked = _llm_pick(groups, n) or [(g, "") for g in groups[:n]]
    issues = []
    for g, label in picked:
        top = g[0]
        issues.append({"title": top["title"], "label": label, "desc": top["desc"][:140], "link": top["link"],
                       "press": _press(top["orig"]), "when": top["when"], "count": len(g),
                       "related": [{"title": a["title"], "link": a["link"], "press": _press(a["orig"])} for a in g[1:4]]})
    return {"ok": True, "issues": issues, "n_articles": len(arts), "error": None,
            "fetched": datetime.now(timezone.utc)}


def magazine_feed(url: str, n: int = 5) -> list[dict]:
    """매거진 RSS 의 최신 글 제목·링크·날짜 (본문은 가져오지 않는다). 실패하면 빈 목록."""
    import requests
    try:
        r = requests.get(url, timeout=10, headers={"User-Agent": "SEOLLEM/1.0 (+wine recommendation; RSS reader)"})
        r.raise_for_status()
        root = ET.fromstring(r.content)
    except Exception:
        return []
    out = []
    for it in root.iter("item"):
        title, link = _clean(it.findtext("title")), (it.findtext("link") or "").strip()
        try:
            when = parsedate_to_datetime(it.findtext("pubDate"))
        except Exception:
            when = None
        if title and link:
            out.append({"title": title, "link": link, "when": when})
        if len(out) >= n:
            break
    return out


def magazines() -> list[dict]:
    """settings.MAGAZINES 에 RSS 가 있으면 최신 글을 붙여 돌려준다."""
    out = []
    for m in MAGAZINES:
        m = dict(m)
        m["items"] = magazine_feed(m["feed"]) if m.get("feed") else []
        out.append(m)
    return out


def ago(when) -> str:
    if when is None:
        return ""
    sec = (datetime.now(timezone.utc) - when.astimezone(timezone.utc)).total_seconds()
    if sec < 3600:
        return f"{max(1, int(sec // 60))}분 전"
    if sec < 86400:
        return f"{int(sec // 3600)}시간 전"
    if sec < 86400 * 7:
        return f"{int(sec // 86400)}일 전"
    return when.astimezone().strftime("%Y-%m-%d")
