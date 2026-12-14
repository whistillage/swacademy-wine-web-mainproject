"""[마지막 학습 요청 1순위] 신규 사용자(콜드 스타트) 실험 데이터 만들기.

앱 사용자는 모두 학습 데이터에 없다. 그래서 사용자 일부를 '처음 온 앱 사용자'로 정해 학습에서 통째로 빼고,
그 사람의 좋아한 와인 일부(k개)만 '앱 기록'처럼 알려 준 뒤 나머지를 맞히는지 본다.

  1) 좋아한 와인이 --min-pos 개 이상인 사용자 중 --frac 비율을 활동량 구간별로 고르게 뽑는다 (콜드 사용자)
  2) 콜드 사용자의 상호작용을 시간순으로 놓고, 뒤쪽 30%(최소 2개)를 정답(target)으로 둔다
  3) 그 앞쪽에서 정답과 가장 가까운 k개(1, 3, 5, 10)를 '앱 기록'(seed)으로 둔다. k가 커져도 작은 k의 seed를 포함한다
  4) 학습용 5개 파일(raw/)은 콜드 사용자를 뺀 interactions.jsonl + 나머지 4개 파일(그대로)
  5) 앱 쪽 기준 방법 2가지(인기순, 맛 기반 앱 근사)의 결과와 지표를 미리 계산해 둔다

실행 (wine_spike 폴더에서, build_dataset.py 를 끝낸 뒤):
    python scripts\\10_build_coldstart.py
결과: data\\spike\\coldstart\\ (모델팀에 이 폴더를 통째로 보낸다)
"""
from __future__ import annotations

import argparse
import importlib.util
import shutil
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.common import RAW_FILES, get_logger, get_paths, load_config  # noqa: E402

log = get_logger("10_coldstart")
KS_SEED = (1, 3, 5, 10)
TOPN = 50


