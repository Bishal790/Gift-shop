# Security

Server-side roles, Argon2 password hashes, signed access tokens, hashed refresh tokens, HttpOnly refresh cookies, validated uploads, UUID filenames, parameterized SQL, server-side order prices, unique UTRs, and ownership-scoped customer data are included. S3 operations use the EC2 instance profile, never send ACLs, and keep private files behind owner/admin checks. The S3 bucket must retain Block Public Access and least-privilege policies.

Before production, use HTTPS, secure cookies, rotate JWT secret, restrict CORS, configure SMTP, add edge rate limiting, review privacy/legal text, back up PostgreSQL and private files, and complete CSRF/reset-token hardening.
