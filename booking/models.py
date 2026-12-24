from typing import Literal

from pydantic import BaseModel, Field

SEATS = {f"{row}{n}": price for row, price in zip("ABCDEFGHIJ", [2499]*2+[1499]*4+[999]*4)
         for n in range(1, 11)}


class Reservation(BaseModel):
    seat: str = Field(pattern=r"^[A-J](10|[1-9])$")
    wait: bool = False


class Payment(BaseModel):
    outcome: Literal["approved", "declined", "lost-response"] = "approved"


class Conflict(Exception):
    pass
