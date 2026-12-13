"""데이터셋 사용자 1명을 '설렘' 플랫폼에 그대로 옮겨 추천 성능을 확인한다 (모델팀 요청 검증).

    python tools/replay_user.py 경로/export_wine_v1.zip                 # 사용자 자동 선택 (기록 수 중간)
    python tools/replay_user.py 경로/export_wine_v1.zip --user USR_1355729
    python tools/replay_user.py 경로/export_wine_v1.zip --user USR_1355729 --test-items WINE_1,WINE_2
    python tools/replay_user.py 경로/export_wine_v1.zip --create-account   # 앱에 데모 계정도 만든다
    python tools/replay_user.py 경로/export_wine_v1.zip --user USR_1355729 --create-account --login 설렘_1 --password wine1234
    python tools/replay_user.py 경로/export_wine_v1.zip --many 300         # 300명 평균 (한 명 결과 보완)

하는 일
1) 사용자의 평점 기록(interaction_meta.csv)을 시간순으로 나눠 앞부분(학습 몫)은 '내 와인 기록'으로,
   뒷부분(기본 20%, 최소 1개)은 정답(test)으로 둔다. 모델팀이 쓴 test 와인을 받았다면 --test-items 로 그대로 넣는다.
2) 앱과 똑같은 코드(build_profile → recommend, 내 기록 반영 켬, 조건 선택 없음)로 추천 20개를 만든다.
3) 같은 정답으로 다른 방식과 비교한다:
   platform          앱 추천 (SPiKE fold-in + 맛 조건 + 숨은 와인 한 자리)
   platform_no_spike 앱 추천에서 SPiKE 를 끈 것 (예전 맛 기반)
   spike_foldin      SPiKE fold-in 만 (기록 벡터 평균 · 와인 벡터)
   spike_user_vector 모델이 학습한 그 사용자의 벡터 (export 에 있을 때, 기준선)
   popularity        평점 많은 순
4) 결과를 화면에 찍고 data/app/replay_<user>.md 로 저장한다 (모델팀에 보낼 수 있는 형태).
5) --create-account 면 앱 DB 에 데모 계정을 만들고 학습 몫 기록(와인·별점·빈티지·날짜)을 넣는다 → 로그인해서 화면으로 확인.
   테스트용으로 데이터셋 interactions.jsonl 의 review 글을 그 기록의 테스팅 노트로 넣는다 (--no-review 로 끔).
   이 글은 실제 사용자가 쓴 글이 아니라 학습용으로 만든 설명문(영어)이다. --all-records 면 정답 와인까지 모두 넣는다.

주의: v1 은 이 사용자의 기록으로도 학습했다. 모델팀 test 와인을 쓰지 않으면 정답 일부가 학습에 들어갔을 수 있어
spike_user_vector 가 특히 높게 나올 수 있다. fold-in 은 사용자 벡터를 쓰지 않지만 와인 벡터에는 영향이 남는다.
"""
from __future__ import annotations

import argparse
import json
import secrets
import sys
import tempfile
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

import logging  # noqa: E402

import streamlit  # noqa: E402,F401  (streamlit 밖에서 실행할 때 나오는 경고 숨기기)
for _n in ("streamlit.runtime.caching.cache_data_api", "streamlit.runtime.scriptrunner_utils.script_run_context",
           "streamlit.runtime.state.session_state_proxy", "streamlit"):
    logging.getLogger(_n).setLevel(logging.ERROR)

from lingering import db, spike  # noqa: E402
from lingering.data import load_items  # noqa: E402
from lingering.personal import DIMS, build_profile  # noqa: E402
from lingering.recommender import MIN_RATINGS_FOR_REC, Preference, recommend  # noqa: E402
from lingering.settings import DATA_DIR, META_DIR  # noqa: E402

NS = (5, 10, 20)


def read_export(zip_path: str) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        zipfile.ZipFile(zip_path).extractall(tmp)
        src = next(Path(tmp).rglob("manifest.json")).parent
        m = json.loads((src / "manifest.json").read_text(encoding="utf-8"))
        d = int(m["dim"])
        out = {"manifest": m,
               "I": np.fromfile(src / "item_emb.f32", "<f4").reshape(-1, d).astype(np.float64),
               "iids": (src / "item_ids.txt").read_text().split()}
        if (src / "user_emb.f32").exists():
            out["U"] = np.fromfile(src / "user_emb.f32", "<f4").reshape(-1, d).astype(np.float64)
            out["uids"] = (src / "user_ids.txt").read_text().split()
    return out


