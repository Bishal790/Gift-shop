# GiftStudio workspace guide

- Keep customer and Superadmin authorization enforced by the backend.
- Never add fake reviews, sales, customer records, product photos, or payment details.
- Preserve original files in assets/; public copies may be optimized independently.
- Store money as integer paise or fixed-precision Decimal values, never floats.
- Do not run migrations automatically on application startup.
- Keep local secrets in ignored .env files and use .env.example for templates.
