"""应用配置，通过环境变量注入。"""

import os
from dotenv import load_dotenv
load_dotenv()
from typing import Optional


def get_env(key: str, default: str = "") -> str:
    return os.environ.get(key, default)


def get_bool_env(key: str, default: bool = False) -> bool:
    val = os.environ.get(key, str(default)).lower()
    return val in ("1", "true", "yes", "on")


class Settings:
    """所有配置项均通过环境变量注入，仓库中不包含真实密钥。"""

    # 应用
    APP_NAME: str = get_env("APP_NAME", "SE-project-backend")
    APP_VERSION: str = get_env("APP_VERSION", "0.1.0")
    DEBUG: bool = get_bool_env("DEBUG", True)

    # 主机
    HOST: str = get_env("HOST", "0.0.0.0")
    PORT: int = int(get_env("PORT", "8000"))

    # LLM / Embedding（未配置时降级为 mock）
    LLM_API_KEY: str = get_env("LLM_API_KEY", "")
    LLM_API_BASE: str = get_env("LLM_API_BASE", "")
    LLM_MODEL: str = get_env("LLM_MODEL", "")
    EMBEDDING_API_KEY: str = get_env("EMBEDDING_API_KEY", "")
    EMBEDDING_API_BASE: str = get_env("EMBEDDING_API_BASE", "")
    EMBEDDING_MODEL: str = get_env("EMBEDDING_MODEL", "")

    REVIEW_AUTH_ENABLED: bool = get_bool_env('REVIEW_AUTH_ENABLED', False)
    ADMIN_TOKEN: str = get_env('ADMIN_TOKEN', '')
    SUBMIT_RATE_LIMIT_PER_MINUTE: int = int(get_env('SUBMIT_RATE_LIMIT_PER_MINUTE', '10'))

    # 检索
    RAG_TOP_K: int = int(get_env("RAG_TOP_K", "3"))

    # 数据库（PostgreSQL + pgvector）
    DATABASE_URL: str = get_env(
        "DATABASE_URL", "postgresql+asyncpg://user:password@localhost:5432/mentor_db"
    )

    # 示例数据开关（第一阶段使用内存示例数据）
    USE_SEED_DATA: bool = get_bool_env("USE_SEED_DATA", True)


settings = Settings()
