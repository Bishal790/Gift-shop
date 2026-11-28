import smtplib
import pytest
from app import email_service
from app.core import settings

class FakeSMTP:
    def __init__(self,*args,**kwargs): self.args=args; self.started_tls=False; self.login_args=None; self.sent=None
    def __enter__(self): return self
    def __exit__(self,*args): return False
    def ehlo(self): pass
    def starttls(self,context=None): self.started_tls=True
    def login(self,user,password): self.login_args=(user,password)
    def send_message(self,message): self.sent=message

@pytest.mark.parametrize("host,username,password",[
    ("smtp.gmail.com","owner@gmail.com","gmail-app-password"),
    ("smtp-relay.brevo.com","a1b2c3@smtp-brevo.com","brevo-smtp-key"),
])
def test_smtp_supports_gmail_and_brevo_without_hardcoded_credentials(monkeypatch,host,username,password):
    created=[]
    def smtp_factory(*args,**kwargs):
        client=FakeSMTP(*args,**kwargs);created.append(client);return client
    monkeypatch.setattr(settings,"email_provider","smtp")
    monkeypatch.setattr(settings,"smtp_host",host)
    monkeypatch.setattr(settings,"smtp_port",587)
    monkeypatch.setattr(settings,"smtp_username",username)
    monkeypatch.setattr(settings,"smtp_password",password)
    monkeypatch.setattr(settings,"email_from_address","shop@example.com")
    monkeypatch.setattr(settings,"email_from_name","GiftStudio")
    monkeypatch.setattr(settings,"smtp_use_tls",True)
    monkeypatch.setattr(settings,"smtp_use_ssl",False)
    monkeypatch.setattr(smtplib,"SMTP",smtp_factory)
    email_service.send_email("customer@example.com","Test","Plain text","<p>HTML</p>")
    smtp=created[0]
    assert smtp.args==(host,587)
    assert smtp.started_tls
    assert smtp.login_args==(username,password)
    assert smtp.sent["To"]=="customer@example.com"
    assert next(smtp.sent.iter_parts()).get_content().strip()=="Plain text"

def test_console_email_is_development_only(monkeypatch):
    monkeypatch.setattr(settings,"email_provider","console")
    monkeypatch.setattr(settings,"app_env","production")
    with pytest.raises(email_service.EmailDeliveryError):
        email_service.send_email("customer@example.com","Test","code 123456","<p>code</p>")


def test_order_status_email_has_plain_text_html_and_tracking_link(monkeypatch):
    sent=[]
    monkeypatch.setattr(email_service,"send_email",lambda *args:sent.append(args))
    email_service.send_order_event_email("customer@example.com","Mina & Co","GS-123","order-123","OUT_FOR_DELIVERY","https://shop.example")
    recipient,subject,text,html=sent[0]
    assert recipient=="customer@example.com"
    assert "GS-123" in subject
    assert "https://shop.example/orders/order-123" in text
    assert "https://shop.example/orders/order-123" in html
    assert "Mina &amp; Co" in html

