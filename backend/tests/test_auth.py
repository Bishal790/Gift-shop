from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException,Response
from fastapi.security import HTTPAuthorizationCredentials
from fastapi.testclient import TestClient
from jose import jwt

from app import api
from app.core import settings
from app.db import get_db
from app.main import app
from app.models import EmailVerificationToken, PasswordResetToken, User, UserSession
from app.security import digest_otp, hash_password, make_access_token, otp_digest_matches, verify_password


class FakeDB:
    def __init__(self, user=None, scalar_values=None):
        self.user = user
        self.scalar_values = list(scalar_values or [])
        self.added = []
        self.deleted = []
        self.executed = []
        self.commits = 0
        self.session = None
        self.updated = None

    def scalar(self, _statement):
        if self.scalar_values:
            return self.scalar_values.pop(0)
        return self.user

    def add(self, value):
        self.added.append(value)

    def flush(self):
        for value in self.added:
            if isinstance(value, UserSession) and value.id is None:
                value.id = uuid4()
                self.session = value

    def commit(self):
        self.commits += 1

    def execute(self, statement):
        self.executed.append(statement)

    def delete(self, value):
        self.deleted.append(value)

    def get(self, model, identity):
        if model is UserSession:
            return self.session if self.session and self.session.id == identity else None
        if model is User:
            return self.user if self.user and self.user.id == identity else None

    def query(self, _model):
        return self

    def filter(self, *_criteria):
        return self

    def update(self, values):
        self.updated = values
        return 1

    def scalars(self, *_args, **_kwargs):
        return SimpleNamespace(all=lambda: [])


def make_user(role="CUSTOMER", verified=True):
    return User(
        id=uuid4(), email="user@example.com", full_name="Gift User",
        password_hash=hash_password("GiftStudio!2026"), role=role,
        is_verified=verified, is_active=True,
    )


def test_customer_and_admin_login_are_role_scoped_and_remember_me_sets_session():
    customer = make_user("CUSTOMER")
    db = FakeDB(user=customer)
    app.dependency_overrides[get_db] = lambda: db
    try:
        with TestClient(app) as client:
            body = {"email": customer.email, "password": "GiftStudio!2026", "remember_me": True}
            assert client.post("/api/v1/auth/admin/login", json=body).status_code == 401
            response = client.post("/api/v1/auth/login", json=body)
        assert response.status_code == 200
        token = response.json()["access_token"]
        claims = jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
        assert claims["role"] == "CUSTOMER"
        assert claims["sid"] == str(db.session.id)
        assert db.session is not None
        assert (db.session.expires_at - datetime.now(timezone.utc)).days >= 29
        assert response.cookies.get("refresh_token")
    finally:
        app.dependency_overrides.clear()


def test_admin_login_rejects_customer_and_bootstrapped_admin_can_sign_in():
    admin_user = make_user("SUPER_ADMIN")
    db = FakeDB(user=admin_user)
    app.dependency_overrides[get_db] = lambda: db
    try:
        with TestClient(app) as client:
            body = {"email": admin_user.email, "password": "GiftStudio!2026"}
            assert client.post("/api/v1/auth/login", json=body).status_code == 401
            response = client.post("/api/v1/auth/admin/login", json=body)
        assert response.status_code == 200
        assert response.json()["user"]["role"] == "SUPER_ADMIN"
    finally:
        app.dependency_overrides.clear()


def test_access_token_is_bound_to_a_live_session_and_role_guard_is_server_side():
    customer = make_user("CUSTOMER")
    db = FakeDB(user=customer)
    session = UserSession(id=uuid4(), user_id=customer.id, refresh_digest="x" * 64,
                          expires_at=datetime.now(timezone.utc) + timedelta(days=1))
    db.session = session
    token = make_access_token(str(customer.id), customer.role, str(session.id))
    creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)
    assert api.current_user(creds, db) is customer
    with pytest.raises(HTTPException) as error:
        api.admin(customer)
    assert error.value.status_code == 403
    session.revoked_at = datetime.now(timezone.utc)
    with pytest.raises(HTTPException) as error:
        api.current_user(creds, db)
    assert error.value.status_code == 401


