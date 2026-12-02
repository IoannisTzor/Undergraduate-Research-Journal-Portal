import os
import tempfile
import uuid
from datetime import date, timedelta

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
from models import db, User, Submission, SubmissionVersion, SubmissionFile, Review, SubmissionWindow  # noqa: E402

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
        "reviewer2": make_user("rob@cmich.edu", "reviewer", "Rob"),
        "editor": make_user("eddie@cmich.edu", "editor", "Eddie"),
        "editor2": make_user("emma@cmich.edu", "editor", "Emma"),
        "admin": make_user("ada@cmich.edu", "admin", "Ada"),
    }


@pytest.fixture
def login(client):
    def do_login(user):
        return client.post("/login", data={"email": user.email, "password": PASSWORD})
    return do_login


@pytest.fixture
def make_submission(app):
    """Create a submission with version 1 and one real (tiny) PDF on disk."""
    def create(author, status="submitted", title="Test study", discipline="biology"):
        submission = Submission(
            author=author,
            title=title,
            submission_type="research-paper",
            discipline=discipline,
            mentor="Dr. Test",
            abstract="A short test abstract.",
            status=status,
        )
        version = SubmissionVersion(submission=submission, version_number=1)
        stored_name = f"test-{uuid.uuid4().hex}.pdf"
        with open(os.path.join(app.config["UPLOAD_FOLDER"], stored_name), "wb") as f:
            f.write(b"%PDF-1.4\n% test file\n")
        SubmissionFile(version=version, file_path=stored_name, original_name="study.pdf")
        db.session.add(submission)
        db.session.commit()
        return submission
    return create


@pytest.fixture
def assign(app):
    """Assign a reviewer to a submission's first round."""
    def create(submission, reviewer, editor, status="not-started"):
        review = Review(
            submission=submission,
            reviewer=reviewer,
            assigner=editor,
            due_date=date.today() + timedelta(days=14),
            status=status,
            review_round=1,
        )
        db.session.add(review)
        db.session.commit()
        return review
    return create


@pytest.fixture
def open_window(app):
    """A submission window that is open today."""
    window = SubmissionWindow(
        opens_on=date.today() - timedelta(days=1),
        closes_on=date.today() + timedelta(days=30),
    )
    db.session.add(window)
    db.session.commit()
    return window