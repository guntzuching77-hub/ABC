"""HRD-02: ukur waktu halaman utama dengan data sebanyak satu yayasan besar.

Hanya berjalan pada database khusus yang namanya berakhiran _perf dan isinya boleh hilang:
  DATABASE_URL=postgresql+psycopg://.../etale_perf alembic upgrade head
  DATABASE_URL=postgresql+psycopg://.../etale_perf python -m scripts.perf
"""
import sys
import time

from sqlalchemy import select, text

from app import config
from app.db import SessionLocal, engine
from app.models import School, User

LIMIT = 2.0  # detik
SCHOOLS, CLASSES, STUDENTS = 20, 12, 30  # 7.200 siswa

FILL = """
CREATE TEMP TABLE sub AS SELECT id, skill, row_number() OVER (ORDER BY code) AS n, count(*) OVER () AS total FROM subcompetencies;
CREATE TEMP TABLE goal AS SELECT DISTINCT ON (o.subcompetency_id) o.id, o.subcompetency_id, s.skill, s.n, s.total
  FROM objectives o JOIN sub s ON s.id = o.subcompetency_id ORDER BY o.subcompetency_id, o.code;
INSERT INTO questions (id, kind, objective_id, difficulty, points, prompt, data, status)
  SELECT gen_random_uuid(), 'true_false', g.id, 1 + k % 10, 1, 'Soal uji ' || k, '{"correct": true}', 'published' FROM goal g, generate_series(1, 100) x(k);
CREATE TEMP TABLE lesson AS SELECT gen_random_uuid() AS id, gen_random_uuid() AS version, g.id AS goal, g.subcompetency_id, g.skill,
  row_number() OVER () AS n, count(*) OVER () AS total FROM goal g, generate_series(1, 8);
INSERT INTO materials (id, owner, status, is_standard, is_promoted) SELECT id, 'platform', 'active', true, false FROM lesson;
INSERT INTO material_versions (id, material_id, number, status, title, objective_id, difficulty, content, price)
  SELECT version, id, 1, 'published', 'Materi uji ' || n, goal, 5, '[{"type": "text","text": "Isi"}]', 0 FROM lesson;
UPDATE materials m SET live_id = l.version FROM lesson l WHERE l.id = m.id;
INSERT INTO schools (id, code, name, foundation_id, status)
  SELECT gen_random_uuid(), 'P' || n, 'Sekolah Uji ' || n, (SELECT id FROM foundations WHERE code = 'CONTOH'), 'active' FROM generate_series(1, :schools) n;
INSERT INTO classes (id, school_id, name, grade, level_id)
  SELECT gen_random_uuid(), s.id, 'Kelas ' || n, 7, (SELECT id FROM education_levels WHERE code = 'SMP') FROM schools s, generate_series(1, :classes) n WHERE s.code LIKE 'P%';
CREATE TEMP TABLE pupil AS SELECT gen_random_uuid() AS id, c.id AS class_id, c.school_id, row_number() OVER () AS n
  FROM classes c, generate_series(1, :students) WHERE c.name LIKE 'Kelas %';
INSERT INTO users (id, name, email, password_hash, status, failed_count) SELECT id, 'Siswa Uji ' || n, 'uji' || n || '@example.test', '-', 'active', 0 FROM pupil;
INSERT INTO user_roles (id, user_id, role, school_id) SELECT gen_random_uuid(), id, 'student', school_id FROM pupil;
INSERT INTO class_students (id, class_id, user_id, started_at) SELECT gen_random_uuid(), class_id, id, now() - interval '200 days' FROM pupil;
INSERT INTO user_roles (id, user_id, role, school_id) SELECT gen_random_uuid(), u.id, r.role, s.id FROM schools s,
  (VALUES ('teacher', 'guru@example.test'), ('principal', 'kepsek@example.test'), ('school_admin', 'admin@example.test')) r(role, email)
  JOIN users u ON u.email = r.email WHERE s.code = 'P1';
INSERT INTO class_teachers (id, class_id, user_id, started_at)
  SELECT gen_random_uuid(), c.id, u.id, now() FROM classes c JOIN schools s ON s.id = c.school_id, users u WHERE s.code = 'P1' AND u.email = 'guru@example.test';
INSERT INTO login_sessions (id, token_hash, user_id, created_at, last_seen_at, expires_at)
  SELECT gen_random_uuid(), md5(id::text || d), id, now() - d * interval '9 days', now() - d * interval '9 days', now() FROM pupil, generate_series(1, 5) d;
CREATE TEMP TABLE work AS SELECT gen_random_uuid() AS id, p.id AS student_id, p.school_id, g.skill, g.id AS goal, g.subcompetency_id,
  now() - d * interval '7 days' AS at, 30 + (p.n * 7 + d * 13) % 70 AS score, d FROM pupil p, generate_series(1, 20) d JOIN goal g ON g.n = 1 + d % g.total;
INSERT INTO attempts (id, mode, skill, student_id, school_id, number, status, sections, started_at, submitted_at, processed_at, scores, state)
  SELECT id, CASE WHEN d % 2 = 0 THEN 'practice' ELSE 'placement' END, skill, student_id, school_id, d, 'submitted', '[]', at, at, at,
  jsonb_build_object(skill, jsonb_build_object('score', score, 'pending', 0)), '{}' FROM work;
INSERT INTO answers (attempt_id, position, section, question_id, subcompetency_id, snapshot, reason, response, seq, saved_at, score)
  SELECT w.id, q.n, 0, q.id, w.subcompetency_id, '{"kind": "true_false","skill": "reading","points": 1,"prompt": "Soal","data": {"correct": true}}', 'uji',
  '{"value": true}', 1, w.at, 1 FROM work w JOIN LATERAL (SELECT id, row_number() OVER () AS n FROM questions WHERE objective_id = w.goal LIMIT 8) q ON true;
INSERT INTO study_items (id, student_id, school_id, material_id, subcompetency_id, status, due_on, late, created_at, opened_at, completed_at)
  SELECT gen_random_uuid(), p.id, p.school_id, l.id, l.subcompetency_id, CASE WHEN l.n % 3 = 0 THEN 'open' ELSE 'done' END, current_date - (l.n % 40)::int + 10,
  l.n % 7 = 0, now() - interval '30 days', now() - interval '20 days', CASE WHEN l.n % 3 = 0 THEN NULL ELSE now() - l.n % 25 * interval '1 day' END
  FROM pupil p JOIN lesson l ON (l.n + p.n) % 5 = 0 AND l.n <= 75;
INSERT INTO learner_states (student_id, subcompetency_id, state, level, level_since, evidence, failures, updated_at)
  SELECT p.id, s.id, CASE WHEN (p.n + s.n) % 4 = 0 THEN 'MASTERED' ELSE 'PRACTICE' END, 5, now(), '{"score": 70, "items": 10}', 0, now() FROM pupil p, sub s;
INSERT INTO config_versions (id, kind, number, values, effective_at, reason) SELECT gen_random_uuid(), 'engine', 1, CAST(:engine AS jsonb), now(), 'uji';
INSERT INTO decisions (id, at, student_id, school_id, subcompetency_id, attempt_id, config_id, rule, reason, evidence, output)
  SELECT gen_random_uuid(), at, student_id, school_id, subcompetency_id, id, (SELECT id FROM config_versions LIMIT 1), 'DDA', 'DDA_STAY', '{}', '{}' FROM work;
INSERT INTO notifications (id, user_id, kind, data, key, created_at)
  SELECT gen_random_uuid(), id, 'result', '{"title": "Uji"}', 'uji:' || d, now() - d * interval '1 day' FROM pupil, generate_series(1, 20) d;
INSERT INTO audit_logs (id, time, actor_id, action, target_id, school_id, result, actor_role)
  SELECT gen_random_uuid(), now() - d * interval '12 hours', id, CASE WHEN d % 3 = 0 THEN 'login' ELSE 'open_material' END, id, school_id, 'ok', 'student'
  FROM pupil, generate_series(1, 70) d;
"""

