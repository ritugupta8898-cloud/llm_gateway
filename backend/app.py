
import os
import math
import httpx
import logging
import time
from contextlib import asynccontextmanager
from fastapi.responses import StreamingResponse
from fastapi import FastAPI, Response, HTTPException,Depends
from dotenv import load_dotenv
from starlette.background import BackgroundTask
from .middlewear import Middleware
from .router import select_model
from .logger_config import setup_logging
from .auth import require_api_key
from .rate_limit import limiter


load_dotenv()
setup_logging(os.getenv("LOG_LEVEL", "INFO"))
logger = logging.getLogger("gateway")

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


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info(
        "gateway_started",
        extra={"props": {"providers": list(models.keys())}}
    )
    yield
    await client.aclose()
    logger.info("gateway_stopped")


app = FastAPI(lifespan=lifespan)
app.add_middleware(Middleware)
async def stream_response(provider: str, body: dict, idx: int, start: float, requested_model: str):
    cfg = models[provider]
    req = client.build_request(
        "POST",
        cfg["url"],
        headers={"Authorization": f"Bearer {cfg['API']}"},
        json={**body, "model": cfg["model_name"], "stream": True},
    )
    resp = await client.send(req, stream=True)
    if resp.status_code != 200:
        await resp.aread()
        try:
            resp.raise_for_status()
        except httpx.HTTPStatusError as e:
            e.provider = provider
            e.is_stream = True
            raise
        finally:
            await resp.aclose()

    async def _iter_bytes():
        try:
            async for chunk in resp.aiter_bytes():
                yield chunk
        except httpx.HTTPError as e:
            logger.warning(
                "stream_interrupted",
                extra={"props": {"provider": provider, "reason": type(e).__name__}},
            )
            raise
        finally:
            await resp.aclose()
            logger.info(
                "chat_completion_stream_succeeded",
                extra={
                    "props": {
                        "requested_model": requested_model,
                        "provider": provider,
                        "upstream_model": cfg["model_name"],
                        "fallback": idx > 0,
                        "latency_ms": round((time.perf_counter() - start) * 1000, 2),
                    }
                },
            )

    return StreamingResponse(
        _iter_bytes(),
        media_type="text/event-stream",
        headers={
            "X-Routed-Provider": provider,
            "X-Fallback-Used": str(idx > 0).lower(),
        },
    )
@app.post("/v1/chat/completions")
async def chat(body: dict, response: Response, authenticated: bool = Depends(require_api_key) ,allowed : bool = Depends(limiter.requested) ):
    if not allowed :
        logger.warning(
                "Too many requests",
            )
        wait_time = math.ceil((1-limiter.curr_capacity)/limiter.refill_rate)
        raise HTTPException(
                status_code=429,
                detail="Too many requests,wait a few seconds and try again",
                headers={"Retry-After": str(wait_time)}
                        )
    model = body.get("model")
 
    if model == "auto":
        model = select_model(body)
        logger.info(
            "model_auto_selected",
            extra={"props": {"selected_provider": model}}
        )

    elif model not in models:
        logger.warning(
            "invalid_model_requested",
            extra={"props": {"requested_model": body.get("model")}}
        )
        raise HTTPException(
            status_code=400,
            detail="Selected Model not found in purse"
        )

    # reordering the models
    names = list(models)
    target = model
    reordered = [target] + [name for name in names if name != target]

    last_error = None
    
    start = time.perf_counter()

    requested_model = body.get("model")

    for idx, name in enumerate(reordered):

        if not models[name]["API"]:
            logger.warning(
                "provider_skipped_missing_key",
                extra={"props": {"provider": name}}
            )
            last_error = f"{name} missing API key"
            continue

        payload = {**body, "model": models[name]["model_name"]}

        try:
            if body.get("stream"):
                return await stream_response(name, body, idx, start, requested_model)
            
            resp = await client.post(
                models[name]["url"],
                headers={"Authorization": f"Bearer {models[name]['API']}"},
                json=payload,
            )
            try:
                resp.raise_for_status()
            except httpx.HTTPStatusError as e:
                e.provider = name
                e.is_stream = False
                raise
            data = resp.json()

            used_fallback = idx > 0
            latency_ms = round((time.perf_counter() - start) * 1000, 2)

            
            response.headers["X-Routed-Provider"] = name
            response.headers["X-Fallback-Used"] = str(used_fallback).lower()

            logger.info(
                "chat_completion_succeeded",
                extra={
                    "props": {
                        "requested_model": requested_model,
                        "provider": name,
                        "upstream_model": models[name]["model_name"],
                        "fallback": used_fallback,
                        "latency_ms": latency_ms,
                        "tokens": data.get("usage", {}),
                    }
                },
            )

            return data

        except httpx.TimeoutException as e:
            last_error = "timeout"

            logger.warning(
                "provider_attempt_failed",
                extra={
                    "props": {
                        "provider": name,
                        "reason": "timeout",
                        "attempt": idx + 1
                    }
                },
            )
            continue
        except ValueError:
                last_error = "Value Error"
                logger.warning(
                    "provider_attempt_failed",
                    extra={
                        "props": {
                            "provider": name,
                            "reason": "Value Error",
                            "attempt": idx + 1
                        }
                    },
                    )
                continue    
        except httpx.ConnectError:
            last_error = "connection error"

            logger.warning(
                "provider_attempt_failed",
                extra={
                    "props": {
                        "provider": name,
                        "reason": "connect_error",
                        "attempt": idx + 1
                    }
                },
            )
            continue

        except httpx.RequestError as e:
            last_error = "request error"

            logger.warning(
                "provider_attempt_failed",
                extra={
                    "props": {
                        "provider": name,
                        "reason": type(e).__name__,
                        "attempt": idx + 1
                    }
                },
            )
            continue

        except httpx.HTTPStatusError as e:
            provider = getattr(e,"provider",name)
            is_stream = getattr(e,"is_stream",False)
            if e.response.status_code == 429 or e.response.status_code >= 500:
                last_error = e.response.status_code

                logger.warning(
                    "provider_attempt_failed",
                    extra={
                        "props": {
                            "provider": provider,
                            "stream": is_stream,
                            "status_code": e.response.status_code,
                            "attempt": idx + 1
                        }
                    },
                )
                continue

            try:
                detail = e.response.json()
            except ValueError:
                detail = e.response.text

            logger.error(
                "provider_client_error",
                extra={
                    "props": {
                        "provider": provider,
                        "stream": is_stream,
                        "status_code": e.response.status_code,
                        "detail": detail
                    }
                },
            )

            raise HTTPException(
                status_code=e.response.status_code,
                detail=detail
            )

    logger.error(
        "all_providers_failed",
        extra={
            "props": {
                "requested_model": requested_model,
                "last_error": last_error,
            }
        },
    )

    raise HTTPException(
        status_code=502,
        detail=f"All upstream providers failed. Last error: {last_error}"
    )