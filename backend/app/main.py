"""FastAPI app: CORS, router registration and table creation."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import models  # noqa: F401  registers tables
from app.config import settings
from app.db import Base, engine
from app.routers import dashboard, dev, items, notes, patient, plans, sms, visits

Base.metadata.create_all(engine)

app = FastAPI(title="CareLoop API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_url],
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1):\d+",
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict:
    return {"ok": True, "llm_mode": settings.llm_mode}


for r in (notes, items, plans, patient, sms, dashboard, dev, visits):
    app.include_router(r.router)
