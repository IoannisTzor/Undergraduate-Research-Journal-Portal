from datetime import date, timedelta

from flask import url_for

from models import db, Review


def first_file_id(submission):
    return submission.versions[0].files[0].id


def build_issue_url(app):
    # Works whether the route lives at /editor/build-issue or /admin/build-issue
    with app.test_request_context():
        return url_for("build_issue")


# ===== Ownership: only the author sees their own work =====

def test_author_can_open_own_submission(client, users, login, make_submission):
    submission = make_submission(users["submitter"])
    login(users["submitter"])
    assert client.get(f"/my-submissions/{submission.id}").status_code == 200


def test_other_submitter_cannot_open_submission(client, users, login, make_submission):
    submission = make_submission(users["submitter"])
    login(users["submitter2"])
    assert client.get(f"/my-submissions/{submission.id}").status_code == 404


def test_author_can_download_own_file(client, users, login, make_submission):
    submission = make_submission(users["submitter"])
    login(users["submitter"])
    assert client.get(f"/files/{first_file_id(submission)}").status_code == 200


def test_other_submitter_cannot_download_file(client, users, login, make_submission):
    submission = make_submission(users["submitter"])
    login(users["submitter2"])
    assert client.get(f"/files/{first_file_id(submission)}").status_code == 404


def test_guest_cannot_download_unpublished_file(client, users, make_submission):
    submission = make_submission(users["submitter"])
    assert client.get(f"/files/{first_file_id(submission)}").status_code == 404


def test_unassigned_reviewer_cannot_download_file(client, users, login, make_submission):
    submission = make_submission(users["submitter"])
    login(users["reviewer"])
    assert client.get(f"/files/{first_file_id(submission)}").status_code == 404


# ===== Reviews =====

def test_assigned_reviewer_can_download_file(client, users, login, make_submission, assign):
    submission = make_submission(users["submitter"], status="under-review")
    assign(submission, users["reviewer"], users["editor"])
    login(users["reviewer"])
    assert client.get(f"/files/{first_file_id(submission)}").status_code == 200


def test_reviewer_cannot_open_another_reviewers_assignment(client, users, login, make_submission, assign):
    submission = make_submission(users["submitter"], status="under-review")
    review = assign(submission, users["reviewer"], users["editor"])
    login(users["reviewer2"])
    assert client.get(f"/assignments/{review.id}").status_code == 404


# ===== Conflicts of interest =====

def test_reviewer_cannot_be_assigned_own_submission(client, users, login, make_submission):
    reviewer = users["reviewer"]
    submission = make_submission(reviewer)
    login(users["editor"])
    response = client.post(
        f"/editor/submissions/{submission.id}",
        data={
            "action": "assign",
            "reviewer_id": reviewer.id,
            "due_date": (date.today() + timedelta(days=14)).isoformat(),
        },
        follow_redirects=True,
    )
    assert b"review their own submissions" in response.data
    reviews = db.session.scalars(db.select(Review).where(Review.reviewer_id == reviewer.id)).all()
    assert reviews == []


def test_editor_cannot_open_own_submission(client, users, login, make_submission):
    submission = make_submission(users["editor"])
    login(users["editor"])
    response = client.get(f"/editor/submissions/{submission.id}")
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/editor/submissions")


def test_editor_cannot_decide_on_own_submission(client, users, login, make_submission):
    submission = make_submission(users["editor"], status="under-review")
    login(users["editor"])
    client.post(
        f"/editor/submissions/{submission.id}",
        data={"action": "decide", "decision": "accepted", "decision_note": "Accepting my own work."},
    )
    db.session.refresh(submission)
    assert submission.status == "under-review"


def test_editor_cannot_assign_reviewer_to_own_submission(client, users, login, make_submission):
    submission = make_submission(users["editor"])
    login(users["editor"])
    client.post(
        f"/editor/submissions/{submission.id}",
        data={
            "action": "assign",
            "reviewer_id": users["reviewer"].id,
            "due_date": (date.today() + timedelta(days=14)).isoformat(),
        },
    )
    reviews = db.session.scalars(db.select(Review).where(Review.submission_id == submission.id)).all()
    assert reviews == []


def test_other_editor_can_manage_editors_submission(client, users, login, make_submission):
    submission = make_submission(users["editor"])
    login(users["editor2"])
    assert client.get(f"/editor/submissions/{submission.id}").status_code == 200


# ===== Building issues: admins only =====

def test_editor_cannot_open_build_issue(app, client, users, login):
    login(users["editor"])
    assert client.get(build_issue_url(app)).status_code == 403


def test_admin_can_open_build_issue(app, client, users, login, make_submission):
    make_submission(users["submitter"], status="accepted")
    login(users["admin"])
    assert client.get(build_issue_url(app)).status_code == 200


def test_admin_can_download_accepted_study(client, users, login, make_submission):
    submission = make_submission(users["submitter"], status="accepted")
    login(users["admin"])
    assert client.get(f"/files/{first_file_id(submission)}").status_code == 200


def test_admin_cannot_download_study_under_review(client, users, login, make_submission):
    submission = make_submission(users["submitter"], status="under-review")
    login(users["admin"])
    assert client.get(f"/files/{first_file_id(submission)}").status_code == 404


def test_published_study_file_is_public(client, users, make_submission):
    submission = make_submission(users["submitter"], status="published")
    assert client.get(f"/files/{first_file_id(submission)}").status_code == 200