def pick_user(inter: pd.DataFrame, exp: dict, how: str) -> str:
    known = set(exp.get("uids", [])) or set(inter["user_id"])
    cnt = inter[inter["user_id"].isin(known)].groupby("user_id").size()
    cnt = cnt[cnt >= 8].sort_values()
    if cnt.empty:
        sys.exit("기록 8개 이상인 사용자가 없어요. --user 로 지정해 주세요.")
    q = {"small": 0.1, "median": 0.5, "large": 0.9}[how]
    return cnt.index[int(q * (len(cnt) - 1))]


def topn(scores: pd.Series, n: int) -> list[str]:
    return scores.dropna().sort_values(ascending=False, kind="stable").head(n).index.tolist()


def md_table(df: pd.DataFrame) -> str:
    """마크다운 표 (추가 패키지 없이)."""
    cols = [str(c) for c in df.columns]
    rows = [[f"{v:g}" if isinstance(v, float) else str(v) for v in r] for r in df.itertuples(index=False)]
    return "\n".join(["| " + " | ".join(cols) + " |", "|" + "|".join("---" for _ in cols) + "|"]
                     + ["| " + " | ".join(r) + " |" for r in rows])


def load_reviews(uid: str) -> dict:
    """데이터셋 interactions.jsonl 의 review 글 (테스트용으로 그 사용자의 노트로 쓴다).
    키: (item_id, 날짜) 와 (item_id, None). 같은 와인을 여러 번 평가했으면 날짜로 맞춘다."""
    p = DATA_DIR / "spike" / "raw" / "interactions.jsonl"
    out: dict = {}
    if not p.exists():
        print(f"(리뷰 파일 {p} 이 없어 노트 없이 넣어요)")
        return out
    key = f'"{uid}"'
    with p.open(encoding="utf-8") as f:
        for line in f:
            if key not in line:
                continue
            d = json.loads(line)
            if d.get("user_id") != uid or not d.get("review"):
                continue
            out[(d["item_id"], str(d.get("timestamp", ""))[:10])] = d["review"]
            out.setdefault((d["item_id"], None), d["review"])
    return out


