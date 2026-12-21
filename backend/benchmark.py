import csv
import json
import os
import time
import httpx

BASE_URL = os.getenv("GATEWAY_URL", "http://127.0.0.1:8000")
OUT_JSON = "evaluation_results/benchmark.json"
OUT_CSV = "evaluation_results/benchmark.csv"

CASES = [
    {
        "name": "easy_auto",
        "payload": {
            "model": "auto",
            "max_tokens": 150,
            "messages": [{"role": "user", "content": "Reply with one short sentence defining HTTP."}],
        },
    },
    {
        "name": "hard_auto",
        "payload": {
            "model": "auto",
            "max_tokens": 300,
            "messages": [
                {
                    "role": "user",
                    "content": "Explain dynamic programming state space, transition cost, and edge cases for 0/1 knapsack with complexity trade-offs.",
                }
            ],
        },
    },
    {
        "name": "direct_gemini",
        "payload": {
            "model": "gemini",
            "max_tokens": 150,
            "messages": [{"role": "user", "content": "Give 2 bullet points on REST vs RPC."}],
        },
    },
    {
        "name": "direct_groq",
        "payload": {
            "model": "groq",
            "max_tokens": 150,
            "messages": [{"role": "user", "content": "Give 2 bullet points on REST vs RPC."}],
        },
    },
]


def run():
    os.makedirs("evaluation_results", exist_ok=True)
    rows = []

    with httpx.Client(timeout=90.0) as client:
        for case in CASES:
            t0 = time.perf_counter()
            status = None
            provider = ""
            fallback = ""
            req_id = ""
            completion_tokens = 0
            error = ""

            try:
                resp = client.post(f"{BASE_URL}/v1/chat/completions", json=case["payload"])
                status = resp.status_code
                provider = resp.headers.get("X-Routed-Provider", "")
                fallback = resp.headers.get("X-Fallback-Used", "")
                req_id = resp.headers.get("X-Request-ID", "")
                body = resp.json()
                if resp.is_success:
                    usage = body.get("usage", {})
                    completion_tokens = usage.get("completion_tokens", 0)
                else:
                    error = str(body.get("detail", body))[:200]
            except Exception as exc:
                error = str(exc)[:200]

            latency_ms = round((time.perf_counter() - t0) * 1000, 2)
            row = {
                "case": case["name"],
                "requested_model": case["payload"]["model"],
                "status": status,
                "provider": provider,
                "fallback_used": fallback,
                "latency_ms": latency_ms,
                "completion_tokens": completion_tokens,
                "request_id": req_id,
                "error": error,
            }
            rows.append(row)
            print(
                f"{row['case']:14} status={row['status']} provider={row['provider']:6} "
                f"fallback={row['fallback_used']:5} latency_ms={row['latency_ms']} "
                f"tokens={row['completion_tokens']}"
            )

    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(rows, f, indent=2)

    fieldnames = list(rows[0].keys()) if rows else []
    with open(OUT_CSV, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    run()