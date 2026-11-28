import uuid
from datetime import datetime, timezone
from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint, JSON
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db import Base
def uid(): return uuid.uuid4()
def now(): return datetime.now(timezone.utc)

class User(Base):
 __tablename__="users"
 id:Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True),primary_key=True,default=uid)
 email:Mapped[str]=mapped_column(String(320),unique=True,index=True)
 full_name:Mapped[str]=mapped_column(String(160))
 password_hash:Mapped[str]=mapped_column(String(255))
 role:Mapped[str]=mapped_column(String(20),default="CUSTOMER",index=True)
 phone:Mapped[str|None]=mapped_column(String(32))
 is_verified:Mapped[bool]=mapped_column(Boolean,default=False)
 is_active:Mapped[bool]=mapped_column(Boolean,default=True)
 marketing_consent:Mapped[bool]=mapped_column(Boolean,default=False)
 created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
class UserSession(Base):
 __tablename__="user_sessions"
 id:Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True),primary_key=True,default=uid)
 user_id:Mapped[uuid.UUID]=mapped_column(ForeignKey("users.id",ondelete="CASCADE"),index=True)
 refresh_digest:Mapped[str]=mapped_column(String(64),unique=True)
 expires_at:Mapped[datetime]=mapped_column(DateTime(timezone=True))
 revoked_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True))
 created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
class EmailVerificationToken(Base):
 __tablename__="email_verification_tokens"
 id:Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True),primary_key=True,default=uid)
 user_id:Mapped[uuid.UUID]=mapped_column(ForeignKey("users.id",ondelete="CASCADE"),index=True)
 code_digest:Mapped[str]=mapped_column(String(64))
 expires_at:Mapped[datetime]=mapped_column(DateTime(timezone=True))
 attempts:Mapped[int]=mapped_column(Integer,default=0)
 created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
class PasswordResetToken(Base):
 __tablename__="password_reset_tokens"
 id:Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True),primary_key=True,default=uid)
 user_id:Mapped[uuid.UUID]=mapped_column(ForeignKey("users.id",ondelete="CASCADE"),index=True)
 token_digest:Mapped[str]=mapped_column(String(64),unique=True)
 expires_at:Mapped[datetime]=mapped_column(DateTime(timezone=True));used_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True))
 attempts:Mapped[int]=mapped_column(Integer,default=0)
 created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
class UserAddress(Base):
 __tablename__="user_addresses"
 id:Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True),primary_key=True,default=uid)
 user_id:Mapped[uuid.UUID]=mapped_column(ForeignKey("users.id",ondelete="CASCADE"),index=True)
 label:Mapped[str]=mapped_column(String(40),default="Home")
 recipient_name:Mapped[str]=mapped_column(String(160)); phone:Mapped[str]=mapped_column(String(32))
 line1:Mapped[str]=mapped_column(String(240)); line2:Mapped[str|None]=mapped_column(String(240))
 city:Mapped[str]=mapped_column(String(100)); state:Mapped[str]=mapped_column(String(100)); postal_code:Mapped[str]=mapped_column(String(20))
 alternate_phone:Mapped[str|None]=mapped_column(String(32)); district:Mapped[str|None]=mapped_column(String(100)); locality:Mapped[str|None]=mapped_column(String(120))
 house_number:Mapped[str|None]=mapped_column(String(120)); street_address:Mapped[str|None]=mapped_column(String(240)); landmark:Mapped[str|None]=mapped_column(String(180))
 is_default:Mapped[bool]=mapped_column(Boolean,default=False)
class Category(Base):
 __tablename__="categories"
 id:Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True),primary_key=True,default=uid)
 name:Mapped[str]=mapped_column(String(120),unique=True); slug:Mapped[str]=mapped_column(String(140),unique=True,index=True)
 description:Mapped[str]=mapped_column(Text,default=""); image_url:Mapped[str|None]=mapped_column(String(500))
 is_active:Mapped[bool]=mapped_column(Boolean,default=True); sort_order:Mapped[int]=mapped_column(Integer,default=0)
