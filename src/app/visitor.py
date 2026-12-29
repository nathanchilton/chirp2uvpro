"""Ties history and downloads to one browser, using Flask's signed session cookie."""
import os
import secrets

from flask import session

from database import DATABASE_PATH


def load_secret_key():
    """Returns SECRET_KEY from the environment, or a random key kept next to the database.

    The key has to survive restarts, or every visitor would lose their history.
    """
    if os.environ.get('SECRET_KEY'):
        return os.environ['SECRET_KEY']

    path = os.path.join(os.path.dirname(DATABASE_PATH), 'secret_key')
    os.makedirs(os.path.dirname(path), exist_ok=True)
    try:
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'w') as f:
            f.write(secrets.token_hex(32))
    except FileExistsError:
        pass
    with open(path) as f:
        key = f.read().strip()
    if not key:
        raise RuntimeError(f"{path} is empty. Delete it to create a new key.")
    return key


def visitor_id():
    """Returns this browser's ID, creating one on first use."""
    if 'visitor_id' not in session:
        session['visitor_id'] = secrets.token_urlsafe(32)
        session.permanent = True
    return session['visitor_id']
