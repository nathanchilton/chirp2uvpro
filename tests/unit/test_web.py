"""Web routes, using Flask's test client. Each client has its own cookies, so it acts as one visitor."""
import html
import io
import os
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
    """Returns a function that opens the page in a new browser."""
    def open_page():
        client = main.app.test_client()
        page = client.get("/").text
        client.environ_base["HTTP_X_CSRFTOKEN"] = re.search(r'name="csrf-token" content="([^"]+)"', page).group(1)
        return client
    return open_page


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


@pytest.mark.parametrize("field", ["input_format", "output_format"])
def test_request_text_is_never_returned_as_html(new_visitor, field):
    script = "<script>alert(1)</script>"
    client = new_visitor()
    for response in (
        client.post("/api/convert/paste", data={"content": CHIRP, field: script}),
        client.post("/api/convert/paste", json={"content": CHIRP, field: script}),
        upload(client, **{field: script}),
    ):
        assert response.status_code == 400
        assert "Unsupported" in response.text
        assert "<script>" not in response.text


def test_names_are_escaped_in_results_and_history(new_visitor):
    client = new_visitor()
    content = "Location,Name,Frequency,Tone\n1,</textarea><img src=x>,146.52,TSQL-R\n"
    response = upload(client, content, name="<img src=x>.csv")
    assert response.status_code == 200
    assert "TSQL-R" in response.text
    assert "<img" not in response.text
    assert "<img" not in client.get("/api/history/fragment").text


def test_internal_errors_are_not_shown(new_visitor, monkeypatch):
    def fail(*args):
        raise RuntimeError("secret path /srv")
    monkeypatch.setattr(routes, "convert_in_groups", fail)
    client = new_visitor()
    for response in (upload(client), client.post("/api/convert/paste", data={"content": CHIRP})):
        assert response.status_code == 500
        assert "secret" not in response.text


@pytest.mark.parametrize("path", ["/api/convert/upload", "/api/convert/paste", "/api/convert/selection", "/api/location"])
def test_posts_without_a_csrf_token_are_refused(path):
    response = main.app.test_client().post(path, data={"content": CHIRP})
    assert response.status_code == 400
    assert "expired" in response.text


def test_uploads_are_not_kept(new_visitor, storage):
    client = new_visitor()
    upload(client, name="../../evil.csv")
    upload(client, "not,a\nradio,file\n")
    saved = [path.name for path in storage.rglob("*") if path.name != "app.db"]
    assert len(saved) == 1
    assert saved[0].startswith("converted_")
    assert not (storage.parent.parent / "evil.csv").exists()


def test_old_files_and_history_are_deleted(new_visitor, storage):
    client = new_visitor()
    old_link = download_link(upload(client, name="old.csv"))
    old_file = storage / old_link.rsplit("/", 1)[1]
    old_upload = storage / "0b0f7a3e-8c1d-4d8e-9d3b-1f2e3d4c5b6a_from old version.csv"
    unrelated = storage / "notes.csv"
    for path in (old_upload, unrelated):
        path.write_text("x")
    for path in (old_file, old_upload, unrelated):
        os.utime(path, (0, 0))
    conn = database.get_db_connection()
    with conn:
        conn.execute("UPDATE conversion_history SET timestamp = '2020-01-01 00:00:00'")
    conn.close()

    new_link = download_link(upload(client, name="new.csv"))
    assert not old_file.exists() and not old_upload.exists()
    assert unrelated.exists()
    assert client.get(new_link).status_code == 200
    history = client.get("/api/history/fragment").text
    assert "new.csv" in history and "old.csv" not in history


def test_size_limit(new_visitor):
    client = new_visitor()
    too_big = "x" * (main.MAX_UPLOAD_BYTES + 1)
    for response in (upload(client, too_big), client.post("/api/convert/paste", data={"content": too_big})):
        assert response.status_code == 413
        assert "too large" in response.text
    # Flask's own limit for form text is 500 kB, less than ours
    padding = "#" + "x" * 1_000_000 + "\n"
    assert client.post("/api/convert/paste", data={"content": padding + CHIRP}).status_code == 200


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "cp1252"])
def test_upload_encodings(new_visitor, encoding):
    content = "Location,Name,Frequency\n1,Caf\u00e9,146.52\n".encode(encoding)
    response = new_visitor().post("/api/convert/upload", data={"file": (io.BytesIO(content), "a.csv")})
    assert "Caf\u00e9,146520000" in response.text


