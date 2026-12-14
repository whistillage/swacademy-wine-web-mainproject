"""라벨 사진에서 읽은 글자(agent.read_label 결과)를 앱 와인 목록과 맞춘다.

점수 = 와인 이름 0.5 + 생산자 0.35 + 품종·산지·국가 0.15. 글자 비교는 악센트·대소문자를 무시하고,
낱말이 겹치는 정도와 글자열 닮은 정도 중 큰 값을 쓴다.
"""
from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher

import pandas as pd

GENERIC = {"wine", "vin", "vino", "vinho", "wein", "red", "white", "rose", "rouge", "blanc", "tinto", "rosso",
           "bianco", "the", "de", "du", "la", "le", "les", "di", "del", "della", "da", "do", "and", "et", "y", "e",
           "estate", "winery", "vineyards", "vineyard", "cellars", "bodega", "bodegas", "chateau", "domaine",
           "cantina", "tenuta", "weingut", "reserve", "reserva", "riserva", "selection", "cuvee",
           "valley", "hills", "creek", "ridge", "river", "family", "wines", "co"}


def norm(s) -> str:
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9 ]+", " ", s).strip()


def _tokens(s: str) -> set[str]:
    return {t for t in norm(s).split() if len(t) > 1 and t not in GENERIC and not t.isdigit()}


def _sim(a: str, b: str) -> float:
    a, b = norm(a), norm(b)
    if not a or not b:
        return 0.0
    ta, tb = _tokens(a), _tokens(b)
    jac = len(ta & tb) / len(ta | tb) if ta and tb else 0.0
    cover = len(ta & tb) / len(ta) if ta else 0.0          # 라벨 낱말이 와인 이름에 얼마나 들어 있나
    return max(jac, 0.8 * cover, SequenceMatcher(None, a, b).ratio() * 0.9)


def match_label(fields: dict, items: pd.DataFrame, top: int = 3) -> pd.DataFrame:
    """후보 와인 top 개 (score 0~1 컬럼 포함). 점수가 낮으면 빈 표."""
    name = " ".join(x for x in [fields.get("wine_name"), fields.get("grape")] if x)
    prod = fields.get("producer") or ""
    seen = fields.get("text_seen") or ""
    extra = " ".join(x for x in [fields.get("grape"), fields.get("region"), fields.get("country")] if x)
    if not (name or prod or seen):
        return items.iloc[0:0]
    # 생산자나 이름 낱말이 하나라도 겹치는 와인만 자세히 본다 (속도)
    keys = _tokens(name) | _tokens(prod) | _tokens(seen)
    pool = items[items["search_text"].map(lambda t: any(k in t for k in keys))] if keys else items
    if pool.empty:
        pool = items
    # 품종 이름만 같은 다른 와인(예: 아무 Pinot Noir)이 뽑히지 않게: 생산자가 닮았거나,
    # 품종을 뺀 와인 이름 낱말(퀴베 이름)이 절반 이상 겹쳐야 후보로 본다
    grape_tok = _tokens(fields.get("grape") or "")
    cuvee = _tokens(fields.get("wine_name") or "") - grape_tok
    rows = []
    for iid, w in pool.iterrows():
        p_sim = _sim(prod, w["winery"]) if prod else 0.0
        c_hit = len(cuvee & _tokens(w["wine_name"])) / len(cuvee) if cuvee else 0.0
        if p_sim < 0.6 and c_hit < 0.5:
            continue
        s_name = max(_sim(name, w["wine_name"]), _sim(seen, w["wine_name"]) * 0.9)
        s_prod = max(_sim(prod, w["winery"]), _sim(seen, w["winery"]) * 0.8)
        s_extra = _sim(extra, " ".join([" ".join(w["grapes_list"] or []), str(w["region"]), str(w["country"])]))
        rows.append((iid, 0.5 * s_name + 0.35 * s_prod + 0.15 * s_extra))
    if not rows:
        return items.iloc[0:0]
    sc = pd.Series(dict(rows)).sort_values(ascending=False)
    sc = sc[sc >= 0.35]
    if len(sc) and sc.iloc[0] >= 0.85:   # 거의 확실한 후보가 있으면 약한 후보는 보여 주지 않는다
        sc = sc[sc >= 0.7]
    sc = sc.head(top)
    return items.loc[sc.index].assign(score=sc.values)


def suggest_similar(fields: dict, items: pd.DataFrame, n: int = 5) -> tuple[pd.DataFrame, str]:
    """목록에 없는 와인일 때 비슷한 와인: 같은 생산자 → 같은 품종·같은 국가 → 같은 품종 순서 (평점 많은 순).
    반환: (와인 표, 어떤 기준으로 골랐는지)"""
    ok = items[items["n_ratings"] >= 5]
    typ = norm(fields.get("type") or "")
    if typ and "wine_type" in ok:   # 라벨에서 읽은 종류(Red, White …)가 있으면 같은 종류만
        same_type = ok[ok["wine_type"].map(norm) == typ]
        ok = same_type if len(same_type) else ok
    prod = _tokens(fields.get("producer") or "")
    if prod:
        same = ok[ok["winery"].map(lambda w: len(prod & _tokens(w)) >= max(1, len(prod) // 2))]
        if len(same):
            return same.sort_values("n_ratings", ascending=False).head(n), "같은 생산자의 와인"
    grape = norm(fields.get("grape") or "")
    country = norm(fields.get("country") or "")
    if grape:
        g = ok[ok["grapes_list"].map(lambda gl: any(norm(x) == grape or grape in norm(x) for x in (gl or [])))]
        if country:
            gc = g[g["country"].map(norm) == country]
            if len(gc):
                return gc.sort_values("n_ratings", ascending=False).head(n), "같은 나라의 같은 품종 와인"
        if len(g):
            return g.sort_values("n_ratings", ascending=False).head(n), "같은 품종 와인"
    return ok.iloc[0:0], ""
