import hashlib,hmac,secrets
from datetime import datetime,timedelta,timezone
from argon2 import PasswordHasher
from jose import jwt
from app.core import settings
_hasher=PasswordHasher()
def hash_password(value):return _hasher.hash(value)
def verify_password(value,hashed):
 try:return _hasher.verify(hashed,value)
 except Exception:return False
def digest(value):return hashlib.sha256(value.encode()).hexdigest()
def make_access_token(user_id,role,session_id):
 now=datetime.now(timezone.utc)
 return jwt.encode({"sub":user_id,"role":role,"sid":session_id,"iat":now,"exp":now+timedelta(minutes=settings.access_token_expire_minutes)},settings.jwt_secret_key,algorithm=settings.jwt_algorithm)
def new_refresh():return secrets.token_urlsafe(48)
def new_otp():return f"{secrets.randbelow(1000000):06d}"
def digest_otp(code):
 return hmac.new(settings.jwt_secret_key.encode(),b"giftstudio:otp:"+code.encode(),hashlib.sha256).hexdigest()
def otp_digest_matches(stored_digest,code):
 expected=digest_otp(code)
 legacy=hashlib.sha256(code.encode()).hexdigest()
 return hmac.compare_digest(stored_digest,expected) or hmac.compare_digest(stored_digest,legacy)
