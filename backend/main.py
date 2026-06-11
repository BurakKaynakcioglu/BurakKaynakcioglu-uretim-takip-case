"""MAGNA Üretim Performans Takip — FastAPI uygulaması (giriş noktası).

Çalıştırma:  uvicorn main:app --reload
Swagger:     http://localhost:8000/docs
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.db import init_db


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()  # tabloları oluştur (yoksa)
    yield


app = FastAPI(
    title="MAGNA Üretim Performans Takip API",
    description=(
        "Enjeksiyon kalıplama üretim verisini import eder, doğrular (veri kalitesi), "
        "raporlar ve doğrulanmış veriyi hedef REST API'ye gönderir."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin, "http://localhost:5173",
                   "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Router'lar
from app.routers import imports, metrics, records, submit, validation  # noqa: E402

app.include_router(imports.router)
app.include_router(records.router)
app.include_router(validation.router)
app.include_router(metrics.router)
app.include_router(submit.router)


@app.get("/api/health", tags=["meta"])
def health():
    return {"status": "ok", "service": "uretim-takip"}


@app.post("/api/admin/reset", tags=["meta"])
def reset():
    """TÜM veriyi temizler (geliştirme/test kolaylığı için)."""
    from app.db import Base, engine
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    return {"status": "reset"}
