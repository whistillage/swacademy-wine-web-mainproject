"""SPiKE 학습 사용자 전원을 설렘 계정으로 만드는 초기 데이터 db/02_trained_users.sql.gz 를 만든다.

docker compose 의 db(postgres) 컨테이너는 처음 뜰 때(데이터 볼륨이 비어 있을 때) db/init.sql(표) 다음에
이 파일을 실행한다. 그래서 docker compose up 만 하면 학습 데이터의 사용자 누구로든 로그인할 수 있다.

- 계정: 사용자마다 1개. 아이디 = 데이터셋 사용자 ID (예: USR_1000004), 비밀번호는 모두 같다 (기본 wine1234)
- 와인 기록: 그 사용자의 상호작용 이력 전부 (interaction_meta.csv: 와인, 별점, 빈티지, 평가한 날). 노트는 비운다
- 모든 계정이 같은 비밀번호라 해시도 하나(같은 salt)를 같이 쓴다 (계정마다 PBKDF2 20만 회를 하지 않으려고).
  시연용 로컬 DB 전용이다. 실제 회원이 있는 DB 에는 넣지 않는다

    python tools/export_trained_users_sql.py <interaction_meta.csv>
    python tools/export_trained_users_sql.py ../data/spike/meta/interaction_meta.csv --password wine1234

interaction_meta.csv 는 wine_spike 빌드 결과(data/spike/meta)이고, 모델팀 데이터셋(wine_v1/meta)에도 같은 파일이 있다.
다시 적용: docker compose down -v  →  docker compose up  (-v 는 DB 데이터를 지우고 init.sql·이 파일로 새로 시작)
"""
from __future__ import annotations

import argparse
import gzip
import secrets
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

APP_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP_ROOT))

from lingering.db import _hash  # noqa: E402
from lingering.settings import META_DIR  # noqa: E402

USER_COLS = ["id", "username", "display_name", "pw_hash", "salt", "created_at", "provider"]
ENTRY_COLS = ["id", "user_id", "item_id", "wine_name", "vintage", "rating", "tasted_on", "is_public",
              "created_at", "updated_at"]


def copy_value(v) -> str:
    """COPY ... FROM stdin (text 형식) 의 값 하나. 빈 값은 \\N."""
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return r"\N"
    s = str(v)
    return s.replace("\\", "\\\\").replace("\t", "\\t").replace("\n", "\\n").replace("\r", "\\r")


def copy_block(table: str, cols: list[str], rows: list[list]) -> list[str]:
    out = [f"COPY {table} ({', '.join(cols)}) FROM stdin;"]
    out += ["\t".join(copy_value(v) for v in r) for r in rows]
    out.append("\\.")
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("interaction_meta", nargs="?", default=str(META_DIR / "interaction_meta.csv"))
    ap.add_argument("--password", default="wine1234")
    ap.add_argument("--out", default=str(APP_ROOT / "db" / "02_trained_users.sql.gz"))
    a = ap.parse_args()

    src = Path(a.interaction_meta)
    if not src.exists():
        sys.exit(f"interaction_meta.csv 가 없어요: {src}")
    if len(a.password) < 8:
        sys.exit("비밀번호는 8자 이상이어야 해요 (앱 가입 규칙과 같음).")
    items = pd.read_csv(META_DIR / "items_meta.csv", usecols=["item_id", "wine_name"]).set_index("item_id")["wine_name"]
    im = pd.read_csv(src, dtype={"vintage": str}).sort_values(["user_id", "timestamp"], kind="stable")
    unknown = sorted(set(im["item_id"]) - set(items.index))
    if unknown:
        sys.exit(f"앱 카탈로그(items_meta.csv)에 없는 와인이 {len(unknown)}개 있어요 (예: {unknown[:3]}). "
                 "deploy_data 를 같은 빌드로 다시 만든 뒤 실행하세요.")
    bad = [u for u in im["user_id"].unique() if not (3 <= len(u) <= 30 and all(c.isalnum() or c in "._-" for c in u))]
    if bad:
        sys.exit(f"앱 아이디 규칙(3~30자, 영문·숫자·._-)에 맞지 않는 사용자 ID 가 있어요: {bad[:3]}")

    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    salt = secrets.token_hex(16)
    pw_hash = _hash(a.password, salt)
    users = sorted(im["user_id"].unique())
    uid = {u: k for k, u in enumerate(users, 1)}
    user_rows = [[uid[u], u, u, pw_hash, salt, now, "local"] for u in users]
    entry_rows = [[k, uid[r.user_id], r.item_id, items[r.item_id], None if pd.isna(r.vintage) else r.vintage,
                   float(r.rating), str(r.timestamp)[:10], 0, now, now]
                  for k, r in enumerate(im.itertuples(), 1)]

    lines = [
        "-- 설렘(SEOLLEM) 초기 데이터 2: SPiKE 학습 사용자 계정과 그 와인 기록. db/init.sql(표) 다음에 실행된다.",
        f"-- 만든 때: {now} · 원본: {src.name} · 계정 {len(user_rows)}개, 와인 기록 {len(entry_rows)}개",
        "-- 아이디 = 데이터셋 사용자 ID, 비밀번호는 모두 같다 (README '팀원과 Docker로 공유' 참고)",
        "-- 다시 만들기: python lingering/tools/export_trained_users_sql.py <interaction_meta.csv>",
        "",
        "SET client_encoding = 'UTF8';",
        "BEGIN;",
        "-- 옛 init.sql 의 entries 표에는 리뷰 공개 칸이 없다 (앱은 켜질 때 추가한다). 여기서 먼저 맞춘다",
        "ALTER TABLE entries ADD COLUMN IF NOT EXISTS is_public INTEGER NOT NULL DEFAULT 0;",
        *copy_block("users", USER_COLS, user_rows),
        *copy_block("entries", ENTRY_COLS, entry_rows),
        "-- 번호를 직접 넣었으므로 다음 번호가 겹치지 않게 맞춘다",
    ]
    for t in ("users", "entries"):
        lines.append(f"SELECT setval(pg_get_serial_sequence('{t}', 'id'), "
                     f"GREATEST((SELECT COALESCE(MAX(id), 0) FROM {t}), 1), (SELECT COUNT(*) > 0 FROM {t}));")
    lines.append("COMMIT;")

    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "wb") as f, gzip.GzipFile(filename="", mode="wb", fileobj=f, mtime=0) as gz:
        gz.write(("\n".join(lines) + "\n").encode("utf-8"))
    per = im.groupby("user_id").size()
    print(f"저장: {out}  ({out.stat().st_size / 1e6:.1f} MB)")
    print(f"계정 {len(user_rows)}개, 와인 기록 {len(entry_rows)}개 (1인당 {per.min()}~{per.max()}개, 중앙값 {int(per.median())}개)")
    print(f"로그인: 아이디 = 사용자 ID (예: {users[0]}), 비밀번호 {a.password}")


if __name__ == "__main__":
    main()
