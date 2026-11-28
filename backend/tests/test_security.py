from app.security import digest,hash_password,verify_password
def test_password_hashing_and_digest():
 hashed=hash_password("GiftStudio!2026")
 assert hashed!="GiftStudio!2026"
 assert verify_password("GiftStudio!2026",hashed)
 assert not verify_password("incorrect",hashed)
 assert digest("code")==digest("code")
