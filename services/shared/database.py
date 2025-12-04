"""
Database Utilities
Provides standardized database connection and operations
"""
import logging
from contextlib import contextmanager
from sqlalchemy import create_engine, pool
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session
from typing import Generator

logger = logging.getLogger(__name__)

Base = declarative_base()


class DatabaseManager:
    """Database connection manager with connection pooling"""

    def __init__(
        self,
        db_url: str,
        pool_size: int = 5,
        max_overflow: int = 10,
        pool_timeout: int = 30,
        pool_recycle: int = 3600
    ):
        self.engine = create_engine(
            db_url,
            poolclass=pool.QueuePool,
            pool_size=pool_size,
            max_overflow=max_overflow,
            pool_timeout=pool_timeout,
            pool_recycle=pool_recycle,
            echo=False
        )
        self.SessionLocal = sessionmaker(
            autocommit=False,
            autoflush=False,
            bind=self.engine
        )
        logger.info("Database connection pool initialized")

    def create_tables(self):
        """Create all tables defined in models"""
        Base.metadata.create_all(bind=self.engine)
        logger.info("Database tables created")

    @contextmanager
    def get_session(self) -> Generator[Session, None, None]:
        """
        Context manager for database sessions

        Usage:
            with db_manager.get_session() as session:
                # Use session here
                session.query(...)
        """
        session = self.SessionLocal()
        try:
            yield session
            session.commit()
        except Exception as e:
            session.rollback()
            logger.error(f"Database session error: {str(e)}")
            raise
        finally:
            session.close()

    def get_db_session(self) -> Session:
        """
        Get a database session (for dependency injection)

        Usage with FastAPI:
            @app.get("/items")
            def get_items(db: Session = Depends(db_manager.get_db_session)):
                # Use db here
        """
        db = self.SessionLocal()
        try:
            return db
        finally:
            db.close()

    def close(self):
        """Close all database connections"""
        self.engine.dispose()
        logger.info("Database connections closed")


def get_database_url(
    user: str,
    password: str,
    host: str,
    port: int,
    database: str,
    driver: str = 'postgresql'
) -> str:
    """
    Construct database URL

    Args:
        user: Database user
        password: Database password
        host: Database host
        port: Database port
        database: Database name
        driver: Database driver (postgresql, mysql, etc.)

    Returns:
        Database URL string
    """
    return f"{driver}://{user}:{password}@{host}:{port}/{database}"
