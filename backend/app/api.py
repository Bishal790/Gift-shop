import hashlib, secrets, uuid
from datetime import datetime,timedelta,timezone
from decimal import Decimal
from fastapi import APIRouter,Depends,HTTPException,Response,Cookie,UploadFile,File
from starlette.concurrency import run_in_threadpool
from fastapi.security import HTTPBearer,HTTPAuthorizationCredentials
from jose import JWTError,jwt
from pydantic import BaseModel,EmailStr,Field,field_validator,model_validator
from sqlalchemy import select,func,delete,literal
from sqlalchemy.exc import IntegrityError
from urllib.parse import urlencode
from sqlalchemy.orm import Session,joinedload
from app.db import get_db
from app.core import settings
from app.models import User,UserSession,EmailVerificationToken,PasswordResetToken,Category,Product,ProductImage,Wishlist,Cart,CartItem,Order,OrderItem,OrderAddress,OrderStatusHistory,Payment,PaymentSubmission,PaymentVerification,InventoryReservation,BusinessSetting,ContactMessage,AuditLog,FileUpload,CustomGiftRequest,CustomGiftQuotation,CustomGiftRequestImage,DeliveryZone,Banner,Occasion,Notification,OrderNotificationEvent,DeliveryAssignment,DeliveryPersonnel,Refund
from app.security import hash_password,verify_password,digest,digest_otp,otp_digest_matches,make_access_token,new_refresh,new_otp
from app.email_service import send_auth_otp,send_order_event_email,EmailDeliveryError
from app.storage import get_storage, public_object_key, private_object_key, validate_private_record_key, media_url, media_response, normalize_catalog_media_url, StorageError
import logging,re
router=APIRouter()
bearer=HTTPBearer(auto_error=False)
logger=logging.getLogger(__name__)
GENERIC_AUTH_MESSAGE="If the address is eligible, instructions will be sent."
async def normalize_uploaded_image(file: UploadFile) -> bytes:
 from PIL import Image,UnidentifiedImageError
 import io
 raw=await file.read(settings.max_upload_size_mb*1024*1024+1)
 if len(raw)>settings.max_upload_size_mb*1024*1024:raise HTTPException(413,"Image exceeds the upload size limit")
 try:
  image=Image.open(io.BytesIO(raw))
  if image.format not in {"JPEG","PNG","WEBP"}:raise HTTPException(415,"Use a JPEG, PNG, or WebP image")
  image.load();image=image.convert("RGB")
 except (UnidentifiedImageError,OSError):raise HTTPException(415,"The uploaded file is not a supported image")
 output=io.BytesIO();image.save(output,"WEBP",quality=86,method=6)
 return output.getvalue()

def store_image(key: str, image: bytes) -> None:
 try:get_storage().put(key,image,"image/webp")
 except StorageError:raise HTTPException(503,"File storage is currently unavailable") from None

def validate_password(value:str)->str:
 if len(value)<10 or not re.search(r"[A-Z]",value) or not re.search(r"[a-z]",value) or not re.search(r"\d",value) or not re.search(r"[^A-Za-z0-9]",value):
  raise ValueError("Use at least 10 characters with upper and lower case letters, a number, and a symbol.")
 return value
def send_code_safely(email:str,code:str,purpose:str):
 try:send_auth_otp(email,code,purpose)
 except EmailDeliveryError:logger.warning("Auth email could not be delivered; provider=%s",settings.email_provider)

def record_order_event(db,order,event_type):
 """Persist a deduplicated in-app/email event after the business transaction commits."""
 try:
  existing=db.scalar(select(OrderNotificationEvent).where(OrderNotificationEvent.order_id==order.id,OrderNotificationEvent.event_type==event_type))
  if existing:return
  customer=db.get(User,order.user_id)
  if not customer:return
  event=OrderNotificationEvent(order_id=order.id,event_type=event_type,attempts=0)
  db.add(event)
  db.add(Notification(user_id=customer.id,title=f"Order {order.order_number}: {event_type.replace('_',' ').title()}",body=f"Your order status has been updated. {event_type.replace('_',' ').title()}."))
  db.commit()
  try:
   send_order_event_email(customer.email,customer.full_name,order.order_number,str(order.id),event_type,settings.frontend_url)
   event.sent_at=datetime.now(timezone.utc)
  except Exception as exc:
   logger.warning("Order email delivery failed; event=%s error=%s",event_type,type(exc).__name__)
  event.attempts+=1
  db.commit()
 except Exception as exc:
  db.rollback()
  logger.warning("Order notification could not be recorded; error=%s",type(exc).__name__)
class Register(BaseModel):
 email:EmailStr; full_name:str=Field(min_length=2,max_length=160); password:str=Field(min_length=10,max_length=128); phone:str|None=None; terms_accepted:bool; marketing_consent:bool=False
 @field_validator("password")
 @classmethod
 def strong_password(cls,value):return validate_password(value)
class Verify(BaseModel): email:EmailStr; code:str=Field(min_length=6,max_length=6)
class ResetRequest(BaseModel):email:EmailStr
class ResetConfirm(BaseModel):
 email:EmailStr;code:str=Field(min_length=6,max_length=6);password:str=Field(min_length=10,max_length=128);confirm_password:str
 @field_validator("password")
 @classmethod
 def strong_password(cls,value):return validate_password(value)
 @model_validator(mode="after")
 def passwords_match(self):
  if self.password!=self.confirm_password:raise ValueError("Passwords do not match")
  return self
class Login(BaseModel): email:EmailStr; password:str;remember_me:bool=False
class ChangePassword(BaseModel):
 current_password:str;new_password:str=Field(min_length=10,max_length=128);confirm_password:str
 @field_validator("new_password")
 @classmethod
 def strong_password(cls,value):return validate_password(value)
 @model_validator(mode="after")
 def passwords_match(self):
  if self.new_password!=self.confirm_password:raise ValueError("Passwords do not match")
  return self
