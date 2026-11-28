# Known limitations

- Live authentication with existing customer/Superadmin accounts was not attempted because private account credentials are unavailable in this environment. Role enforcement, recovery rules, and session behavior are covered by automated tests.
- Gmail/Brevo delivery requires the shop owner's SMTP credentials and verified sender. Development console mode is not suitable for production. Real provider delivery was not exercised in this run.
- The PIN lookup uses a third-party public lookup service. Automated tests mock provider responses; a live network lookup and provider availability have not been verified here. The UI allows manual district/locality/city correction when lookup fails. Serviceability is a separate check against configured delivery zones.
- Order event records deduplicate notifications and emails per event, but there is no background retry worker for transient SMTP failures. Failed email delivery is logged without sensitive content and does not undo the order action.
- Customer order/address/browser flows use mocked API responses in Playwright; backend ownership, validation, migration, and service logic have separate tests. They have not been exercised end-to-end against production-like customer data.
- Payment processing remains manual. UPI verification preserves the existing evidence/manual verification flow; no payment gateway was added. COD payment collection remains an admin-recorded action.
- Existing orders are not backfilled with preparation estimates or delivery ETAs. These fields appear when configured for new orders or set by an administrator.
- Responsive browser checks cover 320, 350, 375, 390, 430, 768, 1024, and 1440 px. They are not a physical-device or formal accessibility audit.
- Production still requires correct SMTP settings, frontend/backend origins, configured serviceable delivery zones and fees, and business-approved legal/privacy/refund text.
