"""Isi CONTOH untuk Sprint 11 sampai 17: bank soal tes awal, siswa tambahan, hasil belajar, essay, tugas materi, dan pesan.

Jalankan setelah scripts.demo: python -m scripts.demo_learning. Tidak mengganti password dan aman dijalankan berulang."""
import sys
import uuid

from sqlalchemy import select, update

from app import config
from app.db import SessionLocal
from app.models import ClassStudent, SchoolClass, User
from app.models_content import Answer, Assessment, Attempt, Question
from app.models_learning import LearningTask

from .demo import Actor, assessment, classroom, objectives


def mc(prompt: str, right: str, *others: str) -> tuple:
    options = sorted([right, *others])
    return "multiple_choice", prompt, {"options": options, "correct": options.index(right)}


def tf(prompt: str, correct: bool) -> tuple:
    return "true_false", prompt, {"correct": correct}


def fill(prompt: str, *answers: str) -> tuple:
    return "fill", prompt, {"blanks": [list(answers)]}


# Dari mudah ke sulit; tingkat kesulitannya dibagi rata dari 1 sampai 10.
GRAMMAR = [
    mc("I ___ a student.", "am", "is", "are"), mc("They ___ my friends.", "are", "is", "am"),
    mc("She ___ milk every morning.", "drinks", "drink", "drinking"), fill("We ___ (play) football on Sundays.", "play"),
    mc("Look! The baby ___.", "is sleeping", "sleeps", "sleep"), fill("He ___ (go) to school yesterday.", "went"),
    mc("___ you like coffee?", "Do", "Does", "Are"), mc("This bag is ___ than that one.", "heavier", "heavy", "heaviest"),
    mc("There isn't ___ sugar left.", "any", "some", "many"), fill("I have ___ (see) that film twice.", "seen"),
    mc("She has lived here ___ 2020.", "since", "for", "from"), mc("If it rains, we ___ at home.", "will stay", "stayed", "would stay"),
    mc("The letter ___ yesterday.", "was sent", "sent", "is sent"), mc("If I ___ rich, I would travel the world.", "were", "am", "will be"),
    mc("He asked me where I ___.", "lived", "do live", "am living there"), mc("By the time we arrived, the film ___.", "had started", "has started", "starts"),
    mc("I wish I ___ harder last year.", "had studied", "studied", "have studied"), mc("Hardly ___ home when it started to rain.", "had I got", "I had got", "did I got"),
    mc("She suggested that he ___ a doctor.", "see", "sees", "seeing"), mc("Not only ___ late, but he also forgot the tickets.", "was he", "he was", "he is"),
]
READING = [
    mc("\"My name is Rina. I am eleven.\" How old is Rina?", "Eleven", "Ten", "Twelve"), tf("\"Budi has a red bicycle.\" Budi's bicycle is red.", True),
    mc("\"The shop opens at 9 and closes at 5.\" When does the shop close?", "At 5", "At 9", "At 7"), tf("\"Sari likes tea but not coffee.\" Sari likes coffee.", False),
    mc("\"Dani missed the bus, so he walked to school.\" Why did Dani walk?", "He missed the bus", "He likes walking", "The school is near"),
    tf("\"All tickets were sold before noon.\" You could buy a ticket at 1 p.m.", False),
    mc("\"Mina took an umbrella because the sky was dark.\" What did Mina expect?", "Rain", "Snow", "Sunshine"),
    mc("\"Although he was tired, Andi finished his homework.\" What is true?", "Andi was tired but he finished", "Andi was too tired to finish", "Andi had no homework"),
    tf("\"Few students passed the test.\" Most students passed the test.", False),
    mc("\"The museum is free on Mondays; other days cost Rp20,000.\" How much is a Tuesday visit?", "Rp20,000", "It is free", "Rp10,000"),
    mc("\"Lina rarely eats meat.\" How often does Lina eat meat?", "Almost never", "Every day", "Often"),
    mc("\"The river is no longer safe for swimming.\" What does this mean?", "It used to be safe", "It was never safe", "It is safe now"),
    tf("\"Unless you register, you cannot join.\" You need to register to join.", True),
    mc("\"Sales rose sharply before levelling off.\" What happened last?", "Sales stayed steady", "Sales rose quickly", "Sales fell"),
    mc("\"The plan was abandoned due to a lack of funds.\" Why did it stop?", "There was not enough money", "Nobody liked it", "It was finished"),
    tf("\"The new law applies to adults only, with no exceptions.\" A child must follow this law.", False),
    mc("\"Her remark was meant as a joke, but it fell flat.\" How did people react?", "They did not find it funny", "They laughed loudly", "They got lost"),
    mc("\"Critics were far from unanimous in their praise.\" What is true?", "Critics had different opinions", "All critics liked it", "No critic wrote about it"),
    tf("\"The results, while encouraging, are by no means conclusive.\" The results prove the idea completely.", False),
    mc("\"The author's optimism is tempered by caution.\" The author is ...", "hopeful but careful", "completely hopeless", "careless"),
]


