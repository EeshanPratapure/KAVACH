"""KAVACH API entry point.

Run (from the backend folder, with the virtualenv active):
    uvicorn main:app --reload --port 8000
Interactive API docs: http://localhost:8000/docs
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from config import settings
from routes import (airlock, approvals, audit, auth, catalog, dashboard, distribution, forensics, notifications,
                    papers, portals, questions, system, trustline)
from sample_data.seed import seed
from services.trustline import start_worker


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Phase 12: a production deployment refuses to start with settings that are unsafe or would lose data.
    problems = settings.production_problems()
    if problems:
        raise RuntimeError("Unsafe production settings:\n- " + "\n- ".join(problems))
    # Create tables and load sample data the first time the app starts.
    if seed():
        print("KAVACH: database was empty — sample data loaded.")
    worker = start_worker()  # TRUSTLINE retries and trustee reminders (off when TRUSTLINE_WORKER_SECONDS=0)
    yield
    if worker is not None:
        worker.cancel()


app = FastAPI(title=settings.app_name, version=settings.app_version, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    # Centre package downloads read these to resume safely (Range / If-Range).
    expose_headers=["Content-Range", "ETag", "Content-Length", "Accept-Ranges"],
)

app.include_router(system.router)
app.include_router(auth.router)
app.include_router(portals.router)
app.include_router(dashboard.router)
app.include_router(questions.router)
app.include_router(catalog.router)
app.include_router(papers.router)
app.include_router(approvals.router)
app.include_router(notifications.router)
app.include_router(distribution.router)
app.include_router(distribution.centre_router)
app.include_router(airlock.router)
app.include_router(forensics.router)
app.include_router(audit.router)
app.include_router(trustline.router)


@app.get("/", include_in_schema=False)
def root() -> dict:
    return {"app": settings.app_name, "docs": "/docs", "health": "/api/health"}