class Product(Base):
 __tablename__="products"
 __table_args__=(CheckConstraint("price >= 0",name="ck_products_price_nonnegative"),CheckConstraint("stock_quantity >= 0",name="ck_products_stock_nonnegative"))
 id:Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True),primary_key=True,default=uid)
 category_id:Mapped[uuid.UUID|None]=mapped_column(ForeignKey("categories.id",ondelete="SET NULL"),index=True)
 name:Mapped[str]=mapped_column(String(180)); slug:Mapped[str]=mapped_column(String(200),unique=True,index=True)
 sku:Mapped[str|None]=mapped_column(String(64),unique=True,index=True)
 short_description:Mapped[str]=mapped_column(String(400),default="")
 description:Mapped[str]=mapped_column(Text,default=""); price:Mapped[float]=mapped_column(Numeric(12,2))
 compare_at_price:Mapped[float|None]=mapped_column(Numeric(12,2)); stock_quantity:Mapped[int]=mapped_column(Integer,default=0)
 made_to_order:Mapped[bool]=mapped_column(Boolean,default=True); is_customizable:Mapped[bool]=mapped_column(Boolean,default=False)
 preparation_days:Mapped[int]=mapped_column(Integer,default=3); is_published:Mapped[bool]=mapped_column(Boolean,default=False,index=True)
 is_featured:Mapped[bool]=mapped_column(Boolean,default=False)
 allow_gift_message:Mapped[bool]=mapped_column(Boolean,default=False)
 allow_customer_photo_upload:Mapped[bool]=mapped_column(Boolean,default=False)
 gift_wrapping_available:Mapped[bool]=mapped_column(Boolean,default=False)
 created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
 category=relationship("Category"); images=relationship("ProductImage",cascade="all, delete-orphan")
class ProductImage(Base):
 __tablename__="product_images"
 id:Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True),primary_key=True,default=uid)
 product_id:Mapped[uuid.UUID]=mapped_column(ForeignKey("products.id",ondelete="CASCADE"),index=True)
 image_url:Mapped[str]=mapped_column(String(500)); alt_text:Mapped[str]=mapped_column(String(200),default="")
 sort_order:Mapped[int]=mapped_column(Integer,default=0); is_primary:Mapped[bool]=mapped_column(Boolean,default=False)
class Wishlist(Base):
 __tablename__="wishlists"
 __table_args__=(UniqueConstraint("user_id","product_id",name="uq_wishlist_user_product"),)
 id:Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True),primary_key=True,default=uid)
 user_id:Mapped[uuid.UUID]=mapped_column(ForeignKey("users.id",ondelete="CASCADE"),index=True)
 product_id:Mapped[uuid.UUID]=mapped_column(ForeignKey("products.id",ondelete="CASCADE"),index=True)
 created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
class Cart(Base):
 __tablename__="carts"
 id:Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True),primary_key=True,default=uid)
 user_id:Mapped[uuid.UUID]=mapped_column(ForeignKey("users.id",ondelete="CASCADE"),unique=True)
 updated_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
class CartItem(Base):
 __tablename__="cart_items"
 __table_args__=(UniqueConstraint("cart_id","product_id",name="uq_cart_product"),CheckConstraint("quantity > 0",name="ck_cart_quantity"))
 id:Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True),primary_key=True,default=uid)
 cart_id:Mapped[uuid.UUID]=mapped_column(ForeignKey("carts.id",ondelete="CASCADE"),index=True)
 product_id:Mapped[uuid.UUID]=mapped_column(ForeignKey("products.id",ondelete="RESTRICT"),index=True)
 quantity:Mapped[int]=mapped_column(Integer)
 customization:Mapped[dict]=mapped_column(JSON,default=dict)
class Order(Base):
 __tablename__="orders"
 __table_args__=(CheckConstraint("total >= 0",name="ck_order_total"),)
 id:Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True),primary_key=True,default=uid)
 order_number:Mapped[str]=mapped_column(String(32),unique=True,index=True)
 user_id:Mapped[uuid.UUID]=mapped_column(ForeignKey("users.id",ondelete="RESTRICT"),index=True)
 status:Mapped[str]=mapped_column(String(40),default="PLACED",index=True); payment_status:Mapped[str]=mapped_column(String(32),default="PENDING")
 payment_method:Mapped[str]=mapped_column(String(16)); subtotal:Mapped[float]=mapped_column(Numeric(12,2))
 delivery_fee:Mapped[float]=mapped_column(Numeric(12,2),default=0); total:Mapped[float]=mapped_column(Numeric(12,2))
 estimated_delivery_start:Mapped[datetime|None]=mapped_column(DateTime(timezone=True)); estimated_delivery_end:Mapped[datetime|None]=mapped_column(DateTime(timezone=True))
 customer_note:Mapped[str|None]=mapped_column(Text); created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
 items=relationship("OrderItem",cascade="all, delete-orphan"); address=relationship("OrderAddress",cascade="all, delete-orphan",uselist=False)