def _eval_module():
    spec = importlib.util.spec_from_file_location("eval_cs", ROOT / "scripts" / "12_eval_coldstart.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def split_cold(inter: pd.DataFrame, rmeta: pd.DataFrame, frac: float, min_pos: int, seed: int):
    n = inter.groupby("user_id").size()
    elig = n[n >= min_pos]
    bins = pd.cut(elig, [min_pos - 1, 9, 19, np.inf], labels=[f"{min_pos}-9", "10-19", "20+"])
    rng = np.random.default_rng(seed)
    cold = []
    for _, users in elig.groupby(bins, observed=True):
        m = max(1, round(len(users) * frac))
        cold.extend(rng.choice(users.index.to_numpy(), size=min(m, len(users)), replace=False).tolist())
    cold = set(cold)

    d = inter[inter["user_id"].isin(cold)].merge(rmeta, on=["user_id", "item_id"], how="left")
    d = d.sort_values(["user_id", "timestamp", "item_id"], kind="stable")
    users_rows, seed_rows, tgt_rows = [], [], []
    for uid, g in d.groupby("user_id", sort=True):
        nt = max(2, round(len(g) * 0.3))
        pool, tgt = g.iloc[:-nt], g.iloc[-nt:]
        users_rows.append({"user_id": uid, "n_pos": len(g), "n_pool": len(pool), "n_target": nt,
                           "activity": str(bins.get(uid, ""))})
        tgt_rows.append(tgt[["user_id", "item_id", "timestamp"]])
        for k in KS_SEED:
            if len(pool) < k:
                continue
            s = pool.iloc[-k:].copy()          # 정답 직전의 k개 (작은 k의 seed는 큰 k의 seed에 포함됨)
            s["k"], s["order"] = k, range(1, k + 1)
            seed_rows.append(s[["user_id", "k", "order", "item_id", "rating", "timestamp", "review"]])
    return (cold, pd.DataFrame(users_rows), pd.concat(seed_rows, ignore_index=True),
            pd.concat(tgt_rows, ignore_index=True))


def taste_frame(meta: pd.DataFrame) -> pd.DataFrame:
    """앱(lingering/data.py)과 같은 방식의 맛 수치 1~5."""
    w = meta.set_index("item_id")
    f = pd.DataFrame(index=w.index)
    f["body"] = w["body_score"].fillna(w.get("body_text")).fillna(3.0)
    f["acidity"] = w["acidity_score"].fillna(w.get("acidity_text")).fillna(3.0)
    f["tannin"] = w.get("tannin_text", pd.Series(index=w.index, dtype=float)).fillna(
        pd.Series(np.where(w["wine_type"] == "Red", 3.0, 1.5), index=w.index))
    f["sweetness"] = w.get("sweetness_text", pd.Series(index=w.index, dtype=float)).fillna(w["sweetness_est"]).fillna(2.0)
    return f.astype(float)


def baselines(seeds: pd.DataFrame, items: list[str], meta: pd.DataFrame, warm_ratings: pd.DataFrame,
              train: pd.DataFrame) -> dict[str, pd.DataFrame]:
    pop_cnt = train["item_id"].value_counts().reindex(items, fill_value=0)
    pop_order = pop_cnt.sort_values(ascending=False, kind="stable").index.tolist()
    # 평균 평점·평점 수는 콜드 사용자를 뺀 평점으로 (정답 누설 방지)
    st = warm_ratings.groupby("item_id")["rating"].agg(["mean", "size"]).reindex(items)
    rating_n = ((st["mean"].fillna(3.0) - 3.0) / 2.0).clip(0, 1)
    pop_n = np.log1p(st["size"].fillna(0)) / max(np.log1p(st["size"].fillna(0)).max(), 1e-9)
    F = taste_frame(meta).reindex(items).fillna(3.0)
    Fv = F.to_numpy()

    pop_rows, taste_rows = [], []
    for (uid, k), g in seeds.groupby(["user_id", "k"]):
        known = set(g["item_id"])
        top = [i for i in pop_order if i not in known][:TOPN]
        pop_rows += [{"user_id": uid, "k": k, "rank": r + 1, "item_id": i, "score": float(pop_cnt[i])} for r, i in enumerate(top)]
        wts = (g["rating"].fillna(4.0) - 3.0).clip(lower=0.5).to_numpy()
        prof = (F.loc[g["item_id"]].to_numpy() * wts[:, None]).sum(0) / wts.sum()
        sim = 1 - np.abs(Fv - prof).mean(1) / 4.0
        score = pd.Series(0.7 * sim + 0.2 * rating_n.to_numpy() + 0.1 * pop_n.to_numpy(), index=items)
        score = score.drop(list(known), errors="ignore").sort_values(ascending=False, kind="stable").head(TOPN)
        taste_rows += [{"user_id": uid, "k": k, "rank": r + 1, "item_id": i, "score": round(float(v), 5)}
                       for r, (i, v) in enumerate(score.items())]
    return {"popularity": pd.DataFrame(pop_rows), "taste_app": pd.DataFrame(taste_rows)}


README = """# 신규 사용자(콜드 스타트) 실험 데이터

학습은 `raw/` 의 5개 파일로 합니다 (콜드 사용자가 빠진 interactions.jsonl, 나머지 4개는 원본과 같음).
평소처럼 warm 사용자로 train/valid/test 를 나눠 모델을 고르고, 콜드 사용자는 아래 방식으로 따로 평가해 주세요.

| 파일 | 내용 |
|---|---|
| raw/ | 학습용 5개 파일 (콜드 사용자 {n_cold}명 제외) |
| cold_users.csv | 콜드 사용자 목록: user_id, n_pos(좋아한 와인 수), n_pool, n_target, activity(활동량 구간) |
| cold_seeds.csv | '앱 기록'으로 알려 주는 와인: user_id, k(1/3/5/10), order, item_id, rating, timestamp, review |
| cold_targets.csv | 맞혀야 할 정답: user_id, item_id, timestamp (사용자마다 시간상 뒤쪽 30%, 최소 2개) |
| predictions_popularity.csv / predictions_taste_app.csv | 앱 쪽 기준 방법의 추천 결과 (사용자·k마다 상위 50개) |
| metrics_popularity.csv / metrics_taste_app.csv | 위 두 방법의 지표 |

## 요청 드리는 결과물
사용자·k마다 상위 50개를 아래 형식으로 주세요. seed 와인은 빼고 순위를 매겨 주세요 (평가 코드도 한 번 더 뺍니다).

    predictions_<방법>.csv : user_id, k, rank, item_id, score

- `spike_foldin` : seed 와인의 아이템 임베딩을 별점 가중 평균해 사용자 표현으로 쓰고 전체 와인과 점수 계산
- `spike_native` : 모델이 학습에 없는 사용자를 직접 추론할 수 있다면 그 방식 (seed 의 review 문장 사용 가능)
- `hybrid_a03` / `hybrid_a05` / `hybrid_a07` : α·SPiKE + (1−α)·맛 기반 (두 점수를 사용자별 0~1 정규화 후)

평가는 같은 코드로: `python scripts/12_eval_coldstart.py data/spike/coldstart/predictions_spike_foldin.csv`
지표: R@5·10·20, N@5·10·20, cov@5(다양성), pop@5(인기 상위 10% 와인 비율). k별로 나옵니다.
"""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--frac", type=float, default=0.10, help="콜드 사용자로 뺄 비율 (활동량 구간별)")
    ap.add_argument("--min-pos", type=int, default=6, help="콜드 사용자 후보의 최소 '좋아한 와인' 수")
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()

    cfg = load_config()
    P = get_paths(cfg)
    raw, meta_dir = P["raw"], P["meta"]
    out = raw.parent / "coldstart"
    if out.exists():
        shutil.rmtree(out)
    (out / "raw").mkdir(parents=True)

    inter = pd.read_json(raw / "interactions.jsonl", lines=True, convert_dates=False)
    imeta = pd.read_csv(meta_dir / "interaction_meta.csv", usecols=["user_id", "item_id", "rating"])
    meta = pd.read_csv(meta_dir / "items_meta.csv")
    rmix = pd.read_csv(meta_dir / "rating_mix.csv", usecols=["user_id", "item_id", "rating"])
    rmeta = inter[["user_id", "item_id", "review"]].merge(imeta, on=["user_id", "item_id"], how="left")

    cold, users, seeds, targets = split_cold(inter[["user_id", "item_id", "timestamp"]], rmeta,
                                             a.frac, a.min_pos, a.seed)
    train = inter[~inter["user_id"].isin(cold)]
    train.to_json(out / "raw" / "interactions.jsonl", orient="records", lines=True, force_ascii=False)
    for f in RAW_FILES:
        if f != "interactions.jsonl":
            shutil.copy2(raw / f, out / "raw" / f)
    users.to_csv(out / "cold_users.csv", index=False)
    seeds.to_csv(out / "cold_seeds.csv", index=False)
    targets.to_csv(out / "cold_targets.csv", index=False)

    lost = set(targets["item_id"]) - set(train["item_id"])
    log.info("콜드 사용자 %d명 (전체 %d명 중), 학습 상호작용 %d건 → %d건",
             len(cold), inter["user_id"].nunique(), len(inter), len(train))
    log.info("seed: %s", seeds.groupby("k")["user_id"].nunique().to_dict())
    if lost:
        log.warning("정답 와인 %d개가 학습 데이터에 한 번도 없습니다 (학습 후 임베딩이 약할 수 있음)", len(lost))

    items = pd.read_csv(raw / "items.csv")["item_id"].tolist()
    preds = baselines(seeds, items, meta, rmix[~rmix["user_id"].isin(cold)], train)
    ev = _eval_module()
    n_items, popular = len(items), set(train["item_id"].value_counts().head(max(1, len(items) // 10)).index)
    allm = []
    for name, p in preds.items():
        p.to_csv(out / f"predictions_{name}.csv", index=False)
        m = ev.evaluate(p, targets, seeds, n_items, popular, name)
        m.to_csv(out / f"metrics_{name}.csv", index=False)
        allm.append(m)
    (out / "README.md").write_text(README.format(n_cold=len(cold)), encoding="utf-8")
    pd.set_option("display.width", 200)
    print("\n[앱 쪽 기준 방법 지표]\n" + pd.concat(allm).to_string(index=False))
    print(f"\n완료: {out}  → 이 폴더를 모델팀에 보냅니다.")


if __name__ == "__main__":
    main()
