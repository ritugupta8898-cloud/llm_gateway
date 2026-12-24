import uuid
from .logger_config import request_id_var
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse
import logging
import time


logger = logging.getLogger("gateway")

class Middleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        token = request_id_var.set(str(uuid.uuid4()))
        start = time.perf_counter()
        try:            
            response = await call_next(request)

            latency_ms = round((time.perf_counter() - start) * 1000, 2)
            response.headers["X-Request-ID"] = request_id_var.get()
            logger.info(
                "request_completed",
                extra={
                    "props": {
                        "method": request.method,
                        "path": request.url.path,
                        "status_code": response.status_code,
                        "latency_ms": latency_ms,
                    }
                },
            )
            return response
        finally:
            request_id_var.reset(token)
               