class ProductData(BaseModel):
 name:str=Field(min_length=2,max_length=180);slug:str;description:str="";price:Decimal=Field(ge=0);compare_at_price:Decimal|None=None;category_id:uuid.UUID|None=None;image_url:str|None=None;is_published:bool=False;is_customizable:bool=False;made_to_order:bool=True;stock_quantity:int=Field(default=0,ge=0);preparation_days:int=Field(default=3,ge=0)
class AddCart(BaseModel): product_id:uuid.UUID;quantity:int=Field(ge=1,le=25);customization:dict={}
class Checkout(BaseModel):payment_method:str;address:dict;note:str|None=None
class UpdateStatus(BaseModel):status:str;note:str|None=None;admin_note:str|None=None;estimated_delivery_start:datetime|None=None;estimated_delivery_end:datetime|None=None
class UTRIn(BaseModel):utr:str=Field(min_length=6,max_length=100);evidence_file_id:uuid.UUID|None=None
class PaymentDecision(BaseModel):approved:bool;note:str|None=None
class CustomRequestIn(BaseModel):occasion:str=Field(min_length=2,max_length=120);budget:Decimal|None=Field(default=None,ge=0);description:str=Field(min_length=10,max_length=4000);attachment_file_ids:list[uuid.UUID]=Field(default_factory=list,max_length=5)
def current_user(creds:HTTPAuthorizationCredentials|None=Depends(bearer),db:Session=Depends(get_db)):
 if not creds:raise HTTPException(401,"Authentication required")
 try:
  claims=jwt.decode(creds.credentials,settings.jwt_secret_key,algorithms=[settings.jwt_algorithm])
  u=db.get(User,uuid.UUID(claims["sub"]));session_id=uuid.UUID(claims["sid"])
 except (JWTError,ValueError,KeyError):raise HTTPException(401,"Invalid or expired session")
 session=db.get(UserSession,session_id)
 if not u or not u.is_active or not u.is_verified or not session or session.user_id!=u.id or session.revoked_at is not None or session.expires_at<=datetime.now(timezone.utc):raise HTTPException(401,"Invalid or inactive account")
 return u
def admin(u:User=Depends(current_user)):
 if u.role!="SUPER_ADMIN":raise HTTPException(403,"Superadmin access required")
 return u
def product_json(p):
 images=sorted(p.images,key=lambda item:(not getattr(item,"is_primary",False),item.sort_order))
 image=normalize_catalog_media_url(images[0].image_url) if images else None
 return {"id":str(p.id),"name":p.name,"slug":p.slug,"description":p.description,"price":float(p.price),"compare_at_price":float(p.compare_at_price) if p.compare_at_price else None,"category_id":str(p.category_id) if p.category_id else None,"category":p.category.name if p.category else None,"image_url":image,"is_customizable":p.is_customizable,"is_published":p.is_published,"made_to_order":p.made_to_order,"stock_quantity":p.stock_quantity,"preparation_days":p.preparation_days}
@router.post("/auth/register",status_code=201)
def register(d:Register,db:Session=Depends(get_db)):
 if not d.terms_accepted:raise HTTPException(422,"Terms acceptance is required")
 email=d.email.lower()
 existing=db.scalar(select(User).where(User.email==email))
 if existing:return {"message":GENERIC_AUTH_MESSAGE}
 u=User(email=email,full_name=d.full_name,password_hash=hash_password(d.password),phone=d.phone,marketing_consent=d.marketing_consent);db.add(u);db.flush()
 code=new_otp();now=datetime.now(timezone.utc)
 db.execute(delete(EmailVerificationToken).where(EmailVerificationToken.user_id==u.id))
 db.add(EmailVerificationToken(user_id=u.id,code_digest=digest_otp(code),expires_at=now+timedelta(minutes=settings.otp_expiry_minutes),created_at=now));db.commit()
 send_code_safely(email,code,"verification")
 return {"message":GENERIC_AUTH_MESSAGE}
@router.post("/auth/resend-verification")
def resend_verification(d:ResetRequest,db:Session=Depends(get_db)):
 email=d.email.lower();u=db.scalar(select(User).where(User.email==email).with_for_update())
 if u and not u.is_verified:
  now=datetime.now(timezone.utc)
  latest=db.scalar(select(EmailVerificationToken).where(EmailVerificationToken.user_id==u.id).order_by(EmailVerificationToken.created_at.desc()))
  if not latest or _utc(latest.created_at)+timedelta(seconds=settings.otp_resend_seconds)<=now:
   db.execute(delete(EmailVerificationToken).where(EmailVerificationToken.user_id==u.id))
   code=new_otp();db.add(EmailVerificationToken(user_id=u.id,code_digest=digest_otp(code),expires_at=now+timedelta(minutes=settings.otp_expiry_minutes),created_at=now));db.commit()
   send_code_safely(email,code,"verification")
 return {"message":GENERIC_AUTH_MESSAGE}
@router.post("/auth/verify-email")
def verify(d:Verify,response:Response,db:Session=Depends(get_db)):
 u=db.scalar(select(User).where(User.email==d.email.lower()));t=db.scalar(select(EmailVerificationToken).where(EmailVerificationToken.user_id==u.id).order_by(EmailVerificationToken.created_at.desc()).with_for_update()) if u else None
 if not t or _utc(t.expires_at)<=datetime.now(timezone.utc) or t.attempts>=settings.otp_max_attempts or not otp_digest_matches(t.code_digest,d.code):
  if t and t.attempts<settings.otp_max_attempts:t.attempts+=1;db.commit()
  raise HTTPException(400,"Invalid or expired verification code")
 if u.role!="CUSTOMER":raise HTTPException(400,"Invalid or expired verification code")
 u.is_verified=True;db.delete(t);db.commit()
 session=new_session(u,response,db)
 return {**session,"message":"Your email has been verified successfully!"}
