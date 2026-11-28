# Database schema

The initial revision defines users, addresses, consent, categories, occasions, products/images, wishlists, carts/items, orders/line snapshots, delivery address snapshots, status history, payments/submissions, delivery staff/assignments, custom requests/quotations, banners, settings, notifications, contact messages, file metadata, audit logs, and inventory reservations. UUID keys, UTC timestamps, NUMERIC money, and uniqueness constraints are used.

```mermaid
erDiagram
  users ||--o{ user_addresses : owns
  users ||--o{ wishlists : likes
  products ||--o{ wishlists : receives
  categories ||--o{ products : contains
  products ||--o{ product_images : displays
  users ||--o{ carts : owns
  carts ||--o{ cart_items : contains
  users ||--o{ orders : places
  orders ||--|{ order_items : snapshots
  orders ||--|| order_addresses : delivers_to
  orders ||--o{ payments : paid_by
  orders ||--o{ order_status_history : tracks
  delivery_personnel ||--o{ delivery_assignments : assigned
  users ||--o{ custom_gift_requests : requests
```

See backend/app/models.py for ORM fields. Order line names/prices and addresses are snapshots; uploaded evidence is private.
