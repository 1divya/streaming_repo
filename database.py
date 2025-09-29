from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base
import os
from config import SETTINGS

DATABASE_URL = os.environ.get("DATABASE_URL", SETTINGS.DATABASE_URL)

# SQLAlchemy engine (blocking). For production, you may want to use async + asyncmy/aiomysql.
engine = create_engine(DATABASE_URL, pool_pre_ping=True, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()


def init_db():
    Base.metadata.create_all(bind=engine)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
