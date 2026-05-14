from database.connection import engine
from database.models import Base

def run_migrations():
    print("Running migrations...")
    try:
        Base.metadata.create_all(bind=engine)
        print("Migrations completed successfully.")
    except Exception as e:
        print(f"Error during migration: {e}")
        print("Make sure MySQL is running and the database 'rafiq' exists.")

if __name__ == "__main__":
    run_migrations()
