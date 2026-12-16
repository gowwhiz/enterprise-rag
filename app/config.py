from pathlib import Path

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent
CORPUS = ROOT / "corpus"
COLLECTIONS = ("Runbooks", "Incidents", "Policies", "Engineering")
MODES = ("bm25", "dense", "hybrid", "reranked")
INDEX_VERSION = "mini-l6-q8-sections-v1"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="RAG_", extra="ignore")
    data: Path = ROOT / "data"
    models: Path = ROOT / "models"
    database_url: SecretStr | None = None
    redis_url: SecretStr | None = None
    token: SecretStr | None = None
    seed: bool = True
    threads: int = Field(3, ge=1, le=16)
    llm_url: str = ""
    llm_model: str = ""
    llm_key: SecretStr | None = None
    gguf: Path | None = None
    # Raw MS MARCO logit, not a probability. Tune on your own held-out set.
    min_logit: float = -4.0

    @model_validator(mode="after")
    def validate_provider(self):
        if self.gguf and self.llm_url:
            raise ValueError("Choose one of RAG_GGUF and RAG_LLM_URL.")
        if self.llm_url and not self.llm_model:
            raise ValueError("Set RAG_LLM_MODEL with RAG_LLM_URL.")
        return self
