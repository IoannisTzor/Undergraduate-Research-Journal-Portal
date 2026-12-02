"""One study's whole journey: submitted, reviewed twice, accepted and published."""
import io
from datetime import date, timedelta

from flask import url_for

from models import db, Issue, Review, Submission


def pdf_file(name):
    return (io.BytesIO(b"%PDF-1.4\n% test file\n"), name)


def docx_file(name):
    return (io.BytesIO(b"PK\x03\x04" + b"word document contents"), name)


def address(app, endpoint, **values):
    with app.test_request_context():
        return url_for(endpoint, **values)


def test_full_journey_from_submission_to_publication(app, client, users, login, open_window):
    submitter, reviewer, editor, admin = users["submitter"], users["reviewer"], users["editor"], users["admin"]

    def switch_to(user):
        client.post("/logout")
        login(user)

    # 1. The student submits a research paper.
    switch_to(submitter)
    client.post(
        "/submit/research-paper",
        data={
            "title": "How soil microbes respond to drought",
            "discipline": "biology",
            "mentor": "Dr. Adams",
            "abstract": "We compared microbial activity in watered and dry soil.",
            "confirm": "on",
            "study_files": pdf_file("soil.pdf"),
        },
        content_type="multipart/form-data",
    )
    [study] = db.session.scalars(db.select(Submission)).all()
    assert study.status == "submitted"

    # 2. The editor assigns a reviewer.
    due = (date.today() + timedelta(days=14)).isoformat()
    manage_url = f"/editor/submissions/{study.id}"
    switch_to(editor)
    client.post(manage_url, data={"action": "assign", "reviewer_id": reviewer.id, "due_date": due})
    db.session.refresh(study)
    assert study.status == "under-review"
    [review1] = study.reviews

    # 3. The reviewer submits a review with a rubric and a confidential note.
    switch_to(reviewer)
    client.post(
        f"/assignments/{review1.id}",
        data={
            "recommendation": "minor-revisions",
            "author_comments": "Please explain how soil moisture was measured.",
            "editor_comments": "Confidential note for the editor only.",
            "rubric_file": docx_file("rubric.docx"),
        },
        content_type="multipart/form-data",
    )
    db.session.refresh(review1)
    assert review1.status == "submitted"

    # 4. The editor sees the confidential note, approves the rubric and requests revisions.
    switch_to(editor)
    assert b"Confidential note for the editor only." in client.get(manage_url).data
    client.post(manage_url, data={"action": "approve-rubric", "review_id": review1.id})
    client.post(manage_url, data={
        "action": "decide",
        "decision": "revisions-requested",
        "decision_note": "Good work. Please address the reviewer's comment.",
    })
    db.session.refresh(study)
    assert study.status == "revisions-requested"

    # 5. The student sees the anonymous review and rubric, never the confidential note or the name.
    switch_to(submitter)
    page = client.get(f"/my-submissions/{study.id}").data
    assert b"Please explain how soil moisture was measured." in page
    assert f"/reviews/{review1.id}/rubric".encode() in page
    assert b"Confidential note" not in page
    assert reviewer.first_name.encode() not in page

    # 6. The student uploads corrections, starting round 2.
    client.post(
        f"/my-submissions/{study.id}",
        data={
            "action": "upload-corrections",
            "response": "I added a section on measuring soil moisture.",
            "revised_files": pdf_file("soil-revised.pdf"),
        },
        content_type="multipart/form-data",
    )
    db.session.refresh(study)
    assert study.status == "revised"
    assert study.current_round == 2

    # 7. The editor assigns the same reviewer again for round 2.
    switch_to(editor)
    client.post(manage_url, data={"action": "assign", "reviewer_id": reviewer.id, "due_date": due})
    review2 = db.session.scalars(
        db.select(Review).where(Review.submission_id == study.id, Review.review_round == 2)
    ).one()

    # 8. The reviewer reviews version 2 and recommends acceptance.
    switch_to(reviewer)
    client.post(
        f"/assignments/{review2.id}",
        data={
            "recommendation": "accept",
            "author_comments": "All comments addressed.",
            "rubric_file": docx_file("rubric-round-2.docx"),
        },
        content_type="multipart/form-data",
    )

    # 9. The editor accepts the study.
    switch_to(editor)
    client.post(manage_url, data={"action": "decide", "decision": "accepted", "decision_note": "Accepted. Congratulations!"})
    db.session.refresh(study)
    assert study.status == "accepted"

    # 10. The admin builds and publishes the issue, with its PDF.
    switch_to(admin)
    client.post(
        address(app, "build_issue"),
        data={
            "action": "publish",
            "volume": "1",
            "semester": "fall",
            "year": "2026",
            "editor_note": "Welcome to our first issue.",
            "study_ids": [str(study.id)],
            "compiled_pdf": pdf_file("issue.pdf"),
        },
        content_type="multipart/form-data",
    )
    [issue] = db.session.scalars(db.select(Issue)).all()
    db.session.refresh(study)
    assert issue.status == "published"
    assert study.status == "published"

    # 11. Any visitor can now read it.
    client.post("/logout")
    assert study.title.encode() in client.get("/").data
    assert client.get(address(app, "study_page", submission_id=study.id)).status_code == 200
    assert client.get(address(app, "download_issue_pdf", issue_id=issue.id)).status_code == 200
    assert client.get(f"/files/{study.versions[-1].files[0].id}").status_code == 200