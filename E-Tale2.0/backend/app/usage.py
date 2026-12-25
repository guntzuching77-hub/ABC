"""Data hanya boleh dihapus permanen bila belum dipakai tabel lain. Yang sudah dipakai cukup dinonaktifkan."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import (ClassStudent, ClassTeacher, Consent, EducationLevel, FoundationTransfer, LoginSession,
                     ParentChild, ResetCode, School, SchoolClass, Stamped, User, UserRole)
from .models_billing import Earning, Invoice, InvoiceItem, LicenseSpan, Payout, Subscription
from .models_content import (Assessment, AssessmentClass, Attempt, CreatorProfile, License, LicenseClass, Material,
                             MaterialShare, MaterialView, Product, Question)
from .models_learning import Decision, LearningTask, Message, RubricScore, StudyItem


def _used(db: Session, ids: list, columns) -> set:
    found = set()
    for column in columns:
        if ids:
            found |= set(db.scalars(select(column).where(column.in_(ids))))
    return found


def used_foundations(db: Session, ids: list) -> set:
    return _used(db, ids, (School.foundation_id, UserRole.foundation_id,
                           FoundationTransfer.from_foundation_id, FoundationTransfer.to_foundation_id,
                           LicenseSpan.foundation_id, Subscription.foundation_id, Invoice.foundation_id))


def used_schools(db: Session, ids: list) -> set:
    return _used(db, ids, (UserRole.school_id, SchoolClass.school_id, FoundationTransfer.school_id, LicenseSpan.school_id,
                           Subscription.school_id, Invoice.school_id, InvoiceItem.school_id, License.school_id,
                           Material.school_id, MaterialShare.to_school_id, Question.school_id, Assessment.school_id,
                           LearningTask.school_id, StudyItem.school_id, Message.school_id))


def used_levels(db: Session, ids: list) -> set:
    """Dipakai kelas, atau dipilih sebagai jenjang sekolah."""
    found = _used(db, ids, (SchoolClass.level_id, Product.level_id))
    if ids:
        found |= set(db.scalars(select(EducationLevel.id).join(School, School.level == EducationLevel.code)
                                .where(EducationLevel.id.in_(ids))))
    return found


def used_classes(db: Session, ids: list) -> set:
    return _used(db, ids, (ClassStudent.class_id, ClassTeacher.class_id, LicenseClass.class_id,
                           AssessmentClass.class_id, LearningTask.class_id))  # termasuk riwayat


def used_users(db: Session, ids: list) -> set:
    """Pernah masuk, ada di kelas, terhubung orang tua/anak, atau pernah mengisi data."""
    found = _used(db, ids, (LoginSession.user_id, ClassStudent.user_id, ClassTeacher.user_id, ParentChild.parent_id,
                            ParentChild.student_id, Consent.student_id, Consent.by_id, ResetCode.created_by,
                            FoundationTransfer.from_by, FoundationTransfer.to_by, Invoice.student_id, Payout.creator_id,
                            Earning.creator_id, CreatorProfile.user_id, Material.creator_id, MaterialView.user_id,
                            Attempt.student_id, StudyItem.student_id, LearningTask.teacher_id, Message.sender_id,
                            Message.recipient_id, Decision.student_id, RubricScore.scored_by))
    for table in Stamped.__subclasses__():
        for column in (table.created_by, table.updated_by):
            if ids:
                query = select(column).where(column.in_(ids))
                if table is User:
                    query = query.where(column != User.id)
                found |= set(db.scalars(query))
    return found
