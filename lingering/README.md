# 설렘과 기다림 (SEOLLEM & GIDARIM) — 개인 맞춤 와인 추천 (Streamlit)

서비스 이름은 **설렘과 기다림**입니다. 코드·폴더 이름은 예전 이름 `lingering` 을 그대로 씁니다.

디자인 시안(메인 / 와인 상세)과 같은 구성의 Streamlit 앱입니다. wine_spike 빌드 결과를 그대로 읽습니다.

## 폴더 위치

```
D:\wine_spike\
  data\spike\meta\            ← python build_dataset.py 결과 (items_meta.csv, vintage_meta.csv, rating_mix.csv)
  data\source\xwines\labels\  ← XWines_Slim_1K_labels.zip 압축 해제 (와인 라벨 이미지)
  lingering\                  ← 이 앱
```

다른 위치에 두었다면 환경 변수로 지정합니다: `LINGERING_DATA_DIR`(data 폴더), `LINGERING_LABELS_DIR`(라벨 폴더).

## 실행

wine_spike의 `.venv`를 그대로 씁니다.

```
cd D:\wine_spike
.venv\Scripts\Activate.ps1
pip install -r lingering\requirements.txt
cd lingering
streamlit run app.py
```

브라우저가 열리지 않으면 http://localhost:8301 로 들어갑니다.

### 테스트

사이트 이미지(`seollem-app`) 안에서 네트워크 없이 돈다. 실제 SPiKE·Claude·PostgreSQL·외부 API 없이 가짜 SPiKE 서버와 새
SQLite 파일, 저장소의 `deploy_data` 를 쓴다 (`tests/conftest.py`). 화면 전체는 Streamlit `AppTest` 로 머리 없이 켜서
화면마다 열어 본다 (`tests/test_app.py`).

```bash
cd lingering && ./tests/run_tests.sh        # 이미지가 없으면 먼저 docker compose build app
```

## 로고

