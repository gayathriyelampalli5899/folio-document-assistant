"""In-process smoke benchmark. Includes SQLite persistence, excludes network and startup."""

import statistics
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi.testclient import TestClient

from folio.main import create_app

QUESTIONS = [
    "When does enrollment close?",
    "What is required for site activation?",
    "Which cities are part of the pilot?",
    "When is the final report due?",
]


def benchmark():
    with tempfile.TemporaryDirectory() as temp:
        with TestClient(
            create_app(Path(temp) / "load.db", model=""), headers={"X-Folio": "1"}
        ) as client:
            scope = [item["id"] for item in client.get("/api/workspace").json()["sources"]]

            def ask(i):
                start = time.perf_counter()
                response = client.post(
                    "/api/ask", json={"scope": scope, "question": QUESTIONS[i % len(QUESTIONS)]}
                )
                assert response.status_code == 200 and response.json()["turn"]["items"]
                return 1000 * (time.perf_counter() - start)

            ask(0)
            for concurrency in (1, 4):
                with ThreadPoolExecutor(max_workers=concurrency) as executor:
                    start = time.perf_counter()
                    timings = list(executor.map(ask, range(40)))
                    elapsed = time.perf_counter() - start
                print(
                    f"{concurrency} client(s) | {len(timings) / elapsed:.1f} requests/s | "
                    f"median {statistics.median(timings):.0f} ms | p95 {sorted(timings)[37]:.0f} ms"
                )


if __name__ == "__main__":
    benchmark()
