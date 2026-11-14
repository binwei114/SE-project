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

    # 认证与登录（P3-B1；契约见 docs/spec/phase3/auth_contract.md 附录 A.1.1）
    # 默认值即契约默认值；阈值不得为 0/负数/空值来关闭认证保护。
    AUTH_SESSION_TTL_SECONDS: int = int(get_env("AUTH_SESSION_TTL_SECONDS", "86400"))
    AUTH_CODE_TTL_SECONDS: int = int(get_env("AUTH_CODE_TTL_SECONDS", "300"))
    AUTH_CODE_MAX_FAILURES: int = int(get_env("AUTH_CODE_MAX_FAILURES", "5"))
    AUTH_CODE_RESEND_SECONDS: int = int(get_env("AUTH_CODE_RESEND_SECONDS", "60"))
    AUTH_CODE_EMAIL_PER_HOUR: int = int(get_env("AUTH_CODE_EMAIL_PER_HOUR", "5"))
    AUTH_CODE_IP_PER_HOUR: int = int(get_env("AUTH_CODE_IP_PER_HOUR", "100"))
    AUTH_COOKIE_NAME: str = get_env("AUTH_COOKIE_NAME", "pku_auth")
    # 本地/SSH 隧道环境 false；公开 HTTPS 环境必须 true（契约 U08/A.2.2）
    AUTH_COOKIE_SECURE: bool = get_bool_env("AUTH_COOKIE_SECURE", False)
    # 逗号分隔的完整 scheme://host:port 白名单；缺失/非法时关闭认证能力（503）
    AUTH_ALLOWED_ORIGINS: str = get_env("AUTH_ALLOWED_ORIGINS", "")
    # 两枚独立的 ≥32 字节随机秘密，只放环境变量，重启保持稳定（契约 A.4.1）
    AUTH_CODE_HMAC_KEY: str = get_env("AUTH_CODE_HMAC_KEY", "")
    AUTH_RATE_HMAC_KEY: str = get_env("AUTH_RATE_HMAC_KEY", "")
    AUTH_PRUNE_INTERVAL_SECONDS: int = int(get_env("AUTH_PRUNE_INTERVAL_SECONDS", "3600"))
    # 运行环境必须为 smtp；console 仅限隔离开发环境（契约 A.3.4）
    AUTH_MAIL_MODE: str = get_env("AUTH_MAIL_MODE", "smtp")
    SMTP_HOST: str = get_env("SMTP_HOST", "")
    SMTP_PORT: int = int(get_env("SMTP_PORT", "587"))
    SMTP_USERNAME: str = get_env("SMTP_USERNAME", "")
    SMTP_PASSWORD: str = get_env("SMTP_PASSWORD", "")
    SMTP_FROM_ADDRESS: str = get_env("SMTP_FROM_ADDRESS", "")
    SMTP_FROM_NAME: str = get_env("SMTP_FROM_NAME", "本科生科研规划平台")
    # 显式 starttls / ssl；不回退明文连接
    SMTP_SECURITY: str = get_env("SMTP_SECURITY", "")
    SMTP_TOTAL_TIMEOUT_SECONDS: float = float(get_env("SMTP_TOTAL_TIMEOUT_SECONDS", "10"))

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
