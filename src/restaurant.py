"""Orders, reservations and complaints. All rules are checked here, not by the LLM."""

import csv
import re
import threading
import uuid
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

from pydantic import BaseModel
from pydantic_ai import RunContext
from pydantic_ai.messages import ModelRequest, UserPromptPart

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
KB = ROOT / "documents" / "restaurant_kb.md"
PKT = timezone(timedelta(hours=5))
FEES = {"clifton": 100, "dha": 150, "saddar": 200, "pechs": 250}
TABLES = {1: 2, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 4, 8: 6, 9: 6, 10: 10}
ORDER_COLS = "order_id name email address items quantity total status created_at".split()
BOOKING_COLS = "reservation_id name email date start_time party_size table_no status".split()
COMPLAINT_COLS = "complaint_id order_id description status created_at".split()

_lock = threading.Lock()
_previews: dict[str, int] = {}  # order details -> user turn when the total was shown


class OrderItem(BaseModel):
    code: str  # menu code such as M3
    quantity: int


def now() -> datetime:
    return datetime.now(PKT).replace(tzinfo=None)


def _menu() -> dict[str, tuple[str, int]]:
    rows = re.findall(
        r"^\| ([SMBRDK]\d) \| (.+?) \| ([\d,]+) \|", KB.read_text(encoding="utf-8"), re.M
    )
    return {code: (item, int(price.replace(",", ""))) for code, item, price in rows}


def _read(file: str) -> list[dict]:
    path = DATA / file
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _add(file: str, columns: list[str], row: dict) -> None:
    DATA.mkdir(exist_ok=True)
    path = DATA / file
    new = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        if new:
            writer.writeheader()
        writer.writerow(row)


def _clean(text: str) -> str:
    """One line, and never read as a spreadsheet formula."""
    return " ".join(text.split()).lstrip("=+-@")


def _valid_email(email: str) -> bool:
    return bool(re.fullmatch(r"[\w.+-]+@[\w-]+(\.[\w-]+)+", email))


def _opening(day: date) -> time:
    return time(14) if day.weekday() == 4 else time(12)  # 4 = Friday


def place_order(
    ctx: RunContext,
    name: str,
    email: str,
    area: str,
    address: str,
    items: list[OrderItem],
    confirmed: bool = False,
) -> str:
    """Preview or save a home delivery order.

    Call with confirmed=False first and show the summary. Call again with the same
    details and confirmed=True only after the customer says yes.

    Args:
        ctx: Run context.
        name: Customer name.
        email: Customer email.
        area: Delivery area: Clifton, DHA, Saddar or PECHS.
        address: Street address.
        items: Menu codes and quantities.
        confirmed: True only after the customer confirmed the summary.
    """
    current = now()
    if not _opening(current.date()) <= current.time() <= time(22, 15):
        return "ERROR: delivery orders are only taken from opening time until 22:15."
    if not name.strip() or not address.strip():
        return "ERROR: name and address are required."
    if not _valid_email(email):
        return "ERROR: invalid email address."
    fee = FEES.get(area.strip().lower())
    if fee is None:
        return "ERROR: we only deliver to Clifton, DHA, Saddar and PECHS."
    menu, wanted = _menu(), {}
    for item in items:
        code = item.code.strip().upper()
        if code not in menu or item.quantity < 1:
            return f"ERROR: invalid menu code or quantity: {code} x{item.quantity}."
        wanted[code] = wanted.get(code, 0) + item.quantity
    if not wanted or max(wanted.values()) > 20:
        return "ERROR: order 1 to 20 of each item. Larger orders go to the manager."
    subtotal = sum(menu[c][1] * q for c, q in wanted.items())
    if subtotal < 800:
        return f"ERROR: minimum order is Rs 800, this is Rs {subtotal}."
    total = subtotal + fee
    lines = ", ".join(f"{menu[c][0]} x{q} = Rs {menu[c][1] * q}" for c, q in wanted.items())
    full_address = _clean(f"{address}, {area}")
    key = f"{name}|{email}|{full_address}|{sorted(wanted.items())}"
    turn = sum(
        isinstance(part, UserPromptPart)
        for message in ctx.messages
        if isinstance(message, ModelRequest)
        for part in message.parts
    )
    with _lock:
        if not confirmed or _previews.get(key, turn) >= turn:
            _previews.setdefault(key, turn)
            return (
                f"NOT SAVED YET. {lines}. Delivery fee Rs {fee}. TOTAL Rs {total}. "
                f"Address: {full_address}. Ask the customer to confirm."
            )
        del _previews[key]
        order_id = "ORD-" + uuid.uuid4().hex[:6].upper()
        _add("orders.csv", ORDER_COLS, {
            "order_id": order_id, "name": _clean(name), "email": email,
            "address": full_address,
            "items": "; ".join(f"{c} x{q}" for c, q in wanted.items()),
            "quantity": sum(wanted.values()), "total": total,
            "status": "confirmed", "created_at": now().isoformat(timespec="seconds"),
        })
    return f"SAVED. Order ID {order_id}, total Rs {total}."


