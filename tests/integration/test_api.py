import pytest
from fastapi.testclient import TestClient
from core.main import create_app


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path/"test.db")) as c:
        c.get("/api/session")
        yield c


def post(client, body, path="/api/bookings", key="first"):
    return client.post(path,json=body,headers={"Idempotency-Key":key})


def test_replay(client):
    booking = post(client,{"seat":"A1"}).json()
    assert post(client,{"seat":"A1"}).json() == booking
    assert post(client,{"seat":"B1"}).status_code == 409
    path = "/api/bookings/"+booking["id"]+"/pay"
    assert post(client,{"outcome":"lost-response"},path).status_code == 504
    assert post(client,{"outcome":"lost-response"},path).json()["replay"]
    assert post(client,{},path,"other").status_code == 409


def test_decline(client):
    booking = post(client,{"seat":"J10"}).json()
    path = "/api/bookings/"+booking["id"]+"/pay"
    assert post(client,{"outcome":"declined"},path).status_code == 402
    assert post(client,{},path,"retry").status_code == 200


def test_buyer_isolation(client):
    booking = post(client,{"seat":"B3"}).json()
    client.cookies.clear()
    assert client.get("/api/event").status_code == 401
    client.get("/api/session")
    assert client.delete("/api/bookings/"+booking["id"]).status_code == 404
    assert post(client,{"seat":"B3"}).status_code == 409
    assert post(client,{"seat":"B3","wait":True}).json()["state"] == "waiting"


def test_invalid_seat(client):
    assert post(client,{"seat":"A11"}).status_code == 422
    assert len(client.get("/api/event").json()["seats"]) == 100
