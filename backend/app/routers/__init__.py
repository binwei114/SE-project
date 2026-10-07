from app.routers.health import router as health_router
from app.routers.mentors import router as mentors_router
from app.routers.chat import router as chat_router

__all__ = ["health_router", "mentors_router", "chat_router"]