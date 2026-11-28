# API documentation

Interactive OpenAPI is available at `/docs` and ReDoc at `/redoc`. The API prefix is `/api/v1`; `/health` checks process health and `/ready` checks database readiness.

## Customer and public API

The public API provides registration, email verification, customer login, Superadmin login, refresh/logout, forgot/reset/change password, product/category/occasion/banner catalog, public settings, wishlist, cart, checkout, customer orders, payment submission, custom gift requests, contact submissions, and customer notifications.

Customer address routes are `GET/POST /addresses`, `PUT/DELETE /addresses/{id}`. `GET /locations/pincode/{pincode}` returns PIN, state, district, and matching post offices; the server applies a short timeout and in-memory cache. `GET /delivery-serviceability/{pincode}` reports configured delivery-zone availability independently from postal validity. The lookup sends only the PIN code upstream; entry remains manual if that service is unavailable.

Customer order routes support `GET /orders?search=&status=&page=&page_size=`, `GET /orders/{id}`, and `GET /notifications`, `GET /notifications/{id}`, `PATCH /notifications/{id}/read`. Order detail includes line items, saved address snapshot, actual status history, payment summary, optional delivery estimate, and delivery contact when appropriate. The detail query is scoped to the authenticated customer. Recovery responses are generic to avoid revealing whether an email is registered; OTP secrets are hashed in storage and are never returned by production API responses.

## Superadmin workspace

All `/api/v1/admin/*` endpoints require a valid `SUPER_ADMIN` session. Role checks remain server-side.

| Area | Endpoints |
| --- | --- |
| Dashboard | `GET /admin/dashboard` |
| Products | `GET/POST /admin/products`, `GET/PUT /admin/products/{id}`, `PATCH /admin/products/{id}/publish`, `DELETE /admin/products/{id}` |
| Categories and occasions | `GET/POST /admin/categories`, `PUT/DELETE /admin/categories/{id}`; matching routes under `/admin/occasions` |
| Orders and payments | `GET /admin/orders`, `GET /admin/orders/{id}`, `PATCH /admin/orders/{id}/status`, `PATCH /admin/orders/{id}/delivery-estimate`, `POST /admin/orders/{id}/assign`, `GET /admin/payments`, `PATCH /admin/payments/{id}` (UPI decision), `PATCH /admin/payments/{id}/cod-collection`, `GET /admin/payment-evidence/{file_id}` |
| Customers and interest | `GET /admin/customers`, `GET /admin/customers/{id}`, `PATCH /admin/customers/{id}/status`, wishlist/cart interest reports |
| Custom requests | `GET /admin/custom-requests`, `PATCH /admin/custom-requests/{id}`, `POST /admin/custom-requests/{id}/quotations` |
| Delivery | Delivery personnel list/create/update, delivery zone list/create |
| Store content | Banner list/create/update/archive, notification list/create |
| Reports and settings | `GET /admin/reports`, profile read/update, audit logs, business settings read/update |

Product image upload is `POST /admin/files/product-image`. Private payment evidence is uploaded using `POST /files/payment-evidence`; customers may only submit evidence belonging to their own session. Admin payment evidence is served through an authorized route.

The dashboard and reports use current database rows and aggregate queries. Monetary calculations use decimal values. Admin routes are documented directly in FastAPI's OpenAPI schema; request/response schemas are defined in `backend/app/admin_api.py` and `backend/app/api.py`.

Order status emails use the configured backend mail provider and plain-text plus HTML parts. An event record prevents repeated sends for the same order/status. SMTP delivery is best-effort after the order commit; this repository does not currently run a background retry worker.
