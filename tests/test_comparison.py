import pytest
from fastapi.testclient import TestClient

from folio.main import create_app
from folio.search import context_for


@pytest.fixture(scope="module")
def workspace(tmp_path_factory):
    app = create_app(tmp_path_factory.mktemp("compare") / "db", model="")
    with TestClient(app, headers={"X-Folio": "1"}) as client:
        examples = client.get("/api/workspace").json()["sources"]
        files = [
            ("First.txt", "The release date is June 12, 2027."),
            ("Second.txt", "The release date is July 3, 2027."),
            ("Other.txt", "The staff meet weekly."),
        ]
        uploaded = [
            client.post("/api/sources", files={"file": (name, text.encode())}).json()["id"]
            for name, text in files
        ]
        yield client, uploaded, [e["id"] for e in examples]


def test_comparison_matches_each_source(workspace):
    client, ids, _ = workspace
    turn = client.post("/api/ask", json={"scope": ids, "question": "Compare release dates"}).json()[
        "turn"
    ]
    assert turn["comparison"]
    assert turn["missing"] == ["Other.txt"]
    assert [item["source"]["id"] for item in turn["items"]] == ids[:2]
    assert "June 12" in turn["items"][0]["text"]
    assert "July 3" in turn["items"][1]["text"]


def test_comparison_limits(workspace):
    client, ids, examples = workspace
    response = client.post(
        "/api/ask", json={"scope": ids + examples, "question": "Compare selected sources"}
    )
    assert response.status_code == 422


def test_two_turn_context():
    turns = [
        {"scope": ["1"], "items": [{}], "question": q}
        for q in ("Unrelated topic", "When is the audit?", "Who leads it?")
    ]
    assert (
        context_for("What are their responsibilities?", ["1"], turns)
        == "When is the audit? Who leads it?"
    )
    assert not context_for("Who leads it?", ["2"], turns)
    assert not context_for("Where is Paris?", ["1"], turns)
    turns[-1]["items"] = []
    assert not context_for("Who leads it?", ["1"], turns)