def evaluate(uid: str, a, items: pd.DataFrame, exp: dict, inter: pd.DataFrame, test_items: str | None = None):
    """사용자 한 명: 앱 방식 추천과 비교 방식들의 hit/recall. 반환 dict (기록이 없으면 None)."""
    h = inter[inter["user_id"] == uid].sort_values("timestamp", kind="stable")
    if h.empty:
        return None
    h = h[h["item_id"].isin(items.index)]

    if test_items:
        test_ids = [t.strip() for t in test_items.split(",") if t.strip()]
        train = h[~h["item_id"].isin(test_ids)]
        split_note = f"모델팀 test 와인 {len(test_ids)}개 사용"
    else:
        k = max(1, int(round(len(h) * a.test_ratio)))
        train, test = h.iloc[:-k], h.iloc[-k:]
        test_ids = test["item_id"].tolist()
        split_note = f"시간순 마지막 {k}개(≈{a.test_ratio:.0%})를 정답으로 (모델팀 split 과 다를 수 있음)"
    test_set = set(test_ids)
    level = a.level or ("입문자" if str(h["experience_level"].iloc[-1]) == "beginner" else "애호가")

    # 1) 앱과 같은 방식: 기록 → 프로필 → 추천
    entries = pd.DataFrame({
        "item_id": train["item_id"].values, "wine_name": [items.at[i, "wine_name"] for i in train["item_id"]],
        "rating": train["rating"].astype(float).values, "note": None, "aromas": None, "food": None,
        **{d: None for d in DIMS}})
    prof = build_profile(entries, items)
    pref = Preference(beginner=(level == "입문자"))
    plat = recommend(items, pref, "similar", n=max(NS), history=prof)
    spike.SPIKE_ON = False          # SPiKE 를 끈 앱 (맛 기반만)
    try:
        plat0 = recommend(items, pref, "similar", n=max(NS), history=prof)
    finally:
        spike.SPIKE_ON = True

    # 2) 같은 후보 범위에서 모델 단독·인기순
    cand = items[(items["n_ratings"] >= MIN_RATINGS_FOR_REC) & ~items.index.isin(prof.tasted)]
    row = {i: k for k, i in enumerate(exp["iids"])}
    known = [i for i in cand.index if i in row]
    I = exp["I"]
    lik = {i: w for i, w in prof.liked.items() if i in row}
    lists = {"platform": plat.index.tolist(), "platform_no_spike": plat0.index.tolist()}
    if lik:
        u = np.average(I[[row[i] for i in lik]], axis=0, weights=list(lik.values()))
        lists["spike_foldin"] = topn(pd.Series(I[[row[i] for i in known]] @ u, index=known), max(NS))
    if "U" in exp and uid in exp["uids"]:
        uu = exp["U"][exp["uids"].index(uid)]
        lists["spike_user_vector"] = topn(pd.Series(I[[row[i] for i in known]] @ uu, index=known), max(NS))
    lists["popularity"] = topn(cand["n_ratings"].astype(float), max(NS))

    reach = len(test_set & set(cand.index))
    res = []
    for name, ids in lists.items():
        r = {"method": name}
        for n in NS:
            hit = len(set(ids[:n]) & test_set)
            r[f"hit@{n}"] = hit
            r[f"R@{n}"] = round(hit / max(1, min(n, reach)), 3)
        r["pop_pct@10"] = round(float(items["n_ratings"].rank(pct=True).loc[ids[:10]].mean()), 2)
        res.append(r)
    res = pd.DataFrame(res)
    return dict(res=res, lists=lists, train=train, h=h, test_set=test_set, prof=prof, plat=plat, level=level,
                split_note=split_note, reach=reach, test_ids=test_ids)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("export_zip")
    ap.add_argument("--user")
    ap.add_argument("--pick", choices=["small", "median", "large"], default="median")
    ap.add_argument("--test-ratio", type=float, default=0.2)
    ap.add_argument("--test-items", help="모델팀이 쓴 이 사용자의 test 와인 id (쉼표로 구분)")
    ap.add_argument("--level", choices=["입문자", "애호가"], default=None, help="앱 경험 수준 (기본: 데이터의 마지막 수준)")
    ap.add_argument("--create-account", action="store_true")
    ap.add_argument("--login", help="데모 계정 아이디 (예: 설렘_1). 기본 demo_<사용자 id>")
    ap.add_argument("--password", help="데모 계정 비밀번호 (8자 이상). 기본은 무작위로 만들어 화면에 출력")
    ap.add_argument("--no-review", action="store_true", help="데모 계정 기록에 데이터셋 review 글을 넣지 않는다")
    ap.add_argument("--all-records", action="store_true",
                    help="데모 계정에 정답 와인까지 모든 기록을 넣는다 (화면 확인용, 평가는 위 결과로)")
    ap.add_argument("--many", type=int, default=0, help="사용자 N명을 무작위로 골라 평균만 낸다 (한 명 결과는 운에 크게 좌우됨)")
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()

    items = load_items()
    exp = read_export(a.export_zip)
    inter = pd.read_csv(META_DIR / "interaction_meta.csv", dtype={"vintage": str})
    if a.many:
        rng = np.random.default_rng(a.seed)
        known = set(exp.get("uids", [])) or set(inter["user_id"])
        cnt = inter[inter["user_id"].isin(known) & inter["item_id"].isin(items.index)].groupby("user_id").size()
        pool = cnt[cnt >= 8].index.to_numpy()
        tabs = []
        for uid in rng.choice(pool, size=min(a.many, len(pool)), replace=False):
            r = evaluate(uid, a, items, exp, inter)
            if r is not None and r["reach"] > 0:
                tabs.append(r["res"].assign(user=uid))
        allr = pd.concat(tabs)
        summ = allr.groupby("method", sort=False)[[c for c in allr.columns if c.startswith(("R@", "pop_"))]].mean().round(3)
        print(f"사용자 {len(tabs)}명 평균 (각자 시간순 마지막 {a.test_ratio:.0%}를 정답으로)\n")
        print(md_table(summ.reset_index()))
        out = DATA_DIR / "app" / f"replay_many_{len(tabs)}.csv"
        out.parent.mkdir(parents=True, exist_ok=True)
        allr.to_csv(out, index=False)
        print(f"\n저장: {out}")
        return
    uid = a.user or pick_user(inter, exp, a.pick)
    r = evaluate(uid, a, items, exp, inter, a.test_items)
    if r is None:
        sys.exit(f"{uid} 의 기록이 interaction_meta.csv 에 없어요.")
    res, lists, train, h, test_set, prof, plat, level, split_note, reach, test_ids = (
        r[k] for k in ("res", "lists", "train", "h", "test_set", "prof", "plat", "level", "split_note", "reach", "test_ids"))
    over = ""
    if "spike_user_vector" in lists:
        ov = len(set(lists["platform"][:10]) & set(lists["spike_user_vector"][:10]))
        over = f"플랫폼 top10 과 모델 사용자 벡터 top10 의 겹침: {ov}/10"

    def name(i):
        w = items.loc[i]
        return f"{w['wine_name']} · {w['winery']} ({w['type_ko']}, {w['country_ko']})"

    lines = [f"# 설렘 플랫폼 재현 확인: {uid}", "",
             f"- 모델: {exp['manifest'].get('modelVersion')} · 데이터 {exp['manifest'].get('dataset')}",
             f"- 기록 {len(h)}개 (앱 카탈로그 안) → 내 와인 기록 {len(train)}개 / 정답 {len(test_ids)}개. {split_note}",
             f"- 좋아한 와인(4점 이상) {len(prof.liked)}개, 싫어한 와인(2.5점 이하) {len(prof.disliked)}개 · 경험 수준 {level}",
             f"- 정답 중 추천 후보에 들어갈 수 있는 와인(평점 {MIN_RATINGS_FOR_REC}건 이상): {reach}개",
             f"- 앱 조건: 내 기록 반영 켬, 맛·종류·국가 선택 없음, 숨은 와인 한 자리 켬", "",
             "## 결과", "", md_table(res), "", over, "",
             "## 내 와인 기록 (앱에 넣은 것)", ""]
    lines += [f"- ★{r.rating:g} {name(r.item_id)} ({str(r.timestamp)[:10]})" for r in train.itertuples()]
    lines += ["", "## 정답 (뒤에 실제로 마신 와인)", ""]
    lines += [f"- ★{r.rating:g} {name(r.item_id)}" for r in h[h["item_id"].isin(test_set)].itertuples()]
    lines += ["", "## 플랫폼 추천 top 10 (✓ = 정답)", ""]
    for k, (i, r) in enumerate(plat.head(10).iterrows(), 1):
        tag = " · 숨은 와인" if r.get("hidden_pick") else ""
        lines.append(f"{k}. {'✓ ' if i in test_set else ''}{name(i)} — {r['reason']}{tag}")
    report = "\n".join(lines)
    print(report)
    out = DATA_DIR / "app" / f"replay_{uid}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(report, encoding="utf-8")
    print(f"\n저장: {out}")

    if a.create_account:
        reviews = load_reviews(uid) if not a.no_review else {}
        rows = h if a.all_records else train
        uname = a.login or f"demo_{uid.lower()}"[:30]
        pw = a.password or secrets.token_urlsafe(9)
        db.init()   # 앱을 한 번도 안 켠 새 DB 파일이어도 표를 만든다
        ok, msg = db.create_user(uname, pw, display_name=a.login or uid)
        if not ok:
            sys.exit(f"계정 만들기 실패: {msg} (이미 있으면 내 와인 기록 → 계정 삭제 후 다시)")
        user = db.verify_user(uname, pw)
        n_rev = 0
        for r in rows.itertuples():
            note = reviews.get((r.item_id, str(r.timestamp)[:10])) or reviews.get((r.item_id, None))
            n_rev += note is not None
            db.add_entry(user["id"], item_id=r.item_id, wine_name=items.at[r.item_id, "wine_name"],
                         vintage=None if pd.isna(r.vintage) else str(r.vintage), rating=float(r.rating),
                         tasted_on=str(r.timestamp)[:10], note=note, aromas=None, food=None,
                         **{d: None for d in DIMS})
        print(f"\n데모 계정: 아이디 {uname} / 비밀번호 {pw}  (데이터셋 {uid} · 기록 {len(rows)}개, 리뷰 {n_rev}개)")
        if a.all_records:
            print("주의: --all-records 로 정답 와인까지 기록에 넣었어요. 화면 확인용이고, 이 계정의 추천은 평가에 쓰면 안 돼요.")
        print("앱에서 로그인 → 경험 수준 " + level + " → '내 기록 반영' 켜기 → 추천 목록을 위 결과와 비교")


if __name__ == "__main__":
    main()
