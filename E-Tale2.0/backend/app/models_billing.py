"""Tabel Sprint 6 dan 8: paket, tarif, langganan, tagihan, pembayaran, komisi. Uang disimpan sebagai rupiah bulat."""
import uuid
from datetime import date, datetime

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, Index, LargeBinary, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base
from .models import Stamped, code_column, now, pk, user_fk

SKILLS = ("grammar", "vocabulary", "reading", "listening", "speaking", "writing")
CYCLES = ("monthly", "yearly")


def one_of(column: str, values) -> str:
    return f"{column} IN ({','.join(repr(v) for v in values)})"


def money(**kw):
    return mapped_column(BigInteger, **kw)


def moment(**kw):
    return mapped_column(DateTime(timezone=True), **kw)


def person():
    return mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class Plan(Stamped, Base):
    __tablename__ = "plans"
    TRACKED = ("name", "status", "description", "quota")
    id: Mapped[uuid.UUID] = pk()
    code: Mapped[str] = mapped_column(String(30), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(String(500))
    quota: Mapped[int | None]  # kosong = tanpa batas
    status: Mapped[str] = mapped_column(String(10), default="active")


class PriceRate(Stamped, Base):
    """Harga per akun per bulan (subscription) atau per siswa per bulan (learning). Harga tidak ditimpa:
    tarif lama diberi tanggal akhir dan tarif baru ditambahkan, jadi riwayatnya tetap ada."""
    __tablename__ = "price_rates"
    __table_args__ = (
        CheckConstraint("(kind = 'subscription' AND plan_id IS NOT NULL AND item IS NULL) OR "
                        "(kind = 'learning' AND plan_id IS NULL AND item IS NOT NULL)", name="rate_kind"),
        CheckConstraint(one_of("cycle", CYCLES), name="rate_cycle"),
        CheckConstraint("price >= 0 AND min_count >= 1 AND (valid_to IS NULL OR valid_to >= valid_from)",
                        name="rate_values"),
    )
    TRACKED = ("valid_to",)
    id: Mapped[uuid.UUID] = pk()
    kind: Mapped[str] = mapped_column(String(12))
    plan_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("plans.id"), index=True)
    item: Mapped[str | None] = mapped_column(String(20))  # complete, atau satu skill
    cycle: Mapped[str] = mapped_column(String(10))
    area: Mapped[str | None] = mapped_column(String(80))   # kota atau provinsi; kosong = semua
    level: Mapped[str | None] = mapped_column(String(10))  # kode jenjang sekolah; kosong = semua
    min_count: Mapped[int] = mapped_column(default=1)      # berlaku mulai jumlah akun/siswa ini
    price: Mapped[int] = money()
    valid_from: Mapped[date]
    valid_to: Mapped[date | None]


class Promo(Stamped, Base):
    __tablename__ = "promos"
    __table_args__ = (
        CheckConstraint(one_of("applies_to", ("subscription", "learning")), name="promo_target"),
        CheckConstraint("value > 0 AND (kind <> 'percent' OR value <= 100) AND (kind <> 'months' OR cycle = 'yearly')",
                        name="promo_value"),
        CheckConstraint(one_of("kind", ("percent", "amount", "months")), name="promo_kind"),
        CheckConstraint("valid_to >= valid_from", name="promo_dates"),
    )
    TRACKED = ("name", "status", "value", "valid_from", "valid_to")
    id: Mapped[uuid.UUID] = pk()
    code: Mapped[str] = mapped_column(String(30), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    applies_to: Mapped[str] = mapped_column(String(12))
    kind: Mapped[str] = mapped_column(String(10))  # percent | amount | months (bonus bulan, hanya tahunan)
    value: Mapped[int] = money()
    cycle: Mapped[str | None] = mapped_column(String(10))
    area: Mapped[str | None] = mapped_column(String(80))
    level: Mapped[str | None] = mapped_column(String(10))
    valid_from: Mapped[date]
    valid_to: Mapped[date]
    status: Mapped[str] = mapped_column(String(10), default="active")


class BillingSettings(Stamped, Base):
    """Satu baris: rekening tujuan transfer dan lama jatuh tempo."""
    __tablename__ = "billing_settings"
    FIELDS = ("bank_name", "bank_account", "bank_holder", "due_days")
    TRACKED = FIELDS
    id: Mapped[int] = mapped_column(primary_key=True, default=1)
    bank_name: Mapped[str | None] = mapped_column(String(80))
    bank_account: Mapped[str | None] = mapped_column(String(40))
    bank_holder: Mapped[str | None] = mapped_column(String(120))
    due_days: Mapped[int] = mapped_column(default=14)


class LicenseSpan(Base):
    """Kapan sebuah akun aktif dengan role tertentu. Diisi oleh trigger database, bukan oleh kode aplikasi,
    supaya setiap jalan (form, import, pindah sekolah, nonaktif) ikut terhitung."""
    __tablename__ = "license_spans"
    __table_args__ = (
        Index("uq_open_span", "user_id", "role", "school_id", "foundation_id", unique=True,
              postgresql_where=text("ended_at IS NULL"), postgresql_nulls_not_distinct=True),
    )
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4,
                                          server_default=text("gen_random_uuid()"))
    user_id: Mapped[uuid.UUID] = user_fk(index=True)
    role: Mapped[str] = mapped_column(String(20))
    school_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("schools.id"), index=True)
    foundation_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("foundations.id"), index=True)
    started_at: Mapped[datetime] = moment()
    ended_at: Mapped[datetime | None] = moment()