# Nama karangan; setiap SKIP soal ke-SKIP dikosongkan, jadi hasil tiap siswa berbeda.
EXTRA = [("Alya Contoh", "siswa.1@example.test", 9), ("Bagas Contoh", "siswa.2@example.test", 5), ("Citra Contoh", "siswa.3@example.test", 4),
         ("Dimas Contoh", "siswa.4@example.test", 3), ("Eka Contoh", "siswa.5@example.test", 2), ("Farah Contoh", "siswa.6@example.test", 6)]
ESSAYS = ["I wake up at six. I take a shower and eat breakfast with my mother. Then I go to school by bus. I like the morning because it is quiet.",
          "Every morning I get up at five. First I help my father. After that I wash my face and I eat rice. I go to school at half past six.",
          "I am wake up at 7. I eating bread. Then I go school with my friend. We is happy.",
          "Yesterday I wake up late so I run to school. My teacher was angry. Today I wake up early and I have time to read a book."]


def bank(admin: Actor, goals: dict[str, str]):
    with SessionLocal() as db:
        known = set(db.scalars(select(Question.prompt)))
    for skill, rows in (("grammar", GRAMMAR), ("reading", READING)):
        for n, (kind, prompt, data) in enumerate(rows):
            if prompt not in known:
                row = admin.call("POST", "/questions", {"kind": kind, "objective_id": goals[skill], "difficulty": n * 10 // len(rows) + 1,
                                                        "prompt": prompt, "data": data})
                admin.call("POST", f"/questions/{row['id']}/submit")


def classmates(office: Actor, room: SchoolClass):
    """Siswa tambahan di kelas contoh. Password acaknya tidak dicatat; admin bisa membuat password sementara."""
    for name, email, _ in EXTRA:
        with SessionLocal() as db:
            user_id = db.scalar(select(User.id).where(User.email == email))
        if not user_id:
            office.call("POST", "/users", {"name": name, "role": "student", "email": email, "school_id": str(room.school_id)})
            with SessionLocal() as db:
                user_id = db.scalar(update(User).where(User.email == email).values(must_change_password=False).returning(User.id))
                db.commit()
        with SessionLocal() as db:
            placed = db.scalar(select(ClassStudent.id).where(ClassStudent.user_id == user_id, ClassStudent.ended_at.is_(None)))
        if not placed:
            office.call("POST", f"/classes/{room.id}/members", {"user_id": str(user_id), "kind": "student"})


def study(student: Actor, mode: str, skill: str, skip: int = 4):
    """Kerjakan satu sesi; tiap soal ke-`skip` dikosongkan supaya hasilnya wajar."""
    answers = {prompt: (kind, data) for kind, prompt, data in GRAMMAR + READING}
    view = student.call("POST", "/adaptive", {"mode": mode, "skill": skill})
    n = 0
    while view["status"] == "in_progress":
        q, response = view["question"], None
        kind, data = answers.get(q["prompt"], (q["kind"], None))
        if data and n % skip != skip - 1:
            response = {"multiple_choice": lambda: {"choice": q["options"].index(data["options"][data["correct"]])},
                        "true_false": lambda: {"value": data["correct"]}, "fill": lambda: {"values": [data["blanks"][0][0]]}}[kind]()
        view = student.call("POST", f"/adaptive/{view['id']}/answer", {"position": q["position"], "response": response})
        n += 1


