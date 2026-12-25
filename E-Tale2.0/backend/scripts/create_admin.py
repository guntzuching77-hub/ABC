"""Membuat Super Admin pertama di server: python -m scripts.create_admin "Nama" email@domain

Password sementara tampil sekali dan wajib diganti. Segera masuk dan daftarkan aplikasi authenticator."""
import sys

from app.db import SessionLocal
from app.models import AuditLog
from app.routers.users import add_user, contact, taken

if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    with SessionLocal() as db:
        try:
            email, _ = contact(sys.argv[2], None, "super_admin")
        except ValueError:
            sys.exit("Email tidak benar.")
        if taken(db, email, None):
            sys.exit("Email itu sudah dipakai.")
        user, password = add_user(db, sys.argv[1], email, None, {"role": "super_admin"})
        db.add(AuditLog(action="create_user", result="ok", target_id=user.id, detail={"after": {"role": "super_admin", "source": "server"}}))
        db.commit()
    print(f"Super Admin dibuat. Email: {email}  Password sementara: {password}")
