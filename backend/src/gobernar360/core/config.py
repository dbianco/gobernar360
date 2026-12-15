"""Runtime settings, read from GOBERNAR360_* environment variables."""

from base64 import urlsafe_b64decode
from functools import lru_cache
from typing import Literal
from urllib.parse import unquote, urlsplit

from pydantic_settings import BaseSettings, SettingsConfigDict

# What deploy/.env.example has where a secret goes.
PLACEHOLDER = "CAMBIAR"
MIN_PASSWORD = 16


def _is_key(value: str) -> bool:
    """32 bytes as `Fernet.generate_key` writes them."""
    try:
        return len(urlsafe_b64decode(value)) == 32
    except ValueError:
        return False


def _has_known_password(database_url: str) -> bool:
    """db/init and the migrations give each role its own name as its password."""
    parts = urlsplit(database_url)
    return parts.password is not None and unquote(parts.password) == parts.username


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="GOBERNAR360_", env_file=".env", extra="ignore")

    # "production" makes the API refuse to start with what is only safe in development.
    environment: Literal["development", "production"] = "development"

    # The API connects as a role that owns no tables, so row-level security applies to it.
    database_url: str = (
        "postgresql+psycopg://gobernar360_app:gobernar360_app@localhost:5434/gobernar360"
    )
    # Owner role, used only for migrations.
    admin_database_url: str = (
        "postgresql+psycopg://gobernar360:gobernar360@localhost:5434/gobernar360"
    )
    # The public transparency page connects as a role that can only read the published
    # copies, never tenant or account data.
    public_database_url: str = (
        "postgresql+psycopg://gobernar360_public:gobernar360_public@localhost:5434/gobernar360"
    )
    # Requests per minute and client address to the public routes.
    public_rate_limit_per_minute: int = 120
    # Complaints accepted from the public page: from one address in an hour, where a whole
    # neighbourhood may share it, and in all for a municipality in a day.
    complaints_per_address: int = 10
    complaints_per_municipality: int = 300
    # Answers to surveys accepted in a day: from one address (a school, a library) and in all.
    survey_answers_per_address: int = 30
    survey_answers_per_municipality: int = 5000
    # Failed sign-ins accepted in the window: for one email from one address, and in all for the
    # email or the address.
    login_failures_limit: int = 10
    login_failures_total: int = 50
    login_failures_window_minutes: int = 15
    session_ttl_hours: int = 12
    cookie_secure: bool = False
    cors_origins: list[str] = ["http://localhost:5173"]

    # Address of the web app as people open it: links in emails, the single sign-on callback
    # and the addresses in the open-data catalogues are built from it.
    app_url: str = "http://localhost:5173"

    # Outgoing email. The defaults point at the local mail catcher of docker-compose.yml.
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_username: str = ""
    smtp_password: str = ""
    # "starttls" upgrades a plain connection (usually port 587); "tls" is implicit TLS (465).
    smtp_security: Literal["none", "starttls", "tls"] = "none"
    smtp_timeout_seconds: float = 10
    email_from: str = "gobernar360 <no-reply@gobernar360.test>"

    invitation_ttl_hours: int = 7 * 24
    password_reset_ttl_minutes: int = 60
    # Password recovery requests accepted per email address within the window.
    password_reset_limit: int = 3
    password_reset_window_minutes: int = 60

    # Single sign-on through an OpenID Connect provider. Empty issuer: disabled.
    oidc_issuer: str = ""
    oidc_client_id: str = ""
    oidc_client_secret: str = ""
    oidc_scopes: str = "openid email profile"

    # CiDi, the provincial account (platform/cidi): whether notices to residents can go out
    # through it. "fake" writes them to a file instead; "live" waits for the Province.
    cidi_mode: Literal["off", "fake", "live"] = "off"
    cidi_fake_inbox: str = "./cidi-fake-inbox.jsonl"

    # IDECOR, the province's map server (maps dashboard): "fake" answers from the saved samples
    # under tests/maps/samples, so the API runs without the internet (end-to-end tests).
    idecor_mode: Literal["live", "fake"] = "live"

    # The assistant over the dashboards (platform/ai): "fake" answers with canned text, so the
    # API runs without a provider (end-to-end tests). The token is the operator's, in the app.
    ai_mode: Literal["live", "fake"] = "live"

    # Open contracting data (purchases dashboard): what identifies who publishes it, at the
    # beginning of every process's identifier. Open Contracting Partnership gives each publisher
    # its own; until this installation has one, this placeholder is not unique in the world.
    ocds_prefix: str = "ocds-000000"

    # Fernet key that encrypts the secrets municipalities save. Without it none is accepted.
    secrets_key: str = ""

    # "json" writes a line per request and per message, for whatever collects them.
    log_format: Literal["text", "json"] = "text"

    # Backups (gobernar360 backup). The key encrypts them: without it they cannot be restored.
    backup_key: str = ""
    backup_dir: str = "./backups"
    backup_keep_daily: int = 7
    backup_keep_weekly: int = 4
    backup_keep_monthly: int = 12
    # A second copy in any storage that speaks S3. Empty: only the directory.
    backup_s3_endpoint: str = ""
    backup_s3_bucket: str = ""
    backup_s3_region: str = "us-east-1"
    backup_s3_access_key: str = ""
    backup_s3_secret_key: str = ""
    backup_s3_prefix: str = "gobernar360/"

    @property
    def is_production(self) -> bool:
        """Secure cookies are only on behind HTTPS, which is where people work."""
        return self.environment == "production" or self.cookie_secure

    def known_passwords(self) -> list[str]:
        """Database settings the API connects with that still have the password the
        repository gives their role, which anybody can read."""
        return [
            f"GOBERNAR360_{name.upper()}"
            for name in ("database_url", "public_database_url")
            if _has_known_password(getattr(self, name))
        ]

    def weak_secrets(self) -> list[str]:
        """What has to be changed before an installation starts (`gobernar360 check-settings`):
        the values of deploy/.env.example and passwords anybody could guess."""
        weak = [
            f"GOBERNAR360_{name.upper()}"
            for name in ("database_url", "admin_database_url", "public_database_url")
            if _has_known_password(url := getattr(self, name))
            or len(password := unquote(urlsplit(url).password or "")) < MIN_PASSWORD
            or PLACEHOLDER in password
        ]
        weak += [
            f"GOBERNAR360_{name.upper()}"
            for name in ("secrets_key", "backup_key")
            if not _is_key(getattr(self, name))
        ]
        return weak

    @property
    def sso_enabled(self) -> bool:
        return bool(self.oidc_issuer and self.oidc_client_id)

    def app_link(self, path: str) -> str:
        return self.app_url.rstrip("/") + path


@lru_cache
def get_settings() -> Settings:
    return Settings()
