import re
import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.api import current_user
from app.db import get_db
from app.models import User, UserAddress, DeliveryZone, Notification

router = APIRouter(tags=["customer addresses"])


class AddressIn(BaseModel):
    label: str = Field(default="Home", pattern="^(Home|Work|Other)$")
    recipient_name: str = Field(min_length=2, max_length=160)
    phone: str = Field(min_length=10, max_length=16)
    alternate_phone: str | None = Field(default=None, max_length=16)
    postal_code: str = Field(pattern=r"^\d{6}$")
    state: str = Field(min_length=2, max_length=100)
    district: str | None = Field(default=None, max_length=100)
    city: str = Field(min_length=2, max_length=100)
    locality: str | None = Field(default=None, max_length=120)
    house_number: str = Field(min_length=1, max_length=120)
    street_address: str = Field(min_length=2, max_length=240)
    landmark: str | None = Field(default=None, max_length=180)
    is_default: bool = False

    @field_validator("phone", "alternate_phone")
    @classmethod
    def validate_mobile(cls, value):
        if value is not None and not re.fullmatch(r"\+?[0-9]{10,15}", value.strip()):
            raise ValueError("Enter a valid mobile number")
        return value.strip() if value else value


def address_dict(row: UserAddress):
    return {key: getattr(row, key) for key in (
        "id", "label", "recipient_name", "phone", "alternate_phone", "postal_code", "state", "district",
        "city", "locality", "house_number", "street_address", "landmark", "is_default",
    )} | {"id": str(row.id)}


@router.get("/addresses")
def list_addresses(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(UserAddress).where(UserAddress.user_id == user.id).order_by(UserAddress.is_default.desc(), UserAddress.id)).all()
    return [address_dict(row) for row in rows]


@router.post("/addresses", status_code=201)
def create_address(data: AddressIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if data.is_default:
        db.execute(update(UserAddress).where(UserAddress.user_id == user.id).values(is_default=False))
    row = UserAddress(user_id=user.id, **data.model_dump())
    db.add(row)
    db.commit()
    db.refresh(row)
    return address_dict(row)


@router.put("/addresses/{address_id}")
def update_address(address_id: uuid.UUID, data: AddressIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    row = db.scalar(select(UserAddress).where(UserAddress.id == address_id, UserAddress.user_id == user.id).with_for_update())
    if not row:
        raise HTTPException(404, "Address not found")
    if data.is_default:
        db.execute(update(UserAddress).where(UserAddress.user_id == user.id, UserAddress.id != row.id).values(is_default=False))
    for key, value in data.model_dump().items():
        setattr(row, key, value)
    db.commit()
    db.refresh(row)
    return address_dict(row)


@router.delete("/addresses/{address_id}")
def delete_address(address_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    row = db.scalar(select(UserAddress).where(UserAddress.id == address_id, UserAddress.user_id == user.id))
    if not row:
        raise HTTPException(404, "Address not found")
    db.delete(row)
    db.commit()
    return {"deleted": True}


@router.get("/delivery-serviceability/{pincode}")
def delivery_serviceability(pincode: str, db: Session = Depends(get_db)):
    if not re.fullmatch(r"\d{6}", pincode):
        raise HTTPException(422, "Enter a valid six-digit Indian PIN code")
    zones = db.scalars(select(DeliveryZone).where(DeliveryZone.is_active.is_(True))).all()
    if not zones:
        return {"pincode": pincode, "serviceable": True, "delivery_fee": None, "message": "Serviceability will be confirmed when the shop prepares your order."}
    matching = [zone for zone in zones if pincode.startswith(zone.postal_code_prefix)]
    if not matching:
        return {"pincode": pincode, "serviceable": False, "delivery_fee": None}
    zone = max(matching, key=lambda item: len(item.postal_code_prefix))
    return {"pincode": pincode, "serviceable": True, "delivery_fee": str(zone.delivery_fee), "zone": zone.name}


@router.get("/notifications")
def customer_notifications(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Notification).where(Notification.user_id == user.id).order_by(Notification.created_at.desc()).limit(100)).all()
    return [{"id": str(row.id), "title": row.title, "body": row.body, "read_at": row.read_at.isoformat() if row.read_at else None, "created_at": row.created_at.isoformat()} for row in rows]


@router.get("/notifications/{notification_id}")
def customer_notification(notification_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    row = db.scalar(select(Notification).where(Notification.id == notification_id, Notification.user_id == user.id))
    if not row:
        raise HTTPException(404, "Notification not found")
    return {"id": str(row.id), "title": row.title, "body": row.body, "read_at": row.read_at.isoformat() if row.read_at else None, "created_at": row.created_at.isoformat()}


@router.patch("/notifications/{notification_id}/read")
def mark_notification_read(notification_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    row = db.scalar(select(Notification).where(Notification.id == notification_id, Notification.user_id == user.id))
    if not row:
        raise HTTPException(404, "Notification not found")
    if row.read_at is None:
        from datetime import datetime, timezone
        row.read_at = datetime.now(timezone.utc)
        db.commit()
    return {"read": True}
