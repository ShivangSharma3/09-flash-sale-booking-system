# Rush · Flash sale booking system

An interactive 100-seat concert sale built with FastAPI and SQLite. Choose a seat, hold it for two minutes, simulate checkout and watch a waiting buyer inherit a released seat. All prices and payment outcomes are fictional.

## Run locally

Use Python 3.11+ from the repository root.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m uvicorn core.main:app --port 8008 --no-access-log
```

Open [Rush](http://127.0.0.1:8008/ui/) or [Swagger UI](http://127.0.0.1:8008/docs). Alternatively use `docker compose up --build`. The native database lives under data/. Compose uses a named volume.

## Experiments

1. Select A1 and choose **Hold seat**. The deadline comes from the server.
2. In a private browser window, open the same URL, select A1 and choose **Join waitlist**. Ordinary tabs share the buyer cookie.
3. In the first window, choose **Lost response + retry** and confirm. The first HTTP response simulates a timeout after committing. The retry reuses the same key and retrieves the existing receipt.
4. Cancel that ticket to simulate a refund. The waiting buyer receives a fresh two-minute hold. Try **Declined** to see a failed checkout with time left for another attempt.

## Architecture

```mermaid
flowchart LR
  UI[Seat map] --> API[FastAPI]
  API --> Store[Booking transactions]
  Store --> DB[(SQLite WAL)]
  Store --> Queue[Per-seat FIFO promotion]
  Store --> Pay[Simulated receipts]
```

A partial unique index allows at most one held or confirmed booking per seat. Transactions acquire SQLite's writer lock before the availability check. The store enforces deadlines and promotes the oldest waiting buyer during the next booking transaction or event refresh. Payment receipts and booking state commit together.

| Endpoint | Behavior |
| --- | --- |
| GET /api/session | Initialize an anonymous buyer cookie |
| GET /api/event | Seat availability and the current buyer's bookings |
| POST /api/bookings | Reserve a seat or queue with `{"seat":"A1","wait":true}` |
| POST /api/bookings/{id}/pay | Simulate approved, declined or lost-response |
| DELETE /api/bookings/{id} | Release, leave the queue or simulate a refund |
| GET /api/metrics | Prometheus-format booking state counts and receipt total |

Both POST routes require an Idempotency-Key header. Reuse the same key and payload for retries. A different payment outcome requires a new key. The cookie identifies the buyer. Clearing it loses access to that buyer's bookings.

## Verification

```bash
python -m pytest -q
python -m benchmarks.flash_sale
```

The benchmark uses a temporary database and 32 threads to make 10,000 reservation attempts across 100 seats through the transaction layer. It verifies distinct seat assignments and receipt counts. HTTP latency and simultaneous network connections are outside this measurement.

## Source layout

| Path | Responsibility |
| --- | --- |
| core/main.py | FastAPI application lifecycle and static UI |
| booking/models.py | Seat pricing and request validation |
| booking/api.py | Buyer identity, HTTP actions and metrics |
| booking/store.py | Transactions, constraints, expiration and queue promotion |
| frontend/ | Independent HTML, CSS and JavaScript |
| tests/unit/ and tests/integration/ | Contention, timing, authorization and HTTP behavior |
| benchmarks/flash_sale.py | Repeatable overselling check |

This localhost learning application serializes writers. There is one event, one seat per reservation and no external payment processor. A real sale would require authenticated buyers, abuse controls, durable payment reconciliation and an independently tested capacity plan.