def exam(student: Actor, assessment_id: uuid.UUID, essay: str, skip: int):
    """Kerjakan assessment kelas sampai terkirim; essay menunggu nilai guru."""
    view = student.call("POST", f"/assessments/{assessment_id}/attempts")
    path = f"/attempts/{view['id']}"
    with SessionLocal() as db:
        rows = db.execute(select(Answer.position, Answer.section, Answer.snapshot).where(Answer.attempt_id == uuid.UUID(view["id"]))
                          .order_by(Answer.position)).all()
    for n in range(len(view["sections"])):
        student.call("POST", f"{path}/sections/{n}/start")
        for place, section, snap in rows:
            data, order = snap["data"], snap.get("order")
            if section != n or (snap["kind"] != "essay" and place % skip == skip - 1):
                continue
            make = {"multiple_choice": lambda: {"choice": order.index(data["correct"])}, "true_false": lambda: {"value": data["correct"]},
                    "fill": lambda: {"values": [b[0] for b in data["blanks"]]}, "essay": lambda: {"text": essay},
                    "match": lambda: {"pairs": [order.index(i) for i in range(len(order))]},
                    "order": lambda: {"order": [order.index(i) for i in range(len(order))]}}.get(snap["kind"])
            if make:
                student.call("PUT", f"{path}/answers/{place}", {"seq": 1, "response": make()})
        student.call("POST", f"{path}/sections/{n}/finish")


def open_test(room: SchoolClass) -> uuid.UUID | None:
    with SessionLocal() as db:
        return db.scalar(select(Assessment.id).where(Assessment.title == "Latihan Unit 1", Assessment.school_id == room.school_id,
                                                     Assessment.status == "open").limit(1))


def activity(teacher: Actor, room: SchoolClass):
    """Hasil belajar tiap siswa contoh. Yang sudah punya hasil dilewati."""
    if not open_test(room):
        assessment(teacher, room.school_id)
    test = open_test(room)
    people = [("siswa.a@example.test", 4), ("siswa.c@example.test", 3)] + [(email, skip) for _, email, skip in EXTRA]
    for n, (email, skip) in enumerate(people):
        student = Actor(email)
        try:
            with SessionLocal() as db:
                done = {tuple(r) for r in db.execute(select(Attempt.mode, Attempt.assessment_id).where(Attempt.student_id == student.user_id))}
            modes = {mode for mode, _ in done}
            if "placement" not in modes:
                study(student, "placement", "reading", skip)
            if "practice" not in modes:
                study(student, "practice", "reading", skip)
            if test and (n == 0 or n % 2) and ("class", test) not in done:  # sebagian belum mengerjakan
                exam(student, test, ESSAYS[n // 2 % len(ESSAYS)], skip)
        finally:
            student.logout()


def demo():
    with SessionLocal() as db:
        teacher_id = db.scalar(select(User.id).where(User.email == "guru@example.test"))
        if db.scalar(select(LearningTask.id).where(LearningTask.teacher_id == teacher_id)):
            return print("Isi contoh belajar sudah ada.")
    room = classroom()
    if not room:
        sys.exit("Guru contoh belum mengajar kelas di Sekolah Contoh. Jalankan scripts.seed dulu.")
    admin, office = Actor("superadmin@example.test"), Actor("admin@example.test")
    teacher, student = Actor("guru@example.test"), Actor("siswa.a@example.test")
    try:
        bank(admin, objectives(admin))
        teacher.call("POST", "/auth/switch-school", {"school_id": str(room.school_id)})
        shelf = teacher.get("/library?size=100").json()["items"]
        if not shelf:
            sys.exit("Materi contoh belum ada. Jalankan scripts.demo dulu.")
        book = next((m for m in shelf if m["source"] == "standard"), shelf[0])
        student.call("PUT", "/my/goals", {"goals": ["school", "fun"], "focus": ["reading", "speaking"], "confidence": {"reading": 3, "speaking": 2}})
        classmates(office, room)
        activity(teacher, room)
        teacher.call("POST", "/tasks", {"material_id": book["id"], "class_id": str(room.id), "note": "Baca sebelum pertemuan berikutnya."})
        teacher.call("POST", "/messages", {"class_id": str(room.id), "body": "Halo semua. Tugas membaca sudah saya kirim, selamat belajar."})
    finally:
        for actor in (admin, office, teacher, student):
            actor.logout()
    print("Isi contoh belajar selesai dibuat.")


if __name__ == "__main__":
    if config.APP_ENV != "local":
        sys.exit("Isi contoh hanya untuk APP_ENV=local")
    demo()