@router.post("/auth/password-reset/request")
def request_password_reset(d:ResetRequest,db:Session=Depends(get_db)):
 u=db.scalar(select(User).where(User.email==d.email.lower()).with_for_update())
 if u and u.is_active:
  now=datetime.now(timezone.utc)
  latest=db.scalar(select(PasswordResetToken).where(PasswordResetToken.user_id==u.id,PasswordResetToken.used_at.is_(None)).order_by(PasswordResetToken.created_at.desc()))
  if not latest or _utc(latest.created_at)+timedelta(seconds=settings.otp_resend_seconds)<=now:
   db.execute(delete(PasswordResetToken).where(PasswordResetToken.user_id==u.id))
   code=new_otp();db.add(PasswordResetToken(user_id=u.id,token_digest=digest_otp(code),expires_at=now+timedelta(minutes=settings.otp_expiry_minutes),attempts=0,created_at=now));db.commit()
   send_code_safely(u.email,code,"password-reset")
 return {"message":GENERIC_AUTH_MESSAGE}
@router.post("/auth/password-reset/confirm")
def confirm_password_reset(d:ResetConfirm,db:Session=Depends(get_db)):
 u=db.scalar(select(User).where(User.email==d.email.lower()))
 t=db.scalar(select(PasswordResetToken).where(PasswordResetToken.user_id==u.id,PasswordResetToken.used_at.is_(None)).order_by(PasswordResetToken.created_at.desc()).with_for_update()) if u else None
 if not t or _utc(t.expires_at)<=datetime.now(timezone.utc) or t.attempts>=settings.otp_max_attempts or not otp_digest_matches(t.token_digest,d.code):
  if t and t.attempts<settings.otp_max_attempts:t.attempts+=1;db.commit()
  raise HTTPException(400,"Invalid or expired reset code")
 t.used_at=datetime.now(timezone.utc);u.password_hash=hash_password(d.password)
 db.query(UserSession).filter(UserSession.user_id==u.id,UserSession.revoked_at.is_(None)).update({UserSession.revoked_at:datetime.now(timezone.utc)})
 db.commit();return {"message":"Password changed. Sign in again."}
def _utc(value):return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)
def new_session(u,r,db,expires_at=None,remember_me=False):
 now=datetime.now(timezone.utc);expires_at=expires_at or now+timedelta(days=30 if remember_me else settings.refresh_token_expire_days)
 # The cookie contains the raw credential; only its digest is persisted.
 raw=new_refresh();session=UserSession(user_id=u.id,refresh_digest=digest(raw),expires_at=expires_at);db.add(session);db.flush();db.commit()
 max_age=max(0,int((expires_at-now).total_seconds()))
 r.set_cookie("refresh_token",raw,httponly=True,secure=settings.cookie_secure,samesite=settings.cookie_samesite,path="/api/v1/auth",max_age=max_age)
 return {"access_token":make_access_token(str(u.id),u.role,str(session.id)),"token_type":"bearer","user":{"id":str(u.id),"name":u.full_name,"email":u.email,"role":u.role}}
def login_for_role(d,response,db,role):
 u=db.scalar(select(User).where(User.email==d.email.lower()))
 if not u or not verify_password(d.password,u.password_hash) or not u.is_active or not u.is_verified or u.role!=role:raise HTTPException(401,"Invalid email or password")
 return new_session(u,response,db,remember_me=d.remember_me)
@router.post("/auth/login")
def login(d:Login,response:Response,db:Session=Depends(get_db)):
 return login_for_role(d,response,db,"CUSTOMER")
@router.post("/auth/admin/login")
def admin_login(d:Login,response:Response,db:Session=Depends(get_db)):
 return login_for_role(d,response,db,"SUPER_ADMIN")
@router.post("/auth/refresh")
def refresh(response:Response,refresh_token:str|None=Cookie(default=None),db:Session=Depends(get_db)):
 if not refresh_token:raise HTTPException(401,"No active session")
 s=db.scalar(select(UserSession).where(UserSession.refresh_digest==digest(refresh_token),UserSession.revoked_at.is_(None)).with_for_update())
 if not s or _utc(s.expires_at)<=datetime.now(timezone.utc):raise HTTPException(401,"Refresh session expired")
 expiry=_utc(s.expires_at);s.revoked_at=datetime.now(timezone.utc);db.flush();user=db.get(User,s.user_id)
 if not user or not user.is_active or not user.is_verified:db.commit();raise HTTPException(401,"Invalid or inactive account")
 return new_session(user,response,db,expires_at=expiry)
@router.post("/auth/logout")
def logout(response:Response,refresh_token:str|None=Cookie(default=None),db:Session=Depends(get_db)):
 s=db.scalar(select(UserSession).where(UserSession.refresh_digest==digest(refresh_token or ""),UserSession.revoked_at.is_(None)))
 if s:s.revoked_at=datetime.now(timezone.utc);db.commit()
 response.delete_cookie("refresh_token",path="/api/v1/auth");return {"message":"Signed out"}
@router.post("/auth/change-password")
def change_password(d:ChangePassword,response:Response,u:User=Depends(current_user),db:Session=Depends(get_db)):
 if not verify_password(d.current_password,u.password_hash):raise HTTPException(400,"Current password is incorrect")
 u.password_hash=hash_password(d.new_password)
 db.query(UserSession).filter(UserSession.user_id==u.id,UserSession.revoked_at.is_(None)).update({UserSession.revoked_at:datetime.now(timezone.utc)})
 db.commit();response.delete_cookie("refresh_token",path="/api/v1/auth")
 return {"message":"Password changed. Please sign in again."}
@router.get("/auth/me")
def me(u:User=Depends(current_user)):return {"id":str(u.id),"name":u.full_name,"email":u.email,"phone":u.phone,"role":u.role,"marketing_consent":u.marketing_consent}
@router.get("/categories")
def categories(db:Session=Depends(get_db)):
 return [{"id":str(x.id),"name":x.name,"slug":x.slug,"description":x.description,"image_url":normalize_catalog_media_url(x.image_url)} for x in db.scalars(select(Category).where(Category.is_active.is_(True)).order_by(Category.sort_order,Category.name)).all()]
@router.get("/occasions")
def public_occasions(db:Session=Depends(get_db)):
 return [{"id":str(x.id),"name":x.name,"slug":x.slug,"image_url":normalize_catalog_media_url(x.image_url),"sort_order":x.sort_order} for x in db.scalars(select(Occasion).where(Occasion.is_active.is_(True)).order_by(Occasion.sort_order,Occasion.name)).all()]
