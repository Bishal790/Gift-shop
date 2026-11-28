# Payments

COD and manual UPI are distinct. UPI is disabled until genuine merchant details are configured. UTRs/screenshots only submit evidence and never approve payment; an admin must check funds in the merchant account. COD collection is recorded separately from delivery. Never ask for a PIN or banking credential.

```mermaid
flowchart TD
  C[Customer chooses UPI] --> O[Order awaits payment]
  O --> U[Customer submits UTR/evidence]
  U --> P[Verification pending]
  P -->|Admin confirms funds| V[Verified]
  P -->|Admin rejects| R[Rejected]
```