def test_reset_request_uses_hashed_ten_minute_otp_and_generic_response(monkeypatch):
    user = make_user()
    db = FakeDB(scalar_values=[user, None])
    delivered = []
    monkeypatch.setattr(api, "send_code_safely", lambda email, code, purpose: delivered.append((email, code, purpose)))
    result = api.request_password_reset(api.ResetRequest(email=user.email), db)
    token = next(item for item in db.added if isinstance(item, PasswordResetToken))
    assert result["message"] == api.GENERIC_AUTH_MESSAGE
    assert delivered[0][0] == user.email
    assert delivered[0][2] == "password-reset"
    assert token.token_digest != delivered[0][1]
    assert otp_digest_matches(token.token_digest, delivered[0][1])
    assert timedelta(minutes=9, seconds=59) < token.expires_at - token.created_at <= timedelta(minutes=10)
    assert len(db.executed) == 1  # invalidate previous codes before storing this one


def test_reset_cooldown_does_not_create_another_code_or_reveal_account(monkeypatch):
    user = make_user()
    now = datetime.now(timezone.utc)
    prior = PasswordResetToken(user_id=user.id, token_digest=digest_otp("123456"),
                               expires_at=now + timedelta(minutes=8), created_at=now,
                               attempts=0, used_at=None)
    db = FakeDB(scalar_values=[user, prior])
    delivered = []
    monkeypatch.setattr(api, "send_code_safely", lambda *args: delivered.append(args))
    result = api.request_password_reset(api.ResetRequest(email=user.email), db)
    assert result["message"] == api.GENERIC_AUTH_MESSAGE
    assert not delivered
    assert not db.added


def test_verification_resend_obeys_sixty_second_cooldown(monkeypatch):
    user=make_user(verified=False)
    recent=EmailVerificationToken(user_id=user.id,code_digest=digest_otp("123456"),
                                 expires_at=datetime.now(timezone.utc)+timedelta(minutes=9),
                                 created_at=datetime.now(timezone.utc),attempts=0)
    db=FakeDB(scalar_values=[user,recent])
    sent=[]
    monkeypatch.setattr(api,"send_code_safely",lambda *args:sent.append(args))
    result=api.resend_verification(api.ResetRequest(email=user.email),db)
    assert result["message"]==api.GENERIC_AUTH_MESSAGE
    assert not sent and not db.added


def test_verification_resend_replaces_old_otp_after_cooldown(monkeypatch):
    user=make_user(verified=False)
    old=EmailVerificationToken(user_id=user.id,code_digest=digest_otp("123456"),
                               expires_at=datetime.now(timezone.utc)-timedelta(minutes=1),
                               created_at=datetime.now(timezone.utc)-timedelta(seconds=61),attempts=1)
    db=FakeDB(scalar_values=[user,old])
    sent=[]
    monkeypatch.setattr(api,"send_code_safely",lambda *args:sent.append(args))
    api.resend_verification(api.ResetRequest(email=user.email),db)
    fresh=next(row for row in db.added if isinstance(row,EmailVerificationToken))
    assert len(db.executed)==1
    assert fresh.code_digest!=old.code_digest
    assert otp_digest_matches(fresh.code_digest,sent[0][1])
    assert sent[0][2]=="verification"


def test_successful_email_verification_establishes_customer_session():
    user=make_user(verified=False)
    token=EmailVerificationToken(user_id=user.id,code_digest=digest_otp("123456"),expires_at=datetime.now(timezone.utc)+timedelta(minutes=5),attempts=0)
    db=FakeDB(user=user,scalar_values=[user,token])
    response=Response()
    result=api.verify(api.Verify(email=user.email,code="123456"),response,db)
    assert result["message"]=="Your email has been verified successfully!"
    assert result["user"]["role"]=="CUSTOMER"
    assert result["access_token"]
    assert user.is_verified
    assert token in db.deleted
    assert db.session and db.session.user_id==user.id
    assert response.headers.get("set-cookie")


def test_failed_email_verification_never_establishes_a_session():
    user=make_user(verified=False)
    token=EmailVerificationToken(user_id=user.id,code_digest=digest_otp("123456"),expires_at=datetime.now(timezone.utc)+timedelta(minutes=5),attempts=0)
    db=FakeDB(user=user,scalar_values=[user,token])
    with pytest.raises(HTTPException):
        api.verify(api.Verify(email=user.email,code="654321"),Response(),db)
    assert not user.is_verified
    assert db.session is None