PAGES = [  # (akun, halaman)
    ("siswa", "/my/learning"), ("siswa", "/my/learning-map"), ("siswa", "/my/progress"), ("siswa", "/my/badges"), ("siswa", "/notifications"),
    ("siswa", "/my/assessments"), ("guru", "/teaching"), ("guru", "/reviews"), ("guru", "/tasks"), ("guru", "/reports/school"), ("guru", "/logs"),
    ("guru", "/library"), ("kepsek", "/teaching"), ("kepsek", "/reports/school"), ("kepsek", "/logs"), ("admin", "/reports/operations"), ("admin", "/users"),
    ("yayasan", "/dashboard"), ("yayasan", "/reports/foundation"), ("yayasan", "/reports/foundation?period=2026"), ("yayasan", "/logs"),
    ("super", "/dashboard"), ("super", "/reports/platform"), ("super", "/reports/platform?period=2026"), ("super", "/logs"), ("super", "/schools"),
    ("super", "/questions"), ("super", "/materials"), ("super", "/calibration/writing")]


def fill():
    from app.adaptive.params import DEFAULTS
    import json
    from scripts.seed import seed
    with SessionLocal() as db:
        seed(db, "password-uji-123")
    values = {"schools": SCHOOLS, "classes": CLASSES, "students": STUDENTS, "engine": json.dumps(DEFAULTS["engine"])}
    with engine.begin() as c:
        for sql in FILL.split(";\n"):
            if sql.strip():
                c.execute(text(sql), {k: v for k, v in values.items() if f":{k}" in sql})
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as c:
        c.execute(text("ANALYZE"))


def main():
    if not config.DATABASE_URL.rsplit("/", 1)[1].endswith("_perf"):
        sys.exit("Hanya untuk database yang namanya berakhiran _perf.")
    with SessionLocal() as db:
        if not db.scalar(select(School.id).where(School.code == "P1")):
            fill()
        school = db.scalar(select(School.id).where(School.code == "P1"))
        student = db.scalar(select(User.email).join(User.roles).where(User.email.like("uji%")).limit(1))
        print({t: db.scalar(text(f"SELECT count(*) FROM {t}")) for t in ("users", "attempts", "answers", "decisions", "study_items", "audit_logs")})
    from scripts.demo import Actor
    mail = {"siswa": student, "guru": "guru@example.test", "kepsek": "kepsek@example.test", "admin": "admin@example.test",
            "yayasan": "foundation@example.test", "super": "superadmin@example.test"}
    actors = {k: Actor(v) for k, v in mail.items()}
    for who in ("guru", "kepsek", "admin"):
        actors[who].call("POST", "/auth/switch-school", {"school_id": str(school)})
    slow = 0
    for who, path in PAGES:
        actors[who].get(path)
        times = []
        for _ in range(3):
            start = time.perf_counter()
            status = actors[who].get(path).status_code
            times.append(time.perf_counter() - start)
        worst = max(times)
        slow += worst > LIMIT or status != 200
        print(f"{'LAMBAT' if worst > LIMIT else 'ok':7}{worst:6.2f} s  {status}  {who:8}{path}")
    for actor in actors.values():
        actor.logout()
    sys.exit(1 if slow else 0)


if __name__ == "__main__":
    main()
