"""Data hanya boleh dihapus permanen bila belum dipakai tabel lain. Yang sudah dipakai cukup dinonaktifkan."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import (ClassStudent, ClassTeacher, Consent, EducationLevel, Foundation, FoundationTransfer, LoginSession,
                     ParentChild, ResetCode, School, SchoolClass, SchoolSettings, StudentProfile, User, UserRole)


def _used(db: Session, ids: list, columns) -> set:
    found = set()
    for column in columns:
        if ids:
            found |= set(db.scalars(select(column).where(column.in_(ids))))
    return found


def used_foundations(db: Session, ids: list) -> set:
    return _used(db, ids, (School.foundation_id, UserRole.foundation_id,
                           FoundationTransfer.from_foundation_id, FoundationTransfer.to_foundation_id))


def used_schools(db: Session, ids: list) -> set:
    return _used(db, ids, (UserRole.school_id, SchoolClass.school_id, FoundationTransfer.school_id))


def used_levels(db: Session, ids: list) -> set:
    """Dipakai kelas, atau dipilih sebagai jenjang sekolah."""
    found = _used(db, ids, (SchoolClass.level_id,))
    if ids:
        found |= set(db.scalars(select(EducationLevel.id).join(School, School.level == EducationLevel.code)
                                .where(EducationLevel.id.in_(ids))))
    return found


def used_classes(db: Session, ids: list) -> set:
    return _used(db, ids, (ClassStudent.class_id, ClassTeacher.class_id))  # termasuk riwayat


def used_users(db: Session, ids: list) -> set:
    """Pernah masuk, ada di kelas, terhubung orang tua/anak, atau pernah mengisi data."""
    found = _used(db, ids, (LoginSession.user_id, ClassStudent.user_id, ClassTeacher.user_id, ParentChild.parent_id,
                            ParentChild.student_id, Consent.student_id, Consent.by_id, ResetCode.created_by,
                            FoundationTransfer.from_by, FoundationTransfer.to_by))
    for table in (User, Foundation, School, SchoolClass, EducationLevel, SchoolSettings, FoundationTransfer,
                  StudentProfile):
        for column in (table.created_by, table.updated_by):
            if ids:
                query = select(column).where(column.in_(ids))
                if table is User:
                    query = query.where(column != User.id)
                found |= set(db.scalars(query))
    return found
