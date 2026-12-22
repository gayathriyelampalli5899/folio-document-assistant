import json

import httpx
import pytest
from fastapi.testclient import TestClient

from folio.answers import compose
from folio.ingest import InvalidDocument, passages
from folio.main import create_app


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    app = create_app(tmp_path_factory.mktemp("db") / "test.db", model="")
    with TestClient(app, headers={"X-Folio": "1"}) as c:
        yield c


@pytest.fixture
def scope(client):
    client.cookies.clear()
    return [s["id"] for s in client.get("/api/workspace").json()["sources"]]


def ask(client, scope, question, chat=None):
    return client.post("/api/ask", json={"question": question, "scope": scope, "chat": chat})


def test_followup_and_history(client, scope):
    first = ask(client, scope, "When is the first data quality review?").json()
    assert "March 15" in first["turn"]["items"][0]["text"]
    chat = first["chat"]
    second = ask(client, scope, "Who owns it?", chat).json()
    assert "Maya Chen" in second["turn"]["items"][0]["text"]
    assert client.get("/api/chats/" + chat).json() == [first["turn"], second["turn"]]
    client.delete("/api/chats/" + chat)
    assert client.get("/api/chats/" + chat).status_code == 404


def test_isolation_and_removal(client, scope):
    item = client.post(
        "/api/sources",
        files={"file": ("schedule.md", b"The Orion release is planned for July 15.")},
    ).json()
    file_id = item["id"]
    result = ask(client, [file_id], "When is the Orion release?").json()
    assert "July 15" in result["turn"]["items"][0]["text"]
    chat = result["chat"]
    cookie = client.cookies.get("folio")
    client.cookies.clear()
    assert client.get("/api/sources/" + file_id).status_code == 401
    client.get("/api/workspace")
    assert client.get("/api/sources/" + file_id).status_code == 404
    assert client.get("/api/chats/" + chat).status_code == 404
    assert ask(client, [file_id], "When?").status_code == 404
    client.delete("/api/sources/" + file_id)
    client.cookies.clear()
    client.cookies.set("folio", cookie)
    assert client.get("/api/sources/" + file_id).status_code == 200
    client.delete("/api/sources/" + file_id)
    assert client.get("/api/chats/" + chat).status_code == 404


def test_scope_and_validation(client, scope):
    result = ask(client, [scope[1]], "What is required for site activation?").json()
    assert result["turn"]["mode"] == "insufficient"
    assert ask(client, scope, "   ").status_code == 422
    assert ask(client, [], "Hello").status_code == 422
    assert client.post("/api/sources", files={"file": ("bad.pdf", b"not pdf")}).status_code == 422
    assert (
        client.post("/api/sources", files={"file": ("Study Timeline.txt", b"hello")}).status_code
        == 409
    )
    assert (
        client.post("/api/sources", files={"file": ("large.txt", b"x" * 5_400_000)}).status_code
        == 413
    )


@pytest.mark.parametrize(
    "name,data",
    [
        ("invalid.txt", b"\x00"),
        ("empty.txt", b" "),
        ("archive.zip", b"foo"),
        ("bad.docx", b"bad"),
        ("big.md", b"example\n" * 301),
    ],
)
def test_bad_file(name, data):
    with pytest.raises(InvalidDocument):
        passages(name, data)


def test_long_line_preserved():
    text = "x" * 3000
    rows = passages("test.md", text.encode())
    assert all(len(chunk) <= 420 and line == "Line 1" for line, chunk in rows)
    assert "".join(chunk for _, chunk in rows) == text


def test_heading_includes_list(client, scope):
    content = b"What to Submit\nGit repository with working source code\nSetup instructions"
    source = client.post("/api/sources", files={"file": ("brief.txt", content)}).json()
    turn = ask(client, [source["id"]], "What should I submit?").json()["turn"]
    assert any("Git repository" in item["text"] for item in turn["items"])


def test_summary_covers_all_samples(client, scope):
    turn = ask(client, scope, "Summarize the selected sources").json()["turn"]
    assert {item["source"]["id"] for item in turn["items"]} == set(scope)


def test_source_change_drops_previous_question(client, scope):
    chat = ask(client, scope, "When is the first data quality review?").json()["chat"]
    turn = ask(client, [scope[2]], "Who owns it?", chat).json()["turn"]
    assert all(item["source"]["id"] == scope[2] for item in turn["items"])
    assert "Maya Chen" not in json.dumps(turn)


@pytest.mark.parametrize(
    "number,evidence,expected", [(12, 1, "synthesis"), (13, 1, "fallback"), (12, 2, "fallback")]
)
def test_synthesis_validation(monkeypatch, number, evidence, expected):
    def model_call(url, **kwargs):
        assert kwargs["json"]["stream"] is False
        claims = [{"text": f"There are {number} sites.", "evidence": evidence}]
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={"message": {"content": json.dumps({"claims": claims})}},
        )

    monkeypatch.setattr(httpx, "post", model_call)
    result = compose("How many sites?", "", [{"text": "There are 12 sites."}], "test")
    assert result["mode"] == expected
    assert "12 sites" in result["items"][0]["text"]


def test_unavailable_model(monkeypatch):
    def unavailable(*args, **kwargs):
        raise httpx.ReadTimeout("timeout")

    monkeypatch.setattr(httpx, "post", unavailable)
    hit = {"text": "Document evidence"}
    assert compose("question", "", [hit], "test")["mode"] == "fallback"


def test_mandatory_conditions_survive_summarization(monkeypatch):
    def unexpected_call(*args, **kwargs):
        pytest.fail("Mandatory conditions must remain verbatim")

    monkeypatch.setattr(httpx, "post", unexpected_call)
    passage = (
        "Participants must be at least 18 years old, have a smartphone and give written consent."
    )
    result = compose("Who is eligible?", "", [{"text": passage}], "test")
    assert result["mode"] == "extractive"
    assert result["items"][0]["text"] == passage
