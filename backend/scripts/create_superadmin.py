import getpass,re
from sqlalchemy import select
from app.db import SessionLocal
from app.models import User
from app.security import hash_password
def main():
 email=input("Superadmin email: ").strip().lower();name=input("Full name: ").strip()
 password=getpass.getpass("Password (10+ chars, upper/lower/number/symbol): ")
 if len(password)<10 or not re.search(r"[A-Z]",password) or not re.search(r"[a-z]",password) or not re.search(r"\d",password) or not re.search(r"[^A-Za-z0-9]",password):raise SystemExit("Password does not meet strength requirements.")
 with SessionLocal() as db:
  if db.scalar(select(User).where(User.email==email)):raise SystemExit("An account already uses that email.")
  db.add(User(email=email,full_name=name,password_hash=hash_password(password),role="SUPER_ADMIN",is_verified=True));db.commit()
 print(f"Superadmin created for {email}.")
if __name__=="__main__":main()
