from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from . import config
from .convert import MAX_BYTES
from .routers import (adaptive, assessments, attempts, auth, branding, classes, creators, dashboard, fees, invoices, learn, levels, logs,
                      materials, media, mfa, notices, organizations, plans, profiles, questions, reports, reset, rubrics,
                      settings, shares, shop, students, subscriptions, tags, teaching, transfers, users)

MAX_BODY = max(MAX_BYTES.values()) + 1_000_000
app = FastAPI(title="E-TALE 2.0 API", docs_url="/docs" if config.APP_ENV == "local" else None, redoc_url=None,
              openapi_url="/openapi.json" if config.APP_ENV == "local" else None)
for module in (auth, mfa, reset, students, organizations, users, classes, logs, levels, settings, branding, transfers,
               profiles, dashboard, plans, subscriptions, invoices, fees, tags, creators, materials, shop, shares, media,
               questions, assessments, attempts, adaptive, learn, teaching, rubrics, notices, reports):
    app.include_router(module.router)


@app.exception_handler(RequestValidationError)
async def invalid_input(request: Request, exc: RequestValidationError):
    # Jangan pantulkan isi permintaan (bisa berisi password) ke dalam jawaban.
    fields = [str(e["loc"][-1]) for e in exc.errors()]
    return JSONResponse({"detail": "invalid_input", "fields": fields}, status_code=422)


@app.middleware("http")
async def no_store(request: Request, call_next):
    if int(request.headers.get("content-length") or 0) > MAX_BODY:
        return JSONResponse({"detail": "media_too_big"}, status_code=413)
    response = await call_next(request)
    response.headers.setdefault("Cache-Control", "no-store")
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.get("/health")
def health():
    return {"ok": True}
