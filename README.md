# GiftStudio

Mobile-first storefront and shop management app for an independent handmade gift business. Branding and business details are configurable; the temporary name is GiftStudio.

## Local setup

Requirements: Python 3.12+ (3.13 supported), Node.js 20+, npm, PostgreSQL 14+.

1. Set backend/.env's DATABASE_URL to your local PostgreSQL credentials. Generate a strong secret for JWT_SECRET_KEY if needed.
2. Create an empty database only for a new installation with pgAdmin or psql -U postgres -f database/create_database.sql. For an existing GiftStudio database, skip this step. Never rerun the creation or seed scripts against a populated database.
3. In PowerShell:

```powershell
cd "D:\download chrome\Gift-shopping-APP\backend"
..\.venv\Scripts\python.exe -m alembic upgrade head
..\.venv\Scripts\python.exe -m scripts.seed_initial_data  # new database only; review the script first
..\.venv\Scripts\python.exe -m scripts.create_superadmin
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

In another terminal:

```powershell
cd "D:\download chrome\Gift-shopping-APP\frontend"
npm install
npm run dev
```

Customer site: http://localhost:5173 · Admin: http://localhost:5173/admin/login · API: http://localhost:8000 · Swagger: http://localhost:8000/docs

The customer storefront and admin workspace use existing PostgreSQL records. Do not run seed scripts against a populated database. Migration `0004_customer_checkout_tracking` adds nullable address/tracking fields and a notification-event table; it leaves `0001_initial` unchanged. Customer experience features include shared persistent wishlist state, session creation after verified OTP, saved addresses, PIN/post-office lookup, checkout price breakdown, and order tracking. See docs/ORDER_WORKFLOW.md, docs/PROGRESS.md, and docs/KNOWN_LIMITATIONS.md for behavior and validation.

PIN lookup calls `api.postalpincode.in` from the backend, caches results for 12 hours, and returns all matching post offices. Only the six-digit PIN is sent to that service. Lookup failures leave the structured address form available for manual entry. Delivery serviceability is checked separately against configured GiftStudio zones.

## Authentication email

Development may use `EMAIL_PROVIDER=console` while `APP_ENV=development`. For Gmail or Brevo SMTP, set `EMAIL_PROVIDER=smtp` and configure `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_USE_TLS`, `SMTP_USE_SSL`, and `EMAIL_FROM_ADDRESS` in `backend/.env`. Gmail uses an App Password; Brevo uses its SMTP key and SMTP login. Never commit these values. Full setup and test steps are in [docs/AUTHENTICATION.md](docs/AUTHENTICATION.md).

## Validation

From `backend`, run `..\.venv\Scripts\python.exe -m pytest -p no:cacheprovider`. From `frontend`, run `npm run lint`, `npm run build`, and `npm run test:e2e`. Playwright browser tests require Chromium; install it with `npx playwright install chromium` if it is not present. No standalone ESLint script is configured; `npm run lint` runs TypeScript project checks.

After updating code, restart the backend from `backend` with `..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000` and the frontend from `frontend` with `npm run dev`. Migrations are applied explicitly with `..\.venv\Scripts\python.exe -m alembic upgrade head`; the app does not run migrations at startup.
