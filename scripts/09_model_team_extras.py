"""모델팀 '추천 후처리 요구사항 요청서'에 함께 보낼 자료를 만든다.

1) 속성 목록: kg.csv 기준 와인 관계별 많이 쓰인 값 3개, 값 있는 와인 수·비율, 최대 값 수
   + 속성 값끼리의 관계(산지→국가 등)와 걸린 값 수
2) 기대 결과 예시: 학습 데이터(interactions.jsonl)에서 취향이 뚜렷한 사용자 2명을 골라
   '나와야 하는 것 / 나오면 안 되는 것'을 채운다
3) (--form 을 주면) 받은 요청서 엑셀을 복사해 wine 도메인으로 모두 채운 파일을 만든다

실행 (wine_spike 폴더에서, build_dataset.py 를 끝낸 뒤):
    python scripts\\09_model_team_extras.py
    python scripts\\09_model_team_extras.py --form "추천_후처리_요구사항_요청서.xlsx" --author Chris
결과: data\\spike\\extras\\ 폴더
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.common import get_logger, get_paths, load_config  # noqa: E402

log = get_logger("09_extras")
DOMAIN = "wine"

# 속성 값끼리의 관계 뜻 (relations.csv 의 2-hop 관계)
VALUE_REL_KO = {
    "wn:regionInCountry": "산지 → 그 산지가 속한 국가",
    "wn:grapeMostlyMakes": "품종 → 그 품종으로 주로 만드는 와인 종류",
    "wn:foodSuitsType": "음식 → 그 음식과 잘 맞는 와인 종류",
}


def short_name(aux_id: str, names: dict[str, str]) -> str:
    """aux 이름이 길면(예: 'high alcohol (13.5-16%)') 괄호 앞까지만."""
    n = str(names.get(aux_id, aux_id.split(":", 1)[-1]))
    return n.split(" (")[0].strip()


def attribute_list(kg: pd.DataFrame, items: pd.DataFrame, names: dict[str, str]) -> tuple[pd.DataFrame, pd.DataFrame]:
    n_items = items["item_id"].nunique()
    it = kg[kg["head_type"] == "item"]
    rows = []
    for rel, g in it.groupby("relation", sort=False):
        top: list[str] = []   # 이름을 줄였을 때 겹치는 값(예: 'varietal (…)' 두 개)은 하나로
        for t in g["tail"].value_counts().index:
            n = short_name(t, names)
            if n not in top:
                top.append(n)
            if len(top) == 3:
                break
        rows.append({"도메인": DOMAIN, "관계": rel,
                     "많이 쓰인 값 (위에서 세 개)": " / ".join(top),
                     "전체 상품": n_items, "값 있는 상품": g["head"].nunique(),
                     "비율": round(g["head"].nunique() / n_items, 4),
                     "최대 값 수": int(g.groupby("head").size().max())})
    attr = pd.DataFrame(rows)
    vr = kg[kg["head_type"] != "item"]
    vrel = pd.DataFrame([{"도메인": DOMAIN, "관계": rel, "뜻": VALUE_REL_KO.get(rel, ""),
                          "걸린 값 수": g["head"].nunique()} for rel, g in vr.groupby("relation", sort=False)])
    return attr, vrel


def expected_examples(inter: pd.DataFrame, meta: pd.DataFrame, min_pos: int = 8) -> pd.DataFrame:
    """주 품종이 뚜렷한 사용자 1명 + 국가가 뚜렷한 사용자 1명. 둘 다 '아직 안 마신 같은 품종/국가 와인'이 3개 이상 있어야 고른다."""
    m = meta[["item_id", "wine_name", "grapes", "country"]].copy()
    m["main_grape"] = m["grapes"].fillna("").astype(str).str.split(r"[;,]").str[0].str.strip()
    d = inter.merge(m, on="item_id", how="left")
    counts = d.groupby("user_id").size()
    d = d[d["user_id"].isin(counts[counts >= min_pos].index)]
    out, used = [], set()

    for col, label, rule in [("main_grape", "주 품종이 {v}인 와인", "같은 주 품종 3개 이상 (규칙 1: 같은 품종 2개까지)"),
                             ("country", "{v} 와인", "같은 국가 4개 이상 (규칙 2: 같은 국가 3개까지)")]:
        best = None
        for uid, g in d.groupby("user_id"):
            if uid in used:
                continue
            vc = g[col].replace("", pd.NA).dropna().value_counts()
            if vc.empty:
                continue
            v, k = vc.index[0], int(vc.iloc[0])
            share = k / len(g)
            room = int(((m[col] == v) & ~m["item_id"].isin(g["item_id"])).sum())
            if share >= 0.6 and room >= 3 and (best is None or (share, len(g)) > best[0]):
                best = ((share, len(g)), uid, v, k, len(g), g["item_id"].tolist())
        if best is None:
            log.warning("%s 기준으로 뚜렷한 사용자를 찾지 못했습니다 (조건: 좋아한 와인 %d개 이상, 60%% 이상 한쪽)", col, min_pos)
            continue
        _, uid, v, k, n, rated = best
        used.add(uid)
        out.append({"사용자 ID": uid,
                    "나와야 하는 것": f"{label.format(v=v)} 1개 이상 (이 사용자가 좋아한 {n}개 중 {k}개가 {v})",
                    "나오면 안 되는 것": f"이미 평가한 와인 {n}개 (예: {', '.join(rated[:3])} …) · {rule}"})
    return pd.DataFrame(out)


def fill_form(form: Path, out: Path, author: str, attr: pd.DataFrame, vrel: pd.DataFrame, ex: pd.DataFrame) -> None:
    import openpyxl
    from openpyxl.workbook.defined_name import DefinedName

    shutil.copy2(form, out)
    wb = openpyxl.load_workbook(out)

    ws = wb["기본 정보"]
    for cell, val in {"B5": DOMAIN, "B6": author, "B7": "5",
                      "B8": "Lingering 앱 메인 추천 칸, 와인 상세 화면의 '비슷한 와인 5개'",
                      "B12": "빼 주세요 (기본)", "B13": "있습니다",
                      "C13": "와인 상세의 '비슷한 와인 5개'가 지금 보고 있는 와인 기준입니다. "
                             "와인 간 유사도(와인마다 가까운 와인 50개) 또는 와인 임베딩을 결과물로 받으면 "
                             "추천 입력(user_id)은 바꾸지 않아도 됩니다."}.items():
        ws[cell] = val
    ws["C12"] = None

    ws = wb["규칙"]
    rules = [
        ("같은 품종 2개까지", "추천 목록 안에 주 품종이 같은 와인은 2개까지만 둔다", "wn:madeFromGrape",
         "한 품종만 줄줄이 나오지 않게 하고 싶다", "꼭 필요",
         "블렌드 와인은 품종이 최대 5개까지 붙어 있어 '하나라도 겹치면 같다'로 보면 너무 엄격합니다. 주 품종(첫 번째 값)만 기준으로 해 주세요."),
        ("같은 국가 3개까지", "추천 목록 안에 같은 국가 와인은 3개까지만 둔다", "wn:producedInCountry",
         "프랑스·이탈리아 와인으로 목록이 채워지지 않게 하고 싶다", "있으면 좋음", ""),
        ("같은 산지 2개까지", "추천 목록 안에 같은 산지 와인은 2개까지만 둔다", "wn:producedInRegion",
         "같은 산지로 쏠리지 않게 하고 싶다", "있으면 좋음", "산지 값이 빠진 와인이 꽤 있습니다."),
    ]
    for i, (name, desc, rel, why, prio, note) in enumerate(rules):
        r = 9 + i
        for col, val in zip("BCDEFGHIJKL", [name, desc, rel, "② 추천 목록 안의 다른 상품", None, "개수 제한",
                                            name.split()[-1].replace("까지", ""), "규칙을 적용하지 않음", why, prio, note]):
            ws[f"{col}{r}"] = val

    ws = wb["기타"]
    notes = [
        "[앱에서 처리 · 모델 규칙 불필요] 입문자 쉬운 맛·단맛 우대(경험 수준은 모델 입력에서 제외), 와인 종류·국가·맛·별점 필터, 색다른 추천, 랜덤 추천",
        "[최우선] 학습에 없는 사용자 입력: user_id 대신 '좋게 평가한 item_id 목록(+별점)' 또는 프로필 텍스트로 추천. 가능 여부·최소 평가 수·응답 시간(CPU) 회신 부탁",
        "[최우선] 후보 목록 점수 방식: '사용자 + 후보 item_id 목록 → 점수', 점수는 0~1 정규화",
        "[결과물] 와인 간 유사도(item_id, neighbor_id, rank, score, 와인마다 50개) 또는 item_embeddings.npy + item_ids.txt",
        "[튜닝] 추천 이유 경로에서 wn:hasAcidity·wn:hasBody·wn:pairsWithFood 같은 흔한 관계는 낮추고 품종·산지·스타일 우선 / 인기 편향(커버리지·인기 와인 비율) 점검",
    ]
    for i, t in enumerate(notes):
        ws[f"B{6 + i}"] = t
    ws["B16"], ws["C16"], ws["D16"] = ("와인별 평점 수, 평균 평점", "새 규칙: 평점 5건 미만 와인 빼기 (앱과 같은 기준으로 평가)",
                                       "meta/items_meta.csv 의 n_ratings, avg_rating")
    for i, row in enumerate(ex.itertuples(index=False)):
        r = 26 + i
        ws[f"B{r}"], ws[f"C{r}"], ws[f"D{r}"] = row[0], row[1], row[2]

    # 속성 목록: 기존 표 아래에 wine 행을 덧붙인다
    ws = wb["속성 목록"]
    r = ws.max_row + 2
    ws.cell(r, 1, "wine 도메인 (새로 추가)")
    r += 1
    for j, h in enumerate(attr.columns, 1):
        ws.cell(r, j, h)
    for row in attr.itertuples(index=False):
        r += 1
        for j, v in enumerate(row, 1):
            ws.cell(r, j, v)
        ws.cell(r, 6).number_format = "0.0%"
    r += 2
    ws.cell(r, 1, "wine: 속성 값끼리의 관계")
    r += 1
    for j, h in enumerate(vrel.columns, 1):
        ws.cell(r, j, h)
    for row in vrel.itertuples(index=False):
        r += 1
        for j, v in enumerate(row, 1):
            ws.cell(r, j, v)

    # '규칙' 시트 기준 속성 목록(▼)에 wine 관계가 나오도록 이름 범위 'wine' 을 추가한다
    if "_lists" in wb.sheetnames:
        lst = wb["_lists"]
        col = lst.max_column + 1
        lst.cell(1, col, DOMAIN)
        for i, rel in enumerate(attr["관계"], 2):
            lst.cell(i, col, rel)
        letter = openpyxl.utils.get_column_letter(col)
        ref = f"'_lists'!${letter}$2:${letter}${len(attr) + 1}"
        if DOMAIN in wb.defined_names:
            del wb.defined_names[DOMAIN]
        wb.defined_names[DOMAIN] = DefinedName(DOMAIN, attr_text=ref)
    wb.save(out)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--form", default=None, help="모델팀에서 받은 요청서 엑셀 (주면 wine 으로 채운 복사본을 만든다)")
    ap.add_argument("--author", default="Chris", help="요청서 작성자 이름")
    ap.add_argument("--min-pos", type=int, default=8, help="기대 결과 예시 사용자의 최소 '좋아한 와인' 수")
    a = ap.parse_args()

    cfg = load_config()
    P = get_paths(cfg)
    raw, meta_dir = P["raw"], P["meta"]
    out_dir = raw.parent / "extras"
    out_dir.mkdir(parents=True, exist_ok=True)

    kg = pd.read_csv(raw / "kg.csv")
    items = pd.read_csv(raw / "items.csv")
    auxs = pd.read_csv(raw / "auxs.csv")
    names = dict(zip(auxs["aux_id"], auxs["name"]))
    inter = pd.read_json(raw / "interactions.jsonl", lines=True, convert_dates=False)[["user_id", "item_id"]]
    meta = pd.read_csv(meta_dir / "items_meta.csv")

    attr, vrel = attribute_list(kg, items, names)
    ex = expected_examples(inter, meta, a.min_pos)
    attr.to_csv(out_dir / "wine_속성목록.csv", index=False, encoding="utf-8-sig")
    vrel.to_csv(out_dir / "wine_속성값관계.csv", index=False, encoding="utf-8-sig")
    ex.to_csv(out_dir / "wine_기대결과예시.csv", index=False, encoding="utf-8-sig")

    pd.set_option("display.width", 200, "display.max_colwidth", 60)
    print("\n[속성 목록]\n" + attr.to_string(index=False))
    print("\n[속성 값끼리의 관계]\n" + vrel.to_string(index=False))
    print("\n[기대 결과 예시]\n" + ex.to_string(index=False))

    if a.form:
        form = Path(a.form)
        if not form.exists():
            sys.exit(f"요청서 파일이 없습니다: {form}")
        out = out_dir / f"{form.stem}_wine.xlsx"
        fill_form(form, out, a.author, attr, vrel, ex)
        print(f"\n요청서 채움: {out}")
    print(f"\nCSV 저장: {out_dir}")


if __name__ == "__main__":
    main()
