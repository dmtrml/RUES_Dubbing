from __future__ import annotations

import time

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.services.jobs import get_next_queued_job, run_job


def run_once() -> None:
    settings = get_settings()
    with SessionLocal() as db:
        job = get_next_queued_job(db)
        if job is None:
            print("Worker checked queue: no jobs.")
            return
        print(f"Worker started job {job.id} ({job.type}).")
        run_job(db, settings, job)
        print(f"Worker finished job {job.id}.")


def main() -> None:
    settings = get_settings()
    print(f"Worker polling every {settings.worker_poll_seconds}s.")
    while True:
        run_once()
        time.sleep(settings.worker_poll_seconds)


if __name__ == "__main__":
    main()
