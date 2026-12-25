"""ADP-04: versi parameter yang berlaku. Versi 1 berasal dari nilai pilot PRD dan ditandai draf."""
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .adaptive.params import DEFAULTS
from .models import now
from .models_learning import ConfigVersion


def newest(db: Session, kind: str) -> ConfigVersion | None:
    return db.scalar(select(ConfigVersion).where(ConfigVersion.kind == kind, ConfigVersion.effective_at <= now())
                     .order_by(ConfigVersion.effective_at.desc(), ConfigVersion.number.desc()).limit(1))


def current(db: Session, kind: str = "engine") -> ConfigVersion:
    row = newest(db, kind)
    if not row:
        db.execute(insert(ConfigVersion).values(kind=kind, number=1, values=DEFAULTS[kind], effective_at=now(),
                                                reason="Nilai awal untuk pilot (PRD 7.10)").on_conflict_do_nothing())
        row = newest(db, kind)
    return row
