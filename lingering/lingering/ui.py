"""화면 조각: 공통 스타일, 와인 카드, 맛 막대. 색과 글꼴은 디자인 시안과 같다."""
from __future__ import annotations

import base64
import html
from pathlib import Path

import pandas as pd
import streamlit as st

from lingering.data import AROMA_KO, label_path
from lingering.logo import LOGO_CSS, LOGO_STYLES, fonts_import_url, logo_html
from lingering.settings import LOGO_FONT

WINE = "#7B1E3A"
INK = "#221A1E"
MUTED = "#6B5F65"
LINE = "#E8E0E3"
TINT = "#F5E9ED"
STAR = "#B45309"

CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Serif+Display&family=Noto+Sans+KR:wght@400;500;700&family=Noto+Serif+KR:wght@600;700&display=swap');
html, body, [class*="css"], .stMarkdown, .stButton button, .stTextInput input {{ font-family: 'Noto Sans KR', system-ui, sans-serif; }}
h1, h2, h3 {{ font-family: 'Noto Serif KR', serif !important; color: {INK}; }}
.lg-card {{ display: flex; flex-direction: column; position: relative; }}
.lg-ai {{ font-size:12px; font-weight:600; letter-spacing:.02em; color:#7a1f2b; border:1px solid #7a1f2b55;
  border-radius:999px; padding:2px 9px; vertical-align:middle; margin-left:6px; }}
