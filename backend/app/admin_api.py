"""Superadmin-only catalog and operations API."""
import re
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.api import admin, current_user
from app.db import get_db
from app.core import settings
from app.storage import validate_private_record_key, media_response, normalize_catalog_media_url, StorageError
from app.models import (
    AuditLog, Banner, BusinessSetting, Cart, CartItem, Category, CustomGiftQuotation,
    CustomGiftRequest, CustomerActivity, DeliveryAssignment, DeliveryPersonnel,
    DeliveryZone, Occasion, Order, OrderAddress, OrderItem, OrderItemCustomization,
    OrderStatusHistory, Payment, PaymentSubmission, PaymentVerification, Product,
    ProductCustomizationOption, ProductImage, ProductOccasion, User, Wishlist, FileUpload, Notification, CustomGiftRequestImage,
)

router = APIRouter(prefix="/admin", tags=["admin workspace"], dependencies=[Depends(admin)])


def audit(db: Session, actor: User, action: str, entity: str, ident: object):
    db.add(AuditLog(actor_id=actor.id, action=action, entity_type=entity, entity_id=str(ident)))


def evidence_href(value: str | None):
    if value and value.startswith("private-file:"):
        return f"{settings.api_prefix}/admin/payment-evidence/{value.split(':', 1)[1]}"
    return None


def slugify(value: str) -> str:
    value = re.sub(r"[^a-zA-Z0-9]+", "-", value.strip().lower()).strip("-")
    return value[:190] or "item"


def product_dict(p: Product):
    images = sorted(p.images, key=lambda i: (not i.is_primary, i.sort_order, str(i.id)))
    return {
        "id": str(p.id), "name": p.name, "slug": p.slug, "sku": p.sku,
        "short_description": p.short_description, "description": p.description,
        "price": float(p.price), "compare_at_price": float(p.compare_at_price) if p.compare_at_price is not None else None,
        "category_id": str(p.category_id) if p.category_id else None,
        "category": p.category.name if p.category else None,
        "occasion_ids": [str(x) for x in getattr(p, "_occasion_ids", [])],
        "images": [{"id": str(i.id), "image_url": normalize_catalog_media_url(i.image_url), "alt_text": i.alt_text, "sort_order": i.sort_order, "is_primary": i.is_primary} for i in images],
        "image_url": normalize_catalog_media_url(images[0].image_url) if images else None,
        "customization_options": [{"id": str(o.id), "label": o.label, "option_type": o.option_type, "required": o.required, "price_adjustment": float(o.price_adjustment)} for o in getattr(p, "_options", [])],
        "stock_quantity": p.stock_quantity, "made_to_order": p.made_to_order,
        "preparation_days": p.preparation_days, "is_customizable": p.is_customizable,
        "is_featured": p.is_featured, "allow_gift_message": p.allow_gift_message,
        "allow_customer_photo_upload": p.allow_customer_photo_upload,
        "gift_wrapping_available": p.gift_wrapping_available,
        "is_published": p.is_published, "created_at": p.created_at.isoformat(),
    }


def load_products(db: Session, query):
    rows = db.scalars(query.options(joinedload(Product.category), joinedload(Product.images))).unique().all()
    if not rows:
        return rows
    ids = [p.id for p in rows]
    associations = db.execute(select(ProductOccasion.product_id, ProductOccasion.occasion_id).where(ProductOccasion.product_id.in_(ids))).all()
    options = db.scalars(select(ProductCustomizationOption).where(ProductCustomizationOption.product_id.in_(ids)).order_by(ProductCustomizationOption.id)).all()
    by_product: dict[uuid.UUID, list] = {}
    for product_id, occasion_id in associations:
        by_product.setdefault(product_id, []).append(occasion_id)
    option_map: dict[uuid.UUID, list] = {}
    for option in options:
        option_map.setdefault(option.product_id, []).append(option)
    for product in rows:
        product._occasion_ids = by_product.get(product.id, [])
        product._options = option_map.get(product.id, [])
    return rows


class ImageIn(BaseModel):
    image_url: str = Field(min_length=1, max_length=500)
    alt_text: str = Field(default="", max_length=200)
    sort_order: int = Field(default=0, ge=0)
    is_primary: bool = False


class CustomizationIn(BaseModel):
    label: str = Field(min_length=1, max_length=120)
    option_type: str = Field(default="text", pattern="^(text|select|file|checkbox)$")
    required: bool = False
    price_adjustment: Decimal = Field(default=Decimal("0"), ge=0)


class ProductIn(BaseModel):
    name: str = Field(min_length=2, max_length=180)
    slug: str | None = Field(default=None, max_length=200)
    sku: str | None = Field(default=None, max_length=64)
    short_description: str = Field(default="", max_length=400)
    description: str = ""
    category_id: uuid.UUID | None = None
    occasion_ids: list[uuid.UUID] = Field(default_factory=list)
    price: Decimal = Field(ge=0)
    compare_at_price: Decimal | None = Field(default=None, ge=0)
    stock_quantity: int = Field(default=0, ge=0)
    made_to_order: bool = True
    preparation_days: int = Field(default=3, ge=0, le=365)
    images: list[ImageIn] = Field(default_factory=list)
    is_featured: bool = False
    is_customizable: bool = False
    customization_options: list[CustomizationIn] = Field(default_factory=list)
    allow_gift_message: bool = False
    allow_customer_photo_upload: bool = False
    gift_wrapping_available: bool = False
    is_published: bool = False

    @field_validator("sku")
    @classmethod
    def clean_sku(cls, value):
        return value.strip() or None if value is not None else None


class CategoryIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    slug: str | None = Field(default=None, max_length=140)
    description: str = ""
    image_url: str | None = Field(default=None, max_length=500)
    is_active: bool = True
    sort_order: int = Field(default=0, ge=0)


class OccasionIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    slug: str | None = Field(default=None, max_length=120)
    image_url: str | None = Field(default=None, max_length=500)
    is_active: bool = True
    sort_order: int = Field(default=0, ge=0)


class BannerIn(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    image_url: str = Field(min_length=1, max_length=500)
    link_url: str | None = Field(default=None, max_length=500)
    is_active: bool = True
    sort_order: int = Field(default=0, ge=0)


class CustomerStatusIn(BaseModel):
    is_active: bool


class OrderAssignmentIn(BaseModel):
    personnel_id: uuid.UUID


class DeliveryEstimateIn(BaseModel):
    start: datetime | None = None
    end: datetime | None = None

    @field_validator("end")
    @classmethod
    def valid_range(cls, value, info):
        start = info.data.get("start")
        if start and value and value < start:
            raise ValueError("Estimated delivery end must not be before the start")
        return value


class PersonnelIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    phone: str = Field(min_length=5, max_length=32)
    is_active: bool = True


class ZoneIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    postal_code_prefix: str = Field(min_length=1, max_length=16)
    delivery_fee: Decimal = Field(default=Decimal("0"), ge=0)
    is_active: bool = True


class RequestUpdateIn(BaseModel):
    status: str = Field(pattern="^(SUBMITTED|IN_REVIEW|QUOTED|ACCEPTED|DECLINED|COMPLETED)$")


class QuoteIn(BaseModel):
    price: Decimal = Field(ge=0)
    message: str = Field(min_length=1, max_length=4000)
    expires_at: datetime | None = None


class NotificationIn(BaseModel):
    user_id: uuid.UUID
    title: str = Field(min_length=2, max_length=160)
    body: str = Field(min_length=1, max_length=4000)


class SettingsIn(BaseModel):
    values: dict[str, str | int | bool]


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db)):
    today = datetime.now(timezone.utc).date()
    order_count = db.scalar(select(func.count(Order.id))) or 0
    statuses = {status: count for status, count in db.execute(select(Order.status, func.count(Order.id)).group_by(Order.status)).all()}
    paid = db.scalar(select(func.coalesce(func.sum(Order.total), 0)).where(Order.payment_status.in_(["VERIFIED", "COLLECTED"]))) or 0
    paid_today = db.scalar(select(func.coalesce(func.sum(Order.total), 0)).where(func.date(Order.created_at) == today, Order.payment_status.in_(["VERIFIED", "COLLECTED"]))) or 0
    low_stock = db.scalar(select(func.count(Product.id)).where(Product.is_published.is_(True), Product.made_to_order.is_(False), Product.stock_quantity <= 5)) or 0
    pending_payment = db.scalar(select(func.count(Payment.id)).where(Payment.status.in_(["PENDING", "VERIFICATION_PENDING"]))) or 0
    recent = db.scalars(select(Order).order_by(Order.created_at.desc()).limit(8)).all()
    popular = db.execute(select(OrderItem.product_id, OrderItem.product_name, func.sum(OrderItem.quantity).label("units")).group_by(OrderItem.product_id, OrderItem.product_name).order_by(func.sum(OrderItem.quantity).desc()).limit(6)).all()
    trend = db.execute(select(func.date(Order.created_at), func.coalesce(func.sum(Order.total), 0)).where(Order.created_at >= datetime.now(timezone.utc) - timedelta(days=30), Order.payment_status.in_(["VERIFIED", "COLLECTED"])).group_by(func.date(Order.created_at)).order_by(func.date(Order.created_at))).all()
    return {
        "revenue_total": float(paid), "revenue_today": float(paid_today), "orders_total": order_count,
        "orders_by_status": statuses,
        "active_products": db.scalar(select(func.count(Product.id)).where(Product.is_published.is_(True))) or 0,
        "customers_total": db.scalar(select(func.count(User.id)).where(User.role == "CUSTOMER")) or 0,
        "pending_payment_verification": pending_payment, "low_stock_products": low_stock,
        "custom_requests_pending": db.scalar(select(func.count(CustomGiftRequest.id)).where(CustomGiftRequest.status.in_(["SUBMITTED", "IN_REVIEW"]))) or 0,
        "wishlist_events": db.scalar(select(func.count(Wishlist.id))) or 0,
        "cart_items": db.scalar(select(func.coalesce(func.sum(CartItem.quantity), 0))) or 0,
        "sales_trend": [{"date": str(day), "revenue": float(amount)} for day, amount in trend],
        "recent_orders": [{"id": str(o.id), "order_number": o.order_number, "status": o.status, "payment_status": o.payment_status, "total": float(o.total), "created_at": o.created_at.isoformat()} for o in recent],
        "popular_products": [{"product_id": str(pid) if pid else None, "name": name, "units": int(units)} for pid, name, units in popular],
    }


