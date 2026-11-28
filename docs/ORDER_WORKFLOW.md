# Customer orders and tracking

Order status and payment status are separate. Existing states remain in use: `PLACED`, `AWAITING_PAYMENT`, `PAYMENT_VERIFICATION_PENDING`, `CONFIRMED`, `PREPARING`, `READY`, `OUT_FOR_DELIVERY`, `DELIVERED`, `CANCELLED`, and `REJECTED`. The admin workflow also handles `DELIVERY_FAILED`, `RETURNED`, and `REFUNDED` without adding an enum type or changing prior rows.

Permitted forward transitions are checked by the backend. A failed delivery can be dispatched again, or moved to returned/cancelled. Delivered, cancelled, rejected, and returned orders can be marked refunded only after a verified/collected payment; the refund is recorded as a manual admin action. Invalid backward transitions are rejected.

Each order status history record retains its event time, customer-facing note, private admin note, and responsible Superadmin id. Delivery estimates can be set independently. The customer's tracking view reads only their own order, uses actual history timestamps, polls while an active tracking page is visible, and stops polling for completed orders. Assigned delivery contact is shown after the order is out for delivery.

```mermaid
flowchart LR
  P[PLACED] --> C[CONFIRMED] --> R[PREPARING] --> Y[READY] --> D[OUT_FOR_DELIVERY] --> L[DELIVERED]
  D --> F[DELIVERY_FAILED] --> D
  F --> T[RETURNED]
  P --> X[CANCELLED]
  P --> A[AWAITING_PAYMENT] --> V[PAYMENT_VERIFICATION_PENDING] --> C
  L --> T --> U[REFUNDED]
  X --> U
```

Payment states are independent. UPI payment is manually reviewed; UPI orders cannot enter preparation before verification. COD collection is recorded separately from delivery. There is no payment gateway, GPS location, or map tracking.

Customer notification rows and email-event records are deduplicated by order and event. Email is sent after the order/status database commit; delivery failure does not undo a successful order update.
