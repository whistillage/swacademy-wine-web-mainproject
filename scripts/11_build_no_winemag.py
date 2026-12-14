"""[마지막 학습 요청 2순위] WineEnthusiast 없이 만든 비교용 데이터셋.

WineEnthusiast(비상업 라이선스)가 성능에 얼마나 기여하는지 보려고, 이 데이터만 빼고 나머지는 똑같이 만든다.
  - 리뷰 문장에서 비평가 맛 설명·대표 맛 문장이 빠진다
  - KG에서 시음 노트로 뽑은 속성(향, 타닌 등)이 빠진다
  - 사용자·와인·상호작용(누가 무엇을 언제)은 원본과 같아야 한다 → 끝에서 자동으로 확인한다

원본(data/spike)은 건드리지 않고 data/spike_nowe 에 만든다.

실행 (wine_spike 폴더에서, 원본 build_dataset.py 를 끝낸 뒤):
    python scripts\\11_build_no_winemag.py
결과: data\\spike_nowe\\raw (모델팀에 보낼 5개 파일), data\\spike_nowe\\ablation_report.txt
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.common import load_config  # noqa: E402

STEPS = ["03_preprocess.py", "04_build_interactions.py", "05_build_kg.py", "06_validate.py"]


def main() -> None:
    base = load_config(ROOT / "config.yaml")
    base_raw = ROOT / base["paths"]["raw"]
    if not (base_raw / "interactions.jsonl").exists():
        sys.exit("원본 데이터셋이 없습니다. 먼저 python build_dataset.py 를 실행하세요.")

    cfg = yaml.safe_load(open(ROOT / "config.yaml", encoding="utf-8"))
    cfg["winemag"]["enabled"] = False
    cfg["paths"]["interim"] = "data/interim_nowe"
    cfg["paths"]["raw"] = "data/spike_nowe/raw"
    cfg["paths"]["meta"] = "data/spike_nowe/meta"
    cfg_path = ROOT / "config_nowe.yaml"
    yaml.safe_dump(cfg, open(cfg_path, "w", encoding="utf-8"), allow_unicode=True, sort_keys=False)

    env = dict(os.environ, WINE_SPIKE_CONFIG=str(cfg_path))
    for step in STEPS:
        print(f"\n===== {step} (WineEnthusiast 제외) =====", flush=True)
        if subprocess.run([sys.executable, str(ROOT / "scripts" / step)], cwd=ROOT, env=env).returncode != 0:
            sys.exit(f"{step} 단계에서 멈췄습니다.")

    new_raw = ROOT / cfg["paths"]["raw"]
    a = pd.read_json(base_raw / "interactions.jsonl", lines=True, convert_dates=False)
    b = pd.read_json(new_raw / "interactions.jsonl", lines=True, convert_dates=False)
    ka, kb = pd.read_csv(base_raw / "kg.csv"), pd.read_csv(new_raw / "kg.csv")
    same_pairs = a[["user_id", "item_id", "timestamp"]].equals(b[["user_id", "item_id", "timestamp"]])
    same_items = set(pd.read_csv(base_raw / "items.csv")["item_id"]) == set(pd.read_csv(new_raw / "items.csv")["item_id"])

    rel = pd.DataFrame({"원본": ka["relation"].value_counts(), "WE 제외": kb["relation"].value_counts()}).fillna(0).astype(int)
    rel["차이"] = rel["WE 제외"] - rel["원본"]
    lines = [
        "WineEnthusiast 제외 비교 데이터셋 확인",
        f"- 상호작용(user_id, item_id, timestamp)이 원본과 순서까지 같은가: {'예' if same_pairs else '아니요 ← 비교가 공정하지 않습니다'}",
        f"- 와인 목록이 원본과 같은가: {'예' if same_items else '아니요'}",
        f"- 사용자 {a['user_id'].nunique()}명 / 와인 {a['item_id'].nunique()}개 / 상호작용 {len(a)}건",
        f"- 리뷰 평균 길이: 원본 {a['review'].str.len().mean():.0f}자 → WE 제외 {b['review'].str.len().mean():.0f}자",
        f"- KG 트리플: 원본 {len(ka)} → WE 제외 {len(kb)}",
        "",
        "관계별 트리플 수",
        rel.to_string(),
        "",
        "모델팀 안내: data/spike_nowe/raw 의 5개 파일로, 원본 학습과 같은 분할 방식·seed·하이퍼파라미터로 학습해 주세요.",
    ]
    report = ROOT / "data" / "spike_nowe" / "ablation_report.txt"
    report.write_text("\n".join(lines), encoding="utf-8")
    print("\n" + "\n".join(lines) + f"\n\n→ {report}")
    if not (same_pairs and same_items):
        sys.exit("원본과 상호작용·와인 목록이 달라 비교에 쓰기 어렵습니다. 위 내용을 확인하세요.")


if __name__ == "__main__":
    main()
