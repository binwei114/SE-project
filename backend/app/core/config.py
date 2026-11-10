"""应用配置，通过环境变量注入。

优先级：进程环境变量 > `backend/.env`（示例见 `backend/.env.example`）。
仓库只提交示例文件，真实密钥只放本机 `.env`（已被 .gitignore 忽略）。
"""

import os
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

# 只补充未设置的变量，不覆盖进程已注入的环境变量（便于 CI/临时覆盖）。
_BACKEND_DIR = Path(__file__).resolve().parents[2]
load_dotenv(_BACKEND_DIR / ".env", override=False)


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
    LLM_TIMEOUT_SECONDS: float = float(get_env("LLM_TIMEOUT_SECONDS", "30"))
    LLM_MAX_RETRIES: int = int(get_env("LLM_MAX_RETRIES", "1"))
    # 单次 LLM 输出上限；推理型/本地模型可调大，默认保持原 1024
    LLM_MAX_TOKENS: int = int(get_env("LLM_MAX_TOKENS", "1024"))
    # 可选：OpenAI 兼容的 reasoning_effort（如 Ollama/Qwen 用 none 关闭思考）
    LLM_REASONING_EFFORT: str = get_env("LLM_REASONING_EFFORT", "")
    EMBEDDING_API_KEY: str = get_env("EMBEDDING_API_KEY", "")
    EMBEDDING_API_BASE: str = get_env("EMBEDDING_API_BASE", "")
    EMBEDDING_MODEL: str = get_env("EMBEDDING_MODEL", "")

    # Embedding provider（统一配置入口：provider / 维度 / 模型 / 批大小 / 重试）
    # openai：OpenAI 兼容 /embeddings 接口；mock：本地确定性向量，仅供离线冒烟；
    # none：显式关闭（向量检索降级为关键词）
    EMBEDDING_PROVIDER: str = get_env("EMBEDDING_PROVIDER", "openai")
    EMBEDDING_DIM: int = int(get_env("EMBEDDING_DIM", "1024"))
    EMBEDDING_BATCH_SIZE: int = int(get_env("EMBEDDING_BATCH_SIZE", "16"))
    EMBEDDING_TIMEOUT_SECONDS: float = float(get_env("EMBEDDING_TIMEOUT_SECONDS", "30"))
    EMBEDDING_MAX_RETRIES: int = int(get_env("EMBEDDING_MAX_RETRIES", "2"))

    # Mentor submission/review branch configuration.
    REVIEW_AUTH_ENABLED: bool = get_bool_env('REVIEW_AUTH_ENABLED', False)
    ADMIN_TOKEN: str = get_env('ADMIN_TOKEN', '')
    SUBMIT_RATE_LIMIT_PER_MINUTE: int = int(get_env('SUBMIT_RATE_LIMIT_PER_MINUTE', '10'))

    # 检索
    RAG_RECALL_K: int = int(get_env("RAG_RECALL_K", "10"))
    RAG_RETURN_K: int = int(get_env("RAG_RETURN_K", "3"))

    # 数据库（PostgreSQL 16 + pgvector，驱动固定 asyncpg）
    DATABASE_URL: str = get_env(
        "DATABASE_URL", "postgresql+asyncpg://user:password@localhost:5432/mentor_db"
    )
    DB_ECHO: bool = get_bool_env("DB_ECHO", False)
    DB_POOL_SIZE: int = int(get_env("DB_POOL_SIZE", "5"))
    DB_MAX_OVERFLOW: int = int(get_env("DB_MAX_OVERFLOW", "5"))
    DB_POOL_RECYCLE_SECONDS: int = int(get_env("DB_POOL_RECYCLE_SECONDS", "1800"))
    DB_CONNECT_TIMEOUT_SECONDS: float = float(get_env("DB_CONNECT_TIMEOUT_SECONDS", "10"))

    # 会话（sessions.expires_at = now() + SESSION_TTL_DAYS）
    SESSION_TTL_DAYS: int = int(get_env("SESSION_TTL_DAYS", "7"))
    # 过期会话清理周期（秒）；<=0 时不启动后台清理（启动时仍会清理一次）
    SESSION_PRUNE_INTERVAL_SECONDS: float = float(
        get_env("SESSION_PRUNE_INTERVAL_SECONDS", "3600")
    )

    # 对话上下文与输入限制（chat 编排；见 docs/spec/phase2/conversation_and_chat_backend_1.md §6/§8）
    CONTEXT_MAX_TURNS: int = int(get_env("CONTEXT_MAX_TURNS", "10"))
    CONTEXT_MAX_TOKENS: int = int(get_env("CONTEXT_MAX_TOKENS", "4000"))
    CHAT_MAX_INPUT_CHARS: int = int(get_env("CHAT_MAX_INPUT_CHARS", "2000"))
    CHAT_RATE_LIMIT_PER_MINUTE: int = int(get_env("CHAT_RATE_LIMIT_PER_MINUTE", "60"))

    # 示例数据开关：默认 false（数据库模式）；显式 true 时浏览接口回退内存示例数据
    USE_SEED_DATA: bool = get_bool_env("USE_SEED_DATA", False)

    @property
    def embedding_configured(self) -> bool:
        """embedding 是否具备可用条件（未配置时上层降级为关键词检索）。"""
        provider = self.EMBEDDING_PROVIDER.strip().lower()
        if provider == "mock":
            return True
        if provider == "openai":
            return bool(self.EMBEDDING_API_KEY and self.EMBEDDING_API_BASE and self.EMBEDDING_MODEL)
        return False


settings = Settings()
