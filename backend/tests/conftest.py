import os
for _k, _v in {
    "AI_MODE": "mock",
    "AI_AUTHORIZATION_TIER": "mock",
    "AI_OPERATING_PROFILE": "safe_mock",
    "GROQ_ENABLED": "false",
    "OPENROUTER_ENABLED": "false",
    "CLOUDFLARE_ENABLED": "false",
    "AI_MAX_RETRIES": "2",
    "HOURLY_GENERATION_LIMIT_PER_STUDENT": "15",
    "DAILY_GENERATION_LIMIT_PER_STUDENT": "100",
    "DAILY_TOKEN_LIMIT_PER_STUDENT": "150000",
    "MAX_CONCURRENT_OPS_PER_STUDENT": "3",
}.items():
    os.environ[_k] = _v

import pytest
from typing import Generator
from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel, create_engine
from sqlalchemy.pool import StaticPool

from app.main import app
from app.core.database import get_session
from app.models.student import Student
from app.models.subject import Subject, Unit, Topic

# In-memory SQLite for testing with StaticPool
TEST_DATABASE_URL = "sqlite:///:memory:"

test_engine = create_engine(
    TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)


@pytest.fixture(name="session")
def session_fixture() -> Generator[Session, None, None]:
    SQLModel.metadata.create_all(test_engine)
    with Session(test_engine) as session:
        yield session
    SQLModel.metadata.drop_all(test_engine)


@pytest.fixture(name="client")
def client_fixture(session: Session) -> Generator[TestClient, None, None]:
    def get_session_override():
        return session

    app.dependency_overrides[get_session] = get_session_override
    client = TestClient(app)
    yield client
    app.dependency_overrides.clear()


@pytest.fixture(autouse=True)
def force_mock_llm_for_tests():
    from app.services.llm_client import MockLLMClient, set_llm_client, reset_llm_client
    set_llm_client(MockLLMClient())
    yield
    reset_llm_client()
