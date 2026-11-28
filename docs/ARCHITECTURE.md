# Architecture

```mermaid
flowchart LR
  Browser[React + Vite] -->|REST /api/v1| API[FastAPI]
  API --> ORM[SQLAlchemy 2]
  ORM --> PG[(PostgreSQL)]
  API --> Files[Private local uploads]
  API --> Mail[Console or SMTP]
  Admin[Superadmin] --> Browser
  Customer[Customer] --> Browser
```

One FastAPI service owns validation, permissions, pricing, order state transitions, and storage. PostgreSQL is configured by environment. Alembic migrations are explicit. Local storage and console email avoid external services during development.