@router.get("/banners/public")
def public_banners(db:Session=Depends(get_db)):
 return [{"id":str(x.id),"title":x.title,"image_url":normalize_catalog_media_url(x.image_url),"link_url":x.link_url,"sort_order":x.sort_order} for x in db.scalars(select(Banner).where(Banner.is_active.is_(True)).order_by(Banner.sort_order)).all()]
@router.get("/products")
def products(search:str|None=None,category:str|None=None,sort:str="newest",skip:int=0,limit:int=24,db:Session=Depends(get_db)):
 q=select(Product).options(joinedload(Product.category),joinedload(Product.images)).where(Product.is_published.is_(True))
 if search:q=q.where(Product.name.ilike(f"%{search[:80]}%"))
 if category:q=q.join(Category).where(Category.slug==category)
 q=q.order_by(Product.price if sort=="price_asc" else Product.created_at.desc()).offset(max(skip,0)).limit(min(max(limit,1),60))
 return [product_json(p) for p in db.scalars(q).unique().all()]
@router.get("/products/{slug}")
def product(slug:str,db:Session=Depends(get_db)):
 p=db.scalar(select(Product).options(joinedload(Product.category),joinedload(Product.images)).where(Product.slug==slug,Product.is_published.is_(True)))
 if not p:raise HTTPException(404,"Gift not found")
 return product_json(p)
@router.get("/wishlist")
def wishlist(u:User=Depends(current_user),db:Session=Depends(get_db)):
 ids=db.scalars(select(Wishlist.product_id).where(Wishlist.user_id==u.id)).all()
 return [product_json(p) for p in db.scalars(select(Product).options(joinedload(Product.category),joinedload(Product.images)).where(Product.id.in_(ids))).unique().all()] if ids else []
@router.post("/wishlist/{pid}")
def like(pid:uuid.UUID,u:User=Depends(current_user),db:Session=Depends(get_db)):
 if not db.get(Product,pid):raise HTTPException(404,"Gift not found")
 if not db.scalar(select(Wishlist).where(Wishlist.user_id==u.id,Wishlist.product_id==pid)):
  db.add(Wishlist(user_id=u.id,product_id=pid))
  try:db.commit()
  except IntegrityError:db.rollback()
 return {"liked":True}
@router.delete("/wishlist/{pid}")
def unlike(pid:uuid.UUID,u:User=Depends(current_user),db:Session=Depends(get_db)):
 x=db.scalar(select(Wishlist).where(Wishlist.user_id==u.id,Wishlist.product_id==pid))
 if x:db.delete(x);db.commit()
 return {"liked":False}
def cart_json(u,db):
 c=db.scalar(select(Cart).where(Cart.user_id==u.id))
 if not c:return {"items":[],"total":0}
 rows=db.execute(select(CartItem,Product).join(Product).where(CartItem.cart_id==c.id)).all()
 items=[{"id":str(i.id),"product":product_json(p),"quantity":i.quantity,"customization":i.customization,"line_total":float(p.price)*i.quantity} for i,p in rows]
 return {"items":items,"total":sum(i["line_total"] for i in items)}
@router.get("/cart")
def get_cart(u:User=Depends(current_user),db:Session=Depends(get_db)):return cart_json(u,db)
@router.post("/cart/items")
def add_cart(d:AddCart,u:User=Depends(current_user),db:Session=Depends(get_db)):
 p=db.get(Product,d.product_id)
 if not p or not p.is_published:raise HTTPException(404,"Gift not found")
 c=db.scalar(select(Cart).where(Cart.user_id==u.id))
 if not c:c=Cart(user_id=u.id);db.add(c);db.flush()
 i=db.scalar(select(CartItem).where(CartItem.cart_id==c.id,CartItem.product_id==p.id))
 if i:i.quantity=min(i.quantity+d.quantity,25);i.customization=d.customization
 else:db.add(CartItem(cart_id=c.id,product_id=p.id,quantity=d.quantity,customization=d.customization))
 db.commit();return cart_json(u,db)
@router.delete("/cart/items/{iid}")
def del_cart(iid:uuid.UUID,u:User=Depends(current_user),db:Session=Depends(get_db)):
 c=db.scalar(select(Cart).where(Cart.user_id==u.id));i=db.scalar(select(CartItem).where(CartItem.id==iid,CartItem.cart_id==c.id)) if c else None
 if i:db.delete(i);db.commit()
 return cart_json(u,db)
