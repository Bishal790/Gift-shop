# Authentication

## Roles and login

The only roles are `CUSTOMER` and `SUPER_ADMIN`. Public registration creates customers only. Customers sign in at `/login`; Superadmins use `/admin/login` and the role-checked `/auth/admin/login` API. Both login forms support Remember Me, password visibility, accessible autocomplete, loading states, and Forgot Password. The Superadmin login and recovery screens use a standalone full-screen layout without customer navigation.

The bootstrap command is run from the backend directory:

```powershell
..\.venv\Scripts\python.exe -m scripts.create_superadmin
```

It prompts for email, name, and a hidden strong password, creates a verified Superadmin, rejects duplicate email, and never prints the password. Do not create admins through customer registration.

## OTP and password security

Email verification and recovery codes expire after 10 minutes, allow at most five attempts, and can be resent once per 60 seconds. Issuing a new code deletes previous codes for that account. The API returns generic responses for registration duplicates, recovery requests, and verification resends to limit account enumeration. OTP values are stored using HMAC-SHA256 keyed by the existing JWT secret. During rollout, verification also accepts existing unexpired SHA-256 OTP digests so pending codes continue to work.

Password reset works for either role. A successful reset revokes every refresh session; access tokens are bound to their server-side session, so revocation takes effect immediately. Change Password requires the current password and also revokes sessions. Passwords must have at least 10 characters with upper and lower case letters, a number, and a symbol. After reset/change, sign in again.

No schema changes are required. The existing `password_reset_tokens`, `email_verification_tokens`, and `user_sessions` tables are reused. The applied initial migration is unchanged.

## Email configuration

The backend uses `EMAIL_PROVIDER=console` only when `APP_ENV=development`. Console messages include the code for local testing. Startup rejects console email outside development, and API responses never contain OTP values. Production log messages contain no OTP, recipient, or SMTP credential.

For real mail, set `EMAIL_PROVIDER=smtp`, `EMAIL_FROM_ADDRESS`, and `EMAIL_FROM_NAME`, then configure one of these using secrets in the ignored `backend/.env` file:

| Provider | SMTP_HOST | SMTP_PORT | SMTP_USERNAME | SMTP_PASSWORD | TLS |
|---|---|---:|---|---|---|
| Gmail | `smtp.gmail.com` | 587 | Full Gmail address | Gmail App Password | `SMTP_USE_TLS=true`, `SMTP_USE_SSL=false` |
| Brevo SMTP | `smtp-relay.brevo.com` | 587 | Login shown in Brevo SMTP settings | Brevo SMTP key | `SMTP_USE_TLS=true`, `SMTP_USE_SSL=false` |

Port 465 may be used with `SMTP_USE_SSL=true` and `SMTP_USE_TLS=false`. Never put a Gmail account password or a Brevo API key in source code. Gmail may require account two-step verification and an App Password. Brevo SMTP credentials are distinct from its API key.

After configuration, restart the backend and register a separate test account or request a password reset. Confirm delivery, expiry, wrong-code handling, cooldown, and successful sign-in with the new password. Automated mail tests mock the SMTP connection; they never send real email.

## Validation

From the backend directory, run:

```powershell
..\.venv\Scripts\python.exe -m pytest tests\test_auth.py tests\test_email_service.py tests\test_superadmin_bootstrap.py -p no:cacheprovider
```

The tests use isolated fake sessions and mocked SMTP; they do not write to the existing PostgreSQL database.

