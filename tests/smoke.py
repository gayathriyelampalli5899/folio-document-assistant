"""HTTP smoke test against the running application, including Docker."""

import httpx

with httpx.Client(base_url="http://127.0.0.1:8000", headers={"X-Folio": "1"}, timeout=60) as client:
    assert "Folio" in client.get("/").raise_for_status().text
    scope = [s["id"] for s in client.get("/api/workspace").raise_for_status().json()["sources"]]
    turn = (
        client.post("/api/ask", json={"scope": scope, "question": "When does enrollment close?"})
        .raise_for_status()
        .json()["turn"]
    )
    assert turn["mode"] == "synthesis", turn
    assert "April 30" in turn["items"][0]["text"], turn
    assert turn["items"][0]["source"]["location"] == "Line 5"
    requirements = (
        client.post(
            "/api/ask", json={"scope": scope, "question": "Who can take part in the study?"}
        )
        .raise_for_status()
        .json()["turn"]
    )
    assert requirements["mode"] == "extractive"
    assert all(
        term in requirements["items"][0]["text"]
        for term in ("18 years", "smartphone", "written consent")
    )
    print("HTTP, synthesis, mandatory conditions and citation checks passed")
