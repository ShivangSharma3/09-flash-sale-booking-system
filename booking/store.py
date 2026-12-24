"""Transactional seat allocation and simulated checkout."""
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from .models import Conflict, SEATS


class MissingBooking(Exception):
    pass


class Store:
    def __init__(self, path, ttl=120, clock=time.time):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.ttl = ttl
        self.clock = clock
        with self.connection() as db:
            db.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS bookings (
                  id TEXT PRIMARY KEY, buyer TEXT NOT NULL, seat TEXT NOT NULL,
                  price INTEGER NOT NULL, state TEXT NOT NULL, deadline REAL,
                  created REAL NOT NULL, request_key TEXT NOT NULL, wait_requested INTEGER NOT NULL,
                  UNIQUE(buyer,request_key)
                );
                CREATE UNIQUE INDEX IF NOT EXISTS occupied ON bookings(seat)
                  WHERE state IN ('held','confirmed');
                CREATE UNIQUE INDEX IF NOT EXISTS waiting ON bookings(seat,buyer)
                  WHERE state='waiting';
                CREATE INDEX IF NOT EXISTS expiry ON bookings(state, deadline);
                CREATE INDEX IF NOT EXISTS history ON bookings(buyer,created);
                CREATE INDEX IF NOT EXISTS queue ON bookings(seat,state,created);
                CREATE TABLE IF NOT EXISTS payments (
                  buyer TEXT, token TEXT, booking TEXT, outcome TEXT, receipt TEXT,
                  PRIMARY KEY(buyer,token)
                );
                CREATE UNIQUE INDEX IF NOT EXISTS paid ON payments(booking)
                  WHERE receipt IS NOT NULL;
            """)

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    @contextmanager
    def transaction(self):
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            now = self.clock()
            expired = db.execute("SELECT seat FROM bookings WHERE state='held' AND deadline<=?",
                                 (now,)).fetchall()
            db.execute("UPDATE bookings SET state='expired',deadline=NULL WHERE state='held' AND deadline<=?",
                       (now,))
            for row in expired:
                self.promote(db, row["seat"], now)
            yield db, now

    def promote(self, db, seat, now):
        db.execute("""UPDATE bookings SET state='held',deadline=? WHERE id=(
            SELECT id FROM bookings WHERE seat=? AND state='waiting' ORDER BY created,rowid LIMIT 1)""",
                   (now+self.ttl, seat))

    def reserve(self, buyer, seat, wait, token):
        if seat not in SEATS:
            raise Conflict("Unknown seat")
        with self.transaction() as (db, now):
            prior = db.execute("SELECT id,seat,state,wait_requested FROM bookings WHERE buyer=? AND request_key=?",
                               (buyer, token)).fetchone()
            if prior:
                if prior["seat"] != seat or prior["wait_requested"] != wait:
                    raise Conflict("Request key already used for another request")
                return {k: prior[k] for k in ("id", "seat", "state")}
            owner = db.execute("SELECT buyer FROM bookings WHERE seat=? AND state IN ('held','confirmed')",
                               (seat,)).fetchone()
            if owner and (not wait or owner["buyer"] == buyer):
                raise Conflict("Seat unavailable. Refresh the map or join the waitlist.")
            if db.execute("SELECT 1 FROM bookings WHERE seat=? AND buyer=? AND state='waiting'",
                          (seat,buyer)).fetchone():
                raise Conflict("Already on the waitlist")
            state = "waiting" if owner else "held"
            booking = uuid4().hex
            db.execute("INSERT INTO bookings VALUES(?,?,?,?,?,?,?,?,?)",
                       (booking, buyer, seat, SEATS[seat], state, None if owner else now+self.ttl, now, token, wait))
            return {"id": booking, "seat": seat, "state": state}

    @staticmethod
    def owned(db, buyer, booking):
        row = db.execute("SELECT * FROM bookings WHERE id=? AND buyer=?", (booking,buyer)).fetchone()
        if not row:
            raise MissingBooking
        return row

    def pay(self, buyer, booking, token, outcome):
        with self.transaction() as (db, now):
            prior = db.execute("SELECT * FROM payments WHERE buyer=? AND token=?", (buyer,token)).fetchone()
            if prior:
                if prior["booking"] != booking or prior["outcome"] != outcome:
                    raise Conflict("Payment key already used with different details")
                return {"receipt": prior["receipt"], "replay": True}
            row = self.owned(db,buyer,booking)
            if row["state"] != "held":
                raise Conflict("Payment requires an active hold")
            receipt = None
            if outcome != "declined":
                receipt = uuid4().hex
                db.execute("UPDATE bookings SET state='confirmed',deadline=NULL WHERE id=?", (booking,))
            db.execute("INSERT INTO payments VALUES(?,?,?,?,?)", (buyer, token, booking, outcome, receipt))
            return {"receipt": receipt, "replay": False}

    def cancel(self, buyer, booking):
        with self.transaction() as (db, now):
            row = self.owned(db,buyer,booking)
            if row["state"] in ("cancelled","expired","refunded"):
                return row["state"]
            state = "refunded" if row["state"] == "confirmed" else "cancelled"
            db.execute("UPDATE bookings SET state=?,deadline=NULL WHERE id=?", (state,booking))
            if row["state"] != "waiting":
                self.promote(db,row["seat"],now)
            return state

    def snapshot(self, buyer):
        with self.transaction() as (db, now):
            seats = {name: {"price": price, "state":"available"} for name,price in SEATS.items()}
            for row in db.execute("SELECT seat,state,buyer FROM bookings WHERE state IN ('held','confirmed')"):
                seats[row["seat"]].update(state=row["state"], mine=row["buyer"] == buyer)
            bookings = [dict(row) for row in db.execute("""
                SELECT b.id,b.seat,b.state,b.price,b.deadline,p.receipt,
                  CASE WHEN b.state='waiting' THEN
                   (SELECT count(*) FROM bookings w WHERE w.seat=b.seat AND w.state='waiting'
                   AND (w.created<b.created OR (w.created=b.created AND w.rowid<=b.rowid))) END AS position
                FROM bookings b LEFT JOIN payments p ON p.booking=b.id AND p.receipt IS NOT NULL
                WHERE b.buyer=? ORDER BY b.rowid DESC""", (buyer,))]
            return {"now":now, "ttl":self.ttl, "seats":seats, "bookings":bookings}