class OrderItem(Base):
 __tablename__="order_items"
 id:Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True),primary_key=True,default=uid)
 order_id:Mapped[uuid.UUID]=mapped_column(ForeignKey("orders.id",ondelete="CASCADE"),index=True)
 product_id:Mapped[uuid.UUID]=mapped_column(ForeignKey("products.id",ondelete="RESTRICT"))
 product_name:Mapped[str]=mapped_column(String(180)); unit_price:Mapped[float]=mapped_column(Numeric(12,2))
 quantity:Mapped[int]=mapped_column(Integer); customization:Mapped[dict]=mapped_column(JSON,default=dict)
 preparation_days:Mapped[int|None]=mapped_column(Integer)
class OrderAddress(Base):
 __tablename__="order_addresses"
 id:Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True),primary_key=True,default=uid)
 order_id:Mapped[uuid.UUID]=mapped_column(ForeignKey("orders.id",ondelete="CASCADE"),unique=True)
 recipient_name:Mapped[str]=mapped_column(String(160)); phone:Mapped[str]=mapped_column(String(32))
 line1:Mapped[str]=mapped_column(String(240)); line2:Mapped[str|None]=mapped_column(String(240))
 city:Mapped[str]=mapped_column(String(100)); state:Mapped[str]=mapped_column(String(100)); postal_code:Mapped[str]=mapped_column(String(20))
 alternate_phone:Mapped[str|None]=mapped_column(String(32)); district:Mapped[str|None]=mapped_column(String(100)); locality:Mapped[str|None]=mapped_column(String(120))
 house_number:Mapped[str|None]=mapped_column(String(120)); street_address:Mapped[str|None]=mapped_column(String(240)); landmark:Mapped[str|None]=mapped_column(String(180)); label:Mapped[str]=mapped_column(String(40),default="Home")
class OrderStatusHistory(Base):
 __tablename__="order_status_history"
 id:Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True),primary_key=True,default=uid)
 order_id:Mapped[uuid.UUID]=mapped_column(ForeignKey("orders.id",ondelete="CASCADE"),index=True)
 status:Mapped[str]=mapped_column(String(40)); customer_note:Mapped[str|None]=mapped_column(Text); internal_note:Mapped[str|None]=mapped_column(Text)
 actor_id:Mapped[uuid.UUID|None]=mapped_column(ForeignKey("users.id",ondelete="SET NULL"))
 created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)

class OrderNotificationEvent(Base):
 __tablename__="order_notification_events"
 __table_args__=(UniqueConstraint("order_id","event_type",name="uq_order_notification_event"),)
 id:Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True),primary_key=True,default=uid)
 order_id:Mapped[uuid.UUID]=mapped_column(ForeignKey("orders.id",ondelete="CASCADE"),index=True)
 event_type:Mapped[str]=mapped_column(String(48)); attempts:Mapped[int]=mapped_column(Integer,default=0)
 sent_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True)); created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
class Payment(Base):
 __tablename__="payments"
 id:Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True),primary_key=True,default=uid)
 order_id:Mapped[uuid.UUID]=mapped_column(ForeignKey("orders.id",ondelete="CASCADE"),index=True)
 method:Mapped[str]=mapped_column(String(16)); amount:Mapped[float]=mapped_column(Numeric(12,2)); status:Mapped[str]=mapped_column(String(30),default="PENDING")
 created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
class PaymentSubmission(Base):
 __tablename__="payment_submissions"
 id:Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True),primary_key=True,default=uid)
 payment_id:Mapped[uuid.UUID]=mapped_column(ForeignKey("payments.id",ondelete="CASCADE"),index=True)
 utr:Mapped[str]=mapped_column(String(100),unique=True,index=True); evidence_url:Mapped[str|None]=mapped_column(String(500))
 submitted_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
class DeliveryPersonnel(Base):
 __tablename__="delivery_personnel"
 id:Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True),primary_key=True,default=uid)
 name:Mapped[str]=mapped_column(String(160)); phone:Mapped[str]=mapped_column(String(32)); is_active:Mapped[bool]=mapped_column(Boolean,default=True)
