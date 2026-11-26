"""Environment-based configuration."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
ROOT_DIR = BACKEND_DIR.parent

DEFAULT_SECRET = "dev-only-change-me"
DEFAULT_API_KEYS = "operator:dev-operator-key,viewer:dev-viewer-key"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "AutoDiag Pro"
    environment: str = "development"
    secret_key: str = DEFAULT_SECRET
    cin_encryption_key: str = ""

    database_url: str = f"sqlite:///{BACKEND_DIR / 'diagnostic.db'}"

    api_keys: str = DEFAULT_API_KEYS
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    public_base_url: str = "http://localhost:5173"

    reports_dir: str = str(BACKEND_DIR / "storage" / "reports")
    catalog_csv: str = str(ROOT_DIR / "datasets" / "vehicle_catalog.csv")
    model_assets_json: str = str(ROOT_DIR / "datasets" / "model_assets.json")

    ai_provider: str = "mock"

    # AUTH_MODE=apikey  -> legacy static X-API-Key roles (development / demo only)
    # AUTH_MODE=firebase -> Firebase Authentication ID tokens (Bearer) + Firestore mirror
    auth_mode: str = "apikey"
    firebase_enabled: bool = False
    firebase_project_id: str = ""
    # Path to a service-account JSON kept OUTSIDE the repository. Empty => Application Default Credentials.
    firebase_credentials_path: str = ""
    firebase_check_revoked: bool = True
    firebase_token_cache_seconds: int = 30

    # Device ingestion (Wokwi virtual ECU / software ELM327 emulator; SIMULATION ONLY), "name:kind:token" pairs, kind in
    # wokwi | obd_emulator. Empty => ingestion endpoints reject everything (secure by default).
    device_tokens: str = ""

    seed_demo_data: bool = False

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def api_key_map(self) -> dict[str, str]:
        """Maps API key -> role."""
        out: dict[str, str] = {}
        for pair in self.api_keys.split(","):
            if ":" in pair:
                role, key = pair.split(":", 1)
                if role.strip() and key.strip():
                    out[key.strip()] = role.strip()
        return out

    @property
    def device_token_map(self) -> dict[str, tuple[str, str]]:
        """token -> (name, kind). Malformed or unknown-kind entries are ignored."""
        out: dict[str, tuple[str, str]] = {}
        for pair in self.device_tokens.split(","):
            parts = [p.strip() for p in pair.split(":", 2)]
            if len(parts) == 3 and all(parts) and parts[1] in ("wokwi", "obd_emulator") and len(parts[2]) >= 16:
                out[parts[2]] = (parts[0], parts[1])
        return out

    @property
    def firebase_auth(self) -> bool:
        return self.auth_mode.lower() == "firebase"

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"

    def assert_safe_for_production(self) -> None:
        if not self.is_production:
            return
        problems = []
        if self.auth_mode != "firebase":
            problems.append("AUTH_MODE must be 'firebase' in production")
        elif not (self.firebase_enabled and self.firebase_project_id):
            problems.append("FIREBASE_ENABLED=true and FIREBASE_PROJECT_ID are required when AUTH_MODE=firebase")
        if any(t.startswith("dev-") for t in self.device_token_map):
            problems.append("DEVICE_TOKENS still contain development tokens")
        if self.secret_key == DEFAULT_SECRET:
            problems.append("SECRET_KEY is still the development default")
        if self.auth_mode != "firebase" and self.api_keys == DEFAULT_API_KEYS:
            problems.append("API_KEYS are still the development defaults")
        if problems:
            raise RuntimeError("Refusing to start in production: " + "; ".join(problems))


@lru_cache
def get_settings() -> Settings:
    return Settings()
