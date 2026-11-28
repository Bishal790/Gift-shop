# Testing

Backend tests: from backend run python -m pytest with an isolated test database. Frontend: npm run build and npm run lint. Never use the development/production database for tests. Mobile checks at 320, 390, 430px require a browser runtime; results are reported only when performed.
