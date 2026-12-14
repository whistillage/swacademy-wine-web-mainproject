"""설렘 도우미(챗봇).

하는 일
  1) 사용법 안내 (content.FAQ)
  2) 와인 지식 답변 (content.GLOSSARY)
  3) 말로 하는 와인 추천·검색: 문장에서 와인 종류·국가·음식·맛·향·가격을 읽어 앱의 추천/검색 함수로 고른다
  4) 운영자 문의 연결

Claude API 키가 있으면 agent.py 의 AI 소믈리에(도구를 쓰는 에이전트)가 먼저 답하고,
키가 없거나 실패하면 이 파일의 규칙 기반 답변으로 돌아간다. 어느 경우든 와인 목록은 앱 데이터에서만 고른다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import pandas as pd

from lingering.content import FAQ, GLOSSARY, GLOSSARY_ALIASES, HELP_INTRO
from lingering.data import COUNTRY_KO, TYPE_KO
from lingering.personal import NOTE_AROMA, NOTE_TASTE
from lingering.recommender import EASY_TASTES, Preference, recommend, search, similar_to
from lingering.settings import BRAND, LEVELS

TYPE_WORDS = {"레드": r"레드|적포도|red", "화이트": r"화이트|백포도|white", "로제": r"로제|rose|rosé",
              "스파클링": r"스파클링|샴페인|프로세코|카바|탄산|sparkling", "디저트": r"디저트 ?와인|스위트 ?와인|아이스 ?와인",
              "포트": r"포트 ?와인|포트"}
# 한국어 음식 → X-Wines 의 어울리는 음식 이름 (부분 일치)
FOOD_WORDS = {
    r"소고기|스테이크|갈비|불고기|쇠고기": ["Beef"], r"양고기|램": ["Lamb"], r"돼지|삼겹|족발|보쌈": ["Pork"],
    r"닭|치킨|오리|가금": ["Poultry"], r"생선|회|초밥|스시": ["Fish"], r"해산물|조개|굴|새우|랍스터|게|홍합": ["Shellfish"],
    r"치즈": ["Cheese"], r"파스타|스파게티": ["Pasta"], r"피자": ["Pizza"], r"매운|떡볶이|마라|커리|카레": ["Spicy"],
    r"디저트|케이크|과자|빵": ["Dessert", "Cake"], r"초콜릿": ["Chocolate"], r"버섯": ["Mushroom"],
    r"샐러드|채식|야채|채소": ["Vegetarian"], r"햄|살라미|하몽|육포": ["Cured Meat"], r"과일": ["Fruit"],
    r"사냥|사슴|멧돼지": ["Game"], r"구이|바베큐|bbq": ["Grilled"], r"안주|핑거|애피타이저|전채": ["Appetizer", "Snack"],
}
FOOD_KO = {r"소고기|스테이크|갈비|불고기|쇠고기": "소고기", r"양고기|램": "양고기", r"돼지|삼겹|족발|보쌈": "돼지고기",
           r"닭|치킨|오리|가금": "닭·오리", r"생선|회|초밥|스시": "생선", r"해산물|조개|굴|새우|랍스터|게|홍합": "해산물",
           r"치즈": "치즈", r"파스타|스파게티": "파스타", r"피자": "피자", r"매운|떡볶이|마라|커리|카레": "매운 음식",
           r"디저트|케이크|과자|빵": "디저트", r"초콜릿": "초콜릿", r"버섯": "버섯", r"샐러드|채식|야채|채소": "채소",
           r"햄|살라미|하몽|육포": "햄·살라미", r"과일": "과일", r"사냥|사슴|멧돼지": "사냥 고기", r"구이|바베큐|bbq": "구이",
           r"안주|핑거|애피타이저|전채": "가벼운 안주"}
COUNTRY_FROM_KO = {ko: en for en, ko in COUNTRY_KO.items()}
# 한국어 품종 이름 → 데이터의 영문 품종 이름 조각
GRAPE_WORDS = {
    r"모스카토|머스캣|moscato|muscat": "Muscat|Moscato", r"리슬링": "Riesling", r"피노 ?누아": "Pinot Noir",
    r"카베르네|까베르네": "Cabernet Sauvignon", r"메를로|멀롯": "Merlot", r"샤르도네|샤도네이": "Chardonnay",
    r"소비뇽 ?블랑": "Sauvignon Blanc", r"시라|쉬라즈": "Syrah|Shiraz", r"말벡": "Malbec", r"산지오베제": "Sangiovese",
    r"네비올로": "Nebbiolo", r"템프라니요": "Tempranillo", r"진판델": "Zinfandel", r"그르나슈|가르나차": "Grenache|Garnacha",
    r"피노 ?그리|피노 ?그리지오": "Pinot Gris|Pinot Grigio", r"게뷔르츠|게부르츠": "Gewürztraminer",
    r"카르메네르": "Carmenère|Carmenere", r"프로세코|글레라": "Glera",
}


def josa(word: str, pair: str = "와과") -> str:
    """받침 유무로 '와/과' 고르기."""
    if not word:
        return pair[0]
    c = ord(word[-1]) - 0xAC00
    return pair[1] if 0 <= c <= 11171 and c % 28 else pair[0]
WANT = r"추천|골라|찾아|어울리|마실|마시고|있어\?|있나|알려 ?줘|뭐가 ?좋|어떤 ?와인|와인 ?좀|줘$|주세요"
QUESTION = r"뭐야|뭐예요|뭔가요|무엇|뜻|란\?|이란|차이|어떻게 ?(달라|다른)|왜|설명"
HOWTO = r"어떻게|방법|어디서|어디에|안 ?돼|안돼|못 ?하|사용법|쓰는 ?법|도움말|help|기능"
CONTACT = r"문의|제안|건의|운영자|연락|버그|오류|에러|신고|불편|개선|요청 ?사항|피드백"
DIM_WORDS_KO = {"body": "바디", "acidity": "산도", "tannin": "타닌", "sweetness": "당도"}


@dataclass
class Reply:
    text: str
    wine_ids: list[str] = field(default_factory=list)
    show_contact: bool = False
    source: str = "rule"   # rule | llm
    reasons: dict = field(default_factory=dict)      # 와인 id -> SPiKE 추천 이유 (ask_spike 로 받은 카드만)
    summary: str | None = None                       # SPiKE 이유 요약


@dataclass
class Ask:
    """문장에서 읽어 낸 와인 조건."""
    types: list[str] = field(default_factory=list)
    country: str | None = None
    foods: list[str] = field(default_factory=list)       # X-Wines 음식 이름 조각
    food_ko: list[str] = field(default_factory=list)
    targets: dict[str, float] = field(default_factory=dict)
    aromas: set[str] = field(default_factory=set)
    max_price: int | None = None
    easy: bool = False
    like_wine: str | None = None                        # "○○ 같은 와인"
    grapes: list[str] = field(default_factory=list)      # 영문 품종 정규식 조각
    grape_ko: list[str] = field(default_factory=list)
    query: str = ""

    def empty(self) -> bool:
        return not (self.types or self.country or self.foods or self.targets or self.aromas
                    or self.max_price or self.easy or self.like_wine or self.grapes)

    def describe(self) -> str:
        bits = list(self.grape_ko) + list(self.types)
        if self.country:
            bits.append(COUNTRY_KO.get(self.country, self.country))
        if self.food_ko:
            f = "·".join(self.food_ko)
            bits.append(f + josa(f) + " 어울리는")
        for k, v in self.targets.items():
            bits.append(f"{DIM_WORDS_KO[k]} {'높은' if v >= 3.5 else '낮은'}")
        if self.max_price:
            bits.append(f"{self.max_price // 10000}만 원 이하")
        if self.easy:
            bits.append("마시기 편한")
        return " · ".join(bits)


def parse(text: str) -> Ask:
    t = text.lower()
    a = Ask(query=text)
    a.types = [k for k, pat in TYPE_WORDS.items() if re.search(pat, t)]
    if "포트" in a.types and re.search(r"리포트|서포트|포트폴리오", t):
        a.types.remove("포트")
    for ko, en in sorted(COUNTRY_FROM_KO.items(), key=lambda x: -len(x[0])):
        if ko and ko in text:
            a.country = en
            break
    for pat, foods in FOOD_WORDS.items():
        if re.search(pat, t):
            a.foods += foods
            a.food_ko.append(FOOD_KO[pat])
    for dim, val, pat in NOTE_TASTE:
        if re.search(pat, text) and dim not in a.targets:
            a.targets[dim] = val
    for code, pat in NOTE_AROMA.items():
        if re.search(pat, text):
            a.aromas.add(code)
    for label, spec in EASY_TASTES.items():   # 버튼 이름 그대로 쓴 경우
        if label in text:
            for k, v in spec.items():
                if k == "aromas":
                    a.aromas |= v
                else:
                    a.targets.setdefault(k, v)
    m = re.search(r"(\d+)\s*만\s*원?\s*(이하|이내|미만|아래|까지)?", text)
    if m:
        a.max_price = int(m.group(1)) * 10000
    for pat, en in GRAPE_WORDS.items():
        m2 = re.search(pat, t)
        if m2:
            a.grapes.append(en)
            a.grape_ko.append(m2.group(0))
    a.easy = bool(re.search(r"마시기 ?(편|쉬)|입문|처음|초보|부담 ?없", text))
    m = re.search(r"[\"'“‘]?([\w가-힣 .'’-]{2,40}?)[\"'”’]?\s*(같은|비슷한|닮은)", text)
    if m:
        a.like_wine = m.group(1).strip()
    return a


def _glossary_answer(text: str) -> str | None:
    hits = []
    for name, pat in GLOSSARY_ALIASES.items():
        if re.search(pat, text, flags=re.I):
            hits.append(name)
    if not hits:
        for _, name, _ in GLOSSARY:
            if name.split(" (")[0] in text:
                hits.append(name)
    if not hits:
        return None
    desc = {name: d for _, name, d in GLOSSARY}
    seen, out = set(), []
    for h in hits:
        if h in desc and h not in seen:
            seen.add(h)
            out.append(f"**{h}**: {desc[h]}")
        if len(out) == 3:
            break
    return "\n\n".join(out) + "\n\n더 많은 내용은 맨 위 줄 **와인 가이드**에서 볼 수 있어요." if out else None


def _faq_answer(text: str) -> str | None:
    for pat, title, ans in FAQ:
        if re.search(pat, text, flags=re.I):
            return f"**{title}**\n\n{ans}"
    return None


def pick_wines(ask: Ask, items: pd.DataFrame, beginner: bool, exclude: set[str], history=None,
               n: int = 5) -> tuple[pd.DataFrame, list[str], str | None]:
    """조건으로 앱 데이터에서 와인을 고른다. 반환: (추천 표, 조건을 푼 안내 문장들, '비슷한 와인'의 기준 와인 id)"""
    if ask.like_wine:
        hit = search(items, ask.like_wine, n=1)
        if not hit.empty:
            base = hit.index[0]
            return similar_to(items, base, n=n), [], base
    pool, notes = condition_pool(ask, items)
    p = Preference(types=ask.types, targets=dict(ask.targets), aromas=set(ask.aromas), country=ask.country,
                   beginner=beginner or ask.easy)
    recs = recommend(items, p, "similar", n=n, exclude=exclude, history=history, candidates=pool)
    if recs.empty and (ask.country or ask.types):
        notes.append("조건이 좁아 국가·종류 조건을 풀어서 골랐어요.")
        p = Preference(targets=dict(ask.targets), aromas=set(ask.aromas), beginner=beginner or ask.easy)
        recs = recommend(items, p, "similar", n=n, exclude=exclude, history=history, candidates=pool)
    return recs, notes, None


def condition_pool(ask: Ask, items: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """품종·음식·가격 조건으로 후보를 좁힌다 (맞는 와인이 너무 적으면 그 조건은 풀고 안내 문장을 남긴다).
    종류·국가·맛은 recommend()가 거르거나 점수로 쓴다."""
    pool = items
    notes = []
    if ask.grapes:
        pat = "|".join(ask.grapes)
        sub = pool[pool["grapes_list"].map(lambda gs: any(re.search(pat, g, flags=re.I) for g in (gs or [])))]
        if len(sub):
            pool = sub
        else:
            notes.append("그 품종의 와인이 목록에 없어 품종 조건은 빼고 골랐어요.")
    if ask.foods:
        pat = "|".join(re.escape(f) for f in ask.foods)
        sub = pool[pool["foods_list"].map(lambda fs: any(re.search(pat, f, flags=re.I) for f in (fs or [])))]
        if len(sub) >= 3:
            pool = sub
        else:
            notes.append("그 음식과 맞는 와인 정보가 적어 음식 조건은 빼고 골랐어요.")
    if ask.max_price:
        sub = pool[pool["price_krw"].notna() & (pool["price_krw"] <= ask.max_price)] if "price_krw" in pool else pool.iloc[0:0]
        if len(sub) >= 1:
            pool = sub
        else:
            notes.append("가격 정보가 있는 와인 중에는 조건에 맞는 게 없어 가격 조건은 빼고 골랐어요.")
    return pool, notes


def wine_reply(ask: Ask, items: pd.DataFrame, beginner: bool, exclude: set[str], history=None, n: int = 5) -> Reply:
    recs, notes, base = pick_wines(ask, items, beginner, exclude, history, n)
    if base is not None:
        return Reply(f"**{items.at[base, 'wine_name']}**와 비슷한 와인이에요.", recs.index.tolist())
    if recs.empty:
        return Reply("조건에 맞는 와인을 찾지 못했어요. 조건을 조금 바꿔서 다시 물어봐 주세요.")
    desc = ask.describe()
    head = f"{desc} 와인으로 골라 봤어요." if desc else "취향에 맞을 만한 와인을 골라 봤어요."
    return Reply(head + ("\n\n" + " ".join(notes) if notes else "")
                 + "\n\n카드의 **자세히**로 맛과 리뷰를 확인해 보세요.", recs.index.tolist())


def rule_reply(text: str, items: pd.DataFrame, beginner: bool, exclude: set[str], history=None) -> Reply:
    t = text.strip()
    if not t:
        return Reply(HELP_INTRO)
    if re.search(r"^(안녕|하이|hi|hello|헬로|도와|도움)", t, flags=re.I) and len(t) < 15:
        return Reply(HELP_INTRO)
    if re.search(CONTACT, t):
        return Reply("의견 고마워요. 아래 **운영자에게 문의하기** 양식으로 보내 주시면 운영자가 확인하고 답변드려요.", show_contact=True)
    ask = parse(t)
    if re.search(r"라벨|사진|카메라", t):   # 라벨 사진 기능 안내
        f = _faq_answer("라벨 사진")
        if f is not None:
            return Reply(f)
    if re.search(r"찾아|검색", t) and not ask.grapes and not re.search(HOWTO, t):   # 이름으로 찾기
        q = re.sub(r"찾아 ?(줘|주세요)?|검색(해 ?줘)?|와인|있어\??", " ", t).strip()
        hits = search(items, q, n=5) if q else items.iloc[0:0]
        if not hits.empty:
            return Reply(f"'{q}'(으)로 찾은 와인이에요.", hits.index.tolist())
    wants_wine = bool(re.search(WANT, t)) and not re.search(HOWTO, t)
    if re.search(QUESTION, t) and not wants_wine:
        g = _glossary_answer(t)
        if g:
            return Reply(g)
    if re.search(HOWTO, t) or (not wants_wine and ask.empty()):
        f = _faq_answer(t)
        if f:
            return Reply(f)
    if wants_wine or not ask.empty():
        return wine_reply(ask, items, beginner, exclude, history)
    hits = search(items, re.sub(r"찾아 ?줘|검색|해 ?줘|와인|있어\??", " ", t).strip() or t, n=5)
    if not hits.empty:
        return Reply("이런 와인을 찾았어요.", hits.index.tolist())
    g = _glossary_answer(t)
    if g:
        return Reply(g)
    return Reply("제가 잘 이해하지 못했어요. 이렇게 물어봐 주세요.\n\n" + HELP_INTRO.split("\n\n", 1)[1])


def reply(text: str, chat: list[dict], items: pd.DataFrame, beginner: bool, exclude: set[str], history=None,
          entries: pd.DataFrame | None = None, user: dict | None = None) -> Reply:
    """AI 소믈리에(도구를 쓰는 Claude 에이전트, 취향 추천은 SPiKE 추천 에이전트에 A2A로) → 안 되면 규칙 기반."""
    from lingering import agent
    r = agent.sommelier(text, chat, items, beginner, exclude, history, entries, user)
    return r if r is not None else rule_reply(text, items, beginner, exclude, history)
