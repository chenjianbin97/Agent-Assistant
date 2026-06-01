"""
Core configuration module.
"""
from pydantic_settings import BaseSettings
from functools import lru_cache
from typing import Optional
from dotenv import load_dotenv


class Settings(BaseSettings):
    """Application settings."""

    # App settings
    app_name: str = "AI Assistant Agent"
    app_version: str = "1.0.0"
    debug: bool = False
    secret_key: str

    # Server settings
    host: str = "0.0.0.0"
    port: int = 8001

    # Database settings
    database_url: str
    database_pool_size: int = 20

    # Redis settings
    redis_url: str

    # LLM Provider 选择: openai 或 anthropic
    llm_provider: str = "openai"  # 默认使用 OpenAI 兼容格式

    # LLM Provider Chain: "provider:model:timeout_s" comma-separated
    # Example: "anthropic:claude-sonnet-4-6:30,silicomflow:Qwen/Qwen2.5-7B-Instruct:15"
    llm_chain: str = ""

    # SiliconFlow settings (兼容OpenAI API格式)
    siliconflow_api_key: Optional[str] = None
    siliconflow_base_url: str = "https://api.siliconflow.cn/v1"
    siliconflow_model: str = "Qwen/Qwen2.5-7B-Instruct"
    siliconflow_fallback_model: Optional[str] = None
    siliconflow_fallback_base_url: Optional[str] = None  # 如果设置则用于 fallback 模型
    siliconflow_timeout: int = 30

    # Anthropic settings (原生 Claude API)
    anthropic_api_key: Optional[str] = None
    anthropic_base_url: Optional[str] = "https://api.anthropic.com"
    anthropic_model: Optional[str] = None
    anthropic_timeout: int = 60
    anthropic_max_tokens: int = 4096

    # Embedding 独立配置
    siliconflow_embedding_api_key: str = ""
    siliconflow_embedding_base_url: str = "https://api.siliconflow.cn/v1"
    siliconflow_embedding_model: str = "BAAI/bge-large-zh-v1.5"

    # Rerank 独立配置
    siliconflow_rerank_api_key: str = ""
    siliconflow_rerank_base_url: str = "https://api.siliconflow.cn/v1"
    siliconflow_rerank_model: str = "BAAI/bge-reranker-large"

    # Tavily Web Search
    tavily_api_key: str = ""

    # Tika Server (已废弃，改用 MarkItDown)

    # File storage
    upload_dir: str = "./uploads"
    max_upload_size: int = 104857600

    # JWT settings
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7

    # Logging
    log_level: str = "INFO"
    log_file: str = "./logs/app.log"

    # Tracing
    tracing_slow_threshold_ms: int = 1000

    # Security
    cors_allow_origins: str = "*"
    allow_guest_login: bool = True

    model_config = {
        "env_file": ".env",
        "case_sensitive": False,
        "extra": "allow",
    }


@lru_cache()
def get_settings() -> Settings:
    """Get cached settings instance.

    .env 文件优先于系统环境变量，确保配置可控。
    """
    load_dotenv(".env", override=True)
    return Settings()
