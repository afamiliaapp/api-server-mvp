import os
import sys
from pathlib import Path
from typing import Generator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

# Ensure api-server-mvp root is on sys.path
ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.database.base import Base  # noqa: E402
from app.database.deps import get_db  # noqa: E402
from app.api.v1.router import api_router  # noqa: E402

SQLALCHEMY_DATABASE_URL = "sqlite:///:memory:"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture(autouse=True)
def reset_database() -> Generator[None, None, None]:
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def db_session():
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client() -> Generator[TestClient, None, None]:
    app = FastAPI(title="Afamilia Test API")
    app.include_router(api_router)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client


def create_user_and_space(
    client: TestClient,
    email: str,
    password: str = "Secret123!",
    firstname: str = "Ada",
    surname: str = "Lovelace",
    space_name: str = "Lovelace Home",
    username: str | None = None,
) -> dict:
    signup_res = client.post(
        "/auth/signup",
        json={
            "firstname": firstname,
            "surname": surname,
            "username": username,
            "email": email,
            "country_code": "+234",
            "phone_number": "8012345678",
            "preferred_language": "en",
            "date_of_birth": "1995-01-15",
            "password": password,
        },
    )
    assert signup_res.status_code == 200, signup_res.text
    user_id = signup_res.json()["user_id"]

    if space_name:
        fam_res = client.post(
            "/auth/signup/family",
            json={
                "user_id": user_id,
                "family_size": 4,
                "role_in_family": "manager",
                "family_space_name": space_name,
                "priorities": ["Chores", "Calendar"],
            },
        )
        assert fam_res.status_code == 200, fam_res.text

    login_res = client.post("/auth/login", json={"email": email, "password": password})
    assert login_res.status_code == 200, login_res.text
    token = login_res.json()["access_token"]
    return {
        "user_id": user_id,
        "email": email,
        "token": token,
        "headers": {"Authorization": f"Bearer {token}"},
    }
