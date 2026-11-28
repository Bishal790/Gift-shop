# Database setup

Create an empty PostgreSQL database named giftstudio using pgAdmin or psql -U postgres -f create_database.sql. Set DATABASE_URL in backend/.env, then run python -m alembic upgrade head. The API does not create tables at startup.
