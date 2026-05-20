from database.connection import engine, Base
from database.models import Skill, User, Conversation, Message, UserProfile

def migrate():
    print("Starting migration...")
    Base.metadata.create_all(bind=engine)
    print("Migration completed successfully.")

if __name__ == "__main__":
    migrate()