@router.post("/checkout",status_code=201)
def checkout(d:Checkout,u:User=Depends(current_user),db:Session=Depends(get_db)):
 method=d.payment_method.upper()
 business={x.key:x.value for x in db.scalars(select(BusinessSetting)).all()}
 cod_enabled=business.get("enable_cod",str(settings.enable_cod)).lower()=="true"
 upi_enabled=business.get("enable_upi",str(settings.enable_upi)).lower()=="true"
 if method not in ("COD","UPI") or (method=="COD" and not cod_enabled):raise HTTPException(400,"Payment method unavailable")
 if method=="UPI":
  merchant=db.get(BusinessSetting,"upi_id")
  if not upi_enabled or not merchant or not merchant.value.strip():raise HTTPException(400,"Manual UPI is not configured by the shop yet")
 c=db.scalar(select(Cart).where(Cart.user_id==u.id));rows=db.execute(select(CartItem,Product).join(Product).where(CartItem.cart_id==c.id).with_for_update()).all() if c else []
 if not rows:raise HTTPException(400,"Your cart is empty")
 a=d.address
 if not all(a.get(k) for k in ("recipient_name","phone","city","state","postal_code")) or not (a.get("house_number") and a.get("street_address") or a.get("line1")):
  raise HTTPException(422,"Complete the delivery address")
 if not re.fullmatch(r"\d{6}",str(a.get("postal_code",""))):raise HTTPException(422,"Enter a valid six-digit Indian PIN code")
 subtotal=sum((Decimal(str(p.price))*i.quantity for i,p in rows),Decimal("0.00"))
 address=d.address
 zone=db.scalar(select(DeliveryZone).where(DeliveryZone.is_active.is_(True),literal(address.get("postal_code","")).like(DeliveryZone.postal_code_prefix+"%")).order_by(func.length(DeliveryZone.postal_code_prefix).desc())) if address.get("postal_code") else None
 if db.scalar(select(func.count(DeliveryZone.id)).where(DeliveryZone.is_active.is_(True))) and not zone:raise HTTPException(422,"Delivery is not available for this PIN code")
 configured_fee=business.get("delivery_fee","0")
 delivery_fee=Decimal(str(zone.delivery_fee if zone else configured_fee or "0"))
 total=subtotal+delivery_fee
 number="GS-"+datetime.now(timezone.utc).strftime("%y%m%d")+"-"+secrets.token_hex(3).upper()
 state="PLACED" if method=="COD" else "AWAITING_PAYMENT";paystate="COD_PENDING" if method=="COD" else "PENDING"
 o=Order(order_number=number,user_id=u.id,status=state,payment_status=paystate,payment_method=method,subtotal=subtotal,delivery_fee=delivery_fee,total=total,customer_note=d.note);db.add(o);db.flush()
 house=str(a.get("house_number") or "").strip()
 street=str(a.get("street_address") or a.get("line1") or "").strip()
 line1=", ".join(part for part in (house,street) if part) or str(a.get("line1") or "")
 db.add(OrderAddress(order_id=o.id,recipient_name=a["recipient_name"],phone=a["phone"],alternate_phone=a.get("alternate_phone"),line1=line1,line2=a.get("landmark") or a.get("line2"),city=a["city"],state=a["state"],district=a.get("district"),locality=a.get("locality"),house_number=house or None,street_address=street,landmark=a.get("landmark"),label=a.get("label","Home"),postal_code=a["postal_code"]))
 for i,p in rows:
  if not p.made_to_order and p.stock_quantity<i.quantity:raise HTTPException(409,f"Insufficient stock for {p.name}")
  if not p.made_to_order:p.stock_quantity-=i.quantity
  db.add(OrderItem(order_id=o.id,product_id=p.id,product_name=p.name,unit_price=p.price,quantity=i.quantity,customization=i.customization,preparation_days=p.preparation_days))
  db.add(InventoryReservation(order_id=o.id,product_id=p.id,quantity=i.quantity,expires_at=datetime.now(timezone.utc)+timedelta(hours=24)))
 db.add(OrderStatusHistory(order_id=o.id,status=state,customer_note="Order placed"));db.add(Payment(order_id=o.id,method=method,amount=total,status=paystate))
 db.query(CartItem).filter(CartItem.cart_id==c.id).delete();db.commit()
 record_order_event(db,o,"PLACED")
 return {"id":str(o.id),"order_number":o.order_number,"status":o.status,"payment_status":o.payment_status,"total":float(total)}
def customer_order_summary(o,db):
 rows=db.execute(select(OrderItem,Product).join(Product,Product.id==OrderItem.product_id).where(OrderItem.order_id==o.id)).all()
 return {"id":str(o.id),"order_number":o.order_number,"status":o.status,"payment_status":o.payment_status,"payment_method":o.payment_method,"subtotal":float(o.subtotal),"delivery_fee":float(o.delivery_fee),"discount":0,"total":float(o.total),"created_at":o.created_at.isoformat(),"estimated_delivery_start":o.estimated_delivery_start.isoformat() if o.estimated_delivery_start else None,"estimated_delivery_end":o.estimated_delivery_end.isoformat() if o.estimated_delivery_end else None,"items":[{"id":str(item.id),"name":item.product_name,"quantity":item.quantity,"unit_price":float(item.unit_price),"preparation_days":item.preparation_days,"customization":item.customization,"image_url":normalize_catalog_media_url(db.scalar(select(ProductImage.image_url).where(ProductImage.product_id==p.id).order_by(ProductImage.is_primary.desc(),ProductImage.sort_order).limit(1)))} for item,p in rows]}

@router.get("/orders")
def orders(u:User=Depends(current_user),db:Session=Depends(get_db),search:str|None=None,status:str|None=None,page:int=1,page_size:int=10):
 query=select(Order).where(Order.user_id==u.id)
 if search:query=query.where(Order.order_number.ilike(f"%{search.strip()[:40]}%"))
 if status:query=query.where(Order.status==status)
 total=db.scalar(select(func.count()).select_from(query.subquery())) or 0
 rows=db.scalars(query.order_by(Order.created_at.desc()).offset((max(1,page)-1)*min(max(page_size,1),50)).limit(min(max(page_size,1),50))).all()
 return {"items":[customer_order_summary(o,db) for o in rows],"total":total,"page":max(1,page),"page_size":min(max(page_size,1),50)}
@router.get("/orders/{oid}")
def order_detail(oid:uuid.UUID,u:User=Depends(current_user),db:Session=Depends(get_db)):
 o=db.scalar(select(Order).options(joinedload(Order.items),joinedload(Order.address)).where(Order.id==oid,Order.user_id==u.id))
 if not o:raise HTTPException(404,"Order not found")
 h=db.scalars(select(OrderStatusHistory).where(OrderStatusHistory.order_id==oid).order_by(OrderStatusHistory.created_at)).all()
 data=customer_order_summary(o,db)
 payment=db.scalar(select(Payment).where(Payment.order_id==o.id))
 assignment=db.execute(select(DeliveryAssignment,DeliveryPersonnel).join(DeliveryPersonnel,DeliveryPersonnel.id==DeliveryAssignment.personnel_id).where(DeliveryAssignment.order_id==o.id).order_by(DeliveryAssignment.assigned_at.desc())).first()
 data.update({"customer_note":o.customer_note,"payment":{"method":payment.method,"status":payment.status} if payment else None,"address":{k:getattr(o.address,k) for k in ("label","recipient_name","phone","alternate_phone","line1","line2","house_number","street_address","landmark","locality","district","city","state","postal_code")} if o.address else None,"history":[{"status":x.status,"note":x.customer_note,"created_at":x.created_at.isoformat()} for x in h],"delivery_assignment":{"name":assignment[1].name,"phone":assignment[1].phone} if assignment and o.status in {"OUT_FOR_DELIVERY","DELIVERED"} else None,"preparation_days":max((item["preparation_days"] or 0 for item in data["items"]),default=0)})
 return data
