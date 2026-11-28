from pathlib import Path
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi import HTTPException
from sqlalchemy import text
from app.api import router
from app.admin_api import router as admin_router
from app.postal_lookup import router as location_router
from app.customer_api import router as customer_router
from app.core import settings
from app.db import SessionLocal
from app.storage import configure_storage, media_response, public_object_key, StorageError
@asynccontextmanager
async def lifespan(_app):
    if settings.app_env=="production" and (settings.jwt_secret_key=="GENERATE_SECRET" or len(settings.jwt_secret_key)<32 or settings.debug):
        raise RuntimeError("Production requires a strong JWT secret and DEBUG=false")
    if settings.email_provider.lower()=="console" and settings.app_env!="development":
        raise RuntimeError("Console email is only permitted in development")
    if settings.email_provider.lower()=="smtp" and not all((settings.smtp_host,settings.smtp_username,settings.smtp_password,settings.email_from_address)):
        raise RuntimeError("SMTP mode requires host, username, password, and from address")
    try:
        configure_storage(settings)
    except StorageError as exc:
        raise RuntimeError(str(exc)) from None
    yield

app=FastAPI(title=settings.app_name,version="0.1.0",docs_url="/docs",redoc_url="/redoc",lifespan=lifespan)
cors_origins=list(settings.cors_origins)
if settings.app_env=="development":
    for origin in (settings.frontend_url.replace("localhost","127.0.0.1"),settings.frontend_url.replace("127.0.0.1","localhost")):
        if origin not in cors_origins:cors_origins.append(origin)
app.add_middleware(CORSMiddleware,allow_origins=cors_origins,allow_credentials=True,allow_methods=["*"],allow_headers=["Authorization","Content-Type"])
app.include_router(admin_router,prefix=settings.api_prefix)
app.include_router(location_router,prefix=settings.api_prefix)
app.include_router(customer_router,prefix=settings.api_prefix)
app.include_router(router,prefix=settings.api_prefix)
if settings.storage_provider.strip().lower() == "local":
    media_dir=Path(settings.upload_dir)/"products"
    media_dir.mkdir(parents=True,exist_ok=True)
    app.mount("/media/products",StaticFiles(directory=media_dir),name="product-media")
elif settings.storage_provider.strip().lower() == "s3":
    @app.get("/media/{key:path}", include_in_schema=False)
    def read_public_media(key: str):
        try:
            filename=key.rsplit("/",1)[-1]
            allowed=public_object_key(filename)
            if key != allowed:
                raise ValueError("Invalid public media key")
            return media_response(allowed,"image/webp",filename)
        except (ValueError,FileNotFoundError):
            raise HTTPException(404,"Media not found")
@app.get("/health")
def health():return {"status":"ok"}
@app.get("/ready")
def ready():
 try:
  with SessionLocal() as db:db.execute(text("SELECT 1"))
  return {"status":"ready","database":"ok"}
 except Exception as exc:return {"status":"not_ready","database":"unavailable","detail":str(exc)[:160]}
