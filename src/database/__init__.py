import sqlite3
import os

# DATA_DIR puts the database, converted files and secret key in one place, such as a Docker volume
DATA_DIR = os.environ.get('DATA_DIR')
DATABASE_PATH = os.path.join(DATA_DIR or os.path.dirname(os.path.abspath(__file__)), 'app.db')

def get_db_connection():
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    os.makedirs(os.path.dirname(DATABASE_PATH), exist_ok=True)
    conn = get_db_connection()
    with conn:
        conn.execute('''
            CREATE TABLE IF NOT EXISTS conversion_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                input_filename TEXT,
                output_filename TEXT,
                status TEXT,
                warning TEXT,
                session_id TEXT
            )
        ''')
        # Databases from before history was per visitor. Their rows belong to nobody and stay hidden.
        columns = [row['name'] for row in conn.execute('PRAGMA table_info(conversion_history)')]
        if 'session_id' not in columns:
            conn.execute('ALTER TABLE conversion_history ADD COLUMN session_id TEXT')
        conn.execute('''
            CREATE TABLE IF NOT EXISTS uploaded_files (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                filename TEXT NOT NULL,
                file_path TEXT NOT NULL,
                upload_timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        ''')
    conn.close()

if __name__ == "__main__":
    init_db()
    print(f"Database initialized at {DATABASE_PATH}")
