"""Web routes, using Flask's test client. Each client has its own cookies, so it acts as one visitor."""
import io
import re

import pytest

import app.api.routes as routes
import app.main as main
import database

CHIRP = "Location,Name,Frequency,Duplex,Offset\n1,N5RCA,146.780000,-,0.600000\n"


@pytest.fixture(autouse=True)
def storage(tmp_path, monkeypatch):
    """Keeps files and history out of the real database and upload folder."""
    monkeypatch.setattr(database, "DATABASE_PATH", str(tmp_path / "app.db"))
    monkeypatch.setattr(main, "UPLOAD_FOLDER", str(tmp_path))
    monkeypatch.setattr(routes, "UPLOAD_FOLDER", str(tmp_path))
    database.init_db()
    return tmp_path


@pytest.fixture
def new_visitor():
    return main.app.test_client


def upload(client, content=CHIRP, name="mine.csv", **data):
    return client.post("/api/convert/upload", data={"file": (io.BytesIO(content.encode()), name), **data})


def download_link(response):
    return re.search(r'href="(/downloads/[^"]+)"', response.text).group(1)


def test_visitors_only_see_their_own_history_and_downloads(new_visitor):
    alice, bob = new_visitor(), new_visitor()
    link = download_link(upload(alice))

    assert "N5RCA,146180000,146780000" in alice.get(link).text
    assert "mine.csv" in alice.get("/api/history/fragment").text

    assert bob.get(link).status_code == 404
    history = bob.get("/api/history/fragment").text
    assert "mine.csv" not in history and link not in history


def test_history_from_before_sessions_is_hidden(new_visitor, storage):
    (storage / "converted_old.csv").write_text("old")
    conn = database.get_db_connection()
    with conn:
        conn.execute("INSERT INTO conversion_history (input_filename, output_filename) VALUES ('old.csv', 'converted_old.csv')")
    conn.close()
    client = new_visitor()
    assert "old.csv" not in client.get("/api/history/fragment").text
    assert client.get("/downloads/converted_old.csv").status_code == 404


def test_existing_database_gets_the_session_column(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATABASE_PATH", str(tmp_path / "old.db"))
    conn = database.get_db_connection()
    with conn:
        conn.execute("CREATE TABLE conversion_history (id INTEGER PRIMARY KEY, timestamp DATETIME, input_filename TEXT, output_filename TEXT, status TEXT, warning TEXT)")
    database.init_db()
    database.init_db()
    assert "session_id" in [row["name"] for row in conn.execute("PRAGMA table_info(conversion_history)")]
    conn.close()