class Subscription(Stamped, Base):
    """Langganan sebuah sekolah, atau sebuah yayasan (tagihan gabungan untuk sekolah yang tidak punya langganan sendiri)."""
    __tablename__ = "subscriptions"
    __table_args__ = (
        CheckConstraint("(school_id IS NULL) <> (foundation_id IS NULL)", name="subscription_holder"),
        CheckConstraint(one_of("cycle", CYCLES), name="subscription_cycle"),
        CheckConstraint(one_of("students_paid_by", ("holder", "parent")), name="subscription_students"),
        Index("uq_school_subscription", "school_id", unique=True, postgresql_where=text("status = 'active'")),
        Index("uq_foundation_subscription", "foundation_id", unique=True, postgresql_where=text("status = 'active'")),
    )
    TRACKED = ("plan_id", "cycle", "quota", "students_paid_by", "status", "ended_on")
    id: Mapped[uuid.UUID] = pk()
    code: Mapped[str] = code_column("subscription_code_seq", "SUB", 4)
    school_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("schools.id"), index=True)
    foundation_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("foundations.id"), index=True)
    plan_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("plans.id"))
    cycle: Mapped[str] = mapped_column(String(10))
    quota: Mapped[int | None]  # kosong = kuota paket
    # parent: siswa membayar biaya belajar yang sudah termasuk akun siswa dan orang tua (PRD 3.2).
    students_paid_by: Mapped[str] = mapped_column(String(10), default="parent")
    started_on: Mapped[date]
    ended_on: Mapped[date | None]
    status: Mapped[str] = mapped_column(String(10), default="active")
    plan: Mapped[Plan] = relationship(lazy="joined", innerjoin=True)


class Invoice(Stamped, Base):
    __tablename__ = "invoices"
    __table_args__ = (
        CheckConstraint(one_of("kind", ("subscription", "license", "student")), name="invoice_kind"),
        CheckConstraint(one_of("status", ("open", "paid", "void")), name="invoice_status"),
        CheckConstraint("total >= 0 AND discount >= 0", name="invoice_total"),
        CheckConstraint("(kind = 'student') = (student_id IS NOT NULL)", name="invoice_student"),
        CheckConstraint("(kind = 'subscription') = (subscription_id IS NOT NULL)", name="invoice_subscription"),
        # Tagihan periode yang sama tidak bisa terbit dua kali, walaupun tombolnya ditekan bersamaan.
        Index("uq_invoice_subscription", "subscription_id", "period_start", unique=True,
              postgresql_where=text("status <> 'void' AND kind = 'subscription'")),
        Index("uq_invoice_license", "school_id", "period_start", unique=True,
              postgresql_where=text("status <> 'void' AND kind = 'license'")),
        Index("uq_invoice_student", "student_id", "school_id", "period_start", unique=True,
              postgresql_where=text("status <> 'void' AND kind = 'student'")),
        Index("ix_invoice_open", "kind", "due_on", postgresql_where=text("status = 'open'")),
    )
    TRACKED = ("status", "due_on")
    id: Mapped[uuid.UUID] = pk()
    code: Mapped[str] = code_column("invoice_code_seq", "INV", 6)
    kind: Mapped[str] = mapped_column(String(12))
    subscription_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("subscriptions.id"))
    school_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("schools.id"), index=True)
    foundation_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("foundations.id"), index=True)
    student_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), index=True)
    period_start: Mapped[date]
    period_end: Mapped[date]
    issued_on: Mapped[date]
    due_on: Mapped[date]
    subtotal: Mapped[int] = money()
    discount: Mapped[int] = money(default=0)
    total: Mapped[int] = money()
    promo_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("promos.id"))
    status: Mapped[str] = mapped_column(String(10), default="open")
    paid_at: Mapped[datetime | None] = moment()
    void_reason: Mapped[str | None] = mapped_column(String(255))
    items: Mapped[list["InvoiceItem"]] = relationship(cascade="all, delete-orphan", order_by="InvoiceItem.position")
    payments: Mapped[list["Payment"]] = relationship(order_by="Payment.created_at")


