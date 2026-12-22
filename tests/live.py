"""Run the evaluation corpus against a live service. Useful when changing model or prompt."""

import httpx

from .test_retrieval import CASES


def main():
    with httpx.Client(
        base_url="http://127.0.0.1:8000", headers={"X-Folio": "1"}, timeout=60, trust_env=False
    ) as client:
        scope = [f["id"] for f in client.get("/api/workspace").raise_for_status().json()["sources"]]
        failures = []
        for question, name, where, keyword in CASES:
            turn = (
                client.post("/api/ask", json={"question": question, "scope": scope})
                .raise_for_status()
                .json()["turn"]
            )
            items = turn["items"]
            if not name:
                ok = turn["mode"] == "insufficient" and not items
            else:
                ok = any(
                    item["source"]["name"] == name
                    and item["source"]["location"] == where
                    and keyword.lower() in item["text"].lower()
                    for item in items
                )
                if keyword == "18 years":
                    ok = ok and all(
                        term in items[0]["text"] for term in ("smartphone", "written consent")
                    )
            if not ok:
                failures.append(question)
            print("PASS" if ok else "REVIEW", turn["mode"], question, flush=True)
        if failures:
            raise SystemExit(f"Review {len(failures)} answer(s): {failures}")


if __name__ == "__main__":
    main()
