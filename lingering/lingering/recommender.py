"""추천 로직. 맛 특성 기반(콘텐츠 기반) + SPiKE 점수 (SPiKE MCP 서버의 score_items, spike.py).
- 내 기록 반영: SPiKE 점수(좋아한 와인 기준)로 개인화, 모델이 모르는 와인은 맛 기반 친밀도로 대신
- 비슷한 와인: 맛·품종 유사도와 SPiKE 와인 벡터 내적을 섞는다
- SPiKE 쪽에 닿지 않으면 맛 기반으로만 (화면에 알림)

- recommend(): 메인 화면 추천 5개. mode = 'similar'(취향과 비슷한) | 'different'(색다른)
- similar_to(): 상세 화면 아래의 '이 와인과 비슷한 와인'
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace

import numpy as np
import pandas as pd

from lingering.data import AROMA_KO
from lingering import spike
from lingering.settings import (HIDDEN_MAX_RANK, HIDDEN_POP_TOP, HIDDEN_SLOT, MIN_RATINGS_FOR_REC, N_RECS,
                                SPIKE_SIMILAR_WEIGHT, SPIKE_WEIGHT)

# 입문자용 쉬운 맛 버튼 → 목표 맛 점수(1~5)와 향
EASY_TASTES = {
    "가볍고 상큼한": {"body": 2.0, "acidity": 4.0},
    "부드러운": {"acidity": 2.5, "tannin": 2.0},
    "묵직하고 진한": {"body": 4.5, "tannin": 4.0},
    "달콤한": {"sweetness": 4.5},
    "과일 향 가득": {"aromas": {"red_fruit", "black_fruit", "tropical_fruit", "orchard_fruit"}},
}
DIMS = ["body", "acidity", "tannin", "sweetness"]
DIM_KO = {"body": "바디", "acidity": "산도", "tannin": "타닌", "sweetness": "당도"}


@dataclass
class Preference:
    types: list[str] = field(default_factory=list)          # 한글 타입 (레드, 화이트 …)
    targets: dict[str, float] = field(default_factory=dict)  # 맛 목표 1~5
    aromas: set[str] = field(default_factory=set)            # 향 코드 (red_fruit …)
    min_rating: float = 0.0
    country: str | None = None
    region: str | None = None
    beginner: bool = True
    easy_labels: list[str] = field(default_factory=list)     # 입문자가 고른 쉬운 맛 (추천 이유 문장용)


def preference_from_easy(labels: list[str], **kw) -> Preference:
    """입문자 버튼 여러 개를 고르면 맛 목표는 평균, 향은 합친다."""
    acc: dict[str, list[float]] = {}
    aromas: set[str] = set()
    for lb in labels:
        for k, v in EASY_TASTES.get(lb, {}).items():
            if k == "aromas":
                aromas |= v
            else:
                acc.setdefault(k, []).append(v)
    targets = {k: float(np.mean(v)) for k, v in acc.items()}
    return Preference(targets=targets, aromas=aromas, easy_labels=labels, beginner=True, **kw)


def _taste_sim(w: pd.DataFrame, targets: dict[str, float]) -> pd.Series:
    if not targets:
        return pd.Series(0.5, index=w.index)
    d = sum((w[f"f_{k}"] - v).abs() for k, v in targets.items()) / (4.0 * len(targets))
    return (1 - d).clip(0, 1)


def _aroma_sim(w: pd.DataFrame, aromas: set[str]) -> pd.Series:
    if not aromas:
        return pd.Series(0.0, index=w.index)
    return w["aroma_set"].map(lambda s: len(s & aromas) / len(aromas))


def _norm(s: pd.Series) -> pd.Series:
    lo, hi = s.min(), s.max()
    return (s - lo) / (hi - lo) if hi > lo else pd.Series(0.5, index=s.index)


def easy_drinking(w: pd.DataFrame) -> pd.Series:
    """입문자용 '마시기 편함' 점수 0~1.
    단맛이 조금 있고(당도 3 근처, 너무 달지는 않게), 타닌이 부드럽고, 바디가 가볍거나 중간이며, 도수가 낮을수록 높다.
    당도는 X-Wines에 없어서 전문가 리뷰 추출값, 없으면 와인 타입 추정값(레드 1, 화이트·로제·스파클링 2, 디저트 5)이다."""
    sweet = (1 - (w["f_sweetness"] - 3.0).abs() / 2.0).clip(0, 1)
    soft = ((5 - w["f_tannin"]) / 4.0).clip(0, 1)
    light = (1 - (w["f_body"] - 2.5).abs() / 2.5).clip(0, 1)
    abv = w["abv"].fillna(12.5)
    low_abv = ((14.5 - abv) / 4.0).clip(0, 1)
    return 0.40 * sweet + 0.25 * soft + 0.20 * light + 0.15 * low_abv


def popular_ids(items: pd.DataFrame, top: float = HIDDEN_POP_TOP) -> set:
    """평점 수 기준 상위 top 비율의 와인 (추천 대상 와인 안에서). 그 밖은 '숨은 와인'."""
    w = items[items["n_ratings"] >= MIN_RATINGS_FOR_REC]
    k = max(1, int(round(len(w) * top)))
    return set(w.sort_values("n_ratings", ascending=False, kind="stable").index[:k])


def hidden_slot(ranked: pd.DataFrame, n: int, popular: set, max_rank: int = HIDDEN_MAX_RANK) -> pd.DataFrame:
    """점수순으로 정렬된 후보에서 n개를 고른다. 상위 n개에 숨은 와인이 하나도 없으면
    n번째 자리를 순위 max_rank 안에서 가장 높은 숨은 와인으로 바꾼다.
    붙는 컬럼: hidden(인기 상위 밖 와인인지), hidden_slot(이 규칙으로 들어온 자리인지),
    hidden_pick('숨은 와인' 표시를 붙일 한 자리: 들어온 자리, 없으면 목록에서 가장 높은 숨은 와인)."""
    top = ranked.head(n)
    swapped = None
    hidden_all = ~ranked.index.isin(popular)
    if n >= 2 and len(top) == n and not hidden_all[:n].any():
        pool = ranked.iloc[n:max_rank][hidden_all[n:max_rank]]
        if len(pool):
            swapped = pool.index[0]
            top = pd.concat([top.iloc[:n - 1], pool.iloc[[0]]])
    hid = ~top.index.isin(popular)
    pick = swapped if swapped is not None else (top.index[hid][0] if hid.any() else None)
    return top.assign(hidden=hid, hidden_slot=top.index == swapped, hidden_pick=top.index == pick)


def _base_filter(w: pd.DataFrame, p: Preference, use_types: bool) -> pd.DataFrame:
    w = w[w["n_ratings"] >= MIN_RATINGS_FOR_REC]
    w = w[w["avg_rating"] >= p.min_rating]
    if p.country:
        w = w[w["country"] == p.country]
    if p.region:
        w = w[w["region"] == p.region]
    if use_types and p.types:
        w = w[w["type_ko"].isin(p.types)]
    return w


def recommend(items: pd.DataFrame, p: Preference, mode: str = "similar", n: int = N_RECS,
              exclude: set[str] | None = None, history=None, candidates: pd.DataFrame | None = None) -> pd.DataFrame:
    """반환: 추천 와인 n개 + reason(추천 이유) 컬럼.
    history(HistoryProfile)를 주면 '내 기록 반영': 이미 마신 와인은 빼고, 고르지 않은 맛 조건은 내 기록의 취향으로
    채우며, 비슷한 와인 모드에서는 내가 좋아한 와인과 닮은 정도를 40% 반영한다."""
    if history is not None and history.usable:
        exclude = set(exclude or set()) | history.tasted
        merged = dict(history.targets)
        merged.update(p.targets)          # 지금 고른 조건이 기록보다 우선
        p = replace(p, targets=merged, aromas=p.aromas or set(history.aromas))
    # candidates: 후보를 미리 좁힌 표 (도우미의 음식·가격 조건 등). 내 기록 비교·인기 기준은 전체 items 로 한다
    w = _base_filter(items if candidates is None else candidates, p, use_types=(mode == "similar"))
    if exclude:
        w = w[~w.index.isin(exclude)]
    if w.empty:
        return w.assign(reason=[], score=[])
    taste = _taste_sim(w, p.targets)
    aroma = _aroma_sim(w, p.aromas)
    sim = 0.8 * taste + 0.2 * aroma if p.aromas else taste
    rating = _norm(w["avg_rating"])
    pop = _norm(np.log1p(w["n_ratings"]))

    ease = easy_drinking(w)
    if mode == "similar":
        if p.beginner:   # 입문자: 마시기 편하고 단맛이 조금 있는 와인을 앞으로
            score = (0.50 * sim + 0.15 * rating + 0.05 * pop + 0.25 * ease
                     + 0.05 * w["beginner_friendly"].astype(float))
        else:
            score = 0.70 * sim + 0.20 * rating + 0.10 * pop
        liked_name = pd.Series("", index=w.index)
        by_model = pd.Series(False, index=w.index)
        if history is not None and history.usable:
            from lingering.personal import affinity
            aff, liked_name = affinity(w, items, history)
            # SPiKE 점수 (MCP score_items, 좋아한 와인 = user_items, 점수-3 = 가중치)
            raw = spike.history_scores(history.liked, w.index)
            if raw is not None and raw.notna().any():
                # 모델이 아는 와인: 모델 백분위 80% + 맛 친밀도 20% (싫어한 와인 반영)
                # 모르는 와인: 맛 친밀도 백분위만 (조금 깎아서)
                sp = spike.pct(raw)
                ap = spike.pct(aff)
                personal = (0.8 * sp + 0.2 * ap).where(sp.notna(), 0.9 * ap)
                score = (1 - SPIKE_WEIGHT) * score + SPIKE_WEIGHT * personal
                by_model = sp.notna()
            else:   # SPiKE 를 쓸 수 없음: 맛 친밀도만
                score = 0.60 * score + 0.40 * _norm(aff)
        out = w.assign(score=score, sim=sim, ease=ease, liked_name=liked_name, by_model=by_model)
        out = out.sort_values("score", ascending=False, kind="stable")
        if HIDDEN_SLOT:   # 인기 쏠림 보완: 5개 중 최소 1개는 숨은 와인
            out = hidden_slot(out, n, popular_ids(items))
        else:
            out = out.head(n).assign(hidden=False, hidden_slot=False, hidden_pick=False)
        if history is not None and history.usable and out["by_model"].any():
            # 추천 이유 "좋아한 ○○와 닮았어요": 보여 줄 와인과 가장 닮은(코사인 0.5 이상) 좋아한 와인
            near = spike.nearest_liked(history.liked, out.index[out["by_model"].astype(bool)])
            if near is not None:
                near_id, near_cos = near
                for i in near_id.index:
                    if near_id[i] and near_cos[i] >= 0.5:
                        out.at[i, "liked_name"] = history.names.get(near_id[i], items.at[near_id[i], "wine_name"])
        def short(name: str, k: int = 16) -> str:
            return name if len(name) <= k else name[:k - 1] + "…"
        out["reason"] = ["덜 알려졌지만 취향에 잘 맞아요" if r.hidden_slot
                         else f"좋아한 {short(r.liked_name, 12)}와 닮았어요" if r.liked_name
                         else "내 기록의 취향 패턴과 잘 맞아요" if r.by_model else _reason_similar(r, p)
                         for r in out.itertuples()]
        return out

    # 색다른 와인: 취향과 거리가 있으면서 평이 좋은 와인을, 국가·품종·타입이 겹치지 않게 고른다
    score = 0.5 * (1 - sim) + 0.4 * rating + 0.1 * pop
    if p.beginner:   # 색다른 추천도 입문자에게는 너무 어려운 와인은 뒤로
        score = 0.80 * score + 0.20 * ease
    cand = w.assign(score=score, sim=sim, ease=ease).sort_values("score", ascending=False).head(300)
    picked: list = []
    for strict in (3, 2, 1, 0):   # 겹침 허용 수준을 차례로 풀어 가며 5개를 채운다
        seen_c = {cand.at[i, "country"] for i in picked}
        seen_g = {(cand.at[i, "grapes_list"] or [""])[0] for i in picked}
        seen_t = {cand.at[i, "wine_type"] for i in picked}
        for r in cand.itertuples():
            if r.Index in picked:
                continue
            g = (r.grapes_list or [""])[0]
            new = (r.country not in seen_c) + (g not in seen_g) + (r.wine_type not in seen_t)
            if new >= strict:
                picked.append(r.Index)
                seen_c.add(r.country); seen_g.add(g); seen_t.add(r.wine_type)
            if len(picked) == n:
                break
        if len(picked) == n:
            break
    out = cand.loc[picked]
    out["reason"] = [_reason_different(r, p) for r in out.itertuples()]
    return out


def _reason_similar(r, p: Preference) -> str:
    if p.beginner and r.ease >= 0.7:
        return "마시기 편하고 은은한 단맛이 있어요" if r.f_sweetness >= 2.5 else "타닌이 부드러워 마시기 편해요"
    if p.easy_labels:
        return f"고른 '{p.easy_labels[0]}' 맛과 가까워요"
    if p.targets:
        k = min(p.targets, key=lambda k: abs(getattr(r, f"f_{k}") - p.targets[k]))
        return f"원하는 {DIM_KO[k]}와 가장 잘 맞아요"
    if p.aromas & r.aroma_set:
        a = next(iter(p.aromas & r.aroma_set))
        return f"{AROMA_KO.get(a, a)} 향이 있어요"
    return f"평점 {r.avg_rating:.1f}, 많이 찾는 와인이에요"


def _reason_different(r, p: Preference) -> str:
    """무엇이 '색다른지' 한 가지를 짚고 평점을 붙인다."""
    tail = f"평점 {r.avg_rating:.1f}"
    if p.types and r.type_ko not in p.types:
        return f"고른 종류가 아닌 {r.type_ko} · {tail}"
    diffs = [(k, getattr(r, f"f_{k}") - v) for k, v in p.targets.items()]
    if diffs:
        k, d = max(diffs, key=lambda x: abs(x[1]))
        if abs(d) >= 1:
            more = {"body": "더 묵직해요", "acidity": "더 상큼해요", "tannin": "타닌이 더 강해요", "sweetness": "더 달아요"}[k]
            less = {"body": "더 가벼워요", "acidity": "더 부드러워요", "tannin": "타닌이 더 부드러워요", "sweetness": "더 드라이해요"}[k]
            return f"평소 취향보다 {more if d > 0 else less} · {tail}"
    grape = (r.grapes_list or [""])[0]
    if grape:
        return f"{r.country_ko}의 {grape} · {tail}"
    return f"{r.country_ko}의 {r.type_ko} · {tail}"


def similar_to(items: pd.DataFrame, item_id: str, n: int = N_RECS) -> pd.DataFrame:
    """상세 화면의 비슷한 와인: 맛 50% + 타입 15% + 품종 20% + 산지·생산자·향 15%."""
    base = items.loc[item_id]
    w = items[(items.index != item_id) & (items["n_ratings"] >= MIN_RATINGS_FOR_REC)]
    taste = 1 - sum((w[f"f_{k}"] - base[f"f_{k}"]).abs() for k in DIMS) / 16.0
    same_type = (w["wine_type"] == base["wine_type"]).astype(float)
    g0 = set(base["grapes_list"])
    grape = w["grapes_list"].map(lambda g: len(g0 & set(g)) / max(1, len(g0 | set(g))))
    same_country = (w["country"] == base["country"]).astype(float)
    same_region = (w["region"] == base["region"]).astype(float)
    same_winery = (w["winery"] == base["winery"]).astype(float)
    a0 = base["aroma_set"]
    aroma = w["aroma_set"].map(lambda s: len(a0 & s) / max(1, len(a0 | s)))
    score = (0.50 * taste + 0.15 * same_type + 0.20 * grape + 0.04 * same_country
             + 0.04 * same_region + 0.03 * same_winery + 0.04 * aroma)
    raw = spike.similar_scores(item_id, w.index)   # SPiKE 와인 벡터 내적 (MCP score_items, 같이 좋아한 패턴)
    if raw is not None and raw.notna().any():
        cp = spike.pct(raw)
        score = ((1 - SPIKE_SIMILAR_WEIGHT) * spike.pct(score) + SPIKE_SIMILAR_WEIGHT * cp).fillna(
            (1 - SPIKE_SIMILAR_WEIGHT) * spike.pct(score))
    out = w.assign(score=score).sort_values("score", ascending=False).head(n).copy()

    def why(i):
        if same_winery[i]:
            return "같은 생산자"
        if grape[i] >= 0.5:
            return "같은 품종"
        if same_region[i]:
            return "같은 산지"
        return "비슷한 맛"
    out["reason"] = [why(i) for i in out.index]
    return out


def random_pick(items: pd.DataFrame, types: list[str] | None = None, country: str | None = None,
                region: str | None = None, beginner: bool = False, n: int = 3, seed: int = 0,
                exclude: set[str] | None = None) -> pd.DataFrame:
    """랜덤 추천 n개. 와인 종류·국가·산지를 고르면 그 안에서만, 아무것도 안 고르면 전체에서 뽑는다.
    맛·별점 조건은 쓰지 않는다. 입문자는 '마시기 편함' 점수가 높을수록 뽑힐 확률이 크다(가중 랜덤)."""
    w = items[items["n_ratings"] >= MIN_RATINGS_FOR_REC]
    if exclude:      # 내 기록 반영 시 이미 마신 와인은 뺀다
        w = w[~w.index.isin(exclude)]
    if types:
        w = w[w["type_ko"].isin(types)]
    if country:
        w = w[w["country"] == country]
    if region:
        w = w[w["region"] == region]
    if w.empty:
        return w.assign(reason=[])
    k = min(n, len(w))
    if beginner:
        ease = easy_drinking(w)
        weights = 0.05 + ease ** 3          # 마시기 편한 와인일수록 훨씬 자주 나오되, 다른 와인도 나올 수 있게
        out = w.sample(n=k, weights=weights, random_state=seed).assign(ease=ease)
    else:
        out = w.sample(n=k, random_state=seed)
    out = out.copy()
    out["reason"] = [
        ("랜덤 · 마시기 편하고 살짝 달콤해요" if beginner and r.f_sweetness >= 2.5 and r.f_tannin <= 3
         else f"랜덤 · {r.country_ko}의 {r.type_ko}") for r in out.itertuples()]
    return out


def search(items: pd.DataFrame, query: str, n: int = 20) -> pd.DataFrame:
    q = query.strip().lower()
    if not q:
        return items.iloc[0:0]
    words = q.split()
    hit = items[items["search_text"].map(lambda t: all(x in t for x in words))]
    return hit.sort_values(["n_ratings"], ascending=False).head(n)