@router.get("/products")
def products(search: str | None = None, status: str | None = None, category_id: uuid.UUID | None = None, page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100), db: Session = Depends(get_db)):
    query = select(Product)
    if search:
        term = f"%{search.strip()}%"
        query = query.where(or_(Product.name.ilike(term), Product.slug.ilike(term), Product.sku.ilike(term)))
    if status == "published": query = query.where(Product.is_published.is_(True))
    elif status == "draft": query = query.where(Product.is_published.is_(False))
    if category_id: query = query.where(Product.category_id == category_id)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = load_products(db, query.order_by(Product.created_at.desc()).offset((page - 1) * page_size).limit(page_size))
    return {"items": [product_dict(p) for p in rows], "total": total, "page": page, "page_size": page_size}


@router.post("/products", status_code=201)
def create_product(data: ProductIn, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    payload = data.model_dump()
    payload["slug"] = (data.slug or slugify(data.name)).strip().lower()
    if db.scalar(select(Product.id).where(Product.slug == payload["slug"])): raise HTTPException(409, "Product slug already exists")
    if data.sku and db.scalar(select(Product.id).where(Product.sku == data.sku)): raise HTTPException(409, "SKU already exists")
    if data.category_id and not db.get(Category, data.category_id): raise HTTPException(422, "Choose an existing category")
    if data.occasion_ids and len(db.scalars(select(Occasion.id).where(Occasion.id.in_(data.occasion_ids), Occasion.is_active.is_(True))).all()) != len(set(data.occasion_ids)): raise HTTPException(422, "Choose active occasions")
    fields = {k: payload[k] for k in ("name", "slug", "sku", "short_description", "description", "category_id", "price", "compare_at_price", "stock_quantity", "made_to_order", "preparation_days", "is_featured", "is_customizable", "allow_gift_message", "allow_customer_photo_upload", "gift_wrapping_available", "is_published")}
    product = Product(**fields); db.add(product); db.flush()
    _save_product_relations(db, product, data)
    audit(db, actor, "product.create", "product", product.id); db.commit()
    rows = load_products(db, select(Product).where(Product.id == product.id))
    return product_dict(rows[0])


def _save_product_relations(db: Session, product: Product, data: ProductIn):
    if data.images:
        primary_count = sum(1 for image in data.images if image.is_primary)
        if primary_count > 1: raise HTTPException(422, "Select at most one primary image")
        for index, image in enumerate(data.images):
            db.add(ProductImage(product_id=product.id, image_url=image.image_url, alt_text=image.alt_text or product.name, sort_order=image.sort_order if image.sort_order else index, is_primary=image.is_primary or (primary_count == 0 and index == 0)))
    for occasion_id in set(data.occasion_ids): db.add(ProductOccasion(product_id=product.id, occasion_id=occasion_id))
    for option in data.customization_options: db.add(ProductCustomizationOption(product_id=product.id, **option.model_dump()))


@router.get("/products/{product_id}")
def product_detail(product_id: uuid.UUID, db: Session = Depends(get_db)):
    rows = load_products(db, select(Product).where(Product.id == product_id))
    if not rows: raise HTTPException(404, "Product not found")
    return product_dict(rows[0])


@router.put("/products/{product_id}")
def update_product(product_id: uuid.UUID, data: ProductIn, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    product = db.get(Product, product_id)
    if not product: raise HTTPException(404, "Product not found")
    payload = data.model_dump()
    slug = (data.slug or slugify(data.name)).strip().lower()
    if db.scalar(select(Product.id).where(Product.slug == slug, Product.id != product.id)): raise HTTPException(409, "Product slug already exists")
    if data.sku and db.scalar(select(Product.id).where(Product.sku == data.sku, Product.id != product.id)): raise HTTPException(409, "SKU already exists")
    if data.category_id and not db.get(Category, data.category_id): raise HTTPException(422, "Choose an existing category")
    if data.occasion_ids and len(db.scalars(select(Occasion.id).where(Occasion.id.in_(data.occasion_ids), Occasion.is_active.is_(True))).all()) != len(set(data.occasion_ids)): raise HTTPException(422, "Choose active occasions")
    for key in ("name", "sku", "short_description", "description", "category_id", "price", "compare_at_price", "stock_quantity", "made_to_order", "preparation_days", "is_featured", "is_customizable", "allow_gift_message", "allow_customer_photo_upload", "gift_wrapping_available", "is_published"):
        setattr(product, key, payload[key])
    product.slug = slug
    db.execute(delete(ProductImage).where(ProductImage.product_id == product.id))
    db.execute(delete(ProductOccasion).where(ProductOccasion.product_id == product.id))
    db.execute(delete(ProductCustomizationOption).where(ProductCustomizationOption.product_id == product.id))
    _save_product_relations(db, product, data)
    audit(db, actor, "product.update", "product", product.id); db.commit()
    rows = load_products(db, select(Product).where(Product.id == product.id))
    return product_dict(rows[0])


@router.patch("/products/{product_id}/publish")
def publish_product(product_id: uuid.UUID, is_published: bool, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    product = db.get(Product, product_id)
    if not product: raise HTTPException(404, "Product not found")
    if is_published and not product.name.strip(): raise HTTPException(422, "A product name is required before publishing")
    product.is_published = is_published
    audit(db, actor, "product.publish" if is_published else "product.unpublish", "product", product.id); db.commit()
    return {"id": str(product.id), "is_published": product.is_published}


@router.delete("/products/{product_id}")
def archive_product(product_id: uuid.UUID, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    product = db.get(Product, product_id)
    if not product: raise HTTPException(404, "Product not found")
    product.is_published = False
    audit(db, actor, "product.archive", "product", product.id); db.commit()
    return {"id": str(product.id), "archived": True}


@router.get("/categories")
def categories(db: Session = Depends(get_db)):
    rows = db.scalars(select(Category).order_by(Category.sort_order, Category.name)).all()
    return [{"id": str(x.id), "name": x.name, "slug": x.slug, "description": x.description, "image_url": normalize_catalog_media_url(x.image_url), "is_active": x.is_active, "sort_order": x.sort_order, "product_count": db.scalar(select(func.count(Product.id)).where(Product.category_id == x.id)) or 0} for x in rows]


@router.post("/categories", status_code=201)
def create_category(data: CategoryIn, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    slug = (data.slug or slugify(data.name))[:140]
    if db.scalar(select(Category.id).where(or_(Category.slug == slug, Category.name.ilike(data.name)))): raise HTTPException(409, "Category name or slug already exists")
    row = Category(name=data.name.strip(), slug=slug, description=data.description, image_url=data.image_url, is_active=data.is_active, sort_order=data.sort_order)
    db.add(row); db.flush(); audit(db, actor, "category.create", "category", row.id); db.commit()
    return {"id": str(row.id), "name": row.name, "slug": row.slug, "description": row.description, "image_url": row.image_url, "is_active": row.is_active, "sort_order": row.sort_order}


@router.put("/categories/{category_id}")
def update_category(category_id: uuid.UUID, data: CategoryIn, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    row = db.get(Category, category_id)
    if not row: raise HTTPException(404, "Category not found")
    slug = (data.slug or slugify(data.name))[:140]
    if db.scalar(select(Category.id).where(or_(Category.slug == slug, Category.name.ilike(data.name)), Category.id != row.id)): raise HTTPException(409, "Category name or slug already exists")
    for key, value in {"name": data.name.strip(), "slug": slug, "description": data.description, "image_url": data.image_url, "is_active": data.is_active, "sort_order": data.sort_order}.items(): setattr(row, key, value)
    audit(db, actor, "category.update", "category", row.id); db.commit()
    return {"id": str(row.id), "name": row.name, "slug": row.slug, "description": row.description, "image_url": row.image_url, "is_active": row.is_active, "sort_order": row.sort_order}


@router.delete("/categories/{category_id}")
def archive_category(category_id: uuid.UUID, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    row = db.get(Category, category_id)
    if not row: raise HTTPException(404, "Category not found")
    if db.scalar(select(func.count(Product.id)).where(Product.category_id == row.id)): raise HTTPException(409, "This category still has products. Disable it instead of deleting it.")
    db.delete(row); audit(db, actor, "category.delete", "category", category_id); db.commit(); return {"deleted": True}


@router.get("/occasions")
def occasions(db: Session = Depends(get_db)):
    return [{"id": str(x.id), "name": x.name, "slug": x.slug, "image_url": normalize_catalog_media_url(x.image_url), "is_active": x.is_active, "sort_order": x.sort_order, "product_count": db.scalar(select(func.count(ProductOccasion.product_id)).where(ProductOccasion.occasion_id == x.id)) or 0} for x in db.scalars(select(Occasion).order_by(Occasion.sort_order, Occasion.name)).all()]


@router.post("/occasions", status_code=201)
def create_occasion(data: OccasionIn, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    slug = (data.slug or slugify(data.name))[:120]
    if db.scalar(select(Occasion.id).where(or_(Occasion.slug == slug, Occasion.name.ilike(data.name)))): raise HTTPException(409, "Occasion name or slug already exists")
    row = Occasion(name=data.name.strip(), slug=slug, image_url=data.image_url, is_active=data.is_active, sort_order=data.sort_order)
    db.add(row); db.flush(); audit(db, actor, "occasion.create", "occasion", row.id); db.commit()
    return {"id": str(row.id), "name": row.name, "slug": row.slug, "image_url": row.image_url, "is_active": row.is_active, "sort_order": row.sort_order}


@router.put("/occasions/{occasion_id}")
def update_occasion(occasion_id: uuid.UUID, data: OccasionIn, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    row = db.get(Occasion, occasion_id)
    if not row: raise HTTPException(404, "Occasion not found")
    slug = (data.slug or slugify(data.name))[:120]
    if db.scalar(select(Occasion.id).where(or_(Occasion.slug == slug, Occasion.name.ilike(data.name)), Occasion.id != row.id)): raise HTTPException(409, "Occasion name or slug already exists")
    row.name, row.slug, row.image_url, row.is_active, row.sort_order = data.name.strip(), slug, data.image_url, data.is_active, data.sort_order
    audit(db, actor, "occasion.update", "occasion", row.id); db.commit()
    return {"id": str(row.id), "name": row.name, "slug": row.slug, "image_url": row.image_url, "is_active": row.is_active, "sort_order": row.sort_order}


@router.delete("/occasions/{occasion_id}")
def archive_occasion(occasion_id: uuid.UUID, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    row = db.get(Occasion, occasion_id)
    if not row: raise HTTPException(404, "Occasion not found")
    row.is_active = False; audit(db, actor, "occasion.archive", "occasion", row.id); db.commit(); return {"archived": True}


@router.get("/orders")
def orders(search: str | None = None, status: str | None = None, payment_status: str | None = None, page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100), db: Session = Depends(get_db)):
    query = select(Order, User.full_name, User.email).join(User, User.id == Order.user_id)
    if search:
        term = f"%{search.strip()}%"
        query = query.where(or_(Order.order_number.ilike(term), User.full_name.ilike(term), User.email.ilike(term)))
    if status: query = query.where(Order.status == status)
    if payment_status: query = query.where(Order.payment_status == payment_status)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.execute(query.order_by(Order.created_at.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return {"items": [{"id": str(o.id), "order_number": o.order_number, "status": o.status, "payment_status": o.payment_status, "payment_method": o.payment_method, "total": float(o.total), "created_at": o.created_at.isoformat(), "customer": name, "email": email} for o, name, email in rows], "total": total, "page": page, "page_size": page_size}


@router.get("/orders/{order_id}")
def order_detail(order_id: uuid.UUID, db: Session = Depends(get_db)):
    order = db.get(Order, order_id)
    if not order: raise HTTPException(404, "Order not found")
    user = db.get(User, order.user_id)
    address = db.scalar(select(OrderAddress).where(OrderAddress.order_id == order.id))
    items = db.scalars(select(OrderItem).where(OrderItem.order_id == order.id)).all()
    payment = db.scalar(select(Payment).where(Payment.order_id == order.id))
    submission = db.scalar(select(PaymentSubmission).where(PaymentSubmission.payment_id == payment.id).order_by(PaymentSubmission.submitted_at.desc())) if payment else None
    history = db.scalars(select(OrderStatusHistory).where(OrderStatusHistory.order_id == order.id).order_by(OrderStatusHistory.created_at)).all()
    assignment = db.execute(select(DeliveryAssignment, DeliveryPersonnel).join(DeliveryPersonnel, DeliveryPersonnel.id == DeliveryAssignment.personnel_id).where(DeliveryAssignment.order_id == order.id).order_by(DeliveryAssignment.assigned_at.desc())).first()
    return {
        "id": str(order.id), "order_number": order.order_number, "status": order.status, "payment_status": order.payment_status,
        "payment_method": order.payment_method, "subtotal": float(order.subtotal), "delivery_fee": float(order.delivery_fee), "total": float(order.total),
        "customer_note": order.customer_note, "created_at": order.created_at.isoformat(), "estimated_delivery_start": order.estimated_delivery_start.isoformat() if order.estimated_delivery_start else None, "estimated_delivery_end": order.estimated_delivery_end.isoformat() if order.estimated_delivery_end else None,
        "customer": {"id": str(user.id), "name": user.full_name, "email": user.email, "phone": user.phone} if user else None,
        "address": {"recipient_name": address.recipient_name, "phone": address.phone, "line1": address.line1, "line2": address.line2, "city": address.city, "state": address.state, "postal_code": address.postal_code} if address else None,
        "items": [{"id": str(item.id), "product_id": str(item.product_id), "name": item.product_name, "unit_price": float(item.unit_price), "quantity": item.quantity, "customization": item.customization} for item in items],
        "payment": {"id": str(payment.id), "amount": float(payment.amount), "method": payment.method, "status": payment.status, "utr": submission.utr if submission else None, "evidence_url": evidence_href(submission.evidence_url) if submission else None} if payment else None,
        "history": [{"status": h.status, "note": h.customer_note, "internal_note": h.internal_note, "actor_id": str(h.actor_id) if h.actor_id else None, "created_at": h.created_at.isoformat()} for h in history],
        "delivery_assignment": {"id": str(assignment[0].id), "assigned_at": assignment[0].assigned_at.isoformat(), "personnel_id": str(assignment[1].id), "name": assignment[1].name, "phone": assignment[1].phone} if assignment else None,
    }


@router.get("/payments")
def payments(db: Session = Depends(get_db)):
    latest_utr = select(PaymentSubmission.utr).where(PaymentSubmission.payment_id == Payment.id).order_by(PaymentSubmission.submitted_at.desc()).limit(1).scalar_subquery()
    latest_evidence = select(PaymentSubmission.evidence_url).where(PaymentSubmission.payment_id == Payment.id).order_by(PaymentSubmission.submitted_at.desc()).limit(1).scalar_subquery()
    rows = db.execute(select(Payment, Order, latest_utr, latest_evidence).join(Order, Order.id == Payment.order_id).order_by(Payment.created_at.desc())).all()
    result=[]
    for payment, order, utr, evidence in rows:
        evidence_url=evidence_href(evidence)
        result.append({"id":str(payment.id),"order_id":str(order.id),"order_number":order.order_number,"method":payment.method,"amount":float(payment.amount),"status":payment.status,"utr":utr,"evidence_url":evidence_url,"created_at":payment.created_at.isoformat()})
    return result


@router.patch("/payments/{payment_id}/cod-collection")
def set_cod_collection(payment_id: uuid.UUID, collected: bool, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    payment=db.get(Payment,payment_id)
    if not payment or payment.method!="COD":raise HTTPException(404,"COD payment not found")
    if payment.status not in {"COD_PENDING","COLLECTED"}:raise HTTPException(409,"COD collection cannot be changed for this payment")
    order=db.get(Order,payment.order_id)
    payment.status="COLLECTED" if collected else "COD_PENDING"
    order.payment_status=payment.status
    db.add(PaymentVerification(payment_id=payment.id,admin_id=actor.id,decision=payment.status,note="COD collection status updated"))
    audit(db,actor,"payment.cod_collection","payment",payment.id);db.commit()
    return {"payment_status":payment.status,"order_status":order.status}


@router.get("/payment-evidence/{file_id}")
def read_payment_evidence(file_id: uuid.UUID, db: Session = Depends(get_db)):
    record=db.get(FileUpload,file_id)
    if not record or not record.is_private:
        raise HTTPException(404,"Payment evidence not found")
    if not db.scalar(select(PaymentSubmission.id).where(PaymentSubmission.evidence_url==f"private-file:{file_id}")):
        raise HTTPException(404,"Payment evidence not found")
    try:key=validate_private_record_key(record.storage_key,"payment-evidence")
    except ValueError:raise HTTPException(404,"Payment evidence not found")
    try:return media_response(key,record.content_type,"payment-evidence.webp",redirect_s3=False)
    except (ValueError,FileNotFoundError,StorageError):raise HTTPException(404,"Payment evidence not found")


@router.post("/orders/{order_id}/assign")
def assign_delivery(order_id: uuid.UUID, data: OrderAssignmentIn, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    order = db.get(Order, order_id); person = db.get(DeliveryPersonnel, data.personnel_id)
    if not order: raise HTTPException(404, "Order not found")
    if not person or not person.is_active: raise HTTPException(422, "Choose an active delivery person")
    if order.status not in {"READY", "OUT_FOR_DELIVERY"}: raise HTTPException(409, "Only ready orders can be assigned for delivery")
    assignment = DeliveryAssignment(order_id=order.id, personnel_id=person.id); db.add(assignment)
    audit(db, actor, "delivery.assign", "order", order.id); db.commit()
    return {"id": str(assignment.id), "order_id": str(order.id), "personnel_id": str(person.id), "name": person.name, "phone": person.phone}


@router.patch("/orders/{order_id}/delivery-estimate")
def set_delivery_estimate(order_id: uuid.UUID, data: DeliveryEstimateIn, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    order = db.get(Order, order_id)
    if not order: raise HTTPException(404, "Order not found")
    order.estimated_delivery_start = data.start
    order.estimated_delivery_end = data.end
    audit(db, actor, "order.delivery_estimate", "order", order.id); db.commit()
    return {"estimated_delivery_start": order.estimated_delivery_start.isoformat() if order.estimated_delivery_start else None, "estimated_delivery_end": order.estimated_delivery_end.isoformat() if order.estimated_delivery_end else None}


@router.get("/customers")
def customers(search: str | None = None, page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100), db: Session = Depends(get_db)):
    query = select(User).where(User.role == "CUSTOMER")
    if search:
        term = f"%{search.strip()}%"; query = query.where(or_(User.full_name.ilike(term), User.email.ilike(term), User.phone.ilike(term)))
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    users = db.scalars(query.order_by(User.created_at.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return {"items": [{"id": str(u.id), "name": u.full_name, "email": u.email, "phone": u.phone, "is_active": u.is_active, "is_verified": u.is_verified, "marketing_consent": u.marketing_consent, "created_at": u.created_at.isoformat(), "order_count": db.scalar(select(func.count(Order.id)).where(Order.user_id == u.id)) or 0, "purchase_total": float(db.scalar(select(func.coalesce(func.sum(Order.total), 0)).where(Order.user_id == u.id, Order.payment_status.in_(["VERIFIED", "COLLECTED"]))) or 0)} for u in users], "total": total}


@router.get("/customers/{customer_id}")
def customer_detail(customer_id: uuid.UUID, db: Session = Depends(get_db)):
    user = db.get(User, customer_id)
    if not user or user.role != "CUSTOMER": raise HTTPException(404, "Customer not found")
    orders = db.scalars(select(Order).where(Order.user_id == user.id).order_by(Order.created_at.desc())).all()
    return {"id": str(user.id), "name": user.full_name, "email": user.email, "phone": user.phone, "is_active": user.is_active, "is_verified": user.is_verified, "marketing_consent": user.marketing_consent, "created_at": user.created_at.isoformat(), "order_count": len(orders), "purchase_total": sum((Decimal(o.total) for o in orders if o.payment_status in {"VERIFIED", "COLLECTED"}), Decimal("0")), "orders": [{"id": str(o.id), "order_number": o.order_number, "status": o.status, "payment_status": o.payment_status, "total": float(o.total), "created_at": o.created_at.isoformat()} for o in orders]}


@router.patch("/customers/{customer_id}/status")
def set_customer_status(customer_id: uuid.UUID, data: CustomerStatusIn, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    user = db.get(User, customer_id)
    if not user or user.role != "CUSTOMER": raise HTTPException(404, "Customer not found")
    user.is_active = data.is_active; audit(db, actor, "customer.activate" if data.is_active else "customer.deactivate", "customer", user.id); db.commit()
    return {"id": str(user.id), "is_active": user.is_active}


@router.get("/customer-interest/wishlist")
def wishlist_interest(db: Session = Depends(get_db)):
    rows = db.execute(select(Product.id, Product.name, Product.slug, func.count(Wishlist.id).label("count")).join(Wishlist, Wishlist.product_id == Product.id).group_by(Product.id, Product.name, Product.slug).order_by(func.count(Wishlist.id).desc())).all()
    return [{"product_id": str(pid), "name": name, "slug": slug, "wishlist_count": count} for pid, name, slug, count in rows]


@router.get("/customer-interest/carts")
def cart_interest(db: Session = Depends(get_db)):
    rows = db.execute(select(Product.id, Product.name, Product.slug, func.sum(CartItem.quantity).label("quantity"), func.count(func.distinct(Cart.user_id)).label("customers")).join(CartItem, CartItem.product_id == Product.id).join(Cart, Cart.id == CartItem.cart_id).group_by(Product.id, Product.name, Product.slug).order_by(func.sum(CartItem.quantity).desc())).all()
    return [{"product_id": str(pid), "name": name, "slug": slug, "quantity": int(quantity), "customer_count": customers} for pid, name, slug, quantity, customers in rows]


@router.get("/custom-requests")
def custom_requests(status: str | None = None, db: Session = Depends(get_db)):
    query = select(CustomGiftRequest).order_by(CustomGiftRequest.created_at.desc())
    if status: query = query.where(CustomGiftRequest.status == status)
    rows = db.scalars(query).all()
    return [{"id": str(r.id), "user_id": str(r.user_id), "occasion": r.occasion, "budget": float(r.budget) if r.budget is not None else None, "description": r.description, "status": r.status, "created_at": r.created_at.isoformat(), "customer": (lambda u: {"name": u.full_name, "email": u.email, "phone": u.phone})(db.get(User, r.user_id)), "attachments": [str(row.file_id) for row in db.scalars(select(CustomGiftRequestImage).where(CustomGiftRequestImage.request_id==r.id)).all() if row.file_id], "quotations": [{"id": str(q.id), "price": float(q.price), "message": q.message, "expires_at": q.expires_at.isoformat() if q.expires_at else None} for q in db.scalars(select(CustomGiftQuotation).where(CustomGiftQuotation.request_id == r.id)).all()]} for r in rows]


@router.get("/custom-request-files/{file_id}",include_in_schema=False)
def read_custom_request_file(file_id: uuid.UUID, db: Session = Depends(get_db)):
    record=db.get(FileUpload,file_id)
    linked=db.scalar(select(CustomGiftRequestImage.id).where(CustomGiftRequestImage.file_id==file_id))
    if not record or not linked or not record.is_private:
        raise HTTPException(404,"Customer attachment not found")
    try:key=validate_private_record_key(record.storage_key,"custom-gifts")
    except ValueError:raise HTTPException(404,"Customer attachment not found")
    try:return media_response(key,record.content_type,"customer-attachment.webp",redirect_s3=False)
    except (ValueError,FileNotFoundError,StorageError):raise HTTPException(404,"Customer attachment not found")


@router.patch("/custom-requests/{request_id}")
def update_custom_request(request_id: uuid.UUID, data: RequestUpdateIn, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    row = db.get(CustomGiftRequest, request_id)
    if not row: raise HTTPException(404, "Custom gift request not found")
    row.status = data.status
    db.add(Notification(user_id=row.user_id,title="Custom gift request update",body=f"Your {row.occasion} request is now {data.status.replace('_',' ').lower()}."))
    audit(db, actor, "custom_request.status", "custom_gift_request", row.id); db.commit(); return {"id": str(row.id), "status": row.status}


@router.post("/custom-requests/{request_id}/quotations", status_code=201)
def quote_custom_request(request_id: uuid.UUID, data: QuoteIn, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    row = db.get(CustomGiftRequest, request_id)
    if not row: raise HTTPException(404, "Custom gift request not found")
    quote = CustomGiftQuotation(request_id=row.id, **data.model_dump()); row.status = "QUOTED"; db.add(quote); db.flush()
    db.add(Notification(user_id=row.user_id,title="Your custom gift quote is ready",body=f"Quote: ₹{data.price:.2f}. {data.message}"))
    audit(db, actor, "custom_request.quote", "custom_gift_request", row.id); db.commit()
    return {"id": str(quote.id), "request_id": str(row.id), "price": float(quote.price), "message": quote.message, "expires_at": quote.expires_at.isoformat() if quote.expires_at else None}


@router.get("/delivery/personnel")
def delivery_personnel(db: Session = Depends(get_db)):
    return [{"id": str(x.id), "name": x.name, "phone": x.phone, "is_active": x.is_active} for x in db.scalars(select(DeliveryPersonnel).order_by(DeliveryPersonnel.name)).all()]


@router.post("/delivery/personnel", status_code=201)
def create_personnel(data: PersonnelIn, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    row = DeliveryPersonnel(**data.model_dump()); db.add(row); db.flush(); audit(db, actor, "delivery_personnel.create", "delivery_personnel", row.id); db.commit()
    return {"id": str(row.id), "name": row.name, "phone": row.phone, "is_active": row.is_active}


@router.put("/delivery/personnel/{person_id}")
def update_personnel(person_id: uuid.UUID, data: PersonnelIn, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    row = db.get(DeliveryPersonnel, person_id)
    if not row: raise HTTPException(404, "Delivery person not found")
    for key, value in data.model_dump().items(): setattr(row, key, value)
    audit(db, actor, "delivery_personnel.update", "delivery_personnel", row.id); db.commit(); return {"id": str(row.id), "name": row.name, "phone": row.phone, "is_active": row.is_active}


@router.get("/delivery/zones")
def delivery_zones(db: Session = Depends(get_db)):
    return [{"id": str(x.id), "name": x.name, "postal_code_prefix": x.postal_code_prefix, "delivery_fee": float(x.delivery_fee), "is_active": x.is_active} for x in db.scalars(select(DeliveryZone).order_by(DeliveryZone.name)).all()]


@router.post("/delivery/zones", status_code=201)
def create_delivery_zone(data: ZoneIn, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    row = DeliveryZone(**data.model_dump()); db.add(row); db.flush(); audit(db, actor, "delivery_zone.create", "delivery_zone", row.id); db.commit()
    return {"id": str(row.id), "name": row.name, "postal_code_prefix": row.postal_code_prefix, "delivery_fee": float(row.delivery_fee), "is_active": row.is_active}


@router.get("/banners")
def banners(db: Session = Depends(get_db)):
    return [{"id": str(x.id), "title": x.title, "image_url": normalize_catalog_media_url(x.image_url), "link_url": x.link_url, "is_active": x.is_active, "sort_order": x.sort_order} for x in db.scalars(select(Banner).order_by(Banner.sort_order, Banner.title)).all()]


@router.post("/banners", status_code=201)
def create_banner(data: BannerIn, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    row = Banner(**data.model_dump()); db.add(row); db.flush(); audit(db, actor, "banner.create", "banner", row.id); db.commit()
    return {"id": str(row.id), **data.model_dump()}


@router.put("/banners/{banner_id}")
def update_banner(banner_id: uuid.UUID, data: BannerIn, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    row = db.get(Banner, banner_id)
    if not row: raise HTTPException(404, "Banner not found")
    for key, value in data.model_dump().items(): setattr(row, key, value)
    audit(db, actor, "banner.update", "banner", row.id); db.commit(); return {"id": str(row.id), **data.model_dump()}


@router.delete("/banners/{banner_id}")
def archive_banner(banner_id: uuid.UUID, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    row = db.get(Banner, banner_id)
    if not row: raise HTTPException(404, "Banner not found")
    row.is_active = False; audit(db, actor, "banner.archive", "banner", row.id); db.commit(); return {"archived": True}


@router.get("/notifications")
def admin_notifications(page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=100), db: Session = Depends(get_db)):
    from app.models import Notification
    q = select(Notification).order_by(Notification.created_at.desc())
    rows = db.scalars(q.offset((page - 1) * page_size).limit(page_size)).all()
    return [{"id": str(x.id), "user_id": str(x.user_id), "title": x.title, "body": x.body, "read_at": x.read_at.isoformat() if x.read_at else None, "created_at": x.created_at.isoformat()} for x in rows]


@router.post("/notifications", status_code=201)
def create_admin_notification(data: NotificationIn, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    from app.models import Notification
    user = db.get(User, data.user_id)
    if not user or user.role != "CUSTOMER": raise HTTPException(404, "Customer not found")
    row = Notification(user_id=user.id, title=data.title, body=data.body); db.add(row); db.flush(); audit(db, actor, "notification.create", "notification", row.id); db.commit()
    return {"id": str(row.id), "user_id": str(user.id), "title": row.title, "body": row.body, "created_at": row.created_at.isoformat()}


@router.get("/reports")
def reports(db: Session = Depends(get_db)):
    monthly = db.execute(select(func.date_trunc("month", Order.created_at).label("month"), func.count(Order.id), func.coalesce(func.sum(Order.total), 0)).where(Order.payment_status.in_(["VERIFIED", "COLLECTED"])).group_by("month").order_by("month")).all()
    methods = db.execute(select(Order.payment_method, func.count(Order.id), func.coalesce(func.sum(Order.total), 0)).group_by(Order.payment_method)).all()
    return {"monthly_sales": [{"month": month.isoformat(), "orders": count, "revenue": float(revenue)} for month, count, revenue in monthly], "payment_methods": [{"method": method, "orders": count, "gross_order_value": float(amount)} for method, count, amount in methods]}


@router.get("/profile")
def admin_profile(user: User = Depends(current_user)):
    return {"id": str(user.id), "name": user.full_name, "email": user.email, "phone": user.phone, "role": user.role}


class ProfileIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    phone: str | None = Field(default=None, max_length=32)


@router.put("/profile")
def update_admin_profile(data: ProfileIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    user.full_name = data.name.strip(); user.phone = data.phone.strip() if data.phone else None
    audit(db, user, "admin.profile.update", "user", user.id); db.commit()
    return {"id": str(user.id), "name": user.full_name, "email": user.email, "phone": user.phone, "role": user.role}


@router.get("/audit-logs")
def audit_logs(page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=100), db: Session = Depends(get_db)):
    query = select(AuditLog).order_by(AuditLog.created_at.desc())
    rows = db.scalars(query.offset((page - 1) * page_size).limit(page_size)).all()
    return [{"id": str(x.id), "actor_id": str(x.actor_id) if x.actor_id else None, "action": x.action, "entity_type": x.entity_type, "entity_id": x.entity_id, "created_at": x.created_at.isoformat()} for x in rows]


@router.get("/settings")
def settings_read(db: Session = Depends(get_db)):
    return {x.key: x.value for x in db.scalars(select(BusinessSetting)).all()}


@router.put("/settings")
def settings_write(data: SettingsIn, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    allowed = {"business_name", "contact_email", "contact_phone", "business_email", "upi_id", "social_instagram", "social_facebook", "delivery_fee", "enable_cod", "enable_upi"}
    if set(data.values) - allowed: raise HTTPException(422, "Unsupported business setting")
    for key, value in data.values.items():
        row = db.get(BusinessSetting, key)
        if row: row.value = str(value)[:500]
        else: db.add(BusinessSetting(key=key, value=str(value)[:500]))
    audit(db, actor, "settings.update", "business_settings", ",".join(data.values.keys())); db.commit()
    return {x.key: x.value for x in db.scalars(select(BusinessSetting)).all()}
