from functools import lru_cache
from pathlib import Path
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[1]
class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BASE_DIR / ".env", env_file_encoding="utf-8", extra="ignore")
    app_name: str = "GiftStudio"
    app_env: str = "development"
    debug: bool = True
    api_prefix: str = "/api/v1"
    database_url: str = "postgresql+psycopg://postgres:CHANGE_ME@localhost:5432/giftstudio"
    jwt_secret_key: str = "GENERATE_SECRET"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7
    frontend_url: str = "http://localhost:5173"
    backend_url: str = "http://localhost:8000"
    cors_origins: list[str] = ["http://localhost:5173"]
    cookie_secure: bool = False
    cookie_samesite: str = "lax"
    otp_expiry_minutes: int = 10
    otp_max_attempts: int = 5
    otp_resend_seconds: int = 60
    email_provider: str = "console"
    email_from_address: str = ""
    email_from_name: str = "GiftStudio"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_use_tls: bool = True
    smtp_use_ssl: bool = False
    enable_cod: bool = True
    enable_upi: bool = False
    upload_dir: str = "uploads"
    max_upload_size_mb: int = 10
    storage_provider: str = "local"
    aws_region: str = ""
    aws_default_region: str = ""
    s3_bucket_name: str = ""
    s3_public_prefix: str = "products"
    s3_private_prefix: str = "private"
    s3_presigned_url_expiry: int = 900
    @field_validator("debug", mode="before")
    @classmethod
    def tolerate_host_debug_values(cls, value):
        if isinstance(value, str) and value.lower() not in {"true", "false", "1", "0", "yes", "no", "on", "off"}:
            return True
        return value
@lru_cache
def get_settings(): return Settings()
settings = get_settings()
