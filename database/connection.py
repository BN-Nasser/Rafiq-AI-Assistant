import os
from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker

# Load environment variables from .env file
load_dotenv()

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "sqlite:///data/rafiq.db"
)

# Use specific args for SQLite to allow multi-threading in FastAPI
engine_args = {"pool_pre_ping": True}
if DATABASE_URL.startswith("sqlite"):
    engine_args["connect_args"] = {"check_same_thread": False}

engine = create_engine(DATABASE_URL, **engine_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# Auto-migrate/create all tables on startup to avoid any background thread race conditions
try:
    from database.models import User, Conversation, Message, UserProfile, Skill
    Base.metadata.create_all(bind=engine)
except Exception as e:
    import logging
    logging.getLogger("Rafiq").warning(f"Database auto-creation failed: {e}")

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
