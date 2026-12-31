import os

import app.api.routes as routes
import database
from tests.conftest import ROOT


def test_tests_do_not_use_the_local_database_or_uploads():
    for path in (database.DATABASE_PATH, routes.UPLOAD_FOLDER):
        assert not os.path.abspath(path).startswith(os.path.join(ROOT, "src"))
