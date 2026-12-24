import hashlib
import secrets
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response

from .models import Payment, Reservation

router = APIRouter(prefix="/api")
Token = Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=128)]


def buyer(request: Request):
    cookie = request.cookies.get("rush_buyer")
    if not cookie:
        raise HTTPException(401, "Open /api/session first")
    return hashlib.sha256(cookie.encode()).hexdigest()


@router.get("/session")
def session(request: Request, response: Response):
    if not request.cookies.get("rush_buyer"):
        response.set_cookie("rush_buyer", secrets.token_urlsafe(32), httponly=True,
                            samesite="strict", max_age=2592000)
    response.headers["Cache-Control"] = "no-store"
    return {"ready": True}


@router.get("/event")
def event(request: Request, response: Response, user=Depends(buyer)):
    response.headers["Cache-Control"] = "no-store"
    return request.app.state.store.snapshot(user)


@router.post("/bookings", status_code=201)
def reserve(request: Request, payload: Reservation, token: Token, user=Depends(buyer)):
    return request.app.state.store.reserve(user,payload.seat,payload.wait,token)


@router.post("/bookings/{booking}/pay")
def checkout(request: Request, booking: str, payload: Payment, token: Token, user=Depends(buyer)):
    result = request.app.state.store.pay(user,booking,token,payload.outcome)
    if payload.outcome == "lost-response" and not result["replay"]:
        raise HTTPException(504, "Simulated lost response. Retry with the same key.")
    if not result["receipt"]:
        raise HTTPException(402, "Simulated decline. Your hold remains active until expiry.")
    return result


@router.delete("/bookings/{booking}")
def cancel(request: Request, booking: str, user=Depends(buyer)):
    return {"state":request.app.state.store.cancel(user,booking)}


@router.get("/metrics", response_class=Response)
def metrics(request: Request):
    store = request.app.state.store
    with store.transaction() as (db, now):
        counts = dict(db.execute("SELECT state,COUNT(*) FROM bookings GROUP BY state"))
        receipts = db.execute("SELECT COUNT(*) FROM payments WHERE receipt IS NOT NULL").fetchone()[0]
    lines = ["# TYPE rush_bookings gauge"]
    for state in ("held","confirmed","waiting","expired","cancelled","refunded"):
        lines.append(f'rush_bookings{{state="{state}"}} {counts.get(state,0)}')
    lines.extend(["# TYPE rush_receipts_total counter", f"rush_receipts_total {receipts}"])
    return Response("\n".join(lines)+"\n", media_type="text/plain; version=0.0.4")
