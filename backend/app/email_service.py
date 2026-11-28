"""Small provider-independent email delivery for auth messages."""
import logging
import smtplib
import ssl
from html import escape
from email.message import EmailMessage
from email.utils import formataddr
from app.core import settings

logger = logging.getLogger(__name__)

class EmailDeliveryError(RuntimeError):
    pass

def send_email(to_address: str, subject: str, text_body: str, html_body: str) -> None:
    provider = settings.email_provider.lower().strip()
    if provider == "console":
        if settings.app_env != "development":
            raise EmailDeliveryError("Console email is only available in development")
        logger.info("Development email to %s | %s\n%s", to_address, subject, text_body)
        return
    if provider != "smtp":
        raise EmailDeliveryError("Unsupported email provider")
    if not all((settings.smtp_host, settings.smtp_username, settings.smtp_password, settings.email_from_address)):
        raise EmailDeliveryError("SMTP email settings are incomplete")
    if settings.smtp_use_ssl and settings.smtp_use_tls:
        raise EmailDeliveryError("Choose SMTP SSL or STARTTLS, not both")

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = formataddr((settings.email_from_name, settings.email_from_address))
    message["To"] = to_address
    message.set_content(text_body)
    message.add_alternative(html_body, subtype="html")
    try:
        context = ssl.create_default_context()
        if settings.smtp_use_ssl:
            with smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, context=context, timeout=15) as smtp:
                smtp.login(settings.smtp_username, settings.smtp_password)
                smtp.send_message(message)
        else:
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as smtp:
                smtp.ehlo()
                if settings.smtp_use_tls:
                    smtp.starttls(context=context)
                    smtp.ehlo()
                smtp.login(settings.smtp_username, settings.smtp_password)
                smtp.send_message(message)
    except (OSError, smtplib.SMTPException) as exc:
        # Do not log message bodies, recipient, SMTP credentials, or provider responses.
        logger.warning("Email delivery failed using configured SMTP provider (%s)", type(exc).__name__)
        raise EmailDeliveryError("Email delivery failed") from None

def auth_otp_email(code: str, purpose: str) -> tuple[str, str, str]:
    if purpose == "verification":
        subject = "Verify your GiftStudio email"
        heading = "Verify your email"
        intro = "Use this one-time code to finish setting up your GiftStudio account."
    else:
        subject = "Your GiftStudio password reset code"
        heading = "Reset your password"
        intro = "Use this one-time code to reset your GiftStudio password."
    text = f"{heading}\n\n{intro}\n\nYour code is {code}. It expires in 10 minutes. If you did not request this, you can ignore this email."
    html = (
        "<div style=\"font-family:Arial,sans-serif;max-width:520px;margin:auto;color:#211b2e\">"
        f"<h1 style=\"color:#8b5cf6\">{heading}</h1><p>{intro}</p>"
        f"<p style=\"font-size:28px;letter-spacing:8px;font-weight:bold\">{code}</p>"
        "<p>This code expires in 10 minutes. If you did not request this, you can ignore this email.</p>"
        "<p>GiftStudio · Handmade with love</p></div>"
    )
    return subject, text, html

def send_auth_otp(to_address: str, code: str, purpose: str) -> None:
    subject, text, html = auth_otp_email(code, purpose)
    send_email(to_address, subject, text, html)


ORDER_STATUS_COPY = {
    "PLACED": ("Order received", "We have received your order and will take it from here."),
    "CONFIRMED": ("Order confirmed", "Your order is confirmed and we're getting it ready."),
    "PREPARING": ("Your gift is being prepared", "Your gift is being made with care."),
    "READY": ("Your gift is packed and ready", "Your gift is packed and ready for delivery."),
    "OUT_FOR_DELIVERY": ("Your gift is out for delivery", "Your gift is on its way to you."),
    "DELIVERED": ("Your gift was delivered", "Your order has been marked delivered."),
    "CANCELLED": ("Order cancelled", "Your order has been cancelled."),
    "REJECTED": ("Order update", "The shop could not accept this order. Please contact us if you need help."),
    "DELIVERY_FAILED": ("Delivery update", "The delivery could not be completed. The shop will follow up with you."),
    "RETURNED": ("Return update", "Your order has been marked as returned."),
    "REFUNDED": ("Refund update", "Your order has been marked as refunded."),
    "PAYMENT_VERIFIED": ("Payment verified", "Your UPI payment has been verified and your order is confirmed."),
}


def send_order_event_email(to_address: str, customer_name: str, order_number: str, order_id: str, event_type: str, frontend_url: str) -> None:
    title, description = ORDER_STATUS_COPY.get(event_type, ("Order update", "There is an update to your GiftStudio order."))
    tracking_url = f"{frontend_url.rstrip('/')}/orders/{order_id}"
    text = f"Hi {customer_name},\n\n{description}\nOrder: {order_number}\nTrack your order: {tracking_url}\n\nGiftStudio"
    html = (
        '<div style="font-family:Arial,sans-serif;max-width:560px;margin:auto;padding:28px;color:#0f172a">'
        '<div style="border-radius:18px;background:#faf7ff;padding:26px">'
        '<p style="color:#8b5cf6;font-weight:bold;letter-spacing:2px">GIFTSTUDIO</p>'
        f'<h1 style="color:#0f172a">{escape(title)}</h1><p>Hi {escape(customer_name)},</p>'
        f'<p>{escape(description)}</p><p>Order <strong>{escape(order_number)}</strong></p>'
        f'<p><a href="{escape(tracking_url, quote=True)}" style="display:inline-block;padding:13px 20px;background:#0f172a;color:white;text-decoration:none;border-radius:10px">Track your order</a></p>'
        '<p style="color:#64748b">Handmade with love · GiftStudio</p></div></div>'
    )
    send_email(to_address, f"{title} · {order_number}", text, html)
