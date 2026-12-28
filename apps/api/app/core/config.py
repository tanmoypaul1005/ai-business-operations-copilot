from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_SECRET = "dev-only-secret-change-me-dev-only-secret"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=("../../.env", ".env"), extra="ignore")

    environment: str = "development"
    secret_key: str = DEV_SECRET
    mongodb_uri: str = "mongodb://localhost:27017"
    mongodb_db: str = "copilot"
    mongodb_dns_servers: str = ""
    redis_url: str = ""  # empty: rate limits are kept in MongoDB
    qdrant_url: str = ""  # empty: vectors are kept in MongoDB
    qdrant_api_key: str = ""
    web_url: str = "http://localhost:3000"

    openai_api_key: str = ""
    gemini_api_key: str = ""
    openai_models: str = "gpt-6-luna,gpt-6.2-sol,gpt-6.3-astra"
    gemini_models: str = "gemini-3.5-flash-lite,gemini-3.8-flash"
    openai_embedding_model: str = "text-embedding-3-small"
    gemini_embedding_model: str = "gemini-embedding-001"
    embedding_dim: int = 768
    # JSON: {"model": [input_usd_per_1m, output_usd_per_1m]} overrides built-in estimates
    model_prices: dict[str, list[float]] = {}

    storage_backend: str = "local"  # local | s3 | cloudinary
    cloudinary_cloud_name: str = ""
    cloudinary_api_key: str = ""
    cloudinary_api_secret: str = ""
    storage_path: str = "./data/uploads"
    s3_bucket: str = ""
    s3_endpoint_url: str = ""
    s3_region: str = ""
    s3_access_key_id: str = ""
    s3_secret_access_key: str = ""
    max_upload_mb: int = 20

    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = "no-reply@localhost"
    require_email_verification: bool | None = None

    superadmin_emails: str = ""
    guest_daily_tokens: int = 50_000  # 0 = no limit
    guest_max_documents: int = 3
    access_token_minutes: int = 15
    refresh_token_days: int = 30
    tasks_inline: bool = False
    mcp_allow_private_urls: bool | None = None

    @property
    def production(self) -> bool:
        return self.environment.lower() == "production"

    @property
    def verify_email_required(self) -> bool:
        return self.production if self.require_email_verification is None else self.require_email_verification

    @property
    def allow_private_mcp(self) -> bool:
        return not self.production if self.mcp_allow_private_urls is None else self.mcp_allow_private_urls


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    if s.production and (s.secret_key == DEV_SECRET or len(s.secret_key) < 32):
        raise RuntimeError("SECRET_KEY (32+ characters) is required in production")
    return s
