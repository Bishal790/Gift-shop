# Testing

Never point automated tests at the development or production database. Backend tests use isolated mocks and temporary files; S3 behavior is tested with a mocked boto3 client, not a live bucket.

From `backend`:

```bash
python -m pytest -p no:cacheprovider
```

From `frontend`:

```bash
npm run lint
npm run check:assets
npm run build
npm run test:e2e
```

Playwright browser tests require Chromium; run `npx playwright install chromium` if needed. On Linux, `npm run check:assets` verifies all statically named references against exact case-sensitive filenames under `public/assets`. For production builds, use `VITE_API_BASE_URL=/api/v1`; Vite rejects localhost API origins in build mode. An explicitly configured relative path or production origin is supported.

The S3 tests verify no ACL is sent, key traversal is rejected, S3 failures do not silently select local storage, presigned URL expiry is passed through, and private routes require authentication/ownership. Live instance-role credentials, bucket permissions, Nginx cookie forwarding, and real S3 upload/view operations must be smoke-tested on EC2; do not use production customer files for test uploads.
