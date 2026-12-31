import asyncio
import time
import uuid
from contextlib import asynccontextmanager, suppress
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from backend.app.core.config import settings
from backend.app.core.logging import logger
from backend.app.core.database import async_engine, AsyncSessionLocal, Base
from backend.app.core.seed import auto_seed_if_needed
from backend.app.api.v1.router import api_router
from backend.app.api.v1.endpoints.metrics import REQUEST_COUNT, REQUEST_LATENCY
from backend.app.ingestion.openaq import sync_station_telemetry
from backend.app.ingestion.openmeteo import sync_corridor_weather
from backend.app.ingestion.firms import sync_active_fires


async def refresh_telemetry():
    """One lightweight scheduler for a single-process service without Celery."""
    while True:
        for sync in (sync_station_telemetry, sync_corridor_weather, sync_active_fires):
            try:
                async with AsyncSessionLocal() as session:
                    await sync(session)
            except Exception as exc:
                logger.warning(f"{sync.__name__} failed ({type(exc).__name__})")
        await asyncio.sleep(900)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: ensure tables exist
    logger.info("Initializing VAYU-NET database schema...")
    async with async_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    async with AsyncSessionLocal() as session:
        await auto_seed_if_needed(session)

    refresh = asyncio.create_task(refresh_telemetry()) if settings.STANDALONE_SYNC else None
    logger.info("VAYU-NET platform startup complete.")
    try:
        yield
    finally:
        if refresh:
            refresh.cancel()
            with suppress(asyncio.CancelledError):
                await refresh
        await async_engine.dispose()


app = FastAPI(
    title="VAYU-NET API",
    description=(
        "Digital Public Good: Federated, AI-Powered Air Quality and Pollution-Source "
        "Intelligence Platform for the Indo-Gangetic Economic Corridor (Punjab-Haryana-Delhi-UP)."
    ),
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    lifespan=lifespan
)

# CORS Policy
app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://vayu-rouge.vercel.app", "http://localhost:5173"],
    # allow_origins=["*"],  # Local development only, in place of the list above.
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def request_timing_and_telemetry_middleware(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
    start_time = time.time()
    
    # Process request
    response = await call_next(request)
    
    duration = time.time() - start_time
    duration_ms = round(duration * 1000, 2)
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Response-Time"] = f"{duration_ms}ms"

    # Prometheus metric update
    endpoint = request.url.path
    status_code = str(response.status_code)
    REQUEST_COUNT.labels(method=request.method, endpoint=endpoint, status_code=status_code).inc()
    REQUEST_LATENCY.labels(endpoint=endpoint).observe(duration)

    # Structured JSON log for non-metrics requests
    if "/metrics" not in endpoint:
        logger.info(
            f"{request.method} {endpoint} {response.status_code} in {duration_ms}ms",
            extra={
                "request_id": request_id,
                "client_ip": request.client.host if request.client else "unknown",
                "duration_ms": duration_ms
            }
        )

    return response


# Mount API V1
app.include_router(api_router, prefix=settings.API_V1_STR)


@app.get("/", tags=["Root"])
async def root():
    return {
        "platform": "VAYU-NET",
        "description": "Federated AI Air Quality & Pollution-Source Intelligence Platform",
        "corridor": "Indo-Gangetic & Delhi-NCR Belts",
        "brics_track": "Clean Air & Climate Resilience (Sustainability)",
        "dpg_status": "Digital Public Good Standard Compliant",
        "version": "1.0.0",
        "docs_url": "/docs",
        "api_v1": settings.API_V1_STR,
    }
