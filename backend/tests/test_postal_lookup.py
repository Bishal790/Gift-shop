import json

import pytest
from fastapi import HTTPException

from app import postal_lookup


class Response:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self, _limit):
        return json.dumps(self.payload).encode()


def test_pincode_lookup_returns_multiple_offices_and_caches_result(monkeypatch):
    postal_lookup._CACHE.clear()
    calls = []
    payload = [{"Status": "Success", "PostOffice": [
        {"Name": "Central Post Office", "District": "Pune", "State": "Maharashtra", "DeliveryStatus": "Delivery"},
        {"Name": "Market Post Office", "District": "Pune", "State": "Maharashtra", "DeliveryStatus": "Non-Delivery"},
    ]}]
    monkeypatch.setattr(postal_lookup, "urlopen", lambda request, timeout: (calls.append((request.full_url, timeout)) or Response(payload)))
    first = postal_lookup.pincode_lookup("411001")
    second = postal_lookup.pincode_lookup("411001")
    assert first["state"] == "Maharashtra"
    assert first["districts"] == ["Pune"]
    assert len(first["post_offices"]) == 2
    assert second == first
    assert len(calls) == 1
    assert calls[0][1] <= 4


def test_invalid_pincode_has_friendly_not_found_result(monkeypatch):
    postal_lookup._CACHE.clear()
    monkeypatch.setattr(postal_lookup, "urlopen", lambda *_args, **_kwargs: Response([{"Status": "Error", "PostOffice": None}]))
    with pytest.raises(HTTPException) as error:
        postal_lookup.pincode_lookup("999999")
    assert error.value.status_code == 404


def test_postal_api_failure_returns_manual_entry_fallback(monkeypatch):
    postal_lookup._CACHE.clear()
    def fail(*_args, **_kwargs):
        raise TimeoutError()
    monkeypatch.setattr(postal_lookup, "urlopen", fail)
    with pytest.raises(HTTPException) as error:
        postal_lookup.pincode_lookup("411001")
    assert error.value.status_code == 503
    assert "manually" in error.value.detail
