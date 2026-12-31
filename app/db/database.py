"""Database configuration and session management."""
import logging
import time
from sqlalchemy import create_engine, text
from sqlalchemy.orm import declarative_base, sessionmaker

from app.config import settings

logger = logging.getLogger(__name__)

DATABASE_URL = (settings.DATABASE_URL or "").strip()

if DATABASE_URL:
    engine = create_engine(
        DATABASE_URL,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=10,
    )
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
else:
    logger.warning("No DATABASE_URL configured; PostgreSQL persistence is disabled")
    engine = None
    SessionLocal = None

Base = declarative_base()


def is_db_configured() -> bool:
    """Return True if a database engine is configured."""
    return engine is not None and SessionLocal is not None


def init_db(retries: int = 10, delay: float = 1.5) -> bool:
    """Create database tables if they do not exist."""
    if not is_db_configured():
        return False

    # Import models so metadata is registered before create_all
    from app.db import models  # noqa: F401

    last_error = None
    for attempt in range(1, retries + 1):
        try:
            Base.metadata.create_all(bind=engine)
            logger.info("Database schema initialized successfully")
            return True
        except Exception as exc:
            last_error = exc
            logger.warning(
                f"Database init attempt {attempt}/{retries} failed: {exc}"
            )
            if attempt < retries:
                time.sleep(delay)

    logger.error(f"Failed to initialize database after {retries} attempts: {last_error}")
    return False


def check_db_connection() -> dict:
    """Return database configuration and connectivity status."""
    if not is_db_configured():
        return {"configured": False, "connected": False}

    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return {"configured": True, "connected": True}
    except Exception as exc:
        logger.warning(f"Database health check failed: {exc}")
        return {"configured": True, "connected": False}


def get_db():
    """FastAPI dependency yielding a SQLAlchemy session."""
    if not is_db_configured():
        raise RuntimeError("Database not configured. Set DATABASE_URL in environment.")

    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
