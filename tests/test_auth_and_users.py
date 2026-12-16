from io import BytesIO
from fastapi.testclient import TestClient

from tests.conftest import create_user_and_space


def test_signup_login_me_and_forgot_password_flow(client: TestClient):
    user = create_user_and_space(client, "alice@example.com", "OldPass123!")

    me_res = client.get("/auth/me", headers=user["headers"])
    assert me_res.status_code == 200
    assert me_res.json()["email"] == "alice@example.com"
    assert me_res.json()["name"] == "Ada Lovelace"

    # Trigger forgot password
    forgot_res = client.post("/auth/forgot-password", json={"email": "alice@example.com"})
    assert forgot_res.status_code == 200
    otp_code = forgot_res.json()["otp_debug"]
    assert otp_code

    # Wrong OTP fails
    bad_otp = client.post(
        "/auth/verify-reset-otp",
        json={"email": "alice@example.com", "otp": "0000"},
    )
    assert bad_otp.status_code == 400

    # Valid OTP succeeds
    good_otp = client.post(
        "/auth/verify-reset-otp",
        json={"email": "alice@example.com", "otp": otp_code},
    )
    assert good_otp.status_code == 200

    # Reset password succeeds and allows login with new password
    reset_res = client.post(
        "/auth/reset-password",
        json={"email": "alice@example.com", "new_password": "NewPass456!"},
    )
    assert reset_res.status_code == 200

    old_login = client.post(
        "/auth/login",
        json={"email": "alice@example.com", "password": "OldPass123!"},
    )
    assert old_login.status_code == 401

    new_login = client.post(
        "/auth/login",
        json={"email": "alice@example.com", "password": "NewPass456!"},
    )
    assert new_login.status_code == 200
    assert "access_token" in new_login.json()


def test_users_route_prefix_fixed_and_profile_avatar_password(client: TestClient):
    user = create_user_and_space(client, "bob@example.com", "Pass123!")

    # /users/ route (no double /users/users/)
    list_res = client.get("/users/")
    assert list_res.status_code == 200
    assert len(list_res.json()) == 1

    # Update profile
    upd_res = client.put(
        "/users/me",
        headers=user["headers"],
        json={"firstname": "Robert", "preferred_language": "fr"},
    )
    assert upd_res.status_code == 200
    assert upd_res.json()["firstname"] == "Robert"
    assert upd_res.json()["preferred_language"] == "fr"

    # Avatar upload - invalid MIME -> 400
    bad_mime = client.post(
        "/users/me/avatar",
        headers=user["headers"],
        files={"file": ("note.txt", BytesIO(b"hello"), "text/plain")},
    )
    assert bad_mime.status_code == 400

    # Avatar upload - oversized -> 413
    too_big = client.post(
        "/users/me/avatar",
        headers=user["headers"],
        files={"file": ("big.png", BytesIO(b"x" * (5 * 1024 * 1024 + 1)), "image/png")},
    )
    assert too_big.status_code == 413

    # Avatar upload - valid PNG -> 200
    good_avatar = client.post(
        "/users/me/avatar",
        headers=user["headers"],
        files={"file": ("avatar.png", BytesIO(b"\x89PNG\r\n\x1a\nfake"), "image/png")},
    )
    assert good_avatar.status_code == 200
    assert good_avatar.json()["avatar_url"].startswith("/static/avatars/")

    # Change password - wrong current fails
    wrong_pw = client.post(
        "/users/me/change-password",
        headers=user["headers"],
        json={"current_password": "Wrong", "new_password": "BetterPassword1!"},
    )
    assert wrong_pw.status_code == 400

    # Change password - valid succeeds
    ok_pw = client.post(
        "/users/me/change-password",
        headers=user["headers"],
        json={"current_password": "Pass123!", "new_password": "BetterPassword1!"},
    )
    assert ok_pw.status_code == 200
