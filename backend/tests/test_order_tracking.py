from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy.dialects import postgresql

from app import api
from app.models import Order, OrderStatusHistory, User


class OrderDB:
    def __init__(self, order, customer):
        self.order = order
        self.customer = customer
        self.added = []
        self.statements = []
        self.commits = 0

    def get(self, model, ident):
        if model is Order and self.order.id == ident:
            return self.order
        if model is User and self.customer.id == ident:
            return self.customer
        return None

    def scalar(self, statement):
        self.statements.append(statement)
        return None

    def add(self, value):
        self.added.append(value)

    def commit(self):
        self.commits += 1

    def rollback(self):
        pass


def make_order(status="PREPARING"):
    return SimpleNamespace(id=uuid4(), user_id=uuid4(), order_number="GS-TEST-1", status=status, payment_method="COD", payment_status="COD_PENDING", estimated_delivery_start=None, estimated_delivery_end=None)


def test_order_status_rejects_backward_transition_and_keeps_history_unchanged():
    order = make_order()
    customer = User(id=order.user_id, email="customer@example.test", full_name="Customer", password_hash="unused", role="CUSTOMER", is_verified=True, is_active=True)
    actor = User(id=uuid4(), email="admin@example.test", full_name="Admin", password_hash="unused", role="SUPER_ADMIN", is_verified=True, is_active=True)
    db = OrderDB(order, customer)
    with pytest.raises(HTTPException) as error:
        api.update_order(order.id, api.UpdateStatus(status="CONFIRMED"), actor, db)
    assert error.value.status_code == 409
    assert order.status == "PREPARING"
    assert not db.added
    assert db.commits == 0


def test_valid_order_status_records_actor_customer_note_and_private_note(monkeypatch):
    order = make_order()
    customer = User(id=order.user_id, email="customer@example.test", full_name="Customer", password_hash="unused", role="CUSTOMER", is_verified=True, is_active=True)
    actor = User(id=uuid4(), email="admin@example.test", full_name="Admin", password_hash="unused", role="SUPER_ADMIN", is_verified=True, is_active=True)
    db = OrderDB(order, customer)
    sent = []
    monkeypatch.setattr(api, "send_order_event_email", lambda *args: sent.append(args))
    result = api.update_order(order.id, api.UpdateStatus(status="READY", note="Packed with care", admin_note="Checked packaging"), actor, db)
    history = next(row for row in db.added if isinstance(row, OrderStatusHistory))
    assert result["status"] == "READY"
    assert history.actor_id == actor.id
    assert history.customer_note == "Packed with care"
    assert history.internal_note == "Checked packaging"
    assert sent and sent[0][4] == "READY"
    with pytest.raises(HTTPException):
        api.update_order(order.id, api.UpdateStatus(status="READY"), actor, db)
    assert len(sent) == 1


def test_customer_order_details_query_is_scoped_to_authenticated_owner():
    order = make_order("PLACED")
    customer = User(id=uuid4(), email="other@example.test", full_name="Other", password_hash="unused", role="CUSTOMER", is_verified=True, is_active=True)
    db = OrderDB(order, customer)
    with pytest.raises(HTTPException) as error:
        api.order_detail(order.id, customer, db)
    assert error.value.status_code == 404
    compiled = str(db.statements[0].compile(dialect=postgresql.dialect()))
    assert "orders.user_id" in compiled
