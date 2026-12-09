from __future__ import annotations

import json
import sqlite3
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from rbi_descriptive_coach.config import database_path
from rbi_descriptive_coach.models import EvaluationResult, GeneratedQuestion


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Repository:
    def __init__(self, path: Path | None = None):
        self.path = path or database_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        return conn

    def initialize(self) -> None:
        with self.connect() as conn:
            conn.executescript(
                """
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS questions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    paper TEXT NOT NULL,
                    topic TEXT NOT NULL,
                    question_type TEXT NOT NULL,
                    marks INTEGER NOT NULL,
                    difficulty TEXT NOT NULL,
                    question_text TEXT NOT NULL,
                    expected_points_json TEXT NOT NULL,
                    examiner_focus_json TEXT NOT NULL,
                    suggested_time_minutes INTEGER NOT NULL,
                    suggested_word_range TEXT NOT NULL,
                    source TEXT NOT NULL DEFAULT 'gemini',
                    is_daily INTEGER NOT NULL DEFAULT 0,
                    generation_date TEXT,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS attempts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    question_id INTEGER NOT NULL REFERENCES questions(id),
                    answer_text TEXT NOT NULL DEFAULT '',
                    mode TEXT NOT NULL,
                    status TEXT NOT NULL,
                    started_at TEXT NOT NULL,
                    submitted_at TEXT,
                    time_taken_seconds INTEGER,
                    word_count INTEGER,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS evaluations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    attempt_id INTEGER NOT NULL UNIQUE REFERENCES attempts(id),
                    total_score REAL NOT NULL,
                    max_score REAL NOT NULL,
                    performance_band TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    section_scores_json TEXT NOT NULL,
                    strengths_json TEXT NOT NULL,
                    weaknesses_json TEXT NOT NULL,
                    model_answer TEXT NOT NULL,
                    improved_answer TEXT NOT NULL,
                    missing_elements_json TEXT NOT NULL,
                    examiner_tips_json TEXT NOT NULL,
                    evaluator_model TEXT NOT NULL,
                    raw_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS improvement_spans (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    evaluation_id INTEGER NOT NULL REFERENCES evaluations(id) ON DELETE CASCADE,
                    exact_text TEXT NOT NULL,
                    start_index INTEGER,
                    end_index INTEGER,
                    issue_type TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    problem TEXT NOT NULL,
                    suggestion TEXT NOT NULL,
                    rewrite TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                """
            )
            self._ensure_column(conn, "questions", "exam", "TEXT NOT NULL DEFAULT 'RBI Grade B'")

    @staticmethod
    def _ensure_column(conn: sqlite3.Connection, table: str, column: str, declaration: str) -> None:
        existing = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
        if column not in existing:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {declaration}")

    def set_setting(self, key: str, value: str) -> None:
        with self.connect() as conn:
            conn.execute(
                "INSERT INTO settings(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, value),
            )

    def get_setting(self, key: str, default: str | None = None) -> str | None:
        with self.connect() as conn:
            row = conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default

    def save_question(self, question: GeneratedQuestion, *, is_daily: bool = False, generation_date: str | None = None) -> int:
        now = utc_now()
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO questions(
                    paper, topic, question_type, marks, difficulty, question_text,
                    expected_points_json, examiner_focus_json, suggested_time_minutes,
                    suggested_word_range, source, is_daily, generation_date, created_at, exam
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    question.paper,
                    question.topic,
                    question.question_type,
                    question.marks,
                    question.difficulty,
                    question.question,
                    json.dumps(question.expected_points),
                    json.dumps(question.examiner_focus),
                    question.suggested_time_minutes,
                    question.suggested_word_range,
                    "gemini",
                    int(is_daily),
                    generation_date,
                    now,
                    question.exam,
                ),
            )
            return int(cur.lastrowid)

    def row_to_question(self, row: sqlite3.Row) -> GeneratedQuestion:
        return GeneratedQuestion(
            question=row["question_text"],
            exam=row["exam"] if "exam" in row.keys() else "RBI Grade B",
            paper=row["paper"],
            topic=row["topic"],
            question_type=row["question_type"],
            marks=row["marks"],
            difficulty=row["difficulty"],
            expected_points=json.loads(row["expected_points_json"]),
            examiner_focus=json.loads(row["examiner_focus_json"]),
            suggested_time_minutes=row["suggested_time_minutes"],
            suggested_word_range=row["suggested_word_range"],
        )

    def get_question(self, question_id: int) -> tuple[int, GeneratedQuestion] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM questions WHERE id=?", (question_id,)).fetchone()
        return (int(row["id"]), self.row_to_question(row)) if row else None

    def get_daily_question(self, generation_date: str, exam: str, paper: str) -> tuple[int, GeneratedQuestion] | None:
        """Return the cached daily question for this exam+paper, if one was already generated today."""
        with self.connect() as conn:
            row = conn.execute(
                """
                SELECT * FROM questions
                WHERE is_daily=1 AND generation_date=? AND exam=? AND paper=?
                ORDER BY id DESC LIMIT 1
                """,
                (generation_date, exam, paper),
            ).fetchone()
        return (int(row["id"]), self.row_to_question(row)) if row else None

    def list_questions(self, limit: int = 200) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM questions ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(row) for row in rows]

    def create_attempt(self, question_id: int, mode: str) -> int:
        now = utc_now()
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO attempts(question_id, answer_text, mode, status, started_at, created_at, updated_at)
                VALUES (?, '', ?, 'draft', ?, ?, ?)
                """,
                (question_id, mode, now, now, now),
            )
            return int(cur.lastrowid)

    def update_attempt_text(self, attempt_id: int, answer_text: str) -> None:
        word_count = len(answer_text.split())
        with self.connect() as conn:
            conn.execute(
                "UPDATE attempts SET answer_text=?, word_count=?, updated_at=? WHERE id=?",
                (answer_text, word_count, utc_now(), attempt_id),
            )

    def submit_attempt(self, attempt_id: int, answer_text: str, time_taken_seconds: int | None) -> None:
        now = utc_now()
        word_count = len(answer_text.split())
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE attempts
                SET answer_text=?, status='submitted', submitted_at=?, time_taken_seconds=?, word_count=?, updated_at=?
                WHERE id=?
                """,
                (answer_text, now, time_taken_seconds, word_count, now, attempt_id),
            )

    def get_attempt(self, attempt_id: int) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM attempts WHERE id=?", (attempt_id,)).fetchone()
        return dict(row) if row else None

    def save_evaluation(self, attempt_id: int, result: EvaluationResult, evaluator_model: str) -> int:
        now = utc_now()
        raw = result.model_dump(mode="json")
        payload = (
            attempt_id,
            result.total_score,
            result.max_score,
            result.performance_band,
            result.summary,
            json.dumps([s.model_dump(mode="json") for s in result.section_scores]),
            json.dumps(result.strengths),
            json.dumps(result.weaknesses),
            result.model_answer,
            result.improved_answer,
            json.dumps(result.missing_elements),
            json.dumps(result.examiner_tips),
            evaluator_model,
            json.dumps(raw),
            now,
        )
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO evaluations(
                    attempt_id,total_score,max_score,performance_band,summary,section_scores_json,
                    strengths_json,weaknesses_json,model_answer,improved_answer,missing_elements_json,
                    examiner_tips_json,evaluator_model,raw_json,created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(attempt_id) DO UPDATE SET
                    total_score=excluded.total_score,
                    max_score=excluded.max_score,
                    performance_band=excluded.performance_band,
                    summary=excluded.summary,
                    section_scores_json=excluded.section_scores_json,
                    strengths_json=excluded.strengths_json,
                    weaknesses_json=excluded.weaknesses_json,
                    model_answer=excluded.model_answer,
                    improved_answer=excluded.improved_answer,
                    missing_elements_json=excluded.missing_elements_json,
                    examiner_tips_json=excluded.examiner_tips_json,
                    evaluator_model=excluded.evaluator_model,
                    raw_json=excluded.raw_json,
                    created_at=excluded.created_at
                """,
                payload,
            )
            row = conn.execute("SELECT id FROM evaluations WHERE attempt_id=?", (attempt_id,)).fetchone()
            evaluation_id = int(row["id"])
            conn.execute("DELETE FROM improvement_spans WHERE evaluation_id=?", (evaluation_id,))
            conn.executemany(
                """
                INSERT INTO improvement_spans(
                    evaluation_id, exact_text, start_index, end_index, issue_type,
                    severity, problem, suggestion, rewrite
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        evaluation_id,
                        span.exact_text,
                        span.start_index,
                        span.end_index,
                        span.issue_type,
                        span.severity,
                        span.problem,
                        span.suggestion,
                        span.rewrite,
                    )
                    for span in result.improvement_spans
                ],
            )
            conn.execute("UPDATE attempts SET status='evaluated', updated_at=? WHERE id=?", (now, attempt_id))
            return evaluation_id

    def get_evaluation_for_attempt(self, attempt_id: int) -> dict[str, Any] | None:
        with self.connect() as conn:
            evaluation = conn.execute("SELECT * FROM evaluations WHERE attempt_id=?", (attempt_id,)).fetchone()
            if not evaluation:
                return None
            spans = conn.execute(
                "SELECT * FROM improvement_spans WHERE evaluation_id=? ORDER BY id",
                (evaluation["id"],),
            ).fetchall()
        data = dict(evaluation)
        data["spans"] = [dict(row) for row in spans]
        return data

    def list_attempt_summaries(self, limit: int = 300) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT a.id AS attempt_id, q.id AS question_id, q.exam, q.paper, q.topic, q.question_type,
                       q.marks, q.question_text, a.submitted_at, e.total_score, e.max_score,
                       e.performance_band, a.word_count, a.time_taken_seconds
                FROM attempts a
                JOIN questions q ON q.id=a.question_id
                LEFT JOIN evaluations e ON e.attempt_id=a.id
                WHERE a.status IN ('submitted','evaluated')
                ORDER BY COALESCE(a.submitted_at, a.updated_at) DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def progress_stats(self) -> dict[str, Any]:
        with self.connect() as conn:
            total = conn.execute("SELECT COUNT(*) c FROM attempts WHERE status='evaluated'").fetchone()["c"]
            avg = conn.execute(
                "SELECT AVG(100.0 * e.total_score / NULLIF(e.max_score,0)) value FROM evaluations e"
            ).fetchone()["value"]
            paper_rows = conn.execute(
                """
                SELECT q.paper, AVG(100.0 * e.total_score / NULLIF(e.max_score,0)) avg_score, COUNT(*) attempts
                FROM evaluations e
                JOIN attempts a ON a.id=e.attempt_id
                JOIN questions q ON q.id=a.question_id
                GROUP BY q.paper ORDER BY avg_score DESC
                """
            ).fetchall()
            exam_rows = conn.execute(
                """
                SELECT q.exam, AVG(100.0 * e.total_score / NULLIF(e.max_score,0)) avg_score, COUNT(*) attempts
                FROM evaluations e
                JOIN attempts a ON a.id=e.attempt_id
                JOIN questions q ON q.id=a.question_id
                GROUP BY q.exam ORDER BY avg_score DESC
                """
            ).fetchall()
            topic_rows = conn.execute(
                """
                SELECT q.topic, AVG(100.0 * e.total_score / NULLIF(e.max_score,0)) avg_score, COUNT(*) attempts
                FROM evaluations e
                JOIN attempts a ON a.id=e.attempt_id
                JOIN questions q ON q.id=a.question_id
                GROUP BY q.topic ORDER BY avg_score ASC
                """
            ).fetchall()
            recent = conn.execute(
                """
                SELECT a.submitted_at, 100.0 * e.total_score / NULLIF(e.max_score,0) percent
                FROM evaluations e JOIN attempts a ON a.id=e.attempt_id
                WHERE a.submitted_at IS NOT NULL
                ORDER BY a.submitted_at DESC LIMIT 10
                """
            ).fetchall()
            weakness_rows = conn.execute(
                "SELECT weaknesses_json FROM evaluations ORDER BY created_at DESC LIMIT 25"
            ).fetchall()
        weakness_counter: Counter[str] = Counter()
        for row in weakness_rows:
            try:
                weakness_counter.update(item for item in json.loads(row["weaknesses_json"]) if item)
            except Exception:
                continue
        return {
            "evaluated_attempts": total,
            "average_percent": round(avg, 1) if avg is not None else None,
            "by_paper": [dict(row) for row in paper_rows],
            "by_exam": [dict(row) for row in exam_rows],
            "by_topic": [dict(row) for row in topic_rows],
            "recent_scores": [dict(row) for row in reversed(recent)],
            "common_weaknesses": [
                {"weakness": weakness, "count": count}
                for weakness, count in weakness_counter.most_common(5)
            ],
        }
