"""The job queue between the web backend and the GPU worker (FR-GEN-04).

Jobs are rows in PostgreSQL. The worker takes the oldest waiting one with
SELECT ... FOR UPDATE SKIP LOCKED, so two workers can never draw the same job, and jobs
survive a restart of the backend, the worker or the whole machine.
"""

from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import GenerationJob, JobStatus, WorkerStatus

# Used for the estimate until real timings have been recorded
DEFAULT_SECONDS = {"generate": 240.0, "seed_reuse": 60.0, "inpaint": 45.0}
WORKER_TIMEOUT = timedelta(seconds=30)


def enqueue(db: Session, case_id: int, user_id: int, kind: str, request: dict[str, Any]) -> GenerationJob:
    job = GenerationJob(case_id=case_id, user_id=user_id, kind=kind, request=request, result=[],
                        status=JobStatus.queued, message="Waiting in the queue")
    db.add(job)
    db.flush()
    return job


def claim_next(db: Session) -> GenerationJob | None:
    job = db.scalars(
        select(GenerationJob)
        .where(GenerationJob.status == JobStatus.queued)
        .order_by(GenerationJob.created_at, GenerationJob.job_id)
        .limit(1)
        .with_for_update(skip_locked=True)
    ).first()
    if job is None:
        return None
    job.status = JobStatus.running
    job.started_at = func.now()
    job.finished_at = None
    job.attempts += 1
    job.error = ""
    job.message = "Starting"
    db.commit()
    db.refresh(job)
    return job


def return_interrupted_jobs(db: Session) -> int:
    """After a crash or power cut, put half-finished jobs back in the queue."""
    jobs = db.scalars(select(GenerationJob).where(GenerationJob.status == JobStatus.running)).all()
    for job in jobs:
        job.status = JobStatus.queued
        job.message = "Waiting in the queue"
    db.commit()
    return len(jobs)


def average_seconds(db: Session, kind: str) -> float:
    recent = db.scalars(
        select(GenerationJob.seconds)
        .where(GenerationJob.kind == kind, GenerationJob.status == JobStatus.done,
               GenerationJob.seconds.is_not(None))
        .order_by(GenerationJob.finished_at.desc()).limit(5)
    ).all()
    return sum(recent) / len(recent) if recent else DEFAULT_SECONDS[kind]


def position_and_wait(db: Session, job: GenerationJob) -> tuple[int, int]:
    """(jobs ahead of this one, estimated seconds until it is finished)."""
    if job.status not in (JobStatus.queued, JobStatus.running):
        return 0, 0
    averages = {kind: average_seconds(db, kind) for kind in DEFAULT_SECONDS}

    def remaining(j: GenerationJob) -> float:
        return averages[j.kind] * (1 - (j.progress or 0) / 100)

    if job.status is JobStatus.running:
        return 0, round(remaining(job))
    ahead = db.scalars(
        select(GenerationJob).where(
            (GenerationJob.status == JobStatus.running)
            | ((GenerationJob.status == JobStatus.queued)
               & ((GenerationJob.created_at < job.created_at)
                  | ((GenerationJob.created_at == job.created_at)
                     & (GenerationJob.job_id < job.job_id)))))
    ).all()
    return len(ahead), round(sum(map(remaining, ahead)) + remaining(job))


def worker_info(db: Session) -> dict[str, Any]:
    """Is a GPU worker running, and how long is the queue?"""
    worker = db.scalars(select(WorkerStatus).order_by(WorkerStatus.last_seen.desc()).limit(1)).first()
    online = bool(worker and datetime.now(timezone.utc) - worker.last_seen < WORKER_TIMEOUT)
    waiting = db.scalar(select(func.count()).select_from(GenerationJob)
                        .where(GenerationJob.status == JobStatus.queued))
    running = db.scalar(select(func.count()).select_from(GenerationJob)
                        .where(GenerationJob.status == JobStatus.running))
    return {"online": online, "device": worker.device if worker else "",
            "state": worker.state if online else "Offline", "waiting": waiting, "running": running}
