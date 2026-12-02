def test_homepage_loads(client):
    response = client.get("/")
    assert response.status_code == 200


def test_guest_is_sent_to_login(client):
    response = client.get("/my-submissions")
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


def test_wrong_role_is_refused(client, users, login):
    login(users["submitter"])
    response = client.get("/editor/submissions")
    assert response.status_code == 403


def test_editor_can_open_all_submissions(client, users, login):
    login(users["editor"])
    response = client.get("/editor/submissions")
    assert response.status_code == 200


def test_wrong_password_is_refused(client, users):
    response = client.post("/login", data={"email": users["submitter"].email, "password": "wrong-password"})
    assert b"match an account" in response.data
    assert client.get("/my-submissions").status_code == 302