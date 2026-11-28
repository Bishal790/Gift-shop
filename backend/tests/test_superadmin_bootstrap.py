import builtins
import getpass
import pytest
from app.models import User
from app.security import verify_password
from scripts import create_superadmin

class BootstrapDB:
    def __init__(self, existing=None):
        self.existing=existing
        self.added=[]
        self.committed=False
    def __enter__(self): return self
    def __exit__(self,*args): return False
    def scalar(self,_stmt): return self.existing
    def add(self,user): self.added.append(user)
    def commit(self): self.committed=True

def test_bootstrap_creates_only_verified_superadmin(monkeypatch,capsys):
    db=BootstrapDB()
    answers=iter(["owner@example.com","Shop Owner"])
    monkeypatch.setattr(builtins,"input",lambda _prompt: next(answers))
    monkeypatch.setattr(getpass,"getpass",lambda _prompt:"GiftStudio!2026")
    monkeypatch.setattr(create_superadmin,"SessionLocal",lambda:db)
    create_superadmin.main()
    assert db.committed
    user=db.added[0]
    assert user.role=="SUPER_ADMIN"
    assert user.is_verified is True
    assert verify_password("GiftStudio!2026",user.password_hash)
    assert "GiftStudio!2026" not in capsys.readouterr().out

def test_bootstrap_refuses_duplicate_email_without_writing(monkeypatch):
    from uuid import uuid4
    existing=User(id=uuid4(),email="owner@example.com",full_name="Existing",
                  password_hash="unused",role="SUPER_ADMIN",is_verified=True)
    db=BootstrapDB(existing)
    answers=iter(["owner@example.com","Shop Owner"])
    monkeypatch.setattr(builtins,"input",lambda _prompt: next(answers))
    monkeypatch.setattr(getpass,"getpass",lambda _prompt:"GiftStudio!2026")
    monkeypatch.setattr(create_superadmin,"SessionLocal",lambda:db)
    with pytest.raises(SystemExit):
        create_superadmin.main()
    assert not db.added
    assert not db.committed

