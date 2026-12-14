"""와인 소식 화면 (뉴스와 매거진)."""
from __future__ import annotations

import streamlit as st
from lingering.settings import NEWS_N, NEWS_TTL_SEC
from lingering.ui import esc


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
