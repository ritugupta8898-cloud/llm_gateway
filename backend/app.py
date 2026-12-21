import os
import httpx
import json
import time
import uuid
from fastapi import FastAPI, Response, HTTPException
from dotenv import load_dotenv
from router import evaluate_hardness, select_model

load_dotenv()
app = FastAPI()
models = {
    "gemini": {
        "model_name": "gemini-3.5-flash-lite",
        "url": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
        "API": os.getenv("GEMINI_API_KEY")
    },
    "groq": {
        "model_name": "openai/gpt-oss-120b",
        "url": "https://api.groq.com/openai/v1/chat/completions",
        "API": os.getenv("GROQ_API_KEY")
    }
}
timeout = httpx.Timeout(connect=5.0, read=60.0, write=10.0, pool=5.0)
client = httpx.AsyncClient(timeout=timeout)


@app.post("/v1/chat/completions")
async def chat(body: dict, response: Response):
    model = body.get("model")
    if model == "auto":
        model = select_model(body)
    elif model not in models:
        raise HTTPException(status_code=400, detail="Selected Model not found in purse")

    names = list(models)
    target = model
    reordered = [target] + [name for name in names if name != target]
    last_error = None
    request_id = str(uuid.uuid4())
    start = time.perf_counter()
    requested_model = body.get("model")
    for idx, name in enumerate(reordered):
        if not models[name]["API"]:
            last_error = f"{name} missing API key"
            continue
        payload = {**body, "model": models[name]["model_name"]}
        try:
            resp = await client.post(
                models[name]["url"],
                headers={"Authorization": f"Bearer {models[name]['API']}"},
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()
            used_fallback = idx > 0
            latency_ms = round((time.perf_counter() - start) * 1000, 2)
            response.headers["X-Request-ID"] = request_id
            response.headers["X-Routed-Provider"] = name
            response.headers["X-Fallback-Used"] = str(used_fallback).lower()
            print(f"req={request_id} requested={requested_model} provider={name} fallback={used_fallback} latency_ms={latency_ms}")
            return data
        except httpx.TimeoutException:
            last_error = "timeout"
            continue
        except httpx.ConnectError:
            last_error = "connection error"
            continue
        except httpx.RequestError:
            last_error = "request error"
            continue
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 429 or e.response.status_code >= 500:
                last_error = e.response.status_code
                continue
            try:
                detail = e.response.json()
            except ValueError:
                detail = e.response.text
            raise HTTPException(status_code=e.response.status_code, detail=detail)
    raise HTTPException(
        status_code=502,
        detail=f"All upstream providers failed. Last error: {last_error}"
    )