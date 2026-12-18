from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    app_port: int = 8000
    secret_key: str = "cs-agent-local-dev-secret-2026"

    database_url: str = f"sqlite+aiosqlite:///{BACKEND_DIR / 'cs_agent.db'}"

    # Primary LLM (DeepSeek)
    primary_llm_provider: str = "deepseek"
    primary_llm_model: str = "deepseek-flash"
    primary_llm_api_key: str = ""
    primary_llm_base_url: str = "https://api.deepseek.com/v1"

    # Fast LLM (Router / Query Rewrite / Compression / Async Memory)
    fast_llm_provider: str = "deepseek"
    fast_llm_model: str = "deepseek-flash"
    fast_llm_api_key: str = ""
    fast_llm_base_url: str = "https://api.deepseek.com/v1"

    # Heterogeneous Fallback LLM (SiliconFlow Qwen)
    fallback_llm_provider: str = "siliconflow"
    fallback_llm_model: str = "Qwen/Qwen3.6-35B-A3B"
    fallback_llm_api_key: str = ""
    fallback_llm_base_url: str = "https://api.siliconflow.cn/v1"

    # Embedding & Reranker (SiliconFlow BAAI)
    siliconflow_api_key: str = ""
    siliconflow_base_url: str = "https://api.siliconflow.cn/v1"
    embedding_model: str = "BAAI/bge-m3"
    embedding_dim: int = 1024
    rerank_model: str = "BAAI/bge-reranker-v2-m3"

    # Policy thresholds
    sliding_window_turns: int = 8
    context_compress_char_limit: int = 2400
    rag_score_threshold: float = 0.45
    react_max_retries: int = 3
    tool_timeout_seconds: float = 12.0
    llm_timeout_seconds: float = 28.0
    circuit_breaker_fail_threshold: int = 3
    circuit_breaker_recovery_seconds: int = 60
    hitl_refund_amount_threshold: float = 2000.0

    # Tracing & LangSmith
    enable_local_trace_store: bool = True
    langchain_tracing_v2: bool = False
    langchain_endpoint: str = "https://api.smith.langchain.com"
    langchain_api_key: str = ""
    langchain_project: str = "smart-cs-agent"

    def configure_langsmith_env(self) -> None:
        if self.langchain_tracing_v2 and self.langchain_api_key:
            os.environ["LANGCHAIN_TRACING_V2"] = "true"
            os.environ["LANGCHAIN_ENDPOINT"] = self.langchain_endpoint
            os.environ["LANGCHAIN_API_KEY"] = self.langchain_api_key
            os.environ["LANGCHAIN_PROJECT"] = self.langchain_project
        else:
            os.environ["LANGCHAIN_TRACING_V2"] = "false"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    settings = Settings()
    settings.configure_langsmith_env()
    return settings