def test_new_file_can_be_downloaded_when_nothing_is_kept(new_visitor, monkeypatch):
    monkeypatch.setattr(routes, "RETENTION_DAYS", 0)
    client = new_visitor()
    assert client.get(download_link(upload(client))).status_code == 200


def many(count):
    return "Location,Name,Frequency\n" + "".join(f"{i},CH{i},146.52\n" for i in range(1, count + 1))


def hidden_fields(response):
    """What the browser sends back from the preview form, besides the ticked channels."""
    fields = re.findall(r'<input type="hidden" name="([^"]+)" value="([^"]*)"', response.text)
    return {name: html.unescape(value) for name, value in fields}


def ticked(response):
    return [int(n) for n in re.findall(r'name="channel" value="(\d+)"[^>]* checked', response.text)]


def test_long_upload_makes_one_download_per_group(new_visitor):
    alice, bob = new_visitor(), new_visitor()
    response = upload(alice, many(61))
    links = re.findall(r'href="(/downloads/[^"]+)"', response.text)
    files = [alice.get(link).text.splitlines()[1:] for link in links]
    assert [len(rows) for rows in files] == [30, 30, 1]
    assert files[2][0].startswith("CH61,")
    assert all(bob.get(link).status_code == 404 for link in links)
    history = alice.get("/api/history/fragment").text
    assert "mine.csv (group 3 of 3)" in history
    assert ticked(response) == list(range(1, 62))


def test_group_files_expire(new_visitor, storage):
    client = new_visitor()
    upload(client, many(31))
    old = list(storage.glob("converted_*"))
    assert len(old) == 2
    for path in old:
        os.utime(path, (0, 0))
    upload(client)
    assert not any(path.exists() for path in old)


def test_choosing_channels_from_an_upload(new_visitor):
    client = new_visitor()
    content = 'Location,Name,Frequency\n1,"A ""x"" & <b>",146.52\n2,B,146.55\n3,C,146.58\n'
    first = upload(client, content)
    response = client.post("/api/convert/selection", data={**hidden_fields(first), "channel": [1, 3]})
    assert response.status_code == 200
    rows = client.get(download_link(response)).text.splitlines()[1:]
    assert len(rows) == 2
    assert rows[0].startswith('"A ""x"" & <b>",') and rows[1].startswith("C,")
    # The others are still listed, so they can be added again
    assert ticked(response) == [1, 3]
    assert 'value="2"' in response.text
    assert hidden_fields(response) == hidden_fields(first)


def test_choosing_channels_from_pasted_text(new_visitor, storage):
    client = new_visitor()
    first = client.post("/api/convert/paste", data={"content": many(31), "output_format": "btech"})
    assert "Group 2 (1 channel)" in first.text
    response = client.post("/api/convert/selection", data={**hidden_fields(first), "channel": list(range(2, 32))})
    assert "Group 2" not in response.text
    assert "30 of 31 selected" in response.text
    # Pasted text never makes files
    assert "/downloads/" not in response.text
    assert not list(storage.glob("converted_*"))


def test_choosing_nothing_keeps_the_table(new_visitor, storage):
    client = new_visitor()
    fields = hidden_fields(client.post("/api/convert/paste", data={"content": many(2)}))
    response = client.post("/api/convert/selection", data={**fields, "input_filename": "a.csv"})
    assert response.status_code == 200
    assert "Choose at least one channel" in response.text
    assert "0 of 2 selected" in response.text
    assert "converted-output" not in response.text
    assert not list(storage.glob("converted_*"))


def test_bad_selection_requests(new_visitor):
    client = new_visitor()
    for data in ({"channel": 1}, {"content": CHIRP, "channel": "<b>"}, {"content": CHIRP, "channel": 1, "output_format": "<b>"}):
        response = client.post("/api/convert/selection", data=data)
        assert response.status_code == 400
        assert "<b>" not in response.text
