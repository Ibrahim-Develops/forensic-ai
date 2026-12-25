"""The GPU worker: takes jobs from the queue and draws them (FR-GEN-04).

It runs as its own process and draws one sketch at a time. Many people can therefore
ask for sketches at once without overloading the graphics card, and a crash of the
graphics driver does not take the website down. start.bat starts it with the rest; by
hand it is:  python -m app.worker.run   (in the backend folder)
"""

import logging
import platform
import sys
import threading
import time
from typing import Any

from PIL import Image
from sqlalchemy import func, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import DBAPIError, OperationalError
from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import SessionLocal, engine as database
from ..models import AttributeSet, Case, GenerationJob, JobStatus, Refinement, SketchVersion, WorkerStatus
from ..nlp.instructions import summarise
from ..services import queue, storage
from ..services.audit import record
from .catalogue import IMAGE_MODELS
from .engine import Drawing, Engine, EngineError
from .finish import finish
from .plan import plan_drawing

log = logging.getLogger("forensic.worker")

POLL_SECONDS = 1.0
HEARTBEAT_SECONDS = 5.0
UNLOAD_AFTER_SECONDS = 15 * 60  # an idle worker gives the graphics memory back
ONE_WORKER_LOCK = 7_312_004  # any fixed number; PostgreSQL gives it to one process at a time
ALREADY_RUNNING = 3  # exit code


class JobCancelled(Exception):
    pass


def _open(relative: str) -> Image.Image:
    with Image.open(storage.resolve(relative)) as image:
        return image.copy()


