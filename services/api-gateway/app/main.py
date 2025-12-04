"""
API Gateway - Main Application
Provides unified entry point for all microservices with authentication, rate limiting, and routing
"""
import logging
from fastapi import FastAPI, Request, HTTPException, Depends, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import httpx
import time
from typing import Optional
import jwt
from datetime import datetime, timedelta
import os
from collections import defaultdict
import asyncio

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Learning Platform API Gateway",
    description="Unified API Gateway for cloud-based learning platform",
    version="1.0.0"
)

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure appropriately for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Service routing configuration
SERVICE_ROUTES = {
    "/api/tts": {
        "url": os.getenv("TTS_SERVICE_URL", "http://tts-service:8001"),
        "strip_prefix": False
    },
    "/api/stt": {
        "url": os.getenv("STT_SERVICE_URL", "http://stt-service:8002"),
        "strip_prefix": False
    },
    "/api/chat": {
        "url": os.getenv("CHAT_SERVICE_URL", "http://chat-service:8003"),
        "strip_prefix": False
    },
    "/api/documents": {
        "url": os.getenv("DOCUMENT_SERVICE_URL", "http://document-reader-service:8004"),
        "strip_prefix": False
    },
    "/api/quiz": {
        "url": os.getenv("QUIZ_SERVICE_URL", "http://quiz-service:8005"),
        "strip_prefix": False
    }
}

# JWT configuration
JWT_SECRET = os.getenv("JWT_SECRET_KEY", "your-secret-key-change-in-production")
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
JWT_EXPIRATION_MINUTES = int(os.getenv("JWT_EXPIRATION_MINUTES", "60"))

# Rate limiting (simple in-memory implementation)
rate_limit_store = defaultdict(list)
RATE_LIMIT_REQUESTS = 100  # requests
RATE_LIMIT_WINDOW = 60  # seconds


# Authentication utilities
def create_access_token(user_id: str, username: str) -> str:
    """Create JWT access token"""
    expire = datetime.utcnow() + timedelta(minutes=JWT_EXPIRATION_MINUTES)
    payload = {
        "user_id": user_id,
        "username": username,
        "exp": expire,
        "iat": datetime.utcnow()
    }
    token = jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)
    return token


def verify_token(token: str) -> dict:
    """Verify and decode JWT token"""
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        return payload
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token has expired")
    except jwt.JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")


async def get_current_user(authorization: Optional[str] = Header(None)) -> dict:
    """Dependency to get current authenticated user"""
    if not authorization:
        raise HTTPException(status_code=401, detail="Authorization header required")

    try:
        scheme, token = authorization.split()
        if scheme.lower() != "bearer":
            raise HTTPException(status_code=401, detail="Invalid authentication scheme")

        payload = verify_token(token)
        return payload
    except ValueError:
        raise HTTPException(status_code=401, detail="Invalid authorization header format")


# Rate limiting middleware
async def check_rate_limit(request: Request, user_id: str):
    """Check if user has exceeded rate limit"""
    current_time = time.time()
    user_requests = rate_limit_store[user_id]

    # Remove old requests outside the window
    user_requests[:] = [req_time for req_time in user_requests if current_time - req_time < RATE_LIMIT_WINDOW]

    if len(user_requests) >= RATE_LIMIT_REQUESTS:
        raise HTTPException(
            status_code=429,
            detail=f"Rate limit exceeded. Max {RATE_LIMIT_REQUESTS} requests per {RATE_LIMIT_WINDOW} seconds"
        )

    user_requests.append(current_time)


# Health check
@app.get("/health")
async def health_check():
    """Gateway health check"""
    return {
        "status": "healthy",
        "service": "api-gateway",
        "timestamp": datetime.utcnow().isoformat()
    }


# Authentication endpoints
@app.post("/auth/login")
async def login(username: str, password: str):
    """
    Login endpoint - returns JWT token
    Note: This is a mock implementation. Integrate with actual user service in production.
    """
    # Mock authentication - replace with actual user verification
    if username and password:
        user_id = f"user_{hash(username) % 10000}"
        token = create_access_token(user_id, username)
        return {
            "access_token": token,
            "token_type": "bearer",
            "expires_in": JWT_EXPIRATION_MINUTES * 60,
            "user_id": user_id,
            "username": username
        }
    else:
        raise HTTPException(status_code=401, detail="Invalid credentials")


@app.post("/auth/register")
async def register(username: str, password: str, email: str):
    """
    Registration endpoint
    Note: Mock implementation. Integrate with actual user service.
    """
    user_id = f"user_{hash(username) % 10000}"
    token = create_access_token(user_id, username)
    return {
        "message": "User registered successfully",
        "user_id": user_id,
        "access_token": token,
        "token_type": "bearer"
    }


@app.get("/auth/verify")
async def verify(current_user: dict = Depends(get_current_user)):
    """Verify token validity"""
    return {
        "valid": True,
        "user_id": current_user["user_id"],
        "username": current_user["username"]
    }


# Proxy handler
@app.api_route("/{path:path}", methods=["GET", "POST", "PUT", "DELETE", "PATCH"])
async def proxy_request(
    path: str,
    request: Request,
    current_user: dict = Depends(get_current_user)
):
    """
    Proxy requests to appropriate microservice
    Includes authentication and rate limiting
    """
    # Check rate limit
    await check_rate_limit(request, current_user["user_id"])

    # Find matching service route
    target_service = None
    for route_prefix, route_config in SERVICE_ROUTES.items():
        if f"/{path}".startswith(route_prefix):
            target_service = route_config
            break

    if not target_service:
        raise HTTPException(status_code=404, detail="Service not found")

    # Construct target URL
    target_url = f"{target_service['url']}/{path}"

    # Prepare headers
    headers = dict(request.headers)
    headers["X-User-ID"] = current_user["user_id"]
    headers["X-Username"] = current_user["username"]

    # Remove host header to avoid conflicts
    headers.pop("host", None)

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            # Get request body
            body = await request.body()

            # Forward request
            response = await client.request(
                method=request.method,
                url=target_url,
                headers=headers,
                content=body,
                params=request.query_params
            )

            # Return response
            return JSONResponse(
                content=response.json() if response.text else {},
                status_code=response.status_code,
                headers=dict(response.headers)
            )

    except httpx.RequestError as e:
        logger.error(f"Error proxying request to {target_url}: {str(e)}")
        raise HTTPException(status_code=502, detail="Bad Gateway - Service unavailable")
    except Exception as e:
        logger.error(f"Unexpected error: {str(e)}")
        raise HTTPException(status_code=500, detail="Internal server error")


# Service discovery endpoint
@app.get("/services")
async def list_services(current_user: dict = Depends(get_current_user)):
    """List available services"""
    services = []
    for route, config in SERVICE_ROUTES.items():
        services.append({
            "prefix": route,
            "url": config["url"],
            "status": "active"
        })
    return {"services": services}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