- 기본 로고는 **설렘과 기다림** 워드마크입니다. 영문 `SEOLLEM & GIDARIM`(Cinzel) 아래 얇은 나눔 줄과 한글 `설렘과 기다림`(Noto Serif KR)을 놓은 와인 라벨 구성이며, 와인잔은 쓰지 않습니다.
- 로고 뒤에는 흑백 와인 셀러 사진(`lingering/brand/cellar.jpg`, 가로 960px 흑백)이 아주 옅게 깔리고 가장자리는 흐리게 사라집니다. 다른 사진으로 바꾸려면 같은 이름으로 덮어쓰면 됩니다. 진하기는 `lingering/settings.py`의 `BACKDROP_OPACITY`(기본 0.12, 0이면 끔)로 조절합니다.
- 예전 Lingering 로고(와인잔 포함)로 돌아가려면 `lingering/settings.py`의 `LOGO_FONT`를 `"B · Fraunces 굵은 이탤릭"`으로 바꿉니다. 아래 설명은 그 예전 로고에 관한 것입니다.
- 글꼴 고르기: 주소 끝에 `?fonts=1`을 붙이면(예: http://localhost:8301/?fonts=1) 왼쪽에 후보 A~G가 나와 바꿔 가며 볼 수 있습니다.
  정한 후보 이름을 `lingering/settings.py`의 `LOGO_FONT`에 적습니다. 후보 목록은 `lingering/logo.py`의 `LOGO_STYLES`.
- 와인잔: 입구가 넓은 버건디형 잔의 볼과 스템 윗부분 1/3만 그리고, 스템 끝은 흐려집니다. 글자 'ing' 뒤에 반투명하게 놓여 담긴 와인이 글자를 받칩니다.
- 직접 찍은 잔 사진으로 바꾸기:
  ```
  python tools\glass_to_illustration.py 내사진.jpg            (똑바로 선 잔을 50° 기울임)
  python tools\glass_to_illustration.py 내사진.jpg --angle 0  (잔을 기울인 채 찍은 사진)
  ```
  결과 `assets\glass.png`가 있으면 로고가 자동으로 그 이미지를 씁니다. 지우면 다시 그림으로 돌아갑니다.
  제조사 홈페이지·쇼핑몰의 제품 사진은 저작권이 있으니, 본인이 찍은 사진을 쓰세요.

## 화면

와인 커머스 사이트처럼 구성했습니다 (판매는 하지 않음).

| 화면 | 구성 |
|---|---|
| 머리글 (고정) | 맨 위 안내 줄(사용법 · 와인 가이드 · 로그인/내 와인 기록/로그아웃) · 로고 + 검색창 + 📷 라벨 찾기 + 경험 수준(입문자/애호가) · 카테고리 탭(추천 · 전체 와인 · 레드 · 화이트 · 로제 · 스파클링 · 디저트 · 포트 · 숨은 와인) |
| 추천 (메인) | 배너(셀러 사진 + 인사 + 와인·평점·국가 수) · 왼쪽 추천 조건(취향 맞춤/색다른/랜덤 3, 내 기록 반영, 종류, 맛, 별점, 국가) · 추천 카드 5개 · 아래 큐레이션 줄(많이 찾는 · 입문자에게 좋은 · 평점 높은 · 숨은 와인, 각 '전체 보기') |
| 목록 (검색·카테고리) | 경로 · 제목 · 총 개수 · 정렬(인기순, 평점 높은 순, 가격 낮은/높은 순) · 왼쪽 필터(종류, 국가, 가격대, 별점) · 카드 4열 · 더 보기(20개씩) |
| 상품 카드 | 라벨 사진 · 종류 배지 · 숨은 와인 배지 · 생산자 · 이름 · 산지 · 별점(★) · 가격(없으면 '가격 정보 없음') · 추천 이유 · 상세 보기 |
| 와인 상세 | 경로 · 큰 사진 | 생산자·이름·별점·평론가 점수·가격·국가/산지/품종/도수/스타일·기록하기 | 평점 분포 → 탭(맛과 향 · 리뷰 · 빈티지) → 비슷한 와인 5개 |
| 입문자 / 애호가 | 쉬운 맛 버튼 / 바디·산도·타닌·당도 슬라이더, 향 11종, 세부 산지 |

상세 화면 주소에는 `?wine=WINE_123` 이 붙어서, 링크로 특정 와인을 바로 열 수 있습니다.

## 로그인과 내 와인 기록

로그인은 두 가지 중 편한 쪽으로 합니다. 어느 쪽이든 기록은 같은 곳에 저장됩니다.
내 PC에서는 `data\app\lingering.db`(SQLite 파일), 배포에서는 PostgreSQL입니다 (아래 '배포' 참고).

| 방식 | 누구에게 | 특징 |
|---|---|---|
| Google로 로그인 | Google 계정이 있는 사람 | 비밀번호를 앱에 저장하지 않음. 로그인이 30일 유지(새로고침해도 유지) |
| 아이디로 가입·로그인 | Google 계정이 없거나 쓰고 싶지 않은 사람 | 아이디·비밀번호를 앱에 저장(암호화). 로그인이 30일 유지(새로고침해도 유지) |

- Google 설정 파일(`.streamlit/secrets.toml`)이 없으면 아이디 로그인만 보입니다. 설정하기 전에도 앱은 그대로 쓸 수 있습니다.
- 아이디 로그인 유지: 로그인하면 브라우저에 무작위 열쇠(쿠키 `seollem_session`)를 넣고, DB `sessions` 표에는 그 열쇠의
  SHA-256 값만 저장합니다. 30일(`db.SESSION_DAYS`)이 지나거나 로그아웃·계정 삭제하면 열쇠가 지워집니다.
  공용 PC에서는 다 쓴 뒤 로그아웃합니다.
- 같은 사람이 Google과 아이디로 각각 가입하면 서로 다른 계정이 되고, 기록도 따로 쌓입니다.
- 기록 항목: 와인(목록에서 검색해 고르거나 직접 입력), 내 점수(0.5~5), 빈티지, 마신 날, 테이스팅 노트, 내가 느낀 맛(바디·산도·타닌·당도, 선택), 느낀 향, 함께 먹은 음식.
- 와인 상세 화면의 **이 와인 기록하기**로 바로 기록할 수 있고, 이미 기록한 와인은 상세 화면에 내 기록이 함께 보입니다.
- 기록 화면에는 기록 수, 평균 점수, 많이 마신 종류·국가, 내 취향 요약(4점 이상 기록 기준)이 나옵니다.
- 저장 파일 `data\app\lingering.db`(SQLite)는 백업할 때 이 파일만 복사하면 되고, 모델팀 전달 묶음에는 들어가지 않습니다.
  이전 버전에서 만든 DB도 앱을 켜면 자동으로 Google 계정 칸이 추가되며, 기존 계정과 기록은 그대로 남습니다.
- 아이디 계정의 비밀번호는 PBKDF2-SHA256(20만 회) + 사용자별 salt로 저장하고 원문은 저장하지 않습니다.

### Google 로그인 설정 (처음 한 번)

1. Google Cloud 콘솔(console.cloud.google.com)에서 프로젝트를 만듭니다.
2. OAuth 동의 화면(Google 인증 플랫폼)을 설정합니다. 앱 이름은 Lingering, 사용자 유형은 '외부'로 둡니다.
   '테스트' 상태에서는 테스트 사용자로 등록한 Google 계정만 로그인할 수 있으니, 팀원 계정을 테스트 사용자로 추가하거나 앱을 게시합니다.
3. OAuth 클라이언트 ID를 만듭니다. 유형은 '웹 애플리케이션'이고, 승인된 리디렉션 URI에 `http://localhost:8301/oauth2callback`을 넣습니다.
4. 만들어진 클라이언트 ID와 클라이언트 보안 비밀번호를 복사합니다.
5. `lingering\.streamlit\secrets.toml.example`을 `secrets.toml`로 복사하고 값을 채웁니다. `cookie_secret`은 아래로 만든 값을 넣습니다.
   ```
   python -c "import secrets; print(secrets.token_hex(32))"
   ```
6. `pip install -r requirements.txt`(Authlib 포함) 후 앱을 다시 실행하면 로그인 창에 **Google로 로그인**이 나옵니다.

- 서버에 올릴 때는 `redirect_uri`를 실제 주소(`https://내주소/oauth2callback`)로 바꾸고, 같은 주소를 3번의 리디렉션 URI에도 추가합니다.
- `secrets.toml`에는 비밀 키가 있으므로 깃(.gitignore에 포함)이나 다른 사람에게 공유하지 않습니다.
- 앱에서 로그아웃해도 브라우저의 Google 계정 로그인은 유지됩니다(Google의 동작 방식).

### 내 기록 반영 (추천 방식의 토글)

- 켜면: 이미 기록한 와인은 추천에서 빠지고, 고르지 않은 맛 조건은 내 취향으로 채워지며,
  비슷한 와인 추천에서 '내가 좋아한 와인과 닮은 정도'가 40% 반영됩니다. 추천 이유에 "좋아한 ○○와 닮았어요"가 나옵니다.
- 좋아한 와인 = 4.0점 이상, 싫어한 와인 = 2.5점 이하 (싫어한 와인과 닮은 와인은 점수가 깎임).
- 맛은 내가 느낀 맛 > 노트 속 표현 > 와인 데이터 순으로 씁니다. 노트에서 '달콤', '떫은', '상큼', '가벼운', '묵직' 같은 맛 표현과
  '체리', '복숭아', '오크', '꿀' 같은 향 표현을 읽습니다 (`lingering/personal.py`의 `NOTE_TASTE`, `NOTE_AROMA`).
- 목록에 없는 와인(직접 입력)은 기록만 되고 추천 반영에는 쓰이지 않습니다.
- 4.0점 이상이나 2.5점 이하 기록이 하나도 없으면 토글이 잠겨 있습니다.

## 상단 메뉴 · About · 도우미 · 바닥글

- **상단 메뉴 (머리글 구분선 바로 위)**: `About`(설렘 사용법, 와인에 대해) · `경험 수준`(입문자 / 애호가) · `이용 방식`(추천 / 검색) 드롭다운. 경험 수준 이름은 `settings.py`의 `LEVELS`로 바꿉니다.
- **설렘 사용법**: 화면 그림과 함께 8단계로 안내합니다. 그림은 `lingering/brand/howto/*.jpg`이며 화면이 바뀌면 새로 찍어 같은 이름으로 덮어쓰면 됩니다. 글은 `lingering/content.py`의 `HOWTO`입니다.
- **와인에 대해**: 입문자 기초(종류, 맛 표현, 마시는 법, 페어링)와 애호가용(품종, 라벨, 양조, 서빙·보관) 두 탭. 글은 `content.py`의 `GUIDE_BASIC`, `GUIDE_ADVANCED`입니다.
- **도우미 (오른쪽 아래 버튼)**: 말로 와인 추천·검색(종류, 국가, 음식, 맛, 향, 품종, 가격, "○○ 같은 와인"), 와인 용어 설명, 사용법 안내, 운영자 문의를 합니다.
  규칙 기반으로 늘 동작하고, `secrets.toml`에 `[llm] anthropic_api_key`를 넣으면 아래 AI 기능이 켜집니다.

## AI 기능 (Claude, 선택)
키가 없거나 호출이 실패하면 모두 규칙 기반으로 돌아가므로 앱은 멈추지 않습니다. 모델은 `settings.LLM_MODEL`,
세션(브라우저 탭)당 AI 호출 수 상한은 `settings.AI_MAX_CALLS`(기본 40)로 정합니다.

| 기능 | 위치 | 코드 | 키 없을 때 |
|---|---|---|---|
| AI 소믈리에 | 도우미 | `agent.sommelier` — Claude가 도구(`ask_spike`, `recommend_wines`, `search_wines`, `wine_detail`, `my_records`, `show_wines`, `contact_operator`)로 추천. 취향이 기준인 추천(로그인 기록, 좋아한다고 말한 와인, "○○ 같은 와인")은 `ask_spike`로 **SPiKE 추천 에이전트(A2A)** 에 묻고, 취향 없이 조건만으로 찾을 때는 `recommend_wines`(앱 추천). 막연한 요청엔 한 번 되묻기 | `chatbot.rule_reply` |
| 노트 코치 | 기록 창 ✨ 버튼 | `notecoach.coach` → `agent.note_coach` (노트 다듬기 + 맛·향·음식 JSON) | `notecoach.rule_coach` (낱말 규칙, 노트 문장은 그대로) |
| 라벨 사진 인식 | 검색 화면, 도우미, 기록 창 | `agent.read_label` (Claude 비전) → `labels.match_label` (이름 0.5 + 생산자 0.35 + 품종·산지 0.15) | 안내 문구만 표시 |

- 와인 이름·평점·가격은 언제나 도구 결과(앱 데이터)에서만 나오고, `show_wines`에 없는 id는 버립니다.
- 사진은 저장하지 않고 1280px로 줄여 보냅니다. 개인정보처리방침의 처리 위탁 표에 Anthropic 항목이 있습니다.
- 비용: Haiku 기준 소믈리에 한 번은 보통 2~4번 호출입니다. 공개 운영 전 Anthropic 콘솔에서 월 사용 한도를 걸어 두세요.
- **ask_spike (SPiKE 추천 에이전트, A2A 1.0)**: 손님의 말 그대로 + 기준(미리 만든 계정 USR_… 은 `user_id`, 좋아한 와인과
  가중치, "○○ 같은" 기준 와인 `viewing_item`)을 보냅니다. 추천 에이전트가 되물으면 사이트가 먼저 답합니다: 조건(가격·종류·음식·
  품종·맛) → `chatbot.parse` 와 `condition_pool` 로 거른 후보, 말 속의 와인 → 검색 결과, 기준 → 좋아한 와인. 그 밖의 질문은
  소믈리에가 손님에게 전합니다. 기준이 하나도 없으면 도구 오류로 돌려 `recommend_wines` 를 쓰게 합니다. 받은 와인은 바로 카드로 보입니다.
- **SPiKE 추천 이유 (단계 B)**: `ask_spike` 로 받은 와인은 도우미 화면에서 가로 카드(한 줄에 둘)로 보이고, 카드마다 SPiKE 의 추천 이유
  (`reason`) 전체와 카드 묶음 위의 이유 요약(`reason_summary`)을 코드가 받은 그대로 붙입니다. 소믈리에의 글은 한두 개의 이유만 그 안에서
  말합니다. `recommend_wines` 로 고른 카드와 페이지 추천에는 SPiKE 이유가 없습니다.
- **운영자 문의**: 도우미 화면의 양식으로 받은 문의는 DB의 `inquiries` 표에 쌓입니다. 확인은 Supabase 대시보드(Table editor → inquiries) 또는
  `python -c "from lingering import db; print(db.list_inquiries())"` (lingering 폴더에서)로 합니다. 운영자 연락처는 `settings.py`의 `OPERATOR_EMAIL`, `OPERATOR_PHONE`.
- **바닥글 (모든 화면 아래)**: 개인정보처리방침·이용약관 링크, 문의, 데이터 출처(X-Wines, WineEnthusiast, 국내 가격, SPiKE), 음주 경고.
  처리방침·약관은 앱 안 화면(`?view=policy`, 글은 `content.py`의 `POLICY_MD`)이며, 외부 페이지가 생기면 `settings.py`의 `PRIVACY_URL`에 주소를 넣습니다.
  **공개 전 법률 검토를 권장합니다.**
- **계정 삭제**: 내 와인 기록 → 계정 관리 → 계정 삭제 (계정과 기록을 바로 지움).

## 숨은 와인 한 자리 (인기 쏠림 보완)

비슷한 와인 추천 5개에 인기 상위 10% 밖의 와인('숨은 와인')이 하나도 없으면, 5번째 자리를 원래 순위 20위 안에서
가장 높은 숨은 와인으로 바꿉니다. 그 카드에는 "숨은 와인" 표시와 "덜 알려졌지만 취향에 잘 맞아요" 이유가 붙습니다.
이미 숨은 와인이 들어 있으면 목록은 그대로 두고, 그중 가장 높은 한 장에만 표시를 붙입니다.
설정은 `lingering/settings.py`의 `HIDDEN_SLOT`(켜기/끄기), `HIDDEN_POP_TOP`(인기 기준, 0.10), `HIDDEN_MAX_RANK`(찾는 범위, 20)입니다.
효과는 `wine_spike/scripts/13_eval_hidden_slot.py`로 신규 사용자 실험 결과에 같은 규칙을 적용해 잽니다.

## 추천 방식 (lingering/recommender.py)

맛 특성 기반(콘텐츠 기반)에, 모델팀이 학습한 **SPiKE 모델**의 점수를 더합니다. SPiKE 점수는 앱 안에 모델 파일을 두지 않고
**SPiKE 추천 서버**(MCP 서버의 `score_items`)에서 받습니다 (「SPiKE 사이트 호출 안내서」).

### SPiKE 연결 (lingering/spike.py)
- 서버 주소와 키는 환경 변수 `SPIKE_KEY`(사이트 접근 키 `spk_wine_…`, git에 올리지 않음), `SPIKE_MCP_URL`, `SPIKE_AGENT_URL`.
  docker compose 로 띄우면 컨테이너 안에서 `host.docker.internal:9301`(MCP), `:9302`(추천 에이전트)를 부릅니다 (`extra_hosts`).
  키는 이 폴더의 `.env` 에 `SPIKE_KEY=…` 로 둡니다.
- **내 기록 반영**: 좋아한 와인(4점 이상)을 `user_items`, (점수−3)을 `user_item_weights` 로 보내면 서버가 그 벡터들을 가중 평균해
  후보와 내적합니다 (예전 앱 안 fold-in 과 같은 계산, 점수 차이 0.0000005 확인). 개인화 점수 = 모델 백분위 0.8 + 맛 친밀도 백분위 0.2
  (싫어한 와인 반영), 최종 = 지금 고른 맛 조건 0.45 + 개인화 0.55 (`SPIKE_WEIGHT`). 모델이 모르는 와인은 맛 친밀도만 씁니다.
- **추천 이유 "좋아한 ○○와 닮았어요"**: 보여 줄 와인과 좋아한 와인의 코사인 (서버의 내적과 벡터 길이로 계산, 0.5 이상일 때).
- **이 와인과 비슷한 와인**: 맛·품종 점수 백분위 0.5 + SPiKE 와인 벡터 **내적** 백분위 0.5 (`SPIKE_SIMILAR_WEIGHT`).
  예전에는 코사인이었고, 순위 상관은 0.993 (앞 20개 중 16개 같음).
- 숨은 와인 한 자리는 그대로 적용됩니다 (SPiKE도 인기 와인 쏠림이 강해서 필요합니다).
- SPiKE 서버에 닿지 않으면(2초) 맛 기반 방식으로 동작하고 화면에 알립니다. 끄려면 `settings.SPIKE_ON = False`.
- 라이선스: v1 모델은 WineEnthusiast(CC BY-NC-SA 4.0)에서 뽑은 정보로 학습했으므로 비상업적 서비스에서만 씁니다.
- 비교 평가: `python scripts\14_eval_app_spike.py 경로\export_wine_v1.zip` (앱 카탈로그 기준, 맛 기반 vs SPiKE vs 섞은 식).

### 리뷰 (와인 상세 '리뷰' 탭)
- **설렘 사용자 리뷰**: 기록할 때 '리뷰로 공개'를 고른 노트만 보입니다 (`entries.is_public`). 이름은 앞 글자만(김**).
  기존 DB 는 앱을 켜면 칸이 자동으로 추가됩니다(기존 기록은 모두 비공개). 상세 화면의 '리뷰 쓰기'로 바로 쓸 수 있습니다.
- **평론가 리뷰**: `scripts/16_build_critic_reviews.py` 가 만든 WineEnthusiast 원문 (같은 와인으로 매칭된 것만), AI 키가 있으면 한국어 보기.
- **사용자 평점**: X-Wines 별점 기록 (글 없음).

### AI 연결 점검 (tools/check_ai.py)
라벨 인식이나 AI 소믈리에가 안 될 때 `python tools\check_ai.py 라벨사진.jpg` 로 키 → 패키지 → 모델 → 라벨 읽기 → 목록 매칭을
차례로 확인합니다. 앱 화면에도 실패 원인과 해결 방법이 함께 나옵니다. 모델은 `settings.LLM_MODELS` 순서로 시도합니다.

### 와인 소식 (lingering/news.py)
- **요즘 와인 이슈**: 네이버 뉴스 검색 API로 여러 검색어(`settings.NEWS_QUERIES`)의 최신 기사를 모아, 제목이 비슷한 기사를 묶고
  많이 보도된 이슈 10개(`NEWS_N`)를 보여 줍니다. 무관한 기사는 `NEWS_EXCLUDE`로 거릅니다. Claude 키가 있으면 후보 제목만 보내
  다시 고르고 한 줄 제목을 붙입니다. 3시간(`NEWS_TTL_SEC`)마다 새로 모읍니다. 키: secrets `[naver] client_id, client_secret`.
- **와인 매거진**: `settings.MAGAZINES`의 사이트 링크와, RSS가 있는 곳(지금은 Decanter)의 최신 글 제목. 본문은 가져오지 않습니다.
- PressReader 등 구독 서비스 잡지는 이용약관상 개인 열람용이라 가져오지 않습니다.

### 가격
- 네이버 쇼핑 검색 API가 2026-07-31 종료되어 자동 수집은 없습니다. 직접 조사한 가격을
  `data/source/price/manual_prices.csv`(item_id, price_krw, note)에 넣고 `python build_dataset.py` →
  `python lingering\tools\prepare_deploy.py` → 앱 재시작. 예전에 모아 둔 `naver_prices.csv`가 있으면 함께 씁니다.
- 가격이 없는 와인은 상세 화면에 '네이버 쇼핑에서 가격 찾아보기' 링크(검색 결과 페이지로 이동)가 나옵니다.
- 국내 가격이 없고 WineEnthusiast 리뷰가 **같은 와인**으로 매칭된 와인은 '해외 참고가'(≈₩)를 보여 줍니다.
  리뷰 당시 미국 가격(달러) × 오늘 환율이며, 1,000원 단위로 반올림합니다. 가격대 필터·가격 정렬에는 쓰지 않습니다.
  환율은 키 없는 공개 API(Frankfurter → ExchangeRate-API)에서 12시간마다 가져오고, 못 가져오면 `settings.FX_FALLBACK_USD_KRW`를 씁니다.
  고정하려면 `secrets.toml`에 `[fx]` `usd_krw = 1400`. 끄려면 `settings.SHOW_REF_PRICE = False`.

### 데이터셋 사용자 1명으로 플랫폼 재현 확인 (tools/replay_user.py)
사용자 한 명의 평점 기록을 시간순으로 나눠 앞부분을 '내 와인 기록'으로 앱에 넣고, 앱과 같은 코드로 추천한 뒤
뒷부분(실제로 나중에 마신 와인)을 맞히는지 봅니다. 앱 방식 · SPiKE 끈 앱 · fold-in 단독 · 모델 사용자 벡터 · 인기순을 함께 비교합니다.
SPiKE 추천 서버를 켜고 `SPIKE_KEY`를 둔 상태에서 실행합니다 ('SPiKE 끈 앱'은 `settings.SPIKE_ON`을 잠시 끄고 계산합니다).
```
python tools\replay_user.py 경로\export_wine_v1.zip --user USR_1355729 --create-account
python tools\replay_user.py 경로\export_wine_v1.zip --many 200
```
- 결과는 `data/app/replay_<user>.md`(모델팀에 보낼 보고서), `--many`는 `data/app/replay_many_<n>.csv`.
- `--create-account`: 앱 DB에 데모 계정(아이디·비밀번호 출력)을 만들어 화면으로도 확인. 확인 뒤 계정 삭제.
  기록마다 와인·별점·빈티지·날짜와, 테스트용으로 데이터셋 `interactions.jsonl`의 review 글(영어 설명문)을 노트로 넣습니다
  (`--no-review`로 끔). `--all-records`는 정답 와인까지 모두 넣는 화면 확인용입니다.
  아이디·비밀번호는 `--login 설렘_1 --password wine1234`처럼 정할 수 있습니다 (기본 demo_<사용자 id>, 무작위 비밀번호).
- 모델팀이 그 사용자의 test 와인을 알려 주면 `--test-items WINE_1,WINE_2`로 같은 정답을 씁니다.
- 한 명은 정답이 1~3개라 운에 크게 좌우됩니다. 결론은 `--many` 평균으로 냅니다.

### 맛 기반 규칙

- **비슷한 와인**: 고른 맛과의 거리(바디·산도·타닌·당도, 향) 70% + 평균 평점 20% + 평점 수 10%.
  입문자는 맛 거리 50% + 평점 15% + 평점 수 5% + **마시기 편함 25%** + 무난한 와인(`beginner_friendly`) 5%.
- **마시기 편함** (`easy_drinking`): 단맛이 조금 있고(당도 3 근처, 너무 달지 않게) 40%, 타닌이 부드러움 25%, 바디가 가볍거나 중간 20%, 도수가 낮음 15%.
  당도는 X-Wines에 없어서 전문가 리뷰에서 뽑은 값, 없으면 와인 타입 추정값(레드 1, 화이트·로제·스파클링 2, 디저트 5)을 씁니다.
- **랜덤 추천** (`random_pick`): 맛·별점 조건 없이 3개. 와인 종류·국가·산지를 고르면 그 안에서만, 안 고르면 전체에서 뽑습니다.
  입문자는 마시기 편한 와인일수록 뽑힐 확률이 커지는 가중 랜덤입니다(시험: 300회 평균 타닌 2.35 → 2.05, 화이트·로제·스파클링 비율 30% → 58%).
  '다시 뽑기'를 누르기 전까지는 다른 조건을 바꿔도 같은 순서로 뽑아서 화면이 계속 바뀌지 않습니다. 평점이 5건 미만인 와인은 뺍니다.
- **색다른 와인**: 취향과의 거리 50% + 평점 40% + 평점 수 10% (입문자는 여기에 마시기 편함 20%를 섞음). 5개가 국가·품종·타입이 겹치지 않도록 고르고, 무엇이 색다른지 이유를 붙입니다.
- **이 와인과 비슷한 와인**: 맛 50% + 같은 타입 15% + 품종 20% + 산지·생산자·향 15% (SPiKE가 있으면 위처럼 섞음).
- 평점이 5건 미만인 와인은 추천에서 뺍니다 (`settings.py`의 `MIN_RATINGS_FOR_REC`).
- 맛 점수는 X-Wines 값(바디·산도)을 먼저 쓰고, 없으면 WineEnthusiast에서 뽑은 값(타닌·당도 포함), 그것도 없으면 보통값(3)을 씁니다.

## 라벨 이미지

`data\source\xwines\labels\` 아래(하위 폴더 포함)의 jpg/png/webp 파일을 찾고, 파일 이름의 숫자를 와인 ID로 연결합니다.
이미지가 없는 와인은 타입 색의 병 그림이 나옵니다. 이미지가 하나도 안 나오면 파일 이름 규칙이 다른 것이니 몇 개를 알려 주세요.

## 지금의 한계

- '리뷰'는 X-Wines 평점 기록(사용자, 수준, 별점, 빈티지, 날짜)이고 글은 없습니다. 리뷰 글은 서비스를 열고 모으는 구조로 만들 예정입니다.
- 가격은 items_meta.csv의 `price_krw`가 있을 때만 표시합니다 (manual_prices.csv 등).
- 고른 추천 조건(맛·별점·산지)은 저장하지 않습니다. 브라우저를 새로 열면 초기화됩니다.

## 팀원과 Docker로 공유 (DB 컨테이너 + init.sql)

`docker compose up --build` 하나로 PostgreSQL 컨테이너와 앱이 함께 뜹니다. DB는 처음 뜰 때 `db/init.sql`(표)과
`db/02_trained_users.sql.gz`(SPiKE 학습 사용자 전원의 계정과 와인 기록)를 차례로 실행합니다.
각자 PC에 자기 DB가 생기는 방식이라 팀원이 남긴 기록은 서로 공유되지 않습니다.

**로그인 (학습 사용자)** — 아이디는 데이터셋 사용자 ID(예: `USR_1000004`), 비밀번호는 모든 계정이 `wine1234`입니다.
로그인하면 '내 와인 기록'에 그 사용자의 상호작용 이력(4.0점 이상 평점: 와인·별점·빈티지·평가한 날)이 모두 보입니다.
v1 기준 계정 9,821개, 기록 86,661개(1인당 3~51개). 예전 데모 계정 `설렘_1`은 없앴고, 같은 사용자의 전체 기록은 `USR_1355729`로 들어갑니다.
모든 계정이 같은 비밀번호라 해시(salt)도 하나를 같이 씁니다. 시연용 로컬 DB 전용이며, 실제 회원이 있는 DB에는 넣지 않습니다.

**02_trained_users.sql.gz 만들기** — 모델을 다시 학습해 사용자가 바뀌면 다시 만듭니다 (lingering 폴더).
```
python tools\export_trained_users_sql.py <interaction_meta.csv>        # wine_spike의 data\spike\meta 또는 모델팀 wine_v1\meta
python tools\export_trained_users_sql.py <interaction_meta.csv> --password 다른비밀번호
```
→ `lingering\db\02_trained_users.sql.gz`. 표(`init.sql`)는 그대로 두고 `tools\export_init_sql.py`로 만듭니다.

**실행 (lingering 폴더)**
```
python tools\prepare_deploy.py                   # (처음 한 번) 이미지에 넣을 와인 데이터 → deploy_data
docker compose up --build                         # → http://localhost:8301
docker compose down                               # 끄기 (DB 데이터는 남음)
docker compose down -v                            # DB까지 지우기 → 다음 up 때 초기 데이터로 새로 시작
```
- `init.sql`·`02_trained_users.sql.gz`는 DB 볼륨이 비어 있을 때만 실행됩니다. 바꿨으면 `down -v` 후 `up`.
- DB를 직접 보려면 DBeaver 등으로 `localhost:8302`, DB·사용자·비밀번호 모두 `seollem` (각자 PC 안에서만 쓰는 값).
- AI 기능: lingering 폴더의 `.env`에 `ANTHROPIC_API_KEY=...` (GitHub에 올라가지 않음).
- Google 로그인: 위 'Google 로그인 설정'대로 `.streamlit\secrets.toml`을 만들고 `docker compose restart app`.
  앱 컨테이너는 `.streamlit` 폴더를 그대로 연결해서 읽고, `.dockerignore`로 `secrets.toml`은 이미지에 넣지 않습니다.
  `redirect_uri`는 `http://localhost:8301/oauth2callback`(앱 주소의 포트 8301 기준, 로컬로 켜도 docker 로 켜도 8301)입니다.
- 팀원에게 줄 것: GitHub 저장소(코드 · `deploy_data` · 모델 · `db/init.sql` · `db/02_trained_users.sql.gz`)뿐입니다. 팀원은 `docker compose up --build`.
- 모두가 하나의 DB를 실시간으로 함께 쓰려면 app 의 `DATABASE_URL`을 Supabase 주소로 바꾸고 db 서비스를 빼면 됩니다.

## 배포 (1단계: Streamlit Community Cloud + PostgreSQL)

구성은 세 가지입니다.

| 역할 | 무엇으로 | 비고 |
|---|---|---|
| 앱(화면+추천) | Streamlit Community Cloud | GitHub 저장소에서 바로 실행. 무료 |
| 계정·기록 DB | PostgreSQL (Supabase 또는 Neon 무료 요금제) | 서버 파일은 재시작 때 사라질 수 있어 외부 DB 필요 |
| 와인 데이터 | 저장소 안 `deploy_data/` | `tools/prepare_deploy.py`로 필요한 파일만 묶음 |

DB 선택은 자동입니다. `DATABASE_URL` 환경 변수나 secrets의 `[database] url`이 있으면 PostgreSQL,
없으면 지금처럼 SQLite 파일을 씁니다. 코드는 같습니다 (`lingering/db.py`).

### 1. 배포용 데이터 묶기 (내 PC)

```
cd D:\wine_spike
.venv\Scripts\Activate.ps1
pip install -r lingering\requirements.txt
python lingering\tools\prepare_deploy.py
```

`lingering\deploy_data\`에 items_meta·vintage_meta·rating_mix(필요한 열만, 압축)와
추천 목록 와인의 라벨 이미지(가로 480px로 축소)만 복사됩니다. 마지막 줄에 전체 용량이 나옵니다.
앱은 `..\data`가 없으면 자동으로 `deploy_data`를 읽습니다. 데이터를 다시 빌드했다면 이 단계를 다시 실행합니다.

### 2. PostgreSQL 만들기 (Supabase 예)

1. supabase.com에서 새 프로젝트를 만듭니다. 지역은 Northeast Asia(Seoul)처럼 가까운 곳, DB 비밀번호는 따로 적어 둡니다.
2. 프로젝트 위쪽 **Connect**에서 **Session pooler** 주소를 복사합니다.
   `postgresql://postgres.<프로젝트ID>:<비밀번호>@aws-0-<지역>.pooler.supabase.com:5432/postgres`
   (Direct connection 주소는 IPv6 전용이라 Community Cloud에서 연결되지 않을 수 있습니다.)
3. 테이블은 앱이 처음 켜질 때 자동으로 만듭니다. 따로 SQL을 실행할 필요는 없습니다.
4. 내 PC의 기존 계정·기록을 옮기려면 (선택, 한 번만):
   ```
   python lingering\tools\migrate_to_postgres.py --url "postgresql://...위 주소..."
   ```
   비밀번호는 해시 그대로 옮겨지므로 기존 아이디·비밀번호로 로그인됩니다. 대상 DB가 비어 있을 때만 실행됩니다.

### 3. GitHub에 올리기

Community Cloud는 저장소 최상위에서 앱을 실행하고 `.streamlit/config.toml`도 최상위에서 찾습니다.
그래서 **lingering 폴더 자체를 저장소의 최상위**로 올립니다 (wine_spike 전체를 올리지 않음).

```
cd D:\wine_spike\lingering
git init
git add .
git commit -m "Lingering 첫 배포"
git branch -M main
git remote add origin https://github.com/<내계정>/lingering.git
git push -u origin main
```

`git status`에서 `secrets.toml`과 `*.db`가 목록에 없는지 확인합니다 (.gitignore에 포함).
`deploy_data/`는 올라가야 합니다.

### 4. Community Cloud에 배포

1. share.streamlit.io에 GitHub 계정으로 로그인 → **Create app** → 저장소 `lingering`, 브랜치 `main`, 파일 `app.py`.
2. 앱 주소(예: `lingering-wine`)를 정합니다 → `https://lingering-wine.streamlit.app`
3. **Advanced settings**에서 Python 3.12를 고르고, **Secrets** 칸에 아래를 붙여 넣습니다.
   ```toml
   [database]
   url = "postgresql://postgres.<프로젝트ID>:<비밀번호>@aws-0-<지역>.pooler.supabase.com:5432/postgres"

   [auth]
   redirect_uri = "https://lingering-wine.streamlit.app/oauth2callback"
   cookie_secret = "새로 만든 긴 무작위 문자열"
   client_id = "XXXXXXXX.apps.googleusercontent.com"
   client_secret = "GOCSPX-XXXXXXXX"
   server_metadata_url = "https://accounts.google.com/.well-known/openid-configuration"
   ```
4. **Deploy**를 누릅니다. 이후에는 `git push`만 하면 자동으로 다시 배포됩니다. Secrets는 앱 설정(Settings → Secrets)에서 고칩니다.

### 5. Google 로그인을 배포 주소에 연결

1. Google Cloud 콘솔 → Google 인증 플랫폼 → **클라이언트** → 기존 클라이언트를 열고,
   승인된 리디렉션 URI에 `https://lingering-wine.streamlit.app/oauth2callback`을 **추가**합니다 (localhost는 남겨 둬도 됨).
2. **브랜딩**에 앱 홈페이지(배포 주소)와 개인정보처리방침 주소를 넣습니다.
3. 테스트 사용자만 쓰게 할 때는 그대로 두고, 누구나 쓰게 하려면 **대상 → 앱 게시**를 누릅니다.
   이름·이메일·프로필만 받으므로 별도 앱 검수 없이 게시할 수 있습니다 (동의 화면에 앱 이름·로고를 보이려면 브랜드 인증 필요).

### 확인

- 배포 주소에서 아이디로 가입 → 기록 1개 저장 → 앱 설정에서 **Reboot** → 다시 로그인해 기록이 남아 있으면 DB 연결이 정상입니다.
- "계정·기록 DB에 연결하지 못했어요"가 나오면 Secrets의 `[database] url`(Session pooler 주소인지, 비밀번호에 `@ : /` 같은 문자가 있으면 URL 인코딩)과 Supabase 프로젝트가 일시 중지 상태인지 확인합니다.
- 무료 요금제 참고: Community Cloud 앱은 한동안 접속이 없으면 잠들고(다음 접속 때 깨어남), Supabase 무료 프로젝트도 오래 쓰지 않으면 일시 중지됩니다.

### 다른 서버에 올리기 (선택)

Google Cloud Run, Render 같은 곳에는 `Dockerfile`로 올립니다.

```
docker build -t lingering .
docker run -p 8080:8080 -e DATABASE_URL="postgresql://..." -v %cd%\.streamlit\secrets.toml:/app/.streamlit/secrets.toml lingering
```

- `[auth]`(Google 로그인)는 secrets.toml 파일로만 읽으므로, 서버의 비밀 저장소(Cloud Run이면 Secret Manager)에서
  `/app/.streamlit/secrets.toml` 경로로 마운트합니다. `redirect_uri`는 그 서버 주소로 바꿉니다.
- Streamlit은 접속마다 웹소켓 연결을 유지하므로 Cloud Run에서는 세션 어피니티(session affinity)를 켭니다.
