import os
import tempfile

import pytest
from dotenv import load_dotenv
from werkzeug.security import generate_password_hash

# Point the app at the TEST database before app.py is imported,
# because app.py reads its settings the moment it's imported.
load_dotenv()
test_url = os.environ.get("TEST_DATABASE_URL")
if not test_url or test_url == os.environ.get("DATABASE_URL"):
    raise RuntimeError("Set TEST_DATABASE_URL in .env to a separate database. Tests delete all its data.")
os.environ["DATABASE_URL"] = test_url
os.environ["UPLOAD_FOLDER"] = tempfile.mkdtemp()

from app import app as flask_app  # noqa: E402
from models import db, User  # noqa: E402

PASSWORD = "testpassword123"
PASSWORD_HASH = generate_password_hash(PASSWORD)


@pytest.fixture
def app():
    flask_app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
    with flask_app.app_context():
        db.drop_all()
        db.create_all()
        yield flask_app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


def make_user(email, role, first_name):
    user = User(first_name=first_name, last_name="Test", email=email, password_hash=PASSWORD_HASH, role=role)
    db.session.add(user)
    db.session.commit()
    return user


@pytest.fixture
def users(app):
    return {
        "submitter": make_user("sally@cmich.edu", "submitter", "Sally"),
        "submitter2": make_user("simon@cmich.edu", "submitter", "Simon"),
        "reviewer": make_user("rita@cmich.edu", "reviewer", "Rita"),
        "editor": make_user("eddie@cmich.edu", "editor", "Eddie"),
        "admin": make_user("ada@cmich.edu", "admin", "Ada"),
    }


@pytest.fixture
def login(client):
    def do_login(user):
        return client.post("/login", data={"email": user.email, "password": PASSWORD})
    return do_login