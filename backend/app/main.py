from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import router as api_v1_router
from app.api.alignment import router as alignment_router
from app.config import get_settings
from app.database import Base, SessionLocal, engine
from app.services.seed_service import ensure_demo_project

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Ensure schema tables exist and seed the deterministic cake-order demo project
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        ensure_demo_project(db, force_reset=False)
    finally:
        db.close()
    yield


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(HTTPException)
async def custom_http_exception_handler(request: Request, exc: HTTPException):
    if isinstance(exc.detail, dict) and "code" in exc.detail and "message" in exc.detail:
        return JSONResponse(status_code=exc.status_code, content=exc.detail)
    return JSONResponse(
        status_code=exc.status_code,
        content={"code": "http_error", "message": str(exc.detail), "details": {}},
    )


app.include_router(api_v1_router, prefix=settings.api_prefix)
app.include_router(alignment_router, prefix=settings.api_prefix)


@app.get("/")
def root():
    return {
        "name": "ScopePilot API",
        "docs": "/docs",
        "health": f"{settings.api_prefix}/health",
    }