def test_change_password_requires_old_password_and_revokes_refresh_sessions():
    user=make_user()
    db=FakeDB()
    request=api.ChangePassword(current_password="GiftStudio!2026",new_password="FreshGift!2026",
                               confirm_password="FreshGift!2026")
    response=Response()
    result=api.change_password(request,response,user,db)
    assert result["message"]=="Password changed. Please sign in again."
    assert verify_password("FreshGift!2026",user.password_hash)
    assert db.updated is not None
    assert "refresh_token" in response.headers.get("set-cookie","")


def test_expired_and_exhausted_codes_are_rejected_and_counted():
    user = make_user()
    expired = PasswordResetToken(user_id=user.id, token_digest=digest_otp("123456"),
                                 expires_at=datetime.now(timezone.utc) - timedelta(seconds=1),
                                 attempts=0)
    db = FakeDB(scalar_values=[user, expired])
    request = api.ResetConfirm(email=user.email, code="123456",
                               password="FreshGift!2026", confirm_password="FreshGift!2026")
    with pytest.raises(HTTPException) as error:
        api.confirm_password_reset(request, db)
    assert error.value.status_code == 400
    assert expired.attempts == 1


def test_invalid_otp_counts_toward_five_attempt_limit_without_incrementing_past_five():
    user=make_user()
    token=PasswordResetToken(user_id=user.id,token_digest=digest_otp("123456"),
                             expires_at=datetime.now(timezone.utc)+timedelta(minutes=5),attempts=4)
    db=FakeDB(scalar_values=[user,token])
    request=api.ResetConfirm(email=user.email,code="654321",password="FreshGift!2026",
                             confirm_password="FreshGift!2026")
    with pytest.raises(HTTPException):api.confirm_password_reset(request,db)
    assert token.attempts==5
    blocked=FakeDB(scalar_values=[user,token])
    with pytest.raises(HTTPException):api.confirm_password_reset(request,blocked)
    assert token.attempts==5


def test_successful_reset_changes_hash_and_revokes_all_refresh_sessions():
    user = make_user()
    token = PasswordResetToken(user_id=user.id, token_digest=digest_otp("123456"),
                               expires_at=datetime.now(timezone.utc) + timedelta(minutes=5),
                               attempts=0, used_at=None)
    db = FakeDB(user=user, scalar_values=[user, token])
    request = api.ResetConfirm(email=user.email, code="123456",
                               password="FreshGift!2026", confirm_password="FreshGift!2026")
    result = api.confirm_password_reset(request, db)
    assert result["message"] == "Password changed. Sign in again."
    assert token.used_at is not None
    assert verify_password("FreshGift!2026", user.password_hash)
    assert db.updated is not None
    assert db.commits == 1
    login_result=api.login_for_role(api.Login(email=user.email,password="FreshGift!2026"),Response(),db,"CUSTOMER")
    assert login_result["user"]["role"]=="CUSTOMER"


def test_password_reset_response_does_not_reveal_unknown_addresses():
    db=FakeDB(scalar_values=[None])
    result=api.request_password_reset(api.ResetRequest(email="nobody@example.com"),db)
    assert result["message"]==api.GENERIC_AUTH_MESSAGE
    assert not db.added


def test_password_reset_confirmation_rejects_mismatched_passwords():
    with pytest.raises(Exception):
        api.ResetConfirm(email="user@example.com", code="123456",
                         password="FreshGift!2026", confirm_password="Different!2026")


def test_registration_existing_address_uses_same_generic_response():
    user = make_user()
    db = FakeDB(user=user)
    result = api.register(api.Register(
        email=user.email, full_name="Another Name", password="GiftStudio!2026",
        terms_accepted=True,
    ), db)
    assert result["message"] == api.GENERIC_AUTH_MESSAGE
    assert not db.added


def test_otp_digest_uses_hmac_and_supports_short_lived_legacy_codes():
    assert digest_otp("012345") != "012345"
    assert otp_digest_matches(digest_otp("012345"), "012345")
    from hashlib import sha256
    assert otp_digest_matches(sha256(b"012345").hexdigest(), "012345")
    assert not otp_digest_matches(digest_otp("012345"), "543210")