class DeliveryAssignment(Base):
 __tablename__="delivery_assignments"
 id:Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True),primary_key=True,default=uid)
 order_id:Mapped[uuid.UUID]=mapped_column(ForeignKey("orders.id",ondelete="CASCADE"),index=True)
 personnel_id:Mapped[uuid.UUID]=mapped_column(ForeignKey("delivery_personnel.id",ondelete="RESTRICT"))
 assigned_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
class CustomGiftRequest(Base):
 __tablename__="custom_gift_requests"
 id:Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True),primary_key=True,default=uid)
 user_id:Mapped[uuid.UUID]=mapped_column(ForeignKey("users.id",ondelete="CASCADE"),index=True)
 occasion:Mapped[str]=mapped_column(String(120)); budget:Mapped[float|None]=mapped_column(Numeric(12,2))
 description:Mapped[str]=mapped_column(Text); status:Mapped[str]=mapped_column(String(32),default="SUBMITTED")
 created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
class CustomGiftQuotation(Base):
 __tablename__="custom_gift_quotations"
 id:Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True),primary_key=True,default=uid)
 request_id:Mapped[uuid.UUID]=mapped_column(ForeignKey("custom_gift_requests.id",ondelete="CASCADE"),index=True)
 price:Mapped[float]=mapped_column(Numeric(12,2)); message:Mapped[str]=mapped_column(Text)
 expires_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True))
class Banner(Base):
 __tablename__="banners"
 id:Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True),primary_key=True,default=uid)
 title:Mapped[str]=mapped_column(String(160)); image_url:Mapped[str]=mapped_column(String(500))
 link_url:Mapped[str|None]=mapped_column(String(500)); is_active:Mapped[bool]=mapped_column(Boolean,default=True)
 sort_order:Mapped[int]=mapped_column(Integer,default=0)
class BusinessSetting(Base):
 __tablename__="business_settings"
 key:Mapped[str]=mapped_column(String(100),primary_key=True); value:Mapped[str]=mapped_column(Text,default="")
class Notification(Base):
 __tablename__="notifications"
 id:Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True),primary_key=True,default=uid)
 user_id:Mapped[uuid.UUID]=mapped_column(ForeignKey("users.id",ondelete="CASCADE"),index=True)
 title:Mapped[str]=mapped_column(String(160)); body:Mapped[str]=mapped_column(Text)
 read_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True)); created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
class ContactMessage(Base):
 __tablename__="contact_messages"
 id:Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True),primary_key=True,default=uid)
 name:Mapped[str]=mapped_column(String(160)); email:Mapped[str]=mapped_column(String(320),index=True)
 subject:Mapped[str]=mapped_column(String(160)); message:Mapped[str]=mapped_column(Text)
 created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
class AuditLog(Base):
 __tablename__="audit_logs"
 id:Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True),primary_key=True,default=uid)
 actor_id:Mapped[uuid.UUID|None]=mapped_column(ForeignKey("users.id",ondelete="SET NULL"))
 action:Mapped[str]=mapped_column(String(120)); entity_type:Mapped[str]=mapped_column(String(100)); entity_id:Mapped[str]=mapped_column(String(100))
 created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
class InventoryReservation(Base):
 __tablename__="inventory_reservations"
 id:Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True),primary_key=True,default=uid)
 order_id:Mapped[uuid.UUID]=mapped_column(ForeignKey("orders.id",ondelete="CASCADE"),index=True)
 product_id:Mapped[uuid.UUID]=mapped_column(ForeignKey("products.id",ondelete="RESTRICT"))
 quantity:Mapped[int]=mapped_column(Integer); expires_at:Mapped[datetime]=mapped_column(DateTime(timezone=True))

class UserConsent(Base):
 __tablename__="user_consents"
 id:Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True),primary_key=True,default=uid)
 user_id:Mapped[uuid.UUID]=mapped_column(ForeignKey("users.id",ondelete="CASCADE"),index=True)
 consent_type:Mapped[str]=mapped_column(String(40));granted:Mapped[bool]=mapped_column(Boolean,default=False)
 updated_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
class Occasion(Base):
 __tablename__="occasions"
 id:Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True),primary_key=True,default=uid)
 name:Mapped[str]=mapped_column(String(100),unique=True);slug:Mapped[str]=mapped_column(String(120),unique=True)
 image_url:Mapped[str|None]=mapped_column(String(500))
 is_active:Mapped[bool]=mapped_column(Boolean,default=True);sort_order:Mapped[int]=mapped_column(Integer,default=0)
