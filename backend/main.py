"""FastAPI application entry point for SmartBank."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from config.settings import get_settings
from database.connection import Base, engine

settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title=settings.app_name, version="0.1.0", description="Employee banking intelligence API", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=[origin.strip() for origin in settings.cors_origins.split(",") if origin.strip()], allow_methods=["GET", "POST", "DELETE"], allow_headers=["Authorization", "Content-Type"])


@app.get("/health", tags=["system"])
def health() -> dict[str, str]:
    """Report that the API process is ready for requests."""

    return {"status": "ok", "service": settings.app_name}


from backend.api.routes import router  # noqa: E402

app.include_router(router, prefix="/api/v1")


