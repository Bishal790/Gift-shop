# Architecture

```mermaid
flowchart LR
  Browser[React + Vite] -->|REST /api/v1| API[FastAPI]
  API --> ORM[SQLAlchemy 2]
  ORM --> PG[(PostgreSQL)]
  API --> Local[Local storage for development]
  API --> S3[Private S3 storage on EC2]
  API --> Mail[Console or SMTP]
  Admin[Superadmin] --> Browser
  Customer[Customer] --> Browser
```

One FastAPI service owns validation, permissions, pricing, order state transitions, and storage. PostgreSQL is configured by environment. Alembic migrations are explicit. Local storage and console email avoid external services during development. The S3 adapter uses instance-role credentials, stable object keys, and no ACLs; private files require application authorization and are streamed by the API.
