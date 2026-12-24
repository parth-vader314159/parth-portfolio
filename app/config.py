"""Application settings, sourced from the environment (.env in development)."""
from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BASE_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- core ---
    app_name: str = "Parth Sharma Photography"
    environment: str = Field(default="development")
    debug: bool = Field(default=True)
    base_url: str = Field(default="http://127.0.0.1:8000")

    # --- security ---
    # Must be overridden in production; startup refuses to boot with the default.
    secret_key: str = Field(default="dev-only-insecure-change-me")
    access_token_ttl_minutes: int = Field(default=60 * 12)
    cookie_secure: bool = Field(default=False)

    # --- database ---
    database_url: str = Field(default=f"sqlite:///{PROJECT_ROOT / 'portfolio.db'}")

    # --- admin bootstrap (used only by `python -m app.seed`) ---
    admin_email: str = Field(default="parth314159@gmail.com")
    admin_password: str = Field(default="")

    # --- media ---
    media_dir: Path = Field(default=PROJECT_ROOT / "media")
    max_upload_bytes: int = Field(default=25 * 1024 * 1024)

    # --- media in object storage ---
    # Naming a bucket moves uploads off the local disk, which is what makes
    # free hosting viable: a free web service rebuilds its filesystem on every
    # deploy. Leave s3_bucket empty and everything stays under media_dir.
    s3_bucket: str = Field(default="")
    s3_endpoint_url: str = Field(default="")
    s3_access_key_id: str = Field(default="")
    s3_secret_access_key: str = Field(default="")
    # R2 accepts "auto"; Backblaze B2 and AWS sign with the real region and
    # reject a placeholder, so there is no default worth having.
    s3_region: str = Field(default="")
    # The hostname the bucket is readable at — photographs are served from
    # there directly, never proxied through the app.
    s3_public_base_url: str = Field(default="")

    # Set while rendering the site to static files. Templates and the script
    # use it to drop the parts that need a server: the enquiry form posts to
    # a mail client instead, and the gallery reads a JSON file rather than
    # calling an API that will not be there.
    static_build: bool = Field(default=False)

    # --- Cloudinary, the production store ---
    # Preferred over the S3 settings above when set. It is here because it is
    # the only storage on this stack that is free permanently and asks for no
    # card: Cloudflare R2 and Backblaze B2 both want one before they will
    # switch on, free allowance or not.
    cloudinary_cloud_name: str = Field(default="")
    cloudinary_api_key: str = Field(default="")
    cloudinary_api_secret: str = Field(default="")

    # --- email about enquiries ---
    # A Gmail address and an app password for it (not the account's own
    # password): myaccount.google.com/apppasswords. Empty means no email is
    # sent; enquiries are still stored and shown in /admin.
    mail_username: str = Field(default="")
    mail_password: str = Field(default="")
    mail_host: str = Field(default="smtp.gmail.com")
    mail_port: int = Field(default=465)
    # Where notices of a new enquiry go. contact_email when empty.
    notify_email: str = Field(default="")

    # --- site content shown in the UI ---
    # The address visitors see and reply to. Notices do not go here: they go
    # to notify_email, or contact_email.
    display_email: str = Field(default="parth290307@gmail.com")
    contact_email: str = Field(default="parth314159@gmail.com")
    contact_phone: str = Field(default="+91 7988412754")
    contact_instagram: str = Field(default="@pi_3.141592653589793238")
    contact_studio: str = Field(default="Thapar, Patiala")
    bookings_open: bool = Field(default=True)
    years_shooting: int = Field(default=5)
    # Shown in the series "Shot on" fact and under the isolated frame.
    shot_on: str = Field(default="Phone, handheld")

    @field_validator("mail_password")
    @classmethod
    def _close_up_app_password(cls, v: str) -> str:
        """Google shows it as four groups of four; the spaces are not part of it."""
        return "".join(v.split())

    @field_validator("database_url")
    @classmethod
    def _normalise_database_url(cls, v: str) -> str:
        """Accept the `postgres://` URLs that Render and Heroku hand out.

        SQLAlchemy 2.0 removed that alias and only knows `postgresql://`,
        so a pasted provider URL would otherwise fail with NoSuchModuleError.
        Also pin the driver to psycopg 3, which is what we install.
        """
        if v.startswith("postgres://"):
            v = "postgresql://" + v[len("postgres://") :]
        if v.startswith("postgresql://"):
            v = "postgresql+psycopg://" + v[len("postgresql://") :]
        return v

    @field_validator("media_dir")
    @classmethod
    def _ensure_media_dir(cls, v: Path) -> Path:
        """Make the upload folders, but never insist on them.

        A serverless filesystem is read-only outside /tmp, so creating these
        at import time would take the whole application down before it served
        a byte — and on a deployment that keeps its photographs in a bucket
        the folders are never opened anyway. Where they are needed, the first
        upload fails loudly rather than silently; that is the right place for
        the error, not here.
        """
        try:
            v.mkdir(parents=True, exist_ok=True)
            (v / "originals").mkdir(exist_ok=True)
            (v / "derived").mkdir(exist_ok=True)
        except OSError:
            pass
        return v

    @property
    def media_in_bucket(self) -> bool:
        """True when photographs live off the app, so it need not serve them."""
        return bool(self.cloudinary_cloud_name or self.s3_bucket)

    @property
    def media_source(self) -> str:
        """Where a browser fetches photographs from, for the CSP's img-src.

        Empty when the app serves them itself. Kept to this account's own
        folder, since every Cloudinary customer shares the one hostname.
        """
        if self.cloudinary_cloud_name:
            return f"https://res.cloudinary.com/{self.cloudinary_cloud_name}/"
        if self.s3_bucket:
            return self.s3_public_base_url.rstrip("/") + "/"
        return ""

    @property
    def is_production(self) -> bool:
        return self.environment.lower() in {"production", "prod"}


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    if settings.is_production and settings.secret_key == "dev-only-insecure-change-me":
        raise RuntimeError(
            "SECRET_KEY must be set to a unique value when ENVIRONMENT=production"
        )
    if settings.s3_bucket and not settings.s3_public_base_url:
        raise RuntimeError(
            "S3_PUBLIC_BASE_URL must be set alongside S3_BUCKET — it is the "
            "hostname photographs are served from"
        )
    if settings.cloudinary_cloud_name and not (
        settings.cloudinary_api_key and settings.cloudinary_api_secret
    ):
        raise RuntimeError(
            "CLOUDINARY_API_KEY and CLOUDINARY_API_SECRET must be set alongside "
            "CLOUDINARY_CLOUD_NAME — uploads are signed with them"
        )
    if settings.s3_bucket and not settings.s3_region:
        raise RuntimeError(
            "S3_REGION must be set alongside S3_BUCKET — Backblaze B2 and AWS "
            'sign requests with the real region (e.g. "us-east-005"); only '
            'Cloudflare R2 accepts "auto"'
        )
    return settings


settings = get_settings()
