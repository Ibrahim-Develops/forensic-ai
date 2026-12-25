"""Creates the tables, the first administrator and the default model settings."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import get_settings
from .database import Base, SessionLocal, engine
from .models import ModelSettings, Role, User
from .security import hash_password
from .worker.catalogue import CONTROLNET, IMAGE_MODELS, local_path


def prepare_database() -> None:
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        _first_admin(db)
        _default_settings(db)
        db.commit()


def _first_admin(db: Session) -> None:
    settings = get_settings()
    if db.scalars(select(User).where(User.role == Role.admin)).first():
        return
    if not settings.admin_password:
        raise RuntimeError("ADMIN_PASSWORD is missing from .env. Run setup.bat.")
    db.add(User(name=settings.admin_name, email=settings.admin_email.lower(), role=Role.admin,
                password_hash=hash_password(settings.admin_password), must_change_password=True))


def _default_settings(db: Session) -> None:
    """The settings from SRS 5.6: 4 images, 512 x 512, 30 steps, guidance 7.5."""
    if db.get(ModelSettings, 1):
        return
    folder = get_settings().models_dir
    installed = [m for m in IMAGE_MODELS.values() if local_path(m, folder)]
    model = installed[0] if installed else next(iter(IMAGE_MODELS.values()))
    db.add(ModelSettings(id=1, image_model=model.repo,
                         front_face_guide=local_path(CONTROLNET, folder) is not None))
