import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from booking.api import router
from booking.models import Conflict
from booking.store import MissingBooking, Store


def create_app(path=None, ttl=120):
    @asynccontextmanager
    async def lifespan(app):
        app.state.store = Store(path or os.getenv("BOOKING_DB","data/booking.db"),ttl)
        yield

    app = FastAPI(title="Rush · Flash sale booking", lifespan=lifespan)
    app.include_router(router)
    app.mount("/ui", StaticFiles(directory=Path(__file__).resolve().parents[1]/"frontend",html=True),name="ui")

    @app.get("/",include_in_schema=False)
    def home():
        return RedirectResponse("/ui/")

    @app.exception_handler(Conflict)
    async def conflict(request, exc):
        return JSONResponse({"detail":str(exc)},status_code=409)

    @app.exception_handler(MissingBooking)
    async def missing(request, exc):
        return JSONResponse({"detail":"Booking unavailable"},status_code=404)

    return app


app = create_app()
