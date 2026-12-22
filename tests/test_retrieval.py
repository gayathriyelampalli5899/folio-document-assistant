"""Small labeled evaluation against the actual quantized models and parser output."""

import pytest
from fastapi.testclient import TestClient

from folio.main import create_app

CASES = [
    (
        "What are the main study objectives?",
        "Study Protocol.pdf",
        "Page 1",
        "weekly digital journals",
    ),
    ("When does enrollment close?", "Study Timeline.txt", "Line 5", "April 30"),
    (
        "What’s required for site activation?",
        "Site Checklist.docx",
        "Paragraph 2",
        "ethics approval",
    ),
    (
        "Who signs off on the activation packet?",
        "Site Checklist.docx",
        "Paragraph 4",
        "Alex Morgan",
    ),
    ("Who can take part in the study?", "Study Protocol.pdf", "Page 2", "18 years"),
    ("How many participants are planned?", "Study Timeline.txt", "Line 5", "240"),
    ("When is the final report due?", "Study Timeline.txt", "Line 9", "July 9"),
    ("Which cities are part of the pilot?", "Study Timeline.txt", "Line 3", "Austin"),
    ("What is the study budget?", None, None, None),
    ("Who sponsors this study?", None, None, None),
    ("What is the capital of Japan?", None, None, None),
    ("What is the protocol cost?", None, None, None),
]


@pytest.fixture(scope="module")
def benchmark(tmp_path_factory):
    app = create_app(tmp_path_factory.mktemp("eval") / "eval.db", model="")
    with TestClient(app, headers={"X-Folio": "1"}) as client:
        scope = [s["id"] for s in client.get("/api/workspace").json()["sources"]]
        yield client, scope


@pytest.mark.parametrize("question,file,where,fact", CASES, ids=[q for q, *_ in CASES])
def test_evidence(benchmark, question, file, where, fact):
    client, scope = benchmark
    result = client.post("/api/ask", json={"scope": scope, "question": question}).json()["turn"]
    if not file:
        assert result["mode"] == "insufficient" and result["items"] == []
        return
    top = result["items"][0]
    source = top["source"]
    assert (source["name"], source["location"]) == (file, where)
    assert fact in top["text"]
    if fact == "18 years":
        assert "smartphone" in top["text"] and "written consent" in top["text"]
    rows = client.get("/api/sources/" + source["id"]).json()["chunks"]
    assert rows[source["index"]] == [where, source["text"]]
    assert top["text"] in source["text"]
