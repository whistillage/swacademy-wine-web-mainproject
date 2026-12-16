"""The whole site, headless (Streamlit AppTest): every screen opens without an error for a guest and for a member,
the member's records reach SPiKE, and when SPiKE is down the site says so and picks by taste. The safety net for
changing app.py's structure. Screens are opened the way the app's own buttons do it (session state)."""
import os

import pytest
from streamlit.testing.v1 import AppTest

from conftest import ROOT

APP = os.path.join(ROOT, "app.py")


def text(at) -> str:
    return "\n".join(str(m.value) for m in [*at.markdown, *at.caption, *at.info, *at.warning, *at.success,
                                            *at.error, *at.title, *at.header, *at.subheader])


def ok(at):
    assert not at.exception, [e.message for e in at.exception]
    return at


def run(**state):
    at = AppTest.from_file(APP, default_timeout=120)
    for k, v in state.items():
        at.session_state[k] = v
    return ok(at.run())


def test_the_home_screen_for_a_guest():
    page = text(run())
    assert "취향에 맞는 와인 5" in page and "시연용 연락처" in page


@pytest.mark.parametrize("view, expect", [("howto", "사용법"), ("guide", "와인에 대해"), ("policy", "개인정보"),
                                          ("news", "와인 소식"), ("chat", "도우미")])
def test_every_side_screen_opens(view, expect):
    assert expect in text(run(view=view))


def test_the_howto_screen_shows_its_pictures():
    """The pictures are found next to the code (a moved file once lost them silently: the text still showed)."""
    at = run(view="howto")
    assert len(at.get("image")) >= 6 and "그림 준비 중" not in text(at)


def test_a_wine_page_mixes_in_spike_similar_wines(items, fake):
    wid = items.index[0]
    page = text(run(item=wid))
    assert items.loc[wid, "wine_name"] in page and "이 와인과 비슷한 와인" in page
    assert any(c.get("viewing_item") == wid for c in fake.calls)
    assert "닿지 않아" not in page


def test_a_wine_page_when_spike_is_down(items, fake):
    fake.mode = "down"
    assert "맛·품종·산지로만 골랐어요" in text(run(item=items.index[0]))


def test_search_and_categories():
    at = run(page="검색", query="Pinot")
    assert "Pinot" in text(at)
    for cat in ("레드", "숨은 와인"):
        [b for b in at.button if b.label == cat][0].click().run()
        ok(at)


def test_a_member_with_records_gets_spike_mixed_in(member, fake):
    page = text(run(user=member, use_history=True))
    assert "내 기록 반영" in page and "닿지 않아" not in page
    assert any(c.get("user_items") for c in fake.calls)


def test_a_member_when_spike_is_down(member, fake):
    fake.mode = "down"
    assert "내 기록의 맛 취향으로만 골랐어요" in text(run(user=member, use_history=True))


def test_the_journal(member):
    at = run(user=member, view="journal")
    assert "내 와인 기록" in text(at) and "8개" in [m.value for m in at.metric]


def test_the_rule_chatbot_answers_without_claude():
    at = run(view="chat")
    at.chat_input[0].set_value("가볍고 달콤한 화이트 추천해 줘").run()
    ok(at)
    assert [b for b in at.button if b.label == "자세히"], "the rule chatbot shows wine cards"


def test_the_chat_opens_over_the_page_and_a_card_leads_to_the_wine(items):
    at = run()
    assert not at.chat_input
    at.button(key="chatfab_btn").click().run()
    assert at.chat_input and "취향에 맞는 와인 5" in text(ok(at)), "the home screen stays behind the window"
    at.chat_input[0].set_value("가볍고 달콤한 화이트 추천해 줘").run()
    [b for b in ok(at).button if b.label == "자세히"][0].click().run()
    assert at.session_state["item"] in items.index and not ok(at).chat_input, "the window folds, the wine page opens"
    at.button(key="pd_back_chat").click().run()
    assert at.chat_input and "가볍고 달콤한 화이트 추천해 줘" in text(ok(at)), "the talk is still there"
