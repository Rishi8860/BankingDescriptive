from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class PracticeMode(str, Enum):
    TIMED = "timed"
    UNTIMED = "untimed"


class QuestionRequest(BaseModel):
    exam: str = "RBI Grade B"
    paper: str
    topic: str
    question_type: str
    marks: int = Field(ge=5, le=100)
    difficulty: str
    current_affairs: bool = False
    strictness: str = "Standard"


class GeneratedQuestion(BaseModel):
    question: str = Field(min_length=20)
    exam: str = "RBI Grade B"
    paper: str
    topic: str
    question_type: str
    marks: int = Field(ge=5, le=100)
    difficulty: str
    expected_points: list[str] = Field(default_factory=list)
    examiner_focus: list[str] = Field(default_factory=list)
    suggested_time_minutes: int = Field(default=20, ge=1, le=120)
    suggested_word_range: str = "350-600 words"

    @field_validator("expected_points", "examiner_focus")
    @classmethod
    def clean_list(cls, value: list[str]) -> list[str]:
        return [item.strip() for item in value if item and item.strip()]


class SectionScore(BaseModel):
    name: str
    score: float = Field(ge=0)
    max_score: float = Field(gt=0)
    feedback: str


class ImprovementSpan(BaseModel):
    exact_text: str
    issue_type: str = "improvement"
    severity: Literal["high", "medium", "low", "positive"] = "medium"
    problem: str
    suggestion: str
    rewrite: str = ""
    start_index: int | None = None
    end_index: int | None = None


class EvaluationResult(BaseModel):
    total_score: float = Field(ge=0)
    max_score: float = Field(gt=0)
    performance_band: str
    summary: str
    section_scores: list[SectionScore] = Field(default_factory=list)
    strengths: list[str] = Field(default_factory=list)
    weaknesses: list[str] = Field(default_factory=list)
    improvement_spans: list[ImprovementSpan] = Field(default_factory=list)
    missing_elements: list[str] = Field(default_factory=list)
    examiner_tips: list[str] = Field(default_factory=list)
    model_answer: str
    improved_answer: str = ""

    @field_validator("strengths", "weaknesses", "missing_elements", "examiner_tips")
    @classmethod
    def clean_list(cls, value: list[str]) -> list[str]:
        return [item.strip() for item in value if item and item.strip()]


class EvaluationContext(BaseModel):
    question: GeneratedQuestion
    answer_text: str = Field(min_length=1)
    strictness: str = "Standard"
    time_taken_seconds: int | None = None
    word_count: int | None = None


class AttemptSummary(BaseModel):
    attempt_id: int
    question_id: int
    paper: str
    topic: str
    question_type: str
    marks: int
    question_text: str
    submitted_at: str | None
    total_score: float | None
    max_score: float | None
    performance_band: str | None
    word_count: int | None
    time_taken_seconds: int | None


class MCQQuestion(BaseModel):
    question: str = Field(min_length=10)
    options: list[str] = Field(min_length=4, max_length=4)
    correct_option: Literal["A", "B", "C", "D"]
    explanation: str = ""
    source_excerpt: str = Field(min_length=10)
    source_page: int | None = Field(default=None, ge=1)
    topic: str = "Current Affairs"
    difficulty: str = "Moderate"

    @field_validator("options")
    @classmethod
    def clean_options(cls, value: list[str]) -> list[str]:
        cleaned = [item.strip() for item in value]
        if len(set(cleaned)) != 4 or any(not item for item in cleaned):
            raise ValueError("MCQ must contain four distinct non-empty options")
        return cleaned

    @field_validator("question", "explanation", "source_excerpt", "topic", "difficulty")
    @classmethod
    def clean_text(cls, value: str) -> str:
        return " ".join(value.split()).strip()


class MCQGenerationBatch(BaseModel):
    questions: list[MCQQuestion] = Field(default_factory=list, max_length=25)
