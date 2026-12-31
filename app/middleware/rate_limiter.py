import time
from collections import defaultdict
from typing import DefaultDict, Dict, List

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.status import HTTP_429_TOO_MANY_REQUESTS

from app.config import settings

EXEMPT_PATHS = {"/health", "/ping", "/docs", "/redoc", "/openapi.json", "/app"}
EXEMPT_PREFIXES = ("/app", "/static", "/api/v1/auth", "/api/v1/me")


def is_rate_limit_exempt(path: str) -> bool:
    if path in EXEMPT_PATHS:
        return True
    return any(path == prefix or path.startswith(f"{prefix}/") for prefix in EXEMPT_PREFIXES)


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app):
        super().__init__(app)
        self.rate_limits: DefaultDict[str, List[float]] = defaultdict(list)
        self.enabled = settings.RATE_LIMIT_ENABLED
        self.max_requests = settings.RATE_LIMIT_REQUESTS
        self.timeframe = settings.RATE_LIMIT_TIMEFRAME
    
    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        if (
            not self.enabled
            or is_rate_limit_exempt(path)
        ):
            return await call_next(request)
        
        # Get client identifier (use API key if available, otherwise IP)
        client_host = request.client.host if request.client else "unknown"
        client_identifier = request.headers.get(settings.API_KEY_HEADER_NAME, client_host)
        
        # Check rate limit
        current_time = time.time()
        
        # Clean up old request timestamps
        self.rate_limits[client_identifier] = [
            timestamp for timestamp in self.rate_limits[client_identifier] 
            if current_time - timestamp < self.timeframe
        ]
        
        # Check if rate limit exceeded
        if len(self.rate_limits[client_identifier]) >= self.max_requests:
            reset_time = min(self.rate_limits[client_identifier]) + self.timeframe - current_time
            headers = {
                "X-RateLimit-Limit": str(self.max_requests),
                "X-RateLimit-Remaining": "0",
                "X-RateLimit-Reset": str(int(reset_time)),
            }
            
            return JSONResponse(
                status_code=HTTP_429_TOO_MANY_REQUESTS,
                content={
                    "detail": f"Rate limit exceeded. Maximum {self.max_requests} requests per {self.timeframe} seconds."
                },
                headers=headers,
            )
        
        # Add current request timestamp
        self.rate_limits[client_identifier].append(current_time)
        
        # Process the request
        response = await call_next(request)
        
        # Add rate limit headers
        remaining = self.max_requests - len(self.rate_limits[client_identifier])
        response.headers["X-RateLimit-Limit"] = str(self.max_requests)
        response.headers["X-RateLimit-Remaining"] = str(remaining)
        
        return response