.lg-abars {{ margin-top: 6px; }}
.lg-abar {{ display:flex; align-items:center; gap:10px; margin:7px 0; font-size:14px; }}
.lg-abar-l {{ width:92px; color:#3b2a2f; }}
.lg-abar-t {{ flex:1; height:9px; background:#efe7e3; border-radius:99px; overflow:hidden; max-width:260px; }}
.lg-abar-t span {{ display:block; height:100%; background:#7B1E3A; opacity:.75; border-radius:99px; }}
.lg-taste-legend {{ font-size:12px; color:#7a6d70; margin-top:2px; }}
/* 숨은 와인 표시: 추천 목록마다 한 자리 (인기 상위 10% 밖 와인) */
.lg-hidden {{ position: absolute; top: 8px; left: 8px; z-index: 2; background: #5E1630; color: #FAF7F5;
              font-size: 11.5px; font-weight: 600; padding: 2px 9px; border-radius: 999px; letter-spacing: .02em; }}
.lg-imgbox {{ height: 150px; border-radius: 12px; background: #F6F0F2; display: flex; align-items: center; justify-content: center; overflow: hidden; }}
.lg-imgbox img {{ max-width: 100%; max-height: 100%; object-fit: contain; }}
.lg-clamp1 {{ display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 1; overflow: hidden; }}
.lg-clamp2 {{ display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; overflow: hidden; }}
.lg-badge {{ display: inline-block; max-width: 100%; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; margin-top: 10px; font-size: 12px; font-weight: 500; padding: 2px 10px; border-radius: 999px; background: {TINT}; color: {WINE}; }}
.lg-name {{ font-weight: 700; font-size: 15px; line-height: 1.35; height: 2.7em; margin: 6px 0 4px; color: {INK}; }}
.lg-sub {{ font-size: 13px; color: {MUTED}; line-height: 1.4; }}
.lg-reason {{ font-size: 13px; line-height: 1.4; height: 2.8em; background: #FAF7F5; border-radius: 8px; padding: 8px 10px; margin: 8px 0 4px; color: {INK}; box-sizing: content-box; }}
.lg-star {{ color: {STAR}; }}
.lg-bar {{ height: 8px; border-radius: 999px; background: #EFE6EA; position: relative; }}
.lg-bar > span {{ position: absolute; left: 0; top: 0; bottom: 0; border-radius: 999px; }}
.lg-chip {{ display: inline-block; padding: 4px 12px; margin: 0 6px 6px 0; border-radius: 999px; background: {TINT}; color: {WINE}; font-size: 13px; }}
.lg-bottle {{ height: 140px; border-radius: 12px; background: #F6F0F2; display: flex; align-items: center; justify-content: center; }}
.lg-big {{ font-family: 'DM Serif Display', serif; font-size: 56px; line-height: 1; color: {INK}; }}
.lg-critic {{ font-family: 'DM Serif Display', serif; font-size: 40px; line-height: 1; color: {WINE}; }}
/* ---------- 머리글 (커머스형): 맨 위 안내 줄 · 로고+검색+경험 수준 · 카테고리 탭. 스크롤해도 고정 ---------- */
header[data-testid="stHeader"] {{ display: none; }}
.block-container, [data-testid="stMainBlockContainer"] {{ padding-top: 0 !important; max-width: 1320px; }}
[data-testid="stLayoutWrapper"]:has(> .st-key-lg_header), .element-container:has(> .st-key-lg_header) {{
    position: sticky; top: 0; z-index: 990; margin-top: -1rem; }}
/* 화면 끝까지 꽉 찬 배경: 가로 스크롤 없이 box-shadow 로 넓히고 clip-path 로 위아래를 자른다 */
.st-key-lg_header {{ background: #FFFFFF; margin-bottom: 22px; gap: 0 !important;
                     box-shadow: 0 0 0 100vmax #FFFFFF, 0 1px 0 100vmax {LINE}; clip-path: inset(0 -100vmax -1px -100vmax); }}
.st-key-lg_util {{ background: #5E1630; padding: 3px 0; gap: 0 !important;
                   box-shadow: 0 0 0 100vmax #5E1630; clip-path: inset(0 -100vmax); }}
.st-key-lg_util p, .st-key-lg_util span, .st-key-lg_util button p {{ color: #F3E6EA !important; font-size: 12.5px !important; }}
.st-key-lg_util button {{ min-height: 26px !important; padding: 0 6px !important; }}
.st-key-lg_util button:hover p {{ color: #FFFFFF !important; text-decoration: underline; }}
.lg-util-note {{ color: #E7D3DA; font-size: 12.5px; white-space: nowrap; }}
.lg-util-user {{ color: #FFFFFF; font-size: 12.5px; white-space: nowrap; }}
.st-key-lg_util [data-testid="stHorizontalBlock"] {{ align-items: center; }}
.st-key-lg_util .stMarkdown p, .st-key-lg_util [data-testid="stMarkdownContainer"] {{ margin: 0 !important; }}
.st-key-lg_main {{ padding: 4px 0 2px; }}
.st-key-lg_main .lg-brand-wrap {{ text-align: left; height: 104px; overflow: visible; }}
.st-key-lg_main .lg-mark {{ zoom: 0.62; padding: 30px 10px 26px; }}
.st-key-lg_main .lg-backdrop {{ width: 620px !important; height: 210px !important; }}
.st-key-hq [data-baseweb="input"], .st-key-hq [data-baseweb="base-input"] {{ border-radius: 999px !important; background: #fff !important; }}
.st-key-hq [data-baseweb="input"] {{ border: 2px solid {WINE} !important; height: 48px; }}
.st-key-hq input {{ padding-left: 20px !important; font-size: 15px !important; height: 44px; }}
.st-key-hq_btn button {{ height: 48px; border-radius: 999px; background: {WINE}; color: #fff; border: none; }}
.st-key-hq_btn button:hover {{ background: #5E1630; color: #fff; }}
.st-key-hq_btn button p {{ font-weight: 700; }}
.st-key-hq_photo button {{ height: 48px; border-radius: 999px; }}
.st-key-level_seg [data-testid="stWidgetLabel"] p {{ font-size: 11.5px; color: {MUTED}; }}
.st-key-lg_nav {{ gap: 26px !important; margin-top: 12px; }}
.st-key-lg_nav button {{ background: transparent !important; border: none !important; border-radius: 0 !important;
                         border-bottom: 3px solid transparent !important; min-height: 42px; padding: 0 4px !important; box-shadow: none !important; }}
.st-key-lg_nav button p {{ font-size: 15.5px; font-weight: 600; color: #3B2E33; }}
.st-key-lg_nav button:hover p {{ color: {WINE}; }}
.st-key-lg_nav button[kind="primary"], .st-key-lg_nav button[data-testid="stBaseButton-primary"] {{ border-bottom-color: {WINE} !important; }}
.st-key-lg_nav button[kind="primary"] p, .st-key-lg_nav button[data-testid="stBaseButton-primary"] p {{ color: {WINE}; font-weight: 800; }}
/* ---------- 메인 배너 ---------- */
.lg-hero {{ position: relative; border-radius: 18px; overflow: hidden; color: #fff; padding: 34px 40px; margin: 4px 0 26px;
            background: linear-gradient(100deg, rgba(62,12,30,.96) 0%, rgba(94,22,48,.88) 45%, rgba(94,22,48,.55) 100%), var(--lg-cellar) center/cover;
            display: flex; align-items: center; justify-content: space-between; gap: 30px; min-height: 170px; }}
.lg-hero-eyebrow {{ font-family: 'Cinzel', serif; letter-spacing: .28em; font-size: 12.5px; color: #E9C9D3; }}
.lg-hero h1 {{ color: #fff !important; font-size: 34px !important; margin: 8px 0 6px !important; padding: 0 !important; }}
.lg-hero p {{ color: #F2E3E8; font-size: 15.5px; margin: 0; }}
.lg-hero-stats {{ display: flex; gap: 12px; }}
.lg-stat {{ background: rgba(255,255,255,.10); border: 1px solid rgba(255,255,255,.22); border-radius: 14px; padding: 12px 18px; min-width: 104px; text-align: center; }}
.lg-stat b {{ display: block; font-size: 22px; font-family: 'DM Serif Display', serif; font-weight: 400; color: #fff; }}
.lg-stat span {{ font-size: 12px; color: #EBD7DE; }}
/* 좁은 화면 (휴대폰): 배너의 글과 숫자를 위아래로, 추천 카드는 한 줄에 하나 */
@media (max-width: 640px) {{
  .lg-hero {{ flex-direction: column; align-items: flex-start; gap: 16px; padding: 22px 20px; min-height: 0; }}
  .lg-hero h1 {{ font-size: 24px !important; }}
  .lg-hero p {{ font-size: 14px; }}
  .lg-hero-stats {{ width: 100%; gap: 8px; }}
  .lg-stat {{ flex: 1; min-width: 0; padding: 8px 6px; }}
  .lg-stat b {{ font-size: 18px; }}
}}
/* ---------- 목록 화면 ---------- */
.lg-crumb {{ font-size: 13px; color: {MUTED}; margin: 2px 0 4px; }}
.lg-crumb b {{ color: {INK}; font-weight: 600; }}
.lg-sep {{ display: inline-block; margin: 0 9px; color: #B3A6AB; }}
.lg-list-title {{ font-family: 'Noto Serif KR', serif; font-size: 28px; font-weight: 700; color: {INK}; margin: 0 0 2px; }}
.lg-count {{ font-size: 14px; color: {MUTED}; }}
.lg-count b {{ color: {WINE}; }}
.lg-section-h {{ display: flex; align-items: baseline; gap: 10px; margin: 34px 0 10px; }}
.lg-sh-t {{ font-family: 'Noto Serif KR', serif; font-size: 23px; font-weight: 700; color: {INK}; }}
.lg-section-h span {{ font-size: 13.5px; color: {MUTED}; }}
.st-key-facets {{ background: #fff; border: 1px solid {LINE}; border-radius: 14px; padding: 18px 18px 8px; }}
.st-key-facets [data-testid="stWidgetLabel"] p, .lg-facet-h {{ font-size: 13.5px; font-weight: 700; color: {INK}; }}
.lg-facet-h {{ margin: 6px 0 2px; padding-top: 12px; border-top: 1px solid #F0E8EB; }}
/* ---------- 상품 카드 ---------- */
div[class*="st-key-card-"] {{ background: #fff; border: 1px solid {LINE}; border-radius: 14px; padding: 10px 10px 12px;
                              transition: box-shadow .15s, transform .15s; gap: 6px !important; }}
div[class*="st-key-card-"]:hover {{ box-shadow: 0 12px 26px -14px rgba(60,20,35,.45); transform: translateY(-2px); border-color: #DCCBD1; }}
div[class*="st-key-card-"] button {{ min-height: 34px; border-radius: 10px; border-color: #E2D6DA; }}
div[class*="st-key-card-"] button p {{ font-size: 13.5px; font-weight: 600; }}
.lg-card .lg-imgbox, .lg-card .lg-bottle {{ background: #F7F3F4; border-radius: 10px; }}
.lg-type {{ position: absolute; top: 8px; right: 8px; z-index: 2; background: rgba(255,255,255,.92); color: {INK};
            font-size: 11.5px; font-weight: 600; padding: 2px 9px; border-radius: 999px; border: 1px solid {LINE}; }}
.lg-winery {{ font-size: 12px; color: {MUTED}; margin-top: 10px; letter-spacing: .01em; }}
.lg-card .lg-name {{ margin: 2px 0 2px; font-size: 15px; }}
.lg-rate {{ font-size: 13.5px; margin-top: 4px; height: 20px; }}
.lg-rate .lg-stars {{ color: {STAR}; letter-spacing: 1px; }}
.lg-price {{ font-size: 17px; font-weight: 800; color: {INK}; margin-top: 4px; height: 24px; }}
.lg-price.ref, .lg-pd-price.ref {{ color: #5A4E53; }}
.lg-reftag {{ font-size: 11px; font-weight: 600; color: #8A7D82; background: #F3EEF0; border-radius: 4px; padding: 1px 6px; margin-left: 6px; vertical-align: 3px; }}
.lg-pd-price .lg-reftag {{ font-size: 12.5px; vertical-align: 6px; }}
.lg-price.none {{ font-size: 13px; font-weight: 500; color: #9A8E93; padding-top: 3px; }}
.lg-card .lg-reason {{ background: {TINT}; color: #5E1630; font-size: 12.5px; border-radius: 8px; padding: 6px 9px; margin: 8px 0 0; height: auto; }}
.lg-card-end {{ height: 12px; }}
/* ---------- 도우미의 SPiKE 추천 카드 (추천 이유 전체) ---------- */
.lg-spike-sum {{ color: {WINE}; font-weight: 700; font-size: 14.5px; margin: 6px 0 10px; }}
.lg-pick {{ display: flex; gap: 12px; padding: 12px 12px 0; background: #fff; box-sizing: border-box; }}
/* 카드 = 글과 그 '자세히' 버튼을 묶은 칸 (st-key-pick_…): 테두리는 칸에, 버튼은 맨 아래 아랫단.
   한 줄의 두 칸은 높이를 같게 (칸을 감싼 Streamlit 블록들도 줄 높이만큼) */
[data-testid="stColumn"]:has([class*="st-key-pick_"]) > [data-testid="stVerticalBlock"],
[data-testid="stColumn"]:has([class*="st-key-pick_"]) > [data-testid="stVerticalBlock"] > [data-testid="stLayoutWrapper"] {{ height: 100%; }}
[class*="st-key-pick_"] {{ gap: 0 !important; height: 100%; border: 1px solid {LINE}; border-radius: 12px;
                          background: #fff; overflow: hidden; justify-content: space-between; }}
[class*="st-key-pick_"] > * {{ flex-shrink: 0; }}
[class*="st-key-pick_"] [data-testid="stMarkdown"],
[class*="st-key-pick_"] [data-testid="stMarkdownContainer"] {{ margin-bottom: 0 !important; }}
[class*="st-key-pick_"] button {{ border-radius: 0 !important; border: none !important;
                                  border-top: 1px solid #F1E8EC !important; background: #fff !important; }}
.lg-pick .lg-imgbox, .lg-pick .lg-bottle {{ width: 76px !important; flex: none; background: #F7F3F4; border-radius: 8px; }}
.lg-pick-body {{ flex: 1; min-width: 0; }}
.lg-pick-n {{ display: inline-block; background: {WINE}; color: #fff; font-size: 11px; font-weight: 800;
             border-radius: 10px; padding: 1px 7px; margin-right: 6px; vertical-align: 1px; }}
.lg-pick-why {{ background: {TINT}; color: #5E1630; font-size: 13px; line-height: 1.5; border-radius: 8px;
               padding: 8px 10px; margin: 10px 12px 12px; }}
/* ---------- 평론가 리뷰 ---------- */
.lg-rev {{ border-top: 1px solid #EFE6EA; padding: 16px 0 6px; }}
.lg-rev-h {{ display: flex; gap: 14px; align-items: center; }}
.lg-rev-pt {{ font-family: 'DM Serif Display', serif; font-size: 26px; color: {WINE}; min-width: 64px; }}
.lg-rev-pt small {{ font-size: 12px; color: #9A8E93; font-family: 'Noto Sans KR', sans-serif; }}
.lg-rev-t {{ font-family: 'Noto Serif KR', serif; font-size: 15px; line-height: 1.7; color: #3B2E33; margin: 10px 0 0 78px; }}
.lg-rev-ko {{ font-size: 14px; line-height: 1.7; color: #5E1630; background: {TINT}; border-radius: 10px; padding: 10px 14px; margin: 6px 0 4px 78px; }}
/* ---------- 와인 소식 ---------- */
.lg-news {{ display: flex; gap: 16px; padding: 16px 4px; border-bottom: 1px solid #EFE6EA; }}
.lg-news-n {{ font-family: 'DM Serif Display', serif; font-size: 28px; color: {WINE}; min-width: 34px; line-height: 1; }}
.lg-news-t {{ font-size: 17px; font-weight: 700; color: {INK}; }}
.lg-news-t a, .lg-news-s a, .lg-mag-i a, .lg-news li a {{ color: inherit; text-decoration: none; }}
.lg-news-t a:hover, .lg-news-s a:hover, .lg-mag-i a:hover, .lg-news li a:hover {{ color: {WINE}; text-decoration: underline; }}
.lg-news-s {{ font-size: 14px; color: #4A3D42; margin-top: 3px; }}
.lg-news-d {{ font-size: 13.5px; color: {MUTED}; margin-top: 5px; }}
.lg-news-m {{ font-size: 12.5px; color: #9A8E93; margin-top: 6px; }}
.lg-news details {{ font-size: 13px; margin-top: 4px; color: {MUTED}; }}
.lg-news ul {{ margin: 4px 0 0 18px; }}
.lg-mag-h {{ font-size: 17px; }}
.lg-mag-i {{ display: flex; justify-content: space-between; gap: 10px; font-size: 13.5px; padding: 6px 0; border-top: 1px solid #F0E8EB; }}
.lg-mag-i span {{ color: #9A8E93; white-space: nowrap; font-size: 12px; }}
.lg-shop {{ display: inline-block; font-size: 13.5px; color: {WINE} !important; margin-top: 2px; }}
[data-testid="stPopoverBody"]:has(.st-key-acct_items) {{ min-width: 0 !important; width: var(--lg-acct-w, 240px) !important; }}
.st-key-acct_menu button {{ min-height: 24px !important; padding: 0 8px !important; background: transparent !important;
                           border: 1px solid rgba(255,255,255,.35) !important; color: #fff !important; }}
.st-key-acct_menu button p, .st-key-acct_menu button svg {{ color: #fff !important; font-size: 13px !important; }}
/* ---------- 상세 화면 ---------- */
.lg-pd-img .lg-imgbox, .lg-pd-img .lg-bottle {{ background: #F7F3F4; border-radius: 16px; }}
.lg-pd-winery {{ font-size: 14px; color: {MUTED}; margin-top: 6px; }}
.lg-pd-name {{ font-family: 'Noto Serif KR', serif; font-size: 30px; font-weight: 700; line-height: 1.25; color: {INK}; margin: 2px 0 8px; }}
.lg-pd-rate {{ font-size: 15px; display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }}
.lg-pd-rate .lg-stars {{ color: {STAR}; font-size: 17px; letter-spacing: 1px; }}
.lg-pd-price {{ font-size: 28px; font-weight: 800; color: {INK}; margin: 14px 0 4px; }}
.lg-pd-price.none {{ font-size: 15px; font-weight: 500; color: #9A8E93; }}
.lg-spec {{ display: grid; grid-template-columns: 64px 1fr; gap: 6px 12px; font-size: 14px; margin: 14px 0 4px; padding-top: 14px; border-top: 1px solid #F0E8EB; }}
.lg-spec span:nth-child(odd) {{ color: {MUTED}; }}
.st-key-pd_box {{ background: #fff; border: 1px solid {LINE}; border-radius: 16px; padding: 22px; }}
.st-key-pd_score {{ background: #FBF8F9; border: 1px solid {LINE}; border-radius: 16px; padding: 20px; }}
/* 도우미 버튼: 모든 화면 오른쪽 아래에 떠 있음 */
.st-key-lg_chatfab {{ position: fixed; right: 26px; bottom: 26px; z-index: 995; width: auto !important; }}
.st-key-lg_chatfab button {{ background: #7B1E3A; color: #FAF7F5; border: none; border-radius: 999px;
                             padding: 10px 20px; box-shadow: 0 6px 18px rgba(60, 20, 35, 0.28); }}
.st-key-lg_chatfab button:hover {{ background: #5E1630; color: #fff; }}
.st-key-lg_chatfab button p {{ font-size: 15px; font-weight: 700; }}
/* 도우미 창: 화면 위에 뜨는 넓은 창 (너비 94%). 뒤는 어둡게, 어두운 곳을 누르면 닫힌다 */
.st-key-lg_chatback {{ position: fixed; inset: 0; z-index: 996; background: rgba(34, 20, 27, .5); }}
.st-key-lg_chatback > *, .st-key-lg_chatback .stButton, .st-key-lg_chatback button {{ width: 100% !important; height: 100% !important; }}
.st-key-lg_chatback button {{ opacity: 0; cursor: default; }}
.st-key-lg_chat {{ position: fixed; left: 3vw; top: 6vh; z-index: 997; width: 94vw !important; height: 88vh; background: #FAF7F5;
                   border-radius: 20px; overflow: hidden; box-shadow: 0 24px 70px rgba(40, 10, 22, .42); flex-wrap: nowrap; }}
.st-key-lg_chat_head {{ background: #fff; border-bottom: 1px solid {LINE}; padding: 14px 22px; flex: none; flex-wrap: nowrap; }}
.st-key-lg_chat_head > [data-testid="stElementContainer"]:first-child {{ flex: 1 1 auto; min-width: 0; }}
.st-key-lg_chat_head [data-testid="stMarkdownContainer"] {{ margin-bottom: 0 !important; }}
.st-key-lg_chat_head button {{ border-radius: 999px; white-space: nowrap; }}
.lg-chat-t {{ font-family: 'Noto Serif KR', serif; font-size: 21px; font-weight: 700; color: {INK}; }}
.st-key-lg_chat > [data-testid="stLayoutWrapper"]:has(> .st-key-lg_chat_body) {{ flex: 1 1 0 !important; height: auto !important; min-height: 0; }}
.st-key-lg_chat_body {{ height: 100% !important; padding: 20px 28px; }}
.st-key-lg_chat_body .stChatMessage p, .st-key-lg_chat_body .stChatMessage li {{ max-width: 920px; }}      /* 넓은 창에서도 읽기 좋은 줄 길이 */
.st-key-lg_chat > [data-testid="stElementContainer"]:has([data-testid="stChatInput"]) {{ flex: none; padding: 12px 22px 16px; background: #fff;
                   border-top: 1px solid {LINE}; }}
/* 추천 카드 줄: 칸이 좁아지면 다음 줄로 */
.st-key-lg_chat [data-testid="stHorizontalBlock"]:has([class*="st-key-pick_"]) {{ flex-wrap: wrap; }}
.st-key-lg_chat [data-testid="stHorizontalBlock"]:has([class*="st-key-pick_"]) > [data-testid="stColumn"]:has([class*="st-key-pick_"]) {{ min-width: 215px; }}
@media (max-width: 640px) {{
  .st-key-lg_chat {{ left: 0; top: 4vh; width: 100vw !important; height: 96vh; height: 96dvh; border-radius: 18px 18px 0 0; }}
  .st-key-lg_chat_head {{ padding: 10px 12px; }}
  .st-key-lg_chat_head .lg-sub {{ display: none; }}
  .st-key-lg_chat_body {{ padding: 14px 12px; }}
}}
/* 바닥글 */
.lg-footer {{ margin-top: 56px; padding: 22px 0 70px; border-top: 1px solid #E5DCE0; color: #7A6F74; font-size: 12.5px; line-height: 1.75; }}
.lg-footer a {{ color: #5E1630; text-decoration: none; font-weight: 600; }}
.lg-footer a:hover {{ text-decoration: underline; }}
.lg-footer {{ background: #FBF8F9; box-shadow: 0 0 0 100vmax #FBF8F9; clip-path: inset(0 -100vmax -100vmax -100vmax); }}
.lg-f-cols {{ display: grid; grid-template-columns: 1.4fr 1fr 1fr; gap: 28px; padding-bottom: 18px; margin-bottom: 14px; border-bottom: 1px solid #EDE3E7; font-size: 13px; }}
.lg-f-brand {{ font-family: 'Cinzel', serif; letter-spacing: .2em; color: #7B1E3A; font-size: 17px; margin-bottom: 6px; }}
.lg-f-brand span {{ font-family: 'Noto Serif KR', serif; letter-spacing: .2em; font-size: 13px; margin-left: 6px; }}
.lg-f-h {{ font-weight: 700; color: #3B2E33; margin-bottom: 6px; }}
.lg-footer .lg-f-credit b {{ color: #4E4448; font-weight: 600; }}
.lg-footer .lg-f-warn {{ margin-top: 8px; }}
.st-key-level button, .st-key-page button {{ min-height: 40px; padding-top: 4px; padding-bottom: 4px; }}
.st-key-level button p, .st-key-page button p {{ font-size: 15px; font-weight: 700; }}
.lg-note {{ font-size: 14px; background: #FAF7F5; border-radius: 10px; padding: 12px 14px; }}
</style>
"""


def brand() -> None:
    """로고: 기본은 '설렘과 기다림' 워드마크. 글꼴은 settings.LOGO_FONT."""
    st.markdown(f'<div class="lg-brand-wrap"><a href="?" target="_self" style="text-decoration:none" '
                f'aria-label="설렘과 기다림 처음으로">{logo_html(LOGO_FONT, WINE)}</a></div>', unsafe_allow_html=True)


def inject_css() -> None:
    fonts = fonts_import_url(LOGO_FONT if LOGO_FONT in LOGO_STYLES else None)
    st.markdown(f'<link href="{fonts}" rel="stylesheet">' + CSS.replace("</style>", LOGO_CSS + "</style>"),
                unsafe_allow_html=True)


def esc(x) -> str:
    return html.escape("" if x is None or (isinstance(x, float) and pd.isna(x)) else str(x))


def bottle_html(color: str, height: int = 140) -> str:
    h = int(height * 0.85)
    return (f'<div class="lg-bottle" style="height:{height}px"><svg width="{int(h * 0.34)}" height="{h}" '
            f'viewBox="0 0 44 128" aria-hidden="true"><path d="M17 4h10v30c0 6 13 12 13 26v60c0 3-2 5-5 5H9'
            f'c-3 0-5-2-5-5V60c0-14 13-20 13-26z" fill="{color}"/><rect x="8" y="72" width="28" height="30" '
            f'rx="2" fill="#FFFFFF" opacity="0.85"/></svg></div>')


@st.cache_data(show_spinner=False)
def _img_data_uri(path: str) -> str:
    mime = {".png": "image/png", ".webp": "image/webp"}.get(Path(path).suffix.lower(), "image/jpeg")
    return f"data:{mime};base64," + base64.b64encode(Path(path).read_bytes()).decode()


def image_box_html(w, height: int = 150) -> str:
    """라벨 이미지(없으면 병 그림)를 고정 높이 상자에 넣는다. 이미지 비율이 달라도 카드 높이가 같다."""
    p = label_path(w["wine_id"])
    if p:
        return (f'<div class="lg-imgbox" style="height:{height}px"><img src="{_img_data_uri(p)}" '
                f'alt="{esc(w["wine_name"])} 라벨"></div>')
    return bottle_html(w["bottle"], height)


def wine_image(w, height: int = 140) -> None:
    st.markdown(image_box_html(w, height), unsafe_allow_html=True)


def stars(v) -> str:
    """평균 별점 → ★★★★☆ (반올림)."""
    if v is None or pd.isna(v):
        return ""
    k = int(round(float(v)))
    return "★" * k + "☆" * (5 - k)


def price_html(w, cls: str = "lg-price") -> str:
    """국내 가격 → 없으면 해외 참고가(≈원화, 회색 꼬리표) → 없으면 '가격 정보 없음'."""
    if "price_krw" in w and pd.notna(w["price_krw"]):
        return f'<div class="{cls}">₩{int(w["price_krw"]):,}</div>'
    if "ref_krw" in w and pd.notna(w["ref_krw"]):
        return (f'<div class="{cls} ref" title="WineEnthusiast 리뷰 당시 미국 가격 ${w["ref_usd"]:g} × 오늘 환율. 국내 판매가가 아니에요">'
                f'≈₩{int(w["ref_krw"]):,}<span class="lg-reftag">해외 참고가</span></div>')
    return f'<div class="{cls} none">가격 정보 없음</div>'


def wine_card(w, key: str, reason: str | None = None, on_open=None, show_reason: bool = True) -> None:
    """상품 카드 1장 (커머스형): 라벨 사진 · 생산자 · 이름 · 산지 · 별점 · 가격 · 추천 이유. 버튼을 누르면 on_open(item_id)."""
    with st.container(key=f"card-{key}"):
        rating = (f'<span class="lg-stars">{stars(w["avg_rating"])}</span> <b>{w["avg_rating"]:.1f}</b> '
                  f'<span class="lg-sub">({int(w["n_ratings"]):,})</span>')
        # 줄마다 높이를 고정해서 카드 아랫선과 버튼이 한 줄로 맞는다 (이름 2줄, 나머지 1줄, 이유 2줄)
        st.markdown(
            '<div class="lg-card">'
            + ('<span class="lg-hidden" title="많이 알려지지 않았지만 취향에 맞는 와인">숨은 와인</span>'
               if bool(w.get("hidden_pick", False)) else "")
            + f'<span class="lg-type">{esc(w["type_ko"])}</span>'
            f'{image_box_html(w, 180)}'
            f'<div class="lg-winery lg-clamp1">{esc(w["winery"])}</div>'
            f'<div class="lg-name lg-clamp2" title="{esc(w["wine_name"])}">{esc(w["wine_name"])}</div>'
            f'<div class="lg-sub lg-clamp1">{esc(w["region"])} · {esc(w["country_ko"])}</div>'
            f'<div class="lg-rate lg-clamp1">{rating}</div>'
            f'{price_html(w)}'
            + (f'<div class="lg-reason"><div class="lg-clamp2" style="height:2.8em" title="{esc(reason) if reason else ""}">'
               f'{esc(reason) if reason else "&nbsp;"}</div></div>' if show_reason else '')
            + '<div class="lg-card-end"></div></div>',
            unsafe_allow_html=True)
        st.button("상세 보기", key=key, on_click=on_open, args=(w["item_id"],), width="stretch")


def bar(label: str, value, words: str, color: str = WINE) -> str:
    pct = 0 if pd.isna(value) else max(0, min(100, float(value) / 5 * 100))
    return (f'<div style="display:grid;grid-template-columns:56px 1fr 110px;align-items:center;gap:12px;'
            f'font-size:14px;margin:6px 0"><span>{esc(label)}</span>'
            f'<span class="lg-bar" role="img" aria-label="{esc(label)} 5점 중 {0 if pd.isna(value) else round(float(value), 1)}점">'
            f'<span style="width:{pct:.0f}%;background:{color}"></span></span>'
            f'<span class="lg-sub">{esc(words)}</span></div>')


def level_words(dim: str, v) -> str:
    if pd.isna(v):
        return "정보 없음"
    words = {"body": ("가벼움", "중간", "묵직함"), "acidity": ("부드러움", "균형", "상큼함"),
             "tannin": ("부드러움", "적당함", "떫음"), "sweetness": ("드라이", "약간 단맛", "달콤함")}[dim]
    return words[2] if v >= 3.5 else words[0] if v <= 2.5 else words[1]


def chips(codes, ko: bool = True) -> str:
    return "".join(f'<span class="lg-chip">{esc(AROMA_KO.get(c, c) if ko else c)}</span>' for c in codes)


def footer() -> None:
    """모든 화면 맨 아래 (커머스형 3단): 브랜드 · 고객 지원 · 정책 / 데이터 출처 / 음주 경고."""
    from lingering.content import CREDITS
    from lingering.settings import BRAND, BRAND_EN, OPERATOR_EMAIL, OPERATOR_PHONE, PRIVACY_URL
    policy = PRIVACY_URL or "?view=policy"
    target = "_blank" if PRIVACY_URL else "_self"
    credits = "<br>".join(f"<b>{esc(k)}</b> · {v}" for k, v in CREDITS)
    st.markdown(
        f'<div class="lg-footer"><div class="lg-f-cols">'
        f'<div><div class="lg-f-brand">SEOLLEM <span>{esc(BRAND)}</span></div>'
        f'<div>맛만 고르면 어울리는 와인을 골라 주는 와인 추천 서비스</div></div>'
        f'<div><div class="lg-f-h">고객 지원</div>이메일 {OPERATOR_EMAIL}<br>'
        f'전화 {OPERATOR_PHONE}<br>시연용 연락처라 실제로 연결되지 않아요<br>오른쪽 아래 도우미에게 물어보기</div>'
        f'<div><div class="lg-f-h">정책</div><a href="{policy}" target="{target}">개인정보처리방침</a><br>'
        f'<a href="{policy}" target="{target}">이용약관</a></div></div>'
        f'<div class="lg-f-credit"><b>데이터 출처</b><br>{credits}</div>'
        f'<div class="lg-f-warn">지나친 음주는 건강에 해로우며, 19세 미만 청소년의 음주는 법으로 금지되어 있습니다.</div>'
        f'<div>© 2026 {BRAND} ({BRAND_EN}) · 비상업적 서비스 · 판매하지 않는 정보 서비스입니다</div></div>',
        unsafe_allow_html=True)


def abv_score(abv) -> float | None:
    """도수(%) → 1~5 (9.5% 이하 1 · 11% 2 · 12.5% 3 · 14% 4 · 15.5% 이상 5)."""
    if abv is None or pd.isna(abv):
        return None
    return float(min(5.0, max(1.0, 1 + (float(abv) - 9.5) / 1.5)))


RADAR_AXES = [("body", "바디"), ("acidity", "산도"), ("tannin", "타닌"), ("sweetness", "당도"), ("abv", "알코올")]
RADAR_WORDS = {"body": ("가벼움", "중간", "묵직함"), "acidity": ("부드러움", "균형", "상큼함"),
               "tannin": ("부드러움", "적당함", "떫음"), "sweetness": ("드라이", "약간 단맛", "달콤함"),
               "abv": ("낮음", "보통", "높음")}


def taste_radar(mine: dict, ref: dict | None = None, size: int = 360) -> str:
    """5각형 맛 그래프 (SVG). mine/ref: 축 → 1~5. 값이 없는 축은 보통(3)으로 그리고 점선 표시."""
    import math
    cx = cy = size / 2
    r = size * 0.33
    n = len(RADAR_AXES)

    def pt(i, v):
        a = -math.pi / 2 + 2 * math.pi * i / n
        rr = r * (v - 0) / 5
        return cx + rr * math.cos(a), cy + rr * math.sin(a)

    def poly(vals):
        return " ".join(f"{x:.1f},{y:.1f}" for x, y in (pt(i, v) for i, v in enumerate(vals)))

    parts = [f'<svg viewBox="0 0 {size} {size}" width="100%" style="max-width:{size}px" role="img" '
             f'aria-label="내 맛 취향 그래프">']
    for lv in (1, 2, 3, 4, 5):   # 눈금 오각형
        parts.append(f'<polygon points="{poly([lv] * n)}" fill="none" stroke="#d9cfc9" '
                     f'stroke-width="{1.2 if lv == 5 else 0.7}"/>')
    for i in range(n):
        x, y = pt(i, 5)
        parts.append(f'<line x1="{cx}" y1="{cy}" x2="{x:.1f}" y2="{y:.1f}" stroke="#e4dbd6" stroke-width="0.7"/>')
    if ref:
        rv = [ref.get(k) or 3.0 for k, _ in RADAR_AXES]
        parts.append(f'<polygon points="{poly(rv)}" fill="none" stroke="#9a8f8a" stroke-width="1.2" '
                     f'stroke-dasharray="4 3"/>')
    mv = [mine.get(k) if mine.get(k) is not None else 3.0 for k, _ in RADAR_AXES]
    parts.append(f'<polygon points="{poly(mv)}" fill="#7B1E3A" fill-opacity="0.22" stroke="#7B1E3A" '
                 f'stroke-width="2" stroke-linejoin="round"/>')
    for i, (k, lbl) in enumerate(RADAR_AXES):
        x, y = pt(i, mv[i])
        known = mine.get(k) is not None
        parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.6" fill="{"#7B1E3A" if known else "#fff"}" '
                     f'stroke="#7B1E3A" stroke-width="1.5"/>')
        lx, ly = pt(i, 6.35)
        anchor = "middle" if abs(lx - cx) < 8 else ("start" if lx > cx else "end")
        v = mine.get(k)
        w = RADAR_WORDS[k]
        word = "정보 없음" if v is None else (w[2] if v >= 3.5 else w[0] if v <= 2.5 else w[1])
        parts.append(f'<text x="{lx:.1f}" y="{ly - 3:.1f}" text-anchor="{anchor}" font-size="13" font-weight="700" '
                     f'fill="#3b2a2f">{lbl}</text>'
                     f'<text x="{lx:.1f}" y="{ly + 12:.1f}" text-anchor="{anchor}" font-size="11.5" '
                     f'fill="#7B1E3A">{word}</text>')
    parts.append("</svg>")
    return "".join(parts)


def aroma_bars(weights: dict[str, float], k: int = 5) -> str:
    top = [(a, w) for a, w in weights.items() if w > 0][:k]
    if not top:
        return ""
    mx = max(w for _, w in top)
    rows = "".join(
        f'<div class="lg-abar"><span class="lg-abar-l">{esc(AROMA_KO.get(a, a))}</span>'
        f'<span class="lg-abar-t"><span style="width:{max(8, 100 * w / mx):.0f}%"></span></span></div>' for a, w in top)
    return f'<div class="lg-abars">{rows}</div>'
