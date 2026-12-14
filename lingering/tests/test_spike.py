"""lingering/spike.py: SPiKE scores from the fake MCP server, and None (taste only) when SPiKE cannot be used."""
import pytest

from conftest import BASE, CLOSED
from lingering import spike


@pytest.fixture(autouse=True)
def fresh_client(monkeypatch):
    monkeypatch.setattr(spike, "_mcp", spike.McpClient(BASE + "/mcp", "spk_wine_test", timeout=5))
    spike._norms.clear()


def test_history_scores_send_the_liked_wines_with_weights(fake):
    out = spike.history_scores({"A": 2.0, "B": 1.5, "C": 0.0}, ["X", "Y", "Z"])
    assert out.to_dict() == {"X": 1.0, "Y": 2.0, "Z": 3.0} and not spike.down()
    assert fake.calls[-1]["user_items"] == ["A", "B"] and fake.calls[-1]["user_item_weights"] == [2.0, 1.5]


def test_nothing_liked_asks_nothing(fake):
    assert spike.history_scores({"A": 0.0}, ["X"]) is None and fake.calls == []


def test_similar_scores_are_against_the_viewed_wine():
    assert spike.similar_scores("A", ["A", "B"]).to_dict() == {"A": 1.0, "B": 0.5}


def test_candidates_are_asked_a_thousand_at_a_time(fake):
    out = spike.similar_scores("W0", [f"W{k}" for k in range(2500)])
    assert len(out) == 2500 and [len(c["candidates"]) for c in fake.calls] == [1000, 1000, 500]


def test_nearest_liked_wine_by_cosine():
    best_id, best = spike.nearest_liked({"A": 2.0}, ["X", "Y"])
    assert set(best_id) == {"A"} and all(0 < c <= 1 for c in best)


@pytest.mark.parametrize("mode", ["down", "html"])
def test_spike_failing_gives_none_and_is_remembered(fake, mode):
    fake.mode = mode
    assert spike.history_scores({"A": 2.0}, ["X"]) is None and spike.down()
    fake.mode = "ok"
    assert spike.history_scores({"A": 2.0}, ["X"]) is not None and not spike.down()


def test_nothing_listening_is_down(monkeypatch):
    monkeypatch.setattr(spike, "_mcp", spike.McpClient(CLOSED + "/mcp", "k", timeout=2))
    assert spike.similar_scores("A", ["B"]) is None and spike.down()


def test_agent_down_is_spike_down():
    with pytest.raises(spike.SpikeDown):
        spike.AgentClient(CLOSED, "k", timeout=2).send("추천")


def test_percentiles_within_the_candidates():
    import pandas as pd
    assert spike.pct(pd.Series([1.0, 3.0, 2.0])).tolist() == [1 / 3, 1.0, 2 / 3]