@router.get("/orders/{oid}/payment-details")
def payment_details(oid:uuid.UUID,u:User=Depends(current_user),db:Session=Depends(get_db)):
 o=db.scalar(select(Order).where(Order.id==oid,Order.user_id==u.id))
 if not o:raise HTTPException(404,"Order not found")
 if o.payment_method!="UPI":raise HTTPException(409,"This order does not use UPI")
 merchant=db.get(BusinessSetting,"upi_id");name=db.get(BusinessSetting,"business_name")
 if not merchant or not merchant.value.strip():raise HTTPException(503,"The shop has not configured UPI details")
 params=urlencode({"pa":merchant.value.strip(),"pn":(name.value if name and name.value else settings.app_name),"am":f"{Decimal(o.total):.2f}","cu":"INR","tn":o.order_number})
 import qrcode,io,base64
 image=qrcode.make("upi://pay?"+params);buffer=io.BytesIO();image.save(buffer,format="PNG")
 return {"upi_uri":"upi://pay?"+params,"qr_data_url":"data:image/png;base64,"+base64.b64encode(buffer.getvalue()).decode(),"upi_id":merchant.value.strip(),"amount":f"{Decimal(o.total):.2f}","order_number":o.order_number}
@router.post("/contact",status_code=201)
def contact(d:dict,db:Session=Depends(get_db)):
 if any(not d.get(k) for k in ("name","email","subject","message")):raise HTTPException(422,"Complete all fields")
 db.add(ContactMessage(**{k:str(d[k])[:1000] for k in ("name","email","subject","message")}));db.commit()
 return {"message":"Thanks. Your message has been received."}
@router.post("/custom-gifts",status_code=201)
def custom_gift(d:CustomRequestIn,u:User=Depends(current_user),db:Session=Depends(get_db)):
 if len(set(d.attachment_file_ids))!=len(d.attachment_file_ids):raise HTTPException(422,"Choose each attachment only once")
 files=db.scalars(select(FileUpload).where(FileUpload.id.in_(d.attachment_file_ids),FileUpload.owner_id==u.id,FileUpload.is_private.is_(True))).all() if d.attachment_file_ids else []
 if len(files)!=len(d.attachment_file_ids):raise HTTPException(422,"One or more attachments could not be found")
 for item in files:
  try:validate_private_record_key(item.storage_key,"custom-gifts")
  except ValueError:raise HTTPException(422,"One or more attachments could not be found")
  if db.scalar(select(CustomGiftRequestImage.id).where(CustomGiftRequestImage.file_id==item.id)):
   raise HTTPException(409,"An attachment has already been submitted")
 request=CustomGiftRequest(user_id=u.id,occasion=d.occasion,budget=d.budget,description=d.description);db.add(request);db.flush()
 for item in files:db.add(CustomGiftRequestImage(request_id=request.id,file_id=item.id))
 db.commit()
 return {"id":str(request.id),"status":request.status,"message":"Your idea has been shared with the shop."}
@router.get("/custom-gifts")
def my_custom_gifts(u:User=Depends(current_user),db:Session=Depends(get_db)):
 rows=db.scalars(select(CustomGiftRequest).where(CustomGiftRequest.user_id==u.id).order_by(CustomGiftRequest.created_at.desc())).all()
 return [{"id":str(x.id),"occasion":x.occasion,"budget":float(x.budget) if x.budget is not None else None,"description":x.description,"status":x.status,"created_at":x.created_at.isoformat(),"attachment_file_ids":[str(i.file_id) for i in db.scalars(select(CustomGiftRequestImage).where(CustomGiftRequestImage.request_id==x.id)) if i.file_id],"quotations":[{"id":str(q.id),"price":float(q.price),"message":q.message,"expires_at":q.expires_at.isoformat() if q.expires_at else None} for q in db.scalars(select(CustomGiftQuotation).where(CustomGiftQuotation.request_id==x.id))]} for x in rows]
@router.post("/orders/{oid}/payment-submissions",status_code=201)
def submit_utr(oid:uuid.UUID,d:UTRIn,u:User=Depends(current_user),db:Session=Depends(get_db)):
 o=db.scalar(select(Order).where(Order.id==oid,Order.user_id==u.id))
 if not o:raise HTTPException(404,"Order not found")
 if o.payment_method!="UPI" or o.payment_status not in {"PENDING","REJECTED"}:raise HTTPException(409,"This order cannot accept payment evidence")
 payment=db.scalar(select(Payment).where(Payment.order_id==o.id))
 if db.scalar(select(PaymentSubmission).where(PaymentSubmission.utr==d.utr)):raise HTTPException(409,"This transaction reference was already submitted")
 evidence=None
 if d.evidence_file_id:
  evidence_file=db.get(FileUpload,d.evidence_file_id)
  if not evidence_file or not evidence_file.is_private or evidence_file.owner_id!=u.id:raise HTTPException(422,"Payment evidence upload was not found")
  evidence=f"private-file:{evidence_file.id}"
 db.add(PaymentSubmission(payment_id=payment.id,utr=d.utr,evidence_url=evidence));payment.status="VERIFICATION_PENDING";o.payment_status="VERIFICATION_PENDING";o.status="PAYMENT_VERIFICATION_PENDING";db.add(OrderStatusHistory(order_id=o.id,status=o.status,customer_note="Payment reference submitted"));db.commit()
 return {"message":"Reference submitted for manual verification.","payment_status":o.payment_status}
