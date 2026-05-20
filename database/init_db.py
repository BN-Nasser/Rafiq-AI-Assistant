
import sqlalchemy
from database.connection import DATABASE_URL

def init_db():
    db_name = DATABASE_URL.split('/')[-1]
    base_url = DATABASE_URL.replace(f'/{db_name}', '')
    engine = sqlalchemy.create_engine(base_url)
    with engine.connect() as conn:
        conn.execute(sqlalchemy.text(f"CREATE DATABASE IF NOT EXISTS {db_name}"))
        conn.commit()
    print(f"Database '{db_name}' ensured.")

if __name__ == "__main__":
    init_db()