class ProductOccasion(Base):
 __tablename__="product_occasions"
 __table_args__=(UniqueConstraint("product_id","occasion_id",name="uq_product_occasion"),)
 product_id:Mapped[uuid.UUID]=mapped_column(ForeignKey("products.id",ondelete="CASCADE"),primary_key=True)
 occasion_id:Mapped[uuid.UUID]=mapped_column(ForeignKey("occasions.id",ondelete="CASCADE"),primary_key=True)
class ProductCustomizationOption(Base):
 __tablename__="product_customization_options"
 id:Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True),primary_key=True,default=uid)
 product_id:Mapped[uuid.UUID]=mapped_column(ForeignKey("products.id",ondelete="CASCADE"),index=True)
 label:Mapped[str]=mapped_column(String(120));option_type:Mapped[str]=mapped_column(String(30),default="text")
 required:Mapped[bool]=mapped_column(Boolean,default=False);price_adjustment:Mapped[float]=mapped_column(Numeric(12,2),default=0)
class CustomerActivity(Base):
 __tablename__="customer_activity"
 id:Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True),primary_key=True,default=uid)
 user_id:Mapped[uuid.UUID]=mapped_column(ForeignKey("users.id",ondelete="CASCADE"),index=True)
 product_id:Mapped[uuid.UUID|None]=mapped_column(ForeignKey("products.id",ondelete="SET NULL"),index=True)
 activity_type:Mapped[str]=mapped_column(String(30));created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
class OrderItemCustomization(Base):
 __tablename__="order_item_customizations"
 id:Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True),primary_key=True,default=uid)
 order_item_id:Mapped[uuid.UUID]=mapped_column(ForeignKey("order_items.id",ondelete="CASCADE"),index=True)
 label:Mapped[str]=mapped_column(String(120));value:Mapped[str]=mapped_column(Text)
class PaymentVerification(Base):
 __tablename__="payment_verifications"
 id:Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True),primary_key=True,default=uid)
 payment_id:Mapped[uuid.UUID]=mapped_column(ForeignKey("payments.id",ondelete="CASCADE"),index=True)
 admin_id:Mapped[uuid.UUID]=mapped_column(ForeignKey("users.id",ondelete="RESTRICT"))
 decision:Mapped[str]=mapped_column(String(20));note:Mapped[str|None]=mapped_column(Text)
 created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
class Refund(Base):
 __tablename__="refunds"
 id:Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True),primary_key=True,default=uid)
 payment_id:Mapped[uuid.UUID]=mapped_column(ForeignKey("payments.id",ondelete="RESTRICT"),index=True)
 amount:Mapped[float]=mapped_column(Numeric(12,2));status:Mapped[str]=mapped_column(String(24),default="REFUND_PENDING")
 reference:Mapped[str|None]=mapped_column(String(120));created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
class CustomGiftRequestImage(Base):
 __tablename__="custom_gift_request_images"
 id:Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True),primary_key=True,default=uid)
 request_id:Mapped[uuid.UUID]=mapped_column(ForeignKey("custom_gift_requests.id",ondelete="CASCADE"),index=True)
 file_id:Mapped[uuid.UUID|None]=mapped_column(ForeignKey("file_uploads.id",ondelete="SET NULL"))
class DeliveryZone(Base):
 __tablename__="delivery_zones"
 id:Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True),primary_key=True,default=uid)
 name:Mapped[str]=mapped_column(String(100));postal_code_prefix:Mapped[str]=mapped_column(String(16),index=True)
 delivery_fee:Mapped[float]=mapped_column(Numeric(12,2),default=0);is_active:Mapped[bool]=mapped_column(Boolean,default=True)
class FileUpload(Base):
 __tablename__="file_uploads"
 id:Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True),primary_key=True,default=uid)
 owner_id:Mapped[uuid.UUID]=mapped_column(ForeignKey("users.id",ondelete="CASCADE"),index=True)
 storage_key:Mapped[str]=mapped_column(String(500),unique=True);content_type:Mapped[str]=mapped_column(String(100))
 size_bytes:Mapped[int]=mapped_column(Integer);is_private:Mapped[bool]=mapped_column(Boolean,default=True)


