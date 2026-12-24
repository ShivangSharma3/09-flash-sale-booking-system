"""Run the booking transaction path against a disposable database."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from booking.models import Conflict, SEATS
from booking.store import Store


def main():
    with TemporaryDirectory() as folder:
        store = Store(Path(folder)/"sale.db", ttl=600)
        seats = list(SEATS)

        def compete(i):
            buyer = f"buyer-{i}"
            try:
                hold = store.reserve(buyer,seats[i % len(seats)],False,str(i))
            except Conflict:
                return "unavailable"
            store.pay(buyer,hold["id"],str(i),"approved")
            return "confirmed"

        start = perf_counter()
        with ThreadPoolExecutor(32) as pool:
            counts = Counter(pool.map(compete,range(10000)))
        with store.connection() as db:
            total, distinct = db.execute("""SELECT count(*),count(DISTINCT seat)
                                           FROM bookings WHERE state='confirmed'""").fetchone()
            paid = db.execute("SELECT count(*) FROM payments WHERE receipt IS NOT NULL").fetchone()[0]
        print(dict(counts),f"elapsed {perf_counter()-start:.2f}s, distinct seats {distinct}, receipts {paid}")
        if total != 100 or distinct != total or paid != total or counts["confirmed"] != 100:
            raise SystemExit("Inventory check failed")


if __name__ == "__main__":
    main()
