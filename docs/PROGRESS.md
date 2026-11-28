# Implementation progress

Updated 2026-11-29.

## Authentication and data safety

- [x] Kept exactly the `CUSTOMER` and `SUPER_ADMIN` roles; public Superadmin registration is not provided.
- [x] Added customer email verification, hashed OTP recovery, 10-minute expiry, 5 attempts, 60-second resend cooldown, previous-code invalidation, generic recovery responses, session revocation, Remember Me, Change Password, validation, loading, autocomplete, and password visibility controls.
- [x] Added configurable Gmail/Brevo SMTP and development-only console email. Setup is documented in README and `docs/AUTHENTICATION.md`.
- [x] Verified the Superadmin bootstrap script's safeguards through isolated tests; no credentials are included here.
- [x] Inspected the existing PostgreSQL database before migration work. It contained 39 tables. Preserved database URL/JWT secret and existing records; did not reset, drop, or recreate the database.
- [x] Left applied migration `0001_initial` unchanged. Added and applied additive revisions `0002_admin_catalog_fields`, `0003_occasion_image`, and `0004_customer_checkout_tracking`; the last adds structured address snapshots, preparation/ETA fields, status actors, and deduplicated order event records.

## Superadmin workspace

- [x] Added role-protected workspace routes and pages for actual-data dashboard, product management, categories, occasions, orders, payments/evidence, customers, wishlist/cart interest, custom requests and quotations, delivery personnel/zones, banners, notifications, reports, profile, business settings, audit logs, and change password.
- [x] Kept the admin workspace outside the customer storefront layout; added responsive desktop sidebar and mobile navigation.
- [x] Added safe product image conversion/storage, private payment evidence, COD collection controls, customer notifications for request updates/quotes, and storefront display of database banners and request quotations.
- [x] Added CORS handling for localhost and 127.0.0.1 in development while keeping production origins explicit.

## Customer experience, checkout, and tracking

- [x] Shared optimistic wishlist state across storefront views, with rollback on API failure, a header count, guest intent resume after login, and duplicate-safe toggling.
- [x] Customer email OTP verification now creates the authenticated session and follows a validated return path after verification.
- [x] Added safe back navigation with route-aware fallback and retained query state where applicable.
- [x] Added customer address CRUD, searchable state/UT selection, PIN office/district lookup, manual city/locality correction, and separate configured-zone serviceability checks.
- [x] Checkout uses saved or structured addresses and server-provided delivery fees; order confirmation/detail pages show backend totals and payment state without recreating an order on refresh.
- [x] Added customer-owned order search/filter/pagination, order timeline, actual status timestamps, preparation duration, ETA, and delivery contact visibility only after dispatch.
- [x] Added admin status exception paths, actor/customer/private notes, and delivery estimate updates. Order event emails use HTML and plain text, are recorded once per event, and cannot roll back an order update if email delivery fails.
- [x] Added customer notification and address screens, loading/empty/error feedback, and responsive layout coverage.
- [x] Added a server-side India PIN lookup with bounded cache and timeout; only the PIN is sent to the external lookup service.

## Validation

- Frontend TypeScript check (`npm run lint -- --pretty false`): passed.
- Frontend production build (`npm run build`): passed.
- Playwright browser suite: 10 passed. Coverage includes wishlist synchronization, guest intent, OTP verification, COD/UPI path, order refresh behavior, back fallback, admin access, and responsive widths.
- Backend suite: 33 passed. Upload fixture tests require permission to create and clean temporary files; test collection excluded leftover temporary fixture directories from earlier runs.
- PostgreSQL migration `0004_customer_checkout_tracking` was applied successfully; the database now reports 40 tables. `0001_initial` was not modified and no records were reset, dropped, or recreated.
- Existing-account login, real Gmail/Brevo delivery, and a live PIN-provider request were not exercised because private credentials/external provider behavior are unavailable in this test run.

## AWS object storage and deployment

- [x] Audited all multipart routes. Product/category/occasion/banner catalog imagery uses the admin catalog uploader; payment evidence and custom-gift reference attachments have separate customer upload paths.
- [x] Added reusable local and S3 storage adapters. S3 uses the default boto3 credential chain (EC2 instance profile), stable object keys, private bucket operations without ACLs, configured expiry for catalog presigned redirects, and startup access validation.
- [x] Private file reads are scoped to the owning customer or authenticated Superadmin and stream through FastAPI; object keys are validated against allowlisted prefixes and UUID WebP filenames.
- [x] Added a safe, non-destructive utility to copy legacy local uploads to S3 without changing database records or deleting local files.
- [x] Set production frontend API fallback to same-origin `/api/v1`; added development-only Vite proxy and build-time rejection of localhost production API settings.
- [x] Added exact-case static asset audit and AWS/Nginx deployment guidance.
- [x] No Alembic migration was needed; existing `file_uploads` and custom-request attachment tables are reused.
- [x] Validation: backend suite 41 passed; frontend TypeScript check passed; static asset audit checked 29 assets; production build passed with `/api/v1` and a 768 MB Node heap; Playwright suite 10 passed.
- [x] Verified a production build explicitly rejects a localhost API URL.
- [ ] Live EC2 IAM role, bucket permissions/privacy settings, Nginx forwarding/cookies, and S3 object read/write still require deployment smoke checks.

## Important setup

For an existing database, do not run database creation or seed scripts. Apply only pending additive migrations with `python -m alembic upgrade head`. For a fresh install, review seed scripts before use. Configure email credentials only in the ignored `backend/.env`; see `docs/AUTHENTICATION.md` and `README.md`.
