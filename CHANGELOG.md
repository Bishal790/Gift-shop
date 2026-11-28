# Changelog

## Unreleased
- Added role-protected Superadmin workspace for actual-data dashboard, catalog, orders/payments, customers, customer interest, custom requests/quotes, delivery, store content, reports, settings, profile, and audit logs.
- Added additive Alembic revisions `0002_admin_catalog_fields` and `0003_occasion_image`; both applied to the configured database without changing `0001_initial` or resetting existing data.
- Added primary/product image support, occasion imagery, private customer payment evidence, COD collection controls, storefront banner/quotation display, and development localhost CORS pairing.
- Added responsive admin routes and mocked API browser coverage for route access, role guard, and standalone auth pages.
- Reviewed and hardened customer and Superadmin authentication without changing the applied database migration or records.
- Added role-specific login, generic email recovery, OTP expiry/attempt/cooldown rules, secure OTP digests, session revocation, Remember Me, and Change Password.
- Added configurable Gmail/Brevo SMTP and development-only console email.
- Removed storefront chrome from Superadmin authentication and added responsive Playwright coverage.
- Added automated auth, SMTP, bootstrap, and viewport tests.
- Added persistent shared wishlist behavior, guest intent resume after login, and automatic customer session creation after successful OTP verification.
- Added structured customer address management, India PIN lookup with manual correction fallback, and delivery-zone serviceability checks.
- Added checkout/order detail price breakdowns, customer order search/filter/pagination, live status timeline, ETA/preparation info, dispatch-gated delivery contact, and foreground-only tracking refresh.
- Added order status actor/notes/ETA support, delivery exception statuses, deduplicated in-app/email order event notifications, and customer notification management.
- Added additive Alembic revision `0004_customer_checkout_tracking` and applied it to the configured PostgreSQL database without modifying `0001_initial` or resetting records.
- Added backend postal/tracking/email tests and customer experience Playwright coverage; updated README, API, order workflow, progress, and limitations documentation.
- Added a reusable local/S3 media storage adapter using EC2 instance-role credentials, validated stable keys, startup bucket checks, and no object ACLs.
- Routed catalog images to S3-backed stable media paths; moved payment evidence and custom-gift reference images into separate private prefixes with authenticated/owned access.
- Added customer custom-gift attachment uploads and admin-only secure previews, plus a non-destructive local-upload copy utility for existing media.
- Switched production API defaults to same-origin `/api/v1`, added a local Vite API/media proxy, rejected localhost API endpoints in production builds, and added a Linux case-sensitive static asset audit.
- Documented S3 IAM/bucket requirements, Nginx routing, constrained EC2 builds, upload migration, and deployment smoke checks. No database migration was added for storage.