@router.get("/settings/public")
def settings_public(db:Session=Depends(get_db)):
 values={x.key:x.value for x in db.scalars(select(BusinessSetting)).all()}
 cod=values.get("enable_cod",str(settings.enable_cod)).lower()=="true"
 upi=values.get("enable_upi",str(settings.enable_upi)).lower()=="true"
 return {"app_name":values.get("business_name") or settings.app_name,"currency":"INR","enable_cod":cod,"enable_upi":upi and bool(values.get("upi_id")),"business":values}
@router.get("/admin/settings")
def admin_settings(_:User=Depends(admin),db:Session=Depends(get_db)):
 return {x.key:x.value for x in db.scalars(select(BusinessSetting)).all()}
@router.put("/admin/settings")
def update_settings(values:dict,u:User=Depends(admin),db:Session=Depends(get_db)):
 allowed={"business_name","contact_email","contact_phone","upi_id","social_instagram","social_facebook","delivery_fee"}
 if set(values)-allowed:raise HTTPException(422,"Unsupported business setting")
 for key,value in values.items():
  row=db.get(BusinessSetting,key)
  if row:row.value=str(value)[:500]
  else:db.add(BusinessSetting(key=key,value=str(value)[:500]))
 db.add(AuditLog(actor_id=u.id,action="settings.update",entity_type="business_settings",entity_id=",".join(values.keys())));db.commit()
 return {x.key:x.value for x in db.scalars(select(BusinessSetting)).all()}
@router.get("/admin/dashboard", include_in_schema=False)
def dashboard(_:User=Depends(admin),db:Session=Depends(get_db)):
 return {"orders":db.scalar(select(func.count(Order.id))) or 0,"products":db.scalar(select(func.count(Product.id))) or 0,"customers":db.scalar(select(func.count(User.id)).where(User.role=="CUSTOMER")) or 0,"pending_payments":db.scalar(select(func.count(Payment.id)).where(Payment.status.in_(["PENDING","VERIFICATION_PENDING"]))) or 0}
@router.get("/admin/products", include_in_schema=False)
def admin_products(_:User=Depends(admin),db:Session=Depends(get_db)):
 return [product_json(p) for p in db.scalars(select(Product).options(joinedload(Product.category),joinedload(Product.images)).order_by(Product.created_at.desc())).unique().all()]
@router.post("/admin/products",status_code=201,include_in_schema=False)
def create_product(d:ProductData,u:User=Depends(admin),db:Session=Depends(get_db)):
 if db.scalar(select(Product).where(Product.slug==d.slug)):raise HTTPException(409,"Slug already exists")
 v=d.model_dump(exclude={"image_url"});p=Product(**v);db.add(p);db.flush()
 if d.image_url:db.add(ProductImage(product_id=p.id,image_url=d.image_url,alt_text=p.name))
 db.add(AuditLog(actor_id=u.id,action="product.create",entity_type="product",entity_id=str(p.id)));db.commit()
 return product_json(p)
@router.get("/admin/orders")
def admin_orders(_:User=Depends(admin),db:Session=Depends(get_db)):
 return [{"id":str(o.id),"order_number":o.order_number,"status":o.status,"payment_status":o.payment_status,"payment_method":o.payment_method,"total":float(o.total),"created_at":o.created_at.isoformat()} for o in db.scalars(select(Order).order_by(Order.created_at.desc())).all()]
@router.get("/admin/payments")
def admin_payments(_:User=Depends(admin),db:Session=Depends(get_db)):
 rows=db.execute(select(Payment,Order,PaymentSubmission).join(Order,Payment.order_id==Order.id).outerjoin(PaymentSubmission,PaymentSubmission.payment_id==Payment.id).order_by(Payment.created_at.desc())).all()
 return [{"id":str(p.id),"order_id":str(o.id),"order_number":o.order_number,"method":p.method,"amount":float(p.amount),"status":p.status,"utr":s.utr if s else None} for p,o,s in rows]
@router.patch("/admin/payments/{payment_id}")
def verify_payment(payment_id:uuid.UUID,d:PaymentDecision,u:User=Depends(admin),db:Session=Depends(get_db)):
 p=db.get(Payment,payment_id)
 if not p or p.method!="UPI":raise HTTPException(404,"UPI payment not found")
 if p.status not in {"VERIFICATION_PENDING","REJECTED"}:raise HTTPException(409,"Payment is not awaiting verification")
 o=db.get(Order,p.order_id);p.status="VERIFIED" if d.approved else "REJECTED";o.payment_status=p.status
 if d.approved:o.status="CONFIRMED";db.add(OrderStatusHistory(order_id=o.id,status=o.status,customer_note="Payment verified; order confirmed",actor_id=u.id))
 else:db.add(OrderStatusHistory(order_id=o.id,status="AWAITING_PAYMENT",customer_note="Payment needs another reference",actor_id=u.id));o.status="AWAITING_PAYMENT"
 db.add(PaymentVerification(payment_id=p.id,admin_id=u.id,decision=p.status,note=d.note));db.add(AuditLog(actor_id=u.id,action="payment.verify",entity_type="payment",entity_id=str(p.id)));db.commit()
 if d.approved:record_order_event(db,o,"PAYMENT_VERIFIED")
 return {"payment_status":p.status,"order_status":o.status}
@router.post("/admin/files/product-image",status_code=201)
async def upload_product_image(file:UploadFile=File(...),u:User=Depends(admin),db:Session=Depends(get_db)):
 image=await normalize_uploaded_image(file)
 name=uuid.uuid4().hex+".webp";key=public_object_key(name);await run_in_threadpool(store_image,key,image)
 meta=FileUpload(owner_id=u.id,storage_key=key,content_type="image/webp",size_bytes=len(image),is_private=False);db.add(meta);db.commit()
 return {"image_url":media_url(key),"id":str(meta.id)}

@router.post("/files/payment-evidence",status_code=201)
async def upload_payment_evidence(file:UploadFile=File(...),u:User=Depends(current_user),db:Session=Depends(get_db)):
 image=await normalize_uploaded_image(file)
 name=uuid.uuid4().hex+".webp";key=private_object_key("payment-evidence",name);await run_in_threadpool(store_image,key,image)
 meta=FileUpload(owner_id=u.id,storage_key=key,content_type="image/webp",size_bytes=len(image),is_private=True);db.add(meta);db.commit()
 return {"file_id":str(meta.id)}

