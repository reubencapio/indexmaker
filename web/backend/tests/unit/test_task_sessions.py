"""Background jobs run one after another in the same worker process."""

import asyncio

from app import tasks
from tests.conftest import TEST_DATABASE_URL


def test_a_second_job_in_the_same_worker_can_use_the_database(monkeypatch):
    # Each job gets a new event loop. Sharing pooled connections between them
    # failed every job after the first with "attached to a different loop".
    monkeypatch.setattr(tasks.settings, "DATABASE_URL", TEST_DATABASE_URL)
    missing = "00000000-0000-0000-0000-000000000000"
    for _ in range(3):
        result = asyncio.run(tasks.generate_report_async(missing))
        assert result["message"] == "Report not found"