class InvoiceItem(Base):
    __tablename__ = "invoice_items"
    id: Mapped[uuid.UUID] = pk()
    invoice_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("invoices.id", ondelete="CASCADE"), index=True)
    position: Mapped[int]
    # role akun | fee | material | license | adjustment
    kind: Mapped[str] = mapped_column(String(20))
    school_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("schools.id"), index=True)
    ref_id: Mapped[uuid.UUID | None] = mapped_column(index=True)  # materi atau produk
    label: Mapped[str] = mapped_column(String(200))  # nama saat tagihan terbit, tidak ikut berubah
    quantity: Mapped[int]            # jumlah akun atau siswa
    days: Mapped[int | None]         # jumlah hari aktif semua akun
    period_days: Mapped[int | None]  # pembagi prorata
    unit_price: Mapped[int] = money()
    amount: Mapped[int] = money()


class Payment(Stamped, Base):
    __tablename__ = "payments"
    __table_args__ = (CheckConstraint("amount > 0", name="payment_amount"),
                      CheckConstraint(one_of("status", ("pending", "verified", "rejected")), name="payment_status"))
    TRACKED = ("status",)
    id: Mapped[uuid.UUID] = pk()
    code: Mapped[str] = code_column("payment_code_seq", "PAY", 6)
    invoice_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("invoices.id"), index=True)
    amount: Mapped[int] = money()
    paid_on: Mapped[date]
    reference: Mapped[str | None] = mapped_column(String(120))
    status: Mapped[str] = mapped_column(String(10), default="pending")
    reject_reason: Mapped[str | None] = mapped_column(String(255))
    checked_at: Mapped[datetime | None] = moment()
    checked_by: Mapped[uuid.UUID | None] = person()
    proof: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    proof_type: Mapped[str | None] = mapped_column(String(20))


class CommissionRule(Stamped, Base):
    """FEE-01. Aturan terbaru yang sudah berlaku dipakai; yang lama disimpan sebagai riwayat."""
    __tablename__ = "commission_rules"
    __table_args__ = (
        UniqueConstraint("kind", "valid_from"),
        CheckConstraint(one_of("kind", ("learning", "material")), name="commission_kind"),
        CheckConstraint("system_pct >= 0 AND school_pct >= 0 AND system_pct + school_pct <= 100 "
                        "AND (kind = 'material' OR system_pct + school_pct = 100)", name="commission_pct"),
    )
    TRACKED = ("system_pct", "school_pct")
    id: Mapped[uuid.UUID] = pk()
    kind: Mapped[str] = mapped_column(String(10))
    system_pct: Mapped[int]
    school_pct: Mapped[int]  # sisanya milik Pembuat Materi
    valid_from: Mapped[date]


class Payout(Stamped, Base):
    __tablename__ = "payouts"
    __table_args__ = (CheckConstraint("(creator_id IS NULL) <> (school_id IS NULL)", name="payout_party"),
                      CheckConstraint(one_of("status", ("pending", "paid", "cancelled")), name="payout_status"))
    TRACKED = ("status",)
    id: Mapped[uuid.UUID] = pk()
    code: Mapped[str] = code_column("payout_code_seq", "OUT", 5)
    creator_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), index=True)
    school_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("schools.id"), index=True)
    amount: Mapped[int] = money()
    status: Mapped[str] = mapped_column(String(10), default="pending")
    paid_on: Mapped[date | None]
    reference: Mapped[str | None] = mapped_column(String(120))


class Earning(Base):
    """Bagian sistem, sekolah, dan pembuat dari satu baris tagihan siswa."""
    __tablename__ = "earnings"
    __table_args__ = (UniqueConstraint("item_id", "party"),
                      CheckConstraint(one_of("party", ("system", "school", "creator")), name="earning_party"))
    id: Mapped[uuid.UUID] = pk()
    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("invoice_items.id", ondelete="CASCADE"))
    invoice_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("invoices.id", ondelete="CASCADE"), index=True)
    period: Mapped[date]
    party: Mapped[str] = mapped_column(String(10))
    school_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("schools.id"), index=True)
    creator_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), index=True)
    material_id: Mapped[uuid.UUID | None] = mapped_column(index=True)
    pct: Mapped[int]
    base: Mapped[int] = money()
    amount: Mapped[int] = money()
    payout_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("payouts.id", ondelete="SET NULL"), index=True)
    created_at: Mapped[datetime] = moment(default=now)
