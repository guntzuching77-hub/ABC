"""NTF-05: pencapaian siswa. Dihitung dari data yang sudah ada, dan yang sudah didapat tidak dicabut."""
import uuid

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .models_content import Attempt
from .models_learning import Badge, LearnerState, StudyItem

# kode: (ukuran, target)
BADGES = {"first_step": ("placements", 1), "all_skills": ("placements", 6), "material_1": ("materials", 1),
          "material_10": ("materials", 10), "on_time_5": ("on_time", 5), "practice_10": ("practices", 10),
          "mastered_1": ("mastered", 1), "mastered_5": ("mastered", 5)}


def measures(db: Session, student_id: uuid.UUID) -> dict[str, int]:
    done = (StudyItem.student_id == student_id, StudyItem.status == "done")
    mine = (Attempt.student_id == student_id, Attempt.status == "submitted")

    def count(what, *where):
        return db.scalar(select(func.count(what)).where(*where))

    return {"placements": count(Attempt.skill.distinct(), *mine, Attempt.mode == "placement", Attempt.processed_at.is_not(None)),
            "materials": count(StudyItem.material_id.distinct(), *done),
            "on_time": count(StudyItem.material_id.distinct(), *done, ~StudyItem.late),
            "practices": count(Attempt.id, *mine, Attempt.mode == "practice"),
            "mastered": count(LearnerState.subcompetency_id, LearnerState.student_id == student_id,
                              LearnerState.mastered_at.is_not(None))}


def award(db: Session, student_id: uuid.UUID):
    db.flush()
    value = measures(db, student_id)
    earned = [code for code, (name, target) in BADGES.items() if value[name] >= target]
    if earned:
        db.execute(insert(Badge).values([{"student_id": student_id, "code": c} for c in earned]).on_conflict_do_nothing())


def badges_json(db: Session, student_id: uuid.UUID) -> list[dict]:
    value = measures(db, student_id)
    earned = dict(db.execute(select(Badge.code, Badge.earned_at).where(Badge.student_id == student_id)).all())
    return [{"code": code, "earned_at": earned.get(code), "value": min(value[name], target), "target": target}
            for code, (name, target) in BADGES.items()]
