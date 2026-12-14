#!/usr/bin/env bash
# 테스트: 사이트 이미지(seollem-app) 안에서 네트워크 없이 돌린다. 실제 SPiKE·Claude·PostgreSQL·외부 API 없이
# (가짜 SPiKE 서버, 새 SQLite 파일, 저장소의 deploy_data: tests/conftest.py). Claude 키가 든 .streamlit/secrets.toml 은
# 컨테이너 안에서 빈 파일로 가린다.
#
#   ./tests/run_tests.sh [pytest 인자…]      (lingering 폴더에서. 이미지가 없으면: docker compose build app)
#
# pytest 는 이미지에 없어서, 처음 한 번 tests/.lib 에 받아 둔다 (이때만 네트워크를 쓴다. git 에 올리지 않음).
set -euo pipefail
HERE=$(cd "$(dirname "$0")/.." && pwd)
LIB="$HERE/tests/.lib"
IMAGE=${IMAGE:-seollem-app}
USER_ARGS=(-u "$(id -u):$(id -g)" -e HOME=/tmp)

if [ ! -d "$LIB/pytest" ]; then
  mkdir -p "$LIB"
  docker run --rm "${USER_ARGS[@]}" -v "$LIB":/pylib "$IMAGE" pip install -q --target /pylib "pytest>=9.2,<10"
fi
MASK=()
[ -f "$HERE/.streamlit/secrets.toml" ] && MASK=(-v /dev/null:/w/.streamlit/secrets.toml:ro)
docker run --rm --network none "${USER_ARGS[@]}" -e PYTHONPATH=/pylib -v "$LIB":/pylib:ro -v "$HERE":/w "${MASK[@]}" \
  -w /w "$IMAGE" python -m pytest "$@"