def _free_table(day: str, start: datetime, party: int) -> int | None:
    busy = {
        int(r["table_no"])
        for r in _read("reservations.csv")
        if r["date"] == day
        and r["status"] == "confirmed"
        and abs(datetime.fromisoformat(f"{day}T{r['start_time']}") - start)
        < timedelta(minutes=90)
    }
    fits = [(seats, no) for no, seats in TABLES.items() if seats >= party and no not in busy]
    return min(fits)[1] if fits else None


def book_table(
    name: str, email: str, booking_date: str, start_time: str, party_size: int
) -> str:
    """Book a table for 90 minutes.

    Args:
        name: Customer name.
        email: Customer email.
        booking_date: Date as YYYY-MM-DD.
        start_time: 24-hour time as HH:MM.
        party_size: Number of guests.
    """
    try:
        start = datetime.strptime(f"{booking_date} {start_time}", "%Y-%m-%d %H:%M")
    except ValueError:
        return "ERROR: use date YYYY-MM-DD and time HH:MM."
    if not name.strip() or not _valid_email(email):
        return "ERROR: a name and a valid email are required."
    if party_size < 1 or party_size > 10:
        return "ERROR: party size must be 1 to 10. Larger parties contact the manager."
    if start <= now() or (start.date() - now().date()).days > 30:
        return "ERROR: book a future time, at most 30 days ahead."
    first = datetime.combine(start.date(), _opening(start.date()))
    last = datetime.combine(start.date(), time(21, 30))
    if not first <= start <= last:
        return f"ERROR: start time must be between {first:%H:%M} and 21:30."
    day = start.date().isoformat()
    with _lock:
        table = _free_table(day, start, party_size)
        if table is None:
            slots = [first + timedelta(minutes=30 * i) for i in range(20)]
            free = [
                s for s in slots
                if now() < s <= last and _free_table(day, s, party_size)
            ]
            free.sort(key=lambda s: abs(s - start))
            options = ", ".join(f"{s:%H:%M}" for s in free[:3]) or "none on this date"
            return f"ERROR: no table free then. Other times: {options}."
        booking_id = "RES-" + uuid.uuid4().hex[:6].upper()
        _add("reservations.csv", BOOKING_COLS, {
            "reservation_id": booking_id, "name": _clean(name), "email": email,
            "date": day, "start_time": f"{start:%H:%M}", "party_size": party_size,
            "table_no": table, "status": "confirmed",
        })
    return f"SAVED. Reservation ID {booking_id}, table {table}, {day} {start:%H:%M}."


def record_complaint(order_id: str, email: str, description: str) -> str:
    """Record a complaint about an existing order.

    Args:
        order_id: Order ID given by the customer.
        email: Email used on that order.
        description: What went wrong.
    """
    wanted = order_id.strip().upper()
    order = next(
        (r for r in _read("orders.csv")
         if r["order_id"] == wanted and r["email"].lower() == email.strip().lower()),
        None,
    )
    if order is None:
        return "ERROR: no order found with that Order ID and email."
    if now() - datetime.fromisoformat(order["created_at"]) > timedelta(hours=24):
        return "ERROR: complaints must be made within 24 hours. Contact the manager."
    if not description.strip():
        return "ERROR: please describe the problem."
    complaint_id = "CMP-" + uuid.uuid4().hex[:6].upper()
    with _lock:
        _add("complaints.csv", COMPLAINT_COLS, {
            "complaint_id": complaint_id, "order_id": wanted,
            "description": _clean(description), "status": "open",
            "created_at": now().isoformat(timespec="seconds"),
        })
    return f"SAVED. Complaint ID {complaint_id}. A manager reviews it within 2 working days."