class Worker:
    def __init__(self, engine: Engine):
        self.engine = engine
        self.state = "Ready"

    # -- life cycle ------------------------------------------------------------
    def run_forever(self) -> None:
        with SessionLocal() as db:
            if returned := queue.return_interrupted_jobs(db):
                log.info("%d interrupted job(s) are back in the queue", returned)
        threading.Thread(target=self._heartbeat, daemon=True).start()
        last_job = time.monotonic()
        while True:
            with SessionLocal() as db:
                if job := queue.claim_next(db):
                    self.process(db, job)
                    last_job = time.monotonic()
                    continue
            self.state = "Ready"
            if self.engine.is_loaded and time.monotonic() - last_job > UNLOAD_AFTER_SECONDS:
                self.engine.unload()
            time.sleep(POLL_SECONDS)

    def _heartbeat(self) -> None:
        """Tells the interface that the worker is alive, also during a long drawing."""
        while True:
            values = {"device": self.engine.device_name, "state": self.state, "last_seen": func.now()}
            try:
                with SessionLocal() as db:
                    db.execute(insert(WorkerStatus).values(worker_id=platform.node(), **values)
                               .on_conflict_do_update(index_elements=["worker_id"], set_=values))
                    db.commit()
            except DBAPIError as error:
                log.warning("Heartbeat could not be saved: %s", error)
            time.sleep(HEARTBEAT_SECONDS)

    # -- one job ----------------------------------------------------------------
    def process(self, db: Session, job: GenerationJob) -> None:
        log.info("Job %d: %s, %d sketch(es)", job.job_id, job.kind, len(job.request["seeds"]))
        try:
            self._draw_all(db, job)
        except JobCancelled:
            db.rollback()
            log.info("Job %d was cancelled", job.job_id)
        except EngineError as error:
            db.rollback()
            log.error("Job %d: %s", job.job_id, error, exc_info=error.__cause__)
            self._fail(db, job, str(error))
        except OperationalError:
            raise  # the database is gone: stop, and take the job up again after the restart
        except Exception:
            db.rollback()
            log.exception("Job %d failed", job.job_id)
            self._fail(db, job, "The sketch could not be drawn because of an unexpected error. Try again. "
                                f"If it happens again, tell your administrator (job {job.job_id}).")

    def _draw_all(self, db: Session, job: GenerationJob) -> None:
        request = job.request
        seeds = request["seeds"]
        # After a retry, sketches that were already finished are not drawn again
        drawn = set(db.scalars(select(SketchVersion.seed).where(SketchVersion.sketch_id.in_(job.result))))

        self.state = "Loading the image model"
        if not self.engine.has(request["model"], request["front_face_guide"]):
            self._report(db, job, job.progress, "Loading the image model")
        self.engine.load(request["model"], request["front_face_guide"])

        self.state = f"Drawing job {job.job_id}"
        seconds = job.seconds or 0.0
        for index, seed in enumerate(seeds):
            if seed in drawn:
                continue
            message = f"Drawing sketch {index + 1} of {len(seeds)}" if len(seeds) > 1 else "Drawing the new version"

            def on_step(step: int, steps: int) -> None:
                self._report(db, job, int(100 * (index + step / steps) / len(seeds)), message)

            started = time.perf_counter()
            drawing, attributes = self._drawing(db, job, seed)
            image = finish(self.engine.draw(drawing, on_step), drawing, attributes)
            seconds += time.perf_counter() - started
            self._save(db, job, seed, image, seconds)
        self._finish(db, job)

    @staticmethod
    def _drawing(db: Session, job: GenerationJob, seed: int) -> tuple[Drawing, dict[str, Any]]:
        r = job.request
        attributes = db.get(AttributeSet, r["attribute_id"]).attributes
        if not r.get("parent_sketch_id"):
            return plan_drawing(r, attributes, seed), attributes
        old = db.get(SketchVersion, r["parent_sketch_id"])
        brush = _open(r["mask_path"]) if r.get("mask_path") else None
        return plan_drawing(r, attributes, seed, _open(old.image_path), old.attribute_set.attributes, brush), attributes

    # -- saving -----------------------------------------------------------------
    def _report(self, db: Session, job: GenerationJob, percent: int, message: str) -> None:
        """Save the progress. If the user has cancelled in the meantime, stop drawing."""
        still_running = db.execute(
            update(GenerationJob)
            .where(GenerationJob.job_id == job.job_id, GenerationJob.status == JobStatus.running)
            .values(progress=percent, message=message).returning(GenerationJob.job_id)).first()
        db.commit()
        if still_running is None:
            raise JobCancelled

    def _save(self, db: Session, job: GenerationJob, seed: int, image: Image.Image, seconds: float) -> None:
        """Store one finished sketch at once, so nothing is lost if a later one fails."""
        r = job.request
        locked = db.scalars(select(GenerationJob).where(GenerationJob.job_id == job.job_id)
                            .with_for_update().execution_options(populate_existing=True)).one()
        if locked.status is not JobStatus.running:
            raise JobCancelled
        db.execute(select(Case.case_id).where(Case.case_id == job.case_id).with_for_update())
        last = db.scalar(select(func.max(SketchVersion.version_no)).where(SketchVersion.case_id == job.case_id))
        sketch = SketchVersion(
            case_id=job.case_id, attribute_id=r["attribute_id"], parent_id=r.get("parent_sketch_id"),
            prompt=r["prompt"], negative_prompt=r["negative_prompt"], seed=seed, steps=r["steps"],
            guidance=r["guidance"], image_path="", version_no=(last or 0) + 1, method=job.kind,
            settings={"model": r["model"], "size": r["size"], "front_face_guide": r["front_face_guide"],
                      "job_id": job.job_id})
        db.add(sketch)
        db.flush()
        sketch.image_path = storage.sketch_file(job.case_id, sketch.sketch_id)
        image.save(storage.new_file(sketch.image_path), "PNG")
        if r.get("parent_sketch_id"):
            db.add(Refinement(sketch_id=r["parent_sketch_id"], new_sketch_id=sketch.sketch_id,
                              feature=r["feature"], instruction=r["instruction"],
                              mask_path=r.get("mask_path")))
        locked.result = [*locked.result, sketch.sketch_id]
        locked.progress = int(100 * len(locked.result) / len(r["seeds"]))
        locked.seconds = round(seconds, 1)
        db.commit()

    def _finish(self, db: Session, job: GenerationJob) -> None:
        done = db.execute(
            update(GenerationJob)
            .where(GenerationJob.job_id == job.job_id, GenerationJob.status == JobStatus.running)
            .values(status=JobStatus.done, progress=100, message="Finished", finished_at=func.now())
            .returning(GenerationJob.job_id)).first()
        if done is None:
            raise JobCancelled
        action = "sketch_generated" if job.kind == "generate" else "sketch_refined"
        record(db, job.user_id, action, self._case_name(db, job), self._what_was_drawn(db, job))
        db.commit()
        log.info("Job %d finished in %.1f s", job.job_id, job.seconds or 0)

    def _fail(self, db: Session, job: GenerationJob, message: str) -> None:
        """Mark the job as failed. Finished versions stay and the job can be retried (SRS 4.3)."""
        failed = db.execute(
            update(GenerationJob)
            .where(GenerationJob.job_id == job.job_id, GenerationJob.status == JobStatus.running)
            .values(status=JobStatus.failed, message="Failed", error=message, finished_at=func.now())
            .returning(GenerationJob.job_id)).first()
        if failed:
            kept = self._what_was_drawn(db, job)
            record(db, job.user_id, "generation_failed", self._case_name(db, job),
                   f"{message} Kept: {kept}" if kept else message)
        db.commit()

    @staticmethod
    def _case_name(db: Session, job: GenerationJob) -> str:
        return f"case {db.get(Case, job.case_id).case_no}"

    @staticmethod
    def _what_was_drawn(db: Session, job: GenerationJob) -> str:
        sketches = db.scalars(select(SketchVersion).where(SketchVersion.sketch_id.in_(job.result))
                              .order_by(SketchVersion.version_no)).all()
        if not sketches:
            return ""
        if job.kind != "generate":
            new, old = sketches[0], db.get(SketchVersion, sketches[0].parent_id)
            change = summarise(old.attribute_set.attributes, new.attribute_set.attributes)
            return f"Version {new.version_no} from version {old.version_no}. {change or 'Area redrawn'}"
        first, last = sketches[0].version_no, sketches[-1].version_no
        numbers = f"Versions {first} to {last}" if last > first else f"Version {first}"
        model = IMAGE_MODELS[job.request["model"]].label if job.request["model"] in IMAGE_MODELS else "?"
        return f"{numbers}, {model}, {job.request['size']} px, {job.request['steps']} steps"


def wait_for_database() -> None:
    """start.bat starts the worker and the backend together, so the tables may not exist yet."""
    for attempt in range(120):
        try:
            with database.connect() as connection:
                if connection.scalar(text("SELECT to_regclass('worker_status')")):
                    return
        except OperationalError:
            if attempt == 119:
                raise
        time.sleep(1)
    raise RuntimeError("The database has no tables. Start the web backend first.")


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(levelname)s  %(message)s")
    wait_for_database()
    with database.connect() as guard:
        if not guard.scalar(text("SELECT pg_try_advisory_lock(:key)"), {"key": ONE_WORKER_LOCK}):
            log.error("Another GPU worker is already running for this database.")
            return ALREADY_RUNNING
        guard.commit()  # the lock belongs to the connection, not to the transaction
        drawing_engine = Engine(get_settings().models_dir)
        log.info("GPU worker is ready on %s", drawing_engine.device_name)
        Worker(drawing_engine).run_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