@router.post("/files/customer-attachments",status_code=201)
async def upload_customer_attachment(file:UploadFile=File(...),u:User=Depends(current_user),db:Session=Depends(get_db)):
 image=await normalize_uploaded_image(file)
 name=uuid.uuid4().hex+".webp";key=private_object_key("customer-attachments",name);await run_in_threadpool(store_image,key,image)
 meta=FileUpload(owner_id=u.id,storage_key=key,content_type="image/webp",size_bytes=len(image),is_private=True);db.add(meta);db.commit()
 return {"file_id":str(meta.id)}

@router.post("/files/custom-gifts/attachments",status_code=201)
async def upload_custom_gift_attachment(file:UploadFile=File(...),u:User=Depends(current_user),db:Session=Depends(get_db)):
 image=await normalize_uploaded_image(file)
 name=uuid.uuid4().hex+".webp";key=private_object_key("custom-gifts",name);await run_in_threadpool(store_image,key,image)
 meta=FileUpload(owner_id=u.id,storage_key=key,content_type="image/webp",size_bytes=len(image),is_private=True);db.add(meta);db.commit()
 return {"file_id":str(meta.id)}

@router.get("/files/customer-attachments/{file_id}",include_in_schema=False)
def read_customer_attachment(file_id:uuid.UUID,u:User=Depends(current_user),db:Session=Depends(get_db)):
 record=db.scalar(select(FileUpload).where(FileUpload.id==file_id,FileUpload.owner_id==u.id,FileUpload.is_private.is_(True)))
 if not record:raise HTTPException(404,"Attachment not found")
 try:key=validate_private_record_key(record.storage_key,"customer-attachments")
 except ValueError:raise HTTPException(404,"Attachment not found")
 try:return media_response(key,record.content_type,"customer-attachment.webp",redirect_s3=False)
 except (ValueError,FileNotFoundError,StorageError):raise HTTPException(404,"Attachment not found")

@router.get("/files/custom-gifts/attachments/{file_id}",include_in_schema=False)
def read_custom_gift_attachment(file_id:uuid.UUID,u:User=Depends(current_user),db:Session=Depends(get_db)):
 record=db.scalar(select(FileUpload).where(FileUpload.id==file_id,FileUpload.owner_id==u.id,FileUpload.is_private.is_(True)))
 if not record:raise HTTPException(404,"Attachment not found")
 try:key=validate_private_record_key(record.storage_key,"custom-gifts")
 except ValueError:raise HTTPException(404,"Attachment not found")
 try:return media_response(key,record.content_type,"custom-gift-reference.webp",redirect_s3=False)
 except (ValueError,FileNotFoundError,StorageError):raise HTTPException(404,"Attachment not found")
TRANSITIONS={"PLACED":{"CONFIRMED","CANCELLED","REJECTED"},"AWAITING_PAYMENT":{"PAYMENT_VERIFICATION_PENDING","CANCELLED"},"PAYMENT_VERIFICATION_PENDING":{"CONFIRMED","CANCELLED","REJECTED"},"CONFIRMED":{"PREPARING","CANCELLED"},"PREPARING":{"READY","CANCELLED"},"READY":{"OUT_FOR_DELIVERY","CANCELLED"},"OUT_FOR_DELIVERY":{"DELIVERED","DELIVERY_FAILED"},"DELIVERY_FAILED":{"OUT_FOR_DELIVERY","RETURNED","CANCELLED"},"DELIVERED":{"RETURNED","REFUNDED"},"CANCELLED":{"REFUNDED"},"REJECTED":{"REFUNDED"},"RETURNED":{"REFUNDED"}}
@router.patch("/admin/orders/{oid}/status")
def update_order(oid:uuid.UUID,d:UpdateStatus,u:User=Depends(admin),db:Session=Depends(get_db)):
 o=db.get(Order,oid)
 if not o:raise HTTPException(404,"Order not found")
 if d.status not in TRANSITIONS.get(o.status,set()):raise HTTPException(409,"Invalid order status transition")
 if d.status in {"PREPARING","READY","OUT_FOR_DELIVERY"} and o.payment_method=="UPI" and o.payment_status!="VERIFIED":raise HTTPException(409,"UPI must be verified first")
 if d.estimated_delivery_start and d.estimated_delivery_end and d.estimated_delivery_end<d.estimated_delivery_start:raise HTTPException(422,"Estimated delivery end must not be before the start")
 if d.status=="REFUNDED":
  payment=db.scalar(select(Payment).where(Payment.order_id==o.id))
  if not payment or payment.status not in {"VERIFIED","COLLECTED"}:raise HTTPException(409,"Only a collected or verified payment can be marked refunded")
  refund=db.scalar(select(Refund).where(Refund.payment_id==payment.id,Refund.status=="REFUNDED"))
  if not refund:db.add(Refund(payment_id=payment.id,amount=payment.amount,status="REFUNDED"))
  payment.status="REFUNDED";o.payment_status="REFUNDED"
 o.status=d.status
 if d.estimated_delivery_start is not None:o.estimated_delivery_start=d.estimated_delivery_start
 if d.estimated_delivery_end is not None:o.estimated_delivery_end=d.estimated_delivery_end
 db.add(OrderStatusHistory(order_id=o.id,status=o.status,customer_note=d.note,internal_note=d.admin_note,actor_id=u.id));db.add(AuditLog(actor_id=u.id,action="order.status",entity_type="order",entity_id=str(o.id)));db.commit()
 record_order_event(db,o,d.status)
 return {"id":str(o.id),"status":o.status}
@router.get("/admin/customers", include_in_schema=False)
def customers(_:User=Depends(admin),db:Session=Depends(get_db)):
 return [{"id":str(u.id),"name":u.full_name,"email":u.email,"phone":u.phone,"marketing_consent":u.marketing_consent,"created_at":u.created_at.isoformat()} for u in db.scalars(select(User).where(User.role=="CUSTOMER").order_by(User.created_at.desc())).all()]

