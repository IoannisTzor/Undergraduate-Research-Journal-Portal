import io
import os

from models import db, Submission, Review


def pdf_file(name="paper.pdf"):
    return (io.BytesIO(b"%PDF-1.4\n% test file\n"), name)


def submit(client, submission_type="research-paper", **changes):
    """Send the submit form. Pass a field as None to leave it out."""
    data = {
        "title": "My study",
        "discipline": "biology",
        "mentor": "Dr. Adams",
        "abstract": "A short abstract.",
        "confirm": "on",
        "study_files": pdf_file(),
    }
    data.update(changes)
    data = {key: value for key, value in data.items() if value is not None}
    return client.post(f"/submit/{submission_type}", data=data, content_type="multipart/form-data")


def all_submissions():
    return db.session.scalars(db.select(Submission)).all()


# ===== Submitting =====

def test_valid_submission_is_saved(app, client, users, login, open_window):
    login(users["submitter"])
    response = submit(client)
    assert response.status_code == 302
    assert "/my-submissions/" in response.headers["Location"]

    [submission] = all_submissions()
    assert submission.author_id == users["submitter"].id
    assert submission.status == "submitted"
    stored = submission.versions[0].files[0]
    assert stored.original_name == "paper.pdf"
    assert os.path.exists(os.path.join(app.config["UPLOAD_FOLDER"], stored.file_path))


def test_fake_pdf_is_refused(client, users, login, open_window):
    login(users["submitter"])
    response = submit(client, study_files=(io.BytesIO(b"just some text"), "fake.pdf"))
    assert b"a valid PDF file" in response.data
    assert all_submissions() == []


def test_png_poster_is_refused(client, users, login, open_window):
    login(users["submitter"])
    png = (io.BytesIO(b"\x89PNG\r\n\x1a\n" + b"image data"), "poster.png")
    response = submit(client, submission_type="poster", study_files=png)
    assert b"a valid PDF file" in response.data
    assert all_submissions() == []


def test_missing_title_is_refused(client, users, login, open_window):
    login(users["submitter"])
    response = submit(client, title="")
    assert b"Please enter a title" in response.data
    assert all_submissions() == []


def test_missing_confirmation_is_refused(client, users, login, open_window):
    login(users["submitter"])
    submit(client, confirm=None)
    assert all_submissions() == []


def test_long_abstract_is_refused(client, users, login, open_window):
    login(users["submitter"])
    response = submit(client, abstract="word " * 251)
    assert b"250 words or fewer" in response.data
    assert all_submissions() == []


def test_unknown_discipline_is_refused(client, users, login, open_window):
    login(users["submitter"])
    submit(client, discipline="astrology")
    assert all_submissions() == []


# ===== Submission windows =====

def test_submit_form_is_closed_without_a_window(client, users, login):
    login(users["submitter"])
    response = client.get("/submit/research-paper")
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/guidelines")


def test_submitting_is_blocked_without_a_window(client, users, login):
    login(users["submitter"])
    submit(client)
    assert all_submissions() == []


# ===== Who can submit =====

def test_reviewer_can_submit(client, users, login, open_window):
    login(users["reviewer"])
    assert submit(client).status_code == 302
    assert len(all_submissions()) == 1


def test_admin_cannot_submit(client, users, login, open_window):
    login(users["admin"])
    assert submit(client).status_code == 403
    assert all_submissions() == []


# ===== Corrections =====

def send_corrections(client, submission):
    return client.post(
        f"/my-submissions/{submission.id}",
        data={
            "action": "upload-corrections",
            "response": "I explained how soil moisture was measured.",
            "revised_files": pdf_file("revised.pdf"),
        },
        content_type="multipart/form-data",
    )


def test_corrections_create_version_2(client, users, login, make_submission):
    submission = make_submission(users["submitter"], status="revisions-requested")
    login(users["submitter"])
    send_corrections(client, submission)

    db.session.refresh(submission)
    assert submission.status == "revised"
    assert [v.version_number for v in submission.versions] == [1, 2]
    assert submission.versions[1].files[0].original_name == "revised.pdf"
    assert submission.current_round == 2


def test_corrections_refused_unless_requested(client, users, login, make_submission):
    submission = make_submission(users["submitter"], status="under-review")
    login(users["submitter"])
    send_corrections(client, submission)

    db.session.refresh(submission)
    assert submission.status == "under-review"
    assert len(submission.versions) == 1


# ===== Withdrawing =====

def test_withdrawing_cancels_unstarted_reviews(client, users, login, make_submission, assign):
    submission = make_submission(users["submitter"], status="under-review")
    review = assign(submission, users["reviewer"], users["editor"])
    login(users["submitter"])
    client.post(f"/my-submissions/{submission.id}", data={"action": "withdraw"})

    db.session.refresh(submission)
    db.session.refresh(review)
    assert submission.status == "withdrawn"
    assert review.status == "cancelled"


def test_published_work_cannot_be_withdrawn(client, users, login, make_submission):
    submission = make_submission(users["submitter"], status="published")
    login(users["submitter"])
    client.post(f"/my-submissions/{submission.id}", data={"action": "withdraw"})

    db.session.refresh(submission)
    assert submission.status == "published"