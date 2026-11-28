"""Server-side India PIN lookup with bounded timeout and an in-process TTL cache."""
import json
import re
import time
from threading import Lock
from urllib.error import URLError
from urllib.request import Request, urlopen

from fastapi import APIRouter, HTTPException, Path

router = APIRouter(prefix="/locations", tags=["locations"])
_CACHE: dict[str, tuple[float, list[dict]]] = {}
_LOCK = Lock()
_TTL_SECONDS = 12 * 60 * 60
_MAX_CACHE_ENTRIES = 256


def fetch_post_offices(pincode: str) -> list[dict]:
    """Fetch post offices only; no customer address or identity is sent upstream."""
    now = time.monotonic()
    with _LOCK:
        cached = _CACHE.get(pincode)
        if cached and cached[0] > now:
            return cached[1]
    request = Request(
        f"https://api.postalpincode.in/pincode/{pincode}",
        headers={"Accept": "application/json", "User-Agent": "GiftStudio/1.0 postal lookup"},
    )
    try:
        with urlopen(request, timeout=3.5) as response:
            payload = json.loads(response.read(1024 * 1024))
    except (OSError, URLError, TimeoutError, ValueError) as exc:
        raise HTTPException(503, "PIN lookup is temporarily unavailable. You can enter the address manually.") from exc
    result = payload[0] if isinstance(payload, list) and payload else {}
    offices = result.get("PostOffice") if result.get("Status", "").lower() == "success" else None
    if not isinstance(offices, list) or not offices:
        raise HTTPException(404, "No postal offices were found for this PIN code.")
    clean = []
    for office in offices:
        if not isinstance(office, dict):
            continue
        clean.append({
            "name": str(office.get("Name") or "")[:120],
            "district": str(office.get("District") or "")[:100],
            "state": str(office.get("State") or "")[:100],
            "delivery_status": str(office.get("DeliveryStatus") or "")[:40],
            "branch_type": str(office.get("BranchType") or "")[:80],
        })
    if not clean:
        raise HTTPException(404, "No postal offices were found for this PIN code.")
    with _LOCK:
        if len(_CACHE) >= _MAX_CACHE_ENTRIES:
            expired = [key for key, (expires, _) in _CACHE.items() if expires <= now]
            for key in expired:
                _CACHE.pop(key, None)
            if len(_CACHE) >= _MAX_CACHE_ENTRIES:
                _CACHE.pop(next(iter(_CACHE)))
        _CACHE[pincode] = (now + _TTL_SECONDS, clean)
    return clean


@router.get("/pincode/{pincode}")
def pincode_lookup(pincode: str = Path(pattern=r"^\d{6}$")):
    offices = fetch_post_offices(pincode)
    states = sorted({office["state"] for office in offices if office["state"]})
    districts = sorted({office["district"] for office in offices if office["district"]})
    return {
        "pincode": pincode,
        "state": states[0] if len(states) == 1 else None,
        "states": states,
        "districts": districts,
        "post_offices": offices,
        "source": "India PIN Code / Post Office directory",
    }
