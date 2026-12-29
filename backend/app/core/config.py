import os
from dataclasses import dataclass, field
from typing import List

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _load_dotenv():
    """Load KEY=VALUE pairs from backend/.env without overriding real env vars."""
    path = os.path.join(BASE_DIR, ".env")
    if not os.path.exists(path):
        return
    try:
        with open(path, encoding="utf-8") as f:
            for raw in f:
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, _, val = line.partition("=")
                key = key.strip()
                val = val.strip().strip('"').strip("'")
                if key and key not in os.environ:
                    os.environ[key] = val
    except OSError:
        pass


_load_dotenv()


@dataclass(frozen=True)
class Settings:
    base_dir: str
    policy_path: str
    fixtures_dir: str
    data_dir: str
    log_level: str
    cors_origins: List[str] = field(default_factory=list)
    # Agent / planner provider: "mock" | "groq" | "gemini"
    agent_provider: str = "mock"
    # Security judges (intent judge, injection screener, causal explainer)
    security_provider: str = "mock"
    injection_screener: bool = True
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-20b"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    # Semantic taint
    embed_model: str = "all-MiniLM-L6-v2"
    semantic_threshold: float = 0.42
    # Intent verifier
    intent_verifier: bool = True
    # Human approval
    require_human_on_ask: bool = True
    # Data dirs
    outbox_dir: str = ""
    # Gmail live integration
    gmail_live: bool = False
    gmail_user: str = "me"
    gmail_credentials_path: str = ""
    gmail_token_path: str = ""
    # IMAP live integration (no-GCP alternative to Gmail)
    imap_live: bool = False
    imap_host: str = ""
    imap_port: int = 993
    imap_user: str = ""
    imap_pass: str = ""
    imap_folder: str = "INBOX"


def load_settings() -> Settings:
    data_dir = os.getenv("AGENTSHIELD_DATA_DIR", os.path.join(BASE_DIR, "data"))
    os.makedirs(data_dir, exist_ok=True)
    origins = os.getenv("AGENTSHIELD_CORS_ORIGINS", "http://localhost:5173,http://localhost:3000")
    return Settings(
        base_dir=BASE_DIR,
        policy_path=os.path.join(BASE_DIR, os.getenv("AGENTSHIELD_POLICY", "policies/default.yaml")),
        fixtures_dir=os.path.join(BASE_DIR, "fixtures"),
        data_dir=data_dir,
        log_level=os.getenv("AGENTSHIELD_LOG_LEVEL", "INFO"),
        cors_origins=[o.strip() for o in origins.split(",") if o.strip()],
        agent_provider=os.getenv("AGENTSHIELD_AGENT_PROVIDER", "mock"),
        security_provider=os.getenv("AGENTSHIELD_SECURITY_PROVIDER", "mock"),
        injection_screener=os.getenv("AGENTSHIELD_INJECTION_SCREENER", "true").lower() == "true",
        groq_api_key=os.getenv("GROQ_API_KEY", ""),
        groq_model=os.getenv("GROQ_MODEL", "openai/gpt-oss-20b"),
        gemini_api_key=os.getenv("GEMINI_API_KEY", ""),
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"),
        embed_model=os.getenv("AGENTSHIELD_EMBED_MODEL", "all-MiniLM-L6-v2"),
        semantic_threshold=float(os.getenv("AGENTSHIELD_SEMANTIC_THRESHOLD", "0.42")),
        intent_verifier=os.getenv("AGENTSHIELD_INTENT_VERIFIER", "true").lower() == "true",
        require_human_on_ask=os.getenv("AGENTSHIELD_REQUIRE_HUMAN_ON_ASK", "true").lower() == "true",
        outbox_dir=os.path.join(data_dir, "outbox"),
        gmail_live=os.getenv("AGENTSHIELD_GMAIL_LIVE", "false").lower() == "true",
        gmail_user=os.getenv("AGENTSHIELD_GMAIL_USER", "me"),
        gmail_credentials_path=os.getenv("AGENTSHIELD_GMAIL_CREDENTIALS", os.path.join(BASE_DIR, "credentials.json")),
        gmail_token_path=os.getenv("AGENTSHIELD_GMAIL_TOKEN", os.path.join(BASE_DIR, "token.json")),
        imap_live=os.getenv("AGENTSHIELD_IMAP_LIVE", "false").lower() == "true",
        imap_host=os.getenv("AGENTSHIELD_IMAP_HOST", ""),
        imap_port=int(os.getenv("AGENTSHIELD_IMAP_PORT", "993")),
        imap_user=os.getenv("AGENTSHIELD_IMAP_USER", ""),
        imap_pass=os.getenv("AGENTSHIELD_IMAP_PASS", ""),
        imap_folder=os.getenv("AGENTSHIELD_IMAP_FOLDER", "INBOX"),
    )


settings = load_settings()


def save_env_updates(updates: dict) -> None:
    """Persist KEY=VALUE updates to backend/.env and refresh the live settings object."""
    path = os.path.join(BASE_DIR, ".env")
    lines = []
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
    seen = set()
    out = []
    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            key = stripped.partition("=")[0].strip()
            if key in updates:
                if key not in seen:
                    out.append(f"{key}={updates[key]}")
                    seen.add(key)
                continue
        out.append(line)
    for key, val in updates.items():
        if key not in seen:
            out.append(f"{key}={val}")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")
    for key, val in updates.items():
        os.environ[key] = val
    reload_settings()


def reload_settings() -> Settings:
    """Re-read .env and mutate the shared settings object in place."""
    _load_dotenv()
    fresh = load_settings()
    for key, val in vars(fresh).items():
        object.__setattr__(settings, key, val)
    return settings
