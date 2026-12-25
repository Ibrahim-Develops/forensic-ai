"""The web backend: the REST API, plus the built frontend when it exists."""

import logging
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import PROJECT_ROOT, get_settings
from .nlp.extractor import get_extractor
from .routers import admin, auth, cases, descriptions, reports, sketches
from .seed import prepare_database
from .services.backup import start_daily_backups

logging.basicConfig(level=logging.INFO, format="%(levelname)s  %(name)s  %(message)s")
FRONTEND = PROJECT_ROOT / "frontend" / "dist"


@asynccontextmanager
async def lifespan(app: FastAPI):
    prepare_database()
    get_extractor()  # load the language model now, so the first user does not wait for it
    stop = threading.Event()
    start_daily_backups(stop)
    yield
    stop.set()


app = FastAPI(title="Forensic AI", version="1.0", lifespan=lifespan,
              description="Prompt-driven forensic facial sketch generation. Sketches support an "
                          "investigation only and are not proof of identity.")

app.add_middleware(CORSMiddleware, allow_origins=get_settings().cors_origin_list,
                   allow_methods=["*"], allow_headers=["Authorization", "Content-Type"],
                   expose_headers=["Content-Disposition"])


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    if request.url.scheme == "https":
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
    if not request.url.path.startswith(("/docs", "/openapi", "/redoc")):
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' blob: data:; style-src 'self' 'unsafe-inline'; "
            "frame-src blob:; object-src blob:; frame-ancestors 'none'; base-uri 'self'")
    return response


@app.exception_handler(RequestValidationError)
async def readable_validation_error(request: Request, error: RequestValidationError):
    """One sentence the interface can show, instead of a list of technical objects."""
    first = error.errors()[0]
    field = str(first["loc"][-1]).replace("_", " ")
    message = first["msg"].removeprefix("Value error, ")
    return JSONResponse({"detail": f"{field[:1].upper() + field[1:]}: {message}"}, status_code=422)


for module in (auth, cases, descriptions, sketches, reports, admin):
    app.include_router(module.router)


@app.get("/api/health", tags=["System"])
def health():
    return {"status": "ok"}


@app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
               include_in_schema=False)
def unknown_api_route(path: str):
    return JSONResponse({"detail": "This address does not exist."}, status_code=404)


if FRONTEND.exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def frontend(path: str):
        """Every other address is a screen of the single-page frontend."""
        file = (FRONTEND / path).resolve()
        if path and file.is_file() and file.is_relative_to(FRONTEND):
            return FileResponse(file)
        return FileResponse(FRONTEND / "index.html", headers={"Cache-Control": "no-cache"})
