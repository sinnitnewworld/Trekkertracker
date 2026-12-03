from fastapi import FastAPI, Request
from fastapi.exceptions import HTTPException
from fastapi.responses import JSONResponse

from .. import __version__
from ..config import get_settings
from . import aerial, booking, checkin, config, incidents, media, operations, session, tracker, trail, treks, views


def create_app() -> FastAPI:
    app = FastAPI(title="Trekker Tracker", version=__version__)

    @app.exception_handler(HTTPException)
    async def problem_handler(request: Request, exc: HTTPException):
        d = exc.detail if isinstance(exc.detail, dict) else {"code": "error", "title": str(exc.detail)}
        body = {"type": f"https://docs.trekkertracker.example/errors/{d.get('code')}", "status": exc.status_code, **d}
        return JSONResponse(body, status_code=exc.status_code, media_type="application/problem+json")

    @app.get("/health")
    def health():
        return {"status": "ok", "role": get_settings().role, "version": __version__}

    app.include_router(session.router)
    app.include_router(config.router)
    app.include_router(treks.router)
    app.include_router(checkin.router)
    app.include_router(tracker.router)
    app.include_router(trail.router)
    app.include_router(incidents.router)
    app.include_router(views.router)
    app.include_router(operations.router)
    app.include_router(aerial.router)
    app.include_router(media.router)

    # Serve the built screens (apps/web/dist) when present: field station and cloud.
    web = get_settings().web_dist
    if web:
        import os

        from fastapi.staticfiles import StaticFiles

        if os.path.isdir(web):
            app.mount("/", StaticFiles(directory=web, html=True), name="web")
    app.include_router(booking.router)
    return app


app = create_app()
