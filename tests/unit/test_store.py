from concurrent.futures import ThreadPoolExecutor

import pytest

from booking.models import Conflict
from booking.store import Store


@pytest.fixture
def lab(tmp_path):
    clock = [100]
    return Store(tmp_path/"book.db",10,lambda:clock[0]),clock


def test_fifo_and_expiry(lab):
    store,clock = lab
    store.reserve("a","A1",False,"1")
    store.reserve("b","A1",True,"2")
    store.reserve("c","A1",True,"3")
    assert store.snapshot("c")["bookings"][0]["position"] == 2
    clock[0] += 10
    assert store.snapshot("b")["bookings"][0]["state"] == "held"
    assert store.snapshot("c")["bookings"][0]["position"] == 1
    clock[0] += 10
    assert store.snapshot("c")["bookings"][0]["state"] == "held"


def test_payment_at_deadline(lab):
    store,clock = lab
    hold = store.reserve("a","A1",False,"1")
    clock[0] += 10
    with pytest.raises(Conflict):
        store.pay("a",hold["id"],"1","approved")
    assert store.snapshot("a")["bookings"][0]["state"] == "expired"


def test_concurrent_buyers(lab):
    store,_ = lab
    def buy(i):
        try:
            return store.reserve(str(i),"C5",False,str(i))
        except Conflict:
            return None
    with ThreadPoolExecutor(12) as pool:
        assert sum(bool(r) for r in pool.map(buy,range(100))) == 1


def test_concurrent_retries(lab):
    store,_ = lab
    booking = store.reserve("a","C2",False,"1")["id"]
    def pay(_):
        return store.pay("a",booking,"token","approved")
    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(pay,range(12)))
    assert len({r["receipt"] for r in results}) == 1
    assert sum(not r["replay"] for r in results) == 1


def test_cancel_promotes_only_once(lab):
    store,_ = lab
    first = store.reserve("a","A1",False,"1")
    store.pay("a",first["id"],"1","approved")
    store.reserve("b","A1",True,"2")
    store.reserve("c","A1",True,"3")
    for _ in range(2):
        assert store.cancel("a",first["id"]) == "refunded"
    assert store.snapshot("b")["bookings"][0]["state"] == "held"
    assert store.snapshot("c")["bookings"][0]["state"] == "waiting"
