from fastapi import FastAPI, Request
from fastapi.exceptions import HTTPException
from fastapi.responses import JSONResponse

from .. import __version__
from ..config import get_settings
from . import admin, aerial, map_pack, authority, booking, camps, checkin, company, breakglass, config, detections, devices, exports, imports, groups, incidents, links, media, operations, partner, reports, review, session, site_settings, status, sync, tracker, trail, treks, views


def create_app() -> FastAPI:
    docs = get_settings().api_docs
    app = FastAPI(title="Trekker Tracker", version=__version__, docs_url="/docs" if docs else None,
                  redoc_url="/redoc" if docs else None, openapi_url="/openapi.json" if docs else None)
    from ..observability import instrument  # noqa: PLC0415

    instrument(app)
    from ..hardening import BodyLimit, SecurityHeaders  # noqa: PLC0415

    app.add_middleware(BodyLimit)
    app.add_middleware(SecurityHeaders)

    @app.exception_handler(HTTPException)
    async def problem_handler(request: Request, exc: HTTPException):
        d = exc.detail if isinstance(exc.detail, dict) else {"code": "error", "title": str(exc.detail)}
        body = {"type": f"https://docs.trekkertracker.example/errors/{d.get('code')}", "status": exc.status_code, **d}
        return JSONResponse(body, status_code=exc.status_code, media_type="application/problem+json",
                            headers=getattr(exc, "headers", None))

    @app.get("/health")
    def health():
        return {"status": "ok", "role": get_settings().role, "version": __version__}

    app.include_router(session.router)
    app.include_router(status.router)
    app.include_router(devices.gateway_router)
    app.include_router(devices.app_router)
    app.include_router(config.router)
    app.include_router(treks.router)
    app.include_router(checkin.router)
    app.include_router(tracker.router)
    app.include_router(trail.router)
    app.include_router(incidents.router)
    app.include_router(views.router)
    app.include_router(operations.router)
    app.include_router(aerial.router)
    app.include_router(map_pack.router)
    app.include_router(map_pack.trails_router)
    app.include_router(media.router)
    app.include_router(sync.router)
    app.include_router(company.router)
    app.include_router(authority.router)
    app.include_router(exports.router)
    app.include_router(reports.router)
    app.include_router(site_settings.router)
    app.include_router(groups.router)
    app.include_router(camps.router)
    app.include_router(detections.router)
    app.include_router(review.router)
    app.include_router(imports.router)
    app.include_router(breakglass.router)
    app.include_router(admin.router)
    app.include_router(links.router)
    app.include_router(links.gateway_router)
    app.include_router(sync.app_router)

    app.include_router(booking.router)
    app.include_router(partner.router)
    app.include_router(partner.app_router)

    # Serve the built screens (apps/web/dist) when present: field station and cloud.
    web = get_settings().web_dist
    if web:
        import os

        from fastapi.staticfiles import StaticFiles

        if os.path.isdir(web):
            app.mount("/", StaticFiles(directory=web, html=True), name="web")
    return app


app = create_app()
