# AWS EC2 deployment

GiftStudio can run on the existing Ubuntu EC2 instance with PostgreSQL on the host, FastAPI under systemd, Nginx serving the React build, and a private S3 bucket for uploads. No database migration is required for storage: the existing `file_uploads` table already stores stable object keys. Do not reset or reseed the populated database.

## IAM role and bucket

Attach the EC2 instance profile role to the instance. The application uses boto3's default AWS credential provider chain, which picks up instance-role credentials automatically. Do not put access keys in `.env` or frontend configuration.

Grant the role only the S3 actions needed by the application:

- `s3:ListBucket` on the bucket ARN (startup checks bucket access).
- `s3:GetObject` and `s3:PutObject` on the bucket's object ARN.
- For SSE-KMS bucket encryption, grant the necessary KMS encrypt/decrypt/data-key actions on that bucket key.

Keep S3 Block Public Access enabled at the account and bucket level, use bucket-owner-enforced object ownership, and do not grant public bucket or object policies. The application never sets an object ACL. Product/catalog media is served through a short-lived signed redirect; private attachments and payment evidence are streamed by FastAPI only after authorization.

## Backend configuration

Set these values in `/opt/giftstudio/backend/.env` (or the working-directory equivalent used by systemd):

```dotenv
APP_ENV=production
DEBUG=false
STORAGE_PROVIDER=s3
AWS_REGION=ap-south-2
AWS_DEFAULT_REGION=ap-south-2
S3_BUCKET_NAME=gift-shop-kdp
S3_PUBLIC_PREFIX=products
S3_PRIVATE_PREFIX=private
S3_PRESIGNED_URL_EXPIRY=900
UPLOAD_DIR=uploads
FRONTEND_URL=https://your-store-domain
BACKEND_URL=https://your-store-domain
COOKIE_SECURE=true
COOKIE_SAMESITE=lax
```

Retain the existing `DATABASE_URL` and `JWT_SECRET_KEY`. Keep SMTP values only in the server-side `.env`; see [AUTHENTICATION.md](AUTHENTICATION.md). At startup, the app checks the provider, bucket, region, expiry, SDK availability, and access to the bucket using the instance role. S3 configuration or access failures stop startup; the app never falls back to disk when `STORAGE_PROVIDER=s3`.

The prefixes are object-key namespaces, not public ACLs. Catalog uploads (product, category, occasion, and banner images) use `products/`. Payment evidence uses `private/payment-evidence/`, general customer attachments use `private/customer-attachments/`, and custom-gift reference images use `private/custom-gifts/`. New media URLs and S3 keys are stable and no presigned URL is saved to PostgreSQL.

## Preserve local uploads when switching providers

If `UPLOAD_DIR` contains files that are already referenced by database rows, copy them before switching the live service to S3. This utility is additive: it skips already-present S3 keys and never deletes local files.

```bash
cd /opt/giftstudio/backend
source ../.venv/bin/activate
python -m scripts.migrate_local_uploads_to_s3       # report eligible files
python -m scripts.migrate_local_uploads_to_s3 --execute
```

Use the same public/private prefixes that were used when creating the media URLs. Keep the local upload directory and its backup until the S3 objects and representative media URLs have been verified. The script copies `products/<uuid>.webp` and `private/<supported-category>/<uuid>.webp` files only, including `payment-evidence`, `customer-attachments`, and `custom-gifts`.

## Frontend build

Set `VITE_API_BASE_URL=/api/v1` in the frontend build environment. This same-origin path works behind Nginx. Vite rejects an explicitly configured localhost API in a production build. Local development uses Vite's `/api` and `/media` proxy to `127.0.0.1:8000`.

On a small EC2 instance, build with a bounded Node heap and retain swap:

```bash
cd /opt/giftstudio/frontend
export VITE_API_BASE_URL=/api/v1
export NODE_OPTIONS=--max-old-space-size=768
npm ci
npm run check:assets
npm run build
```

The output is `frontend/dist`. Keep static asset path casing exact; Linux filesystems are case-sensitive.

## Nginx routing

Serve the SPA from `frontend/dist` and proxy both the API and the media endpoint without rewriting their paths:

```nginx
server {
    # Configure listen, TLS certificates, server_name, and logging for the domain.
    root /opt/giftstudio/frontend/dist;
    index index.html;

    location /api/ {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
    location /media/ {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
    location / {
        try_files $uri $uri/ /index.html;
    }
}
```

Run Uvicorn bound to `127.0.0.1:8000` with `--proxy-headers --forwarded-allow-ips=127.0.0.1`. Keep TLS termination at Nginx, set the secure-cookie options above, and keep the API and media paths same-origin to avoid cross-origin cookie/CORS issues.

## Release and smoke checks

Apply only pending Alembic migrations as a controlled release step; this storage work adds none. Restart the backend service after changing `.env`, then reload Nginx after installing a new frontend build. Check `/health` and `/ready`, then test customer login/refresh, an admin catalog upload, storefront image display, customer payment evidence upload and authorized admin view, and a custom-gift attachment viewed by an admin. Confirm direct bucket object URLs are denied and the role has no public ACL/policy grants. Never print `.env` values or presigned URLs into logs or deployment reports.

The S3 storage and route tests use a mocked S3 client; they do not upload to the live AWS bucket. Verify the instance profile, bucket policy, and one real test object on EC2 during rollout.
