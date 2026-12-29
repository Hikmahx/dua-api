import re
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.body_limit import BodySizeLimit
from app.core.config import get_settings
from app.db.database import init_db
from app.routers import auth, blocks, duas, health, kindred, library, shares, users

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    print(f"Starting {settings.APP_NAME}")
    init_db()
    print("Server ready")
    yield
    print("Server shutting down")


app = FastAPI(title=settings.APP_NAME, lifespan=lifespan)

# added first, so CORS wraps it and a browser can read the 413
app.add_middleware(BodySizeLimit)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ERRORS
# The app reads { "error": { "code", "message" } }.
# Routes and services just raise HTTPException(status_code=..., detail="some_code").
@app.exception_handler(StarletteHTTPException)
async def http_error(_: Request, exc: StarletteHTTPException):
    detail = str(exc.detail)
    code = detail if re.fullmatch(r"[a-z_]+", detail) else ("not_found" if exc.status_code == 404 else "error")
    return JSONResponse(
        {"error": {"code": code, "message": detail}}, status_code=exc.status_code, headers=exc.headers
    )


@app.exception_handler(RequestValidationError)
async def validation_error(_: Request, exc: RequestValidationError):
    # The input is not echoed back, because it can hold tokens
    details = [{"field": ".".join(str(p) for p in e["loc"][1:]), "message": e["msg"]} for e in exc.errors()]
    return JSONResponse(
        {"error": {"code": "validation_failed", "message": "Invalid request", "details": details}},
        status_code=422,
    )


# ROUTES
app.include_router(health.router, prefix="/api/health", tags=["Health"])
app.include_router(auth.router, prefix="/api/auth", tags=["Auth"])
app.include_router(users.router, prefix="/api/users", tags=["Users"])
app.include_router(library.router, prefix="/api/library", tags=["Library"])
app.include_router(kindred.router, prefix="/api/kindred", tags=["Kindred"])
app.include_router(shares.router, prefix="/api/shares", tags=["Shares"])
app.include_router(blocks.router, prefix="/api/blocks", tags=["Blocks"])
app.include_router(duas.router, prefix="/api/duas", tags=["AI"])


@app.get("/")
def root():
    return {"status": "ok", "app": settings.APP_NAME}
