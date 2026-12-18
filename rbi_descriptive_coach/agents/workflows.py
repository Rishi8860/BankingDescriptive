from __future__ import annotations

from typing import Any, TypedDict

from langchain_core.output_parsers import PydanticOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langgraph.graph import END, START, StateGraph

from rbi_descriptive_coach.models import (
    EvaluationContext,
    EvaluationResult,
    GeneratedQuestion,
    MCQGenerationBatch,
    QuestionRequest,
)
from rbi_descriptive_coach.services.gemini import GeminiClientFactory
from rbi_descriptive_coach.services.current_affairs import align_excerpt_to_source
from rbi_descriptive_coach.services.highlighting import align_improvement_spans


class QuestionGraphState(TypedDict, total=False):
    request: QuestionRequest
    brief: str
    question: GeneratedQuestion
    validation_errors: list[str]
    attempts: int
    error: str | None


class EvaluationGraphState(TypedDict, total=False):
    context: EvaluationContext
    rubric: str
    result: EvaluationResult
    validation_errors: list[str]
    attempts: int
    error: str | None


class QuestionGenerationWorkflow:
    """LangGraph workflow for generating validated RBI-style questions."""

    def __init__(self, client_factory: GeminiClientFactory):
        parser = PydanticOutputParser(pydantic_object=GeneratedQuestion)
        llm = client_factory.create(temperature=0.55, max_tokens=3000)
        prompt = ChatPromptTemplate.from_messages(
            [
                (
                    "system",
                    "You are an expert item writer for Indian competitive banking examinations, covering both "
                    "RBI Grade B Phase II descriptive papers and IBPS/SBI PO descriptive English papers. "
                    "Write original, realistic, exam-worthy questions. They must test conceptual clarity, "
                    "analysis, structure, and ability to connect static syllabus ideas with current relevance. "
                    "Do not mention that you are an AI. Do not include answers.",
                ),
                (
                    "human",
                    "Create one question using this generation brief:\n{brief}\n\n"
                    "Requirements:\n"
                    "- Match the requested exam, paper, topic, question type, marks, and difficulty exactly.\n"
                    "- The question should be self-contained and unambiguous.\n"
                    "- For RBI English précis or comprehension tasks, include the required passage and task instructions inside the question field with clear labels.\n"
                    "- For IBPS/SBI PO 'Formal letter' or 'Informal letter' tasks, state the sender/recipient context, the purpose of the letter, and any details the candidate must include. Do not write the letter yourself.\n"
                    "- For IBPS/SBI PO 'Essay' tasks, phrase it as a clear essay prompt on the given topic.\n"
                    "- It should resemble genuine examination questions, not generic school questions.\n"
                    "- Include 4 to 7 expected points and 3 to 5 examiner focus areas.\n"
                    "- Suggest a realistic completion time and word range.\n"
                    "- If current affairs was requested, frame it in a way that remains answerable even if the candidate knows only broad recent developments; avoid hyper-specific data dependencies.\n\n"
                    "{format_instructions}",
                ),
            ]
        )
        self.chain = prompt | llm | parser
        self.format_instructions = parser.get_format_instructions()
        self.graph = self._build_graph()

    def _prepare(self, state: QuestionGraphState) -> dict[str, Any]:
        request = state["request"]
        current = "Yes" if request.current_affairs else "No"
        brief = (
            f"Examination: {request.exam}\n"
            f"Paper: {request.paper}\n"
            f"Topic: {request.topic}\n"
            f"Question type: {request.question_type}\n"
            f"Marks: {request.marks}\n"
            f"Difficulty: {request.difficulty}\n"
            f"Current-affairs orientation: {current}\n"
            f"Desired candidate skill: produce a structured, well-organized response appropriate for this exam and task type."
        )
        return {"brief": brief, "validation_errors": [], "error": None}

    def _generate(self, state: QuestionGraphState) -> dict[str, Any]:
        attempts = int(state.get("attempts", 0)) + 1
        try:
            question = self.chain.invoke(
                {"brief": state["brief"], "format_instructions": self.format_instructions}
            )
            return {"question": question, "attempts": attempts, "error": None}
        except Exception as exc:  # network and parser errors are retried by the graph
            return {"attempts": attempts, "error": str(exc), "validation_errors": [str(exc)]}

    def _validate(self, state: QuestionGraphState) -> dict[str, Any]:
        if state.get("error"):
            return {"validation_errors": [state["error"] or "Question generation failed."]}

        request = state["request"]
        question = state["question"]
        normalized = question.model_copy(
            update={
                "exam": request.exam,
                "paper": request.paper,
                "topic": request.topic,
                "question_type": request.question_type,
                "marks": request.marks,
                "difficulty": request.difficulty,
            }
        )
        errors: list[str] = []
        if len(normalized.question.strip()) < 40:
            errors.append("Generated question is too short.")
        if len(normalized.expected_points) < 3:
            errors.append("Generated question has too few expected points.")
        if len(normalized.examiner_focus) < 2:
            errors.append("Generated question has too few examiner focus areas.")
        if not normalized.suggested_word_range.strip():
            errors.append("Missing suggested word range.")
        return {"question": normalized, "validation_errors": errors}

    @staticmethod
    def _route_after_validation(state: QuestionGraphState) -> str:
        errors = state.get("validation_errors", [])
        if errors and int(state.get("attempts", 0)) < 2:
            return "retry"
        return "finish"

    def _build_graph(self):
        workflow = StateGraph(QuestionGraphState)
        workflow.add_node("prepare", self._prepare)
        workflow.add_node("generate", self._generate)
        workflow.add_node("validate", self._validate)
        workflow.add_edge(START, "prepare")
        workflow.add_edge("prepare", "generate")
        workflow.add_edge("generate", "validate")
        workflow.add_conditional_edges(
            "validate",
            self._route_after_validation,
            {"retry": "generate", "finish": END},
        )
        return workflow.compile()

    def generate(self, request: QuestionRequest) -> GeneratedQuestion:
        state = self.graph.invoke({"request": request, "attempts": 0})
        errors = state.get("validation_errors", [])
        question = state.get("question")
        if errors or question is None:
            raise RuntimeError("Could not generate a valid question: " + "; ".join(errors or ["unknown error"]))
        return question


class EvaluationWorkflow:
    """LangGraph workflow for examiner-style scoring and aligned inline feedback."""

    def __init__(self, client_factory: GeminiClientFactory):
        parser = PydanticOutputParser(pydantic_object=EvaluationResult)
        llm = client_factory.create(temperature=0.15, max_tokens=8192)
        prompt = ChatPromptTemplate.from_messages(
            [
                (
                    "system",
                    "You are a demanding but fair descriptive-paper examiner for Indian competitive banking "
                    "examinations (RBI Grade B and IBPS/SBI PO). "
                    "Evaluate answers exactly against the requested question and the exam's conventions "
                    "(for letters: format, salutation, tone, and closing; for essays and analytical answers: "
                    "relevance, structure, and conclusions). Reward relevance, conceptual accuracy, "
                    "analysis, current examples, structure, concise expression, and practical conclusions. "
                    "Do not reward irrelevant fact dumping. Be specific, actionable, and evidence-based. "
                    "Return only the parser-compliant JSON object.",
                ),
                (
                    "human",
                    "Evaluate this answer.\n\n"
                    "QUESTION METADATA:\n{question_metadata}\n\n"
                    "EXPECTED POINTS:\n{expected_points}\n\n"
                    "RUBRIC:\n{rubric}\n\n"
                    "EVALUATION STRICTNESS: {strictness}\n\n"
                    "CANDIDATE ANSWER:\n{answer}\n\n"
                    "TIME TAKEN SECONDS: {time_taken}\n"
                    "WORD COUNT: {word_count}\n\n"
                    "Critical output rules:\n"
                    "- total_score must be out of the question's maximum marks, not out of 100.\n"
                    "- section_scores should follow the rubric proportions but be scaled so their maximum scores sum to the question's maximum marks.\n"
                    "- improvement_spans must contain at most 8 items.\n"
                    "- exact_text must be copied verbatim as one contiguous substring from the candidate answer. Never paraphrase exact_text.\n"
                    "- Prefer short spans of 8 to 35 words so they can be highlighted precisely.\n"
                    "- Use severity high for conceptual/relevance errors, medium for missing analysis/vagueness, low for style/grammar, positive for strong lines.\n"
                    "- Include concrete rewrites for weak spans.\n"
                    "- missing_elements should mention important points the candidate omitted.\n"
                    "- examiner_tips must be practical and specific.\n"
                    "- model_answer should be a strong RBI-style answer of appropriate depth, not merely an outline.\n"
                    "- improved_answer should preserve the candidate's intent while improving structure, accuracy, and expression.\n\n"
                    "{format_instructions}",
                ),
            ]
        )
        self.chain = prompt | llm | parser
        self.format_instructions = parser.get_format_instructions()
        self.graph = self._build_graph()

    @staticmethod
    def _rubric_for(context: EvaluationContext) -> str:
        question_type = context.question.question_type.casefold()
        if context.question.exam == "IBPS/SBI PO":
            if "letter" in question_type:
                return (
                    "Format, salutation and closing: 20; content relevance and completeness: 30; "
                    "organization and tone: 20; grammar and language: 20; conciseness: 10. Total 100, scaled to marks."
                )
            return (
                "Relevance and understanding of the topic: 25; organization and structure: 20; "
                "quality of arguments and examples: 25; grammar and vocabulary: 20; conclusion: 10. Total 100, scaled to marks."
            )
        if context.question.paper == "English Writing Skills":
            if "precis" in question_type:
                return (
                    "Identification of central idea: 30; compression and omission of detail: 25; "
                    "clarity and coherence: 20; grammar and expression: 15; suitable title and tone: 10. Total 100, scaled to marks."
                )
            if "comprehension" in question_type:
                return (
                    "Understanding of the passage: 35; accuracy and relevance of response: 25; "
                    "clarity and organization: 20; grammar and expression: 10; concise use of own words: 10. Total 100, scaled to marks."
                )
            return (
                "Relevance and understanding: 25; organization: 20; quality of arguments: 20; "
                "grammar and usage: 15; vocabulary and expression: 10; conclusion: 10. Total 100, scaled to marks."
            )
        return (
            "Relevance and coverage: 20; conceptual accuracy: 20; analytical depth: 20; "
            "examples/data/current linkage: 15; structure and coherence: 10; language and clarity: 10; "
            "conclusion/way forward: 5. Total 100, scaled to marks."
        )

    def _select_rubric(self, state: EvaluationGraphState) -> dict[str, Any]:
        return {"rubric": self._rubric_for(state["context"]), "validation_errors": [], "error": None}

    def _evaluate(self, state: EvaluationGraphState) -> dict[str, Any]:
        attempts = int(state.get("attempts", 0)) + 1
        context = state["context"]
        question = context.question
        question_metadata = (
            f"Exam: {question.exam}\n"
            f"Paper: {question.paper}\n"
            f"Topic: {question.topic}\n"
            f"Question type: {question.question_type}\n"
            f"Marks: {question.marks}\n"
            f"Difficulty: {question.difficulty}\n"
            f"Suggested word range: {question.suggested_word_range}\n"
            f"Question: {question.question}"
        )
        expected_points = "\n".join(f"- {point}" for point in question.expected_points)
        try:
            result = self.chain.invoke(
                {
                    "question_metadata": question_metadata,
                    "expected_points": expected_points or "- Use relevant conceptual and current dimensions.",
                    "rubric": state["rubric"],
                    "strictness": context.strictness,
                    "answer": context.answer_text,
                    "time_taken": context.time_taken_seconds if context.time_taken_seconds is not None else "not recorded",
                    "word_count": context.word_count if context.word_count is not None else len(context.answer_text.split()),
                    "format_instructions": self.format_instructions,
                }
            )
            return {"result": result, "attempts": attempts, "error": None}
        except Exception as exc:
            return {"attempts": attempts, "error": str(exc), "validation_errors": [str(exc)]}

    def _validate(self, state: EvaluationGraphState) -> dict[str, Any]:
        if state.get("error"):
            return {"validation_errors": [state["error"] or "Evaluation failed."]}
        result = state.get("result")
        context = state["context"]
        errors: list[str] = []
        if result is None:
            errors.append("No evaluation result returned.")
        else:
            if not result.summary.strip():
                errors.append("Evaluation summary is empty.")
            if not result.model_answer.strip():
                errors.append("Model answer is empty.")
            if len(result.section_scores) < 3:
                errors.append("Evaluation has too few section scores.")
            if result.total_score < 0 or result.total_score > result.max_score + 0.01 or result.max_score > 100:
                errors.append("Total score is implausible for the question marks.")
        return {"validation_errors": errors}

    @staticmethod
    def _route_after_validation(state: EvaluationGraphState) -> str:
        errors = state.get("validation_errors", [])
        if errors and int(state.get("attempts", 0)) < 2:
            return "retry"
        if errors:
            return "finish"
        return "postprocess"

    def _postprocess(self, state: EvaluationGraphState) -> dict[str, Any]:
        context = state["context"]
        result = state["result"]
        max_marks = float(context.question.marks)

        # If the model accidentally scores out of 100, scale back to the marks available.
        total = float(result.total_score)
        result_max = float(result.max_score)
        if abs(result_max - max_marks) > 0.01 and result_max > 0:
            total = total * (max_marks / result_max)
        total = max(0.0, min(total, max_marks))

        section_scores = result.section_scores
        section_max_total = sum(float(section.max_score) for section in section_scores)
        if section_scores and section_max_total > 0 and abs(section_max_total - max_marks) > 0.5:
            factor = max_marks / section_max_total
            section_scores = [
                section.model_copy(
                    update={
                        "score": round(min(float(section.score) * factor, float(section.max_score) * factor), 2),
                        "max_score": round(float(section.max_score) * factor, 2),
                    }
                )
                for section in section_scores
            ]

        spans = align_improvement_spans(context.answer_text, result.improvement_spans)
        percent = (total / max_marks) * 100 if max_marks else 0
        if percent >= 75:
            band = "excellent"
        elif percent >= 60:
            band = "good"
        elif percent >= 40:
            band = "average"
        else:
            band = "needs significant improvement"

        processed = result.model_copy(
            update={
                "total_score": round(total, 2),
                "max_score": max_marks,
                "performance_band": band,
                "section_scores": section_scores,
                "improvement_spans": spans,
            }
        )
        return {"result": processed, "validation_errors": []}

    def _build_graph(self):
        workflow = StateGraph(EvaluationGraphState)
        workflow.add_node("select_rubric", self._select_rubric)
        workflow.add_node("evaluate", self._evaluate)
        workflow.add_node("validate", self._validate)
        workflow.add_node("postprocess", self._postprocess)
        workflow.add_edge(START, "select_rubric")
        workflow.add_edge("select_rubric", "evaluate")
        workflow.add_edge("evaluate", "validate")
        workflow.add_conditional_edges(
            "validate",
            self._route_after_validation,
            {"retry": "evaluate", "finish": END, "postprocess": "postprocess"},
        )
        workflow.add_edge("postprocess", END)
        return workflow.compile()

    def evaluate(self, context: EvaluationContext) -> EvaluationResult:
        state = self.graph.invoke({"context": context, "attempts": 0})
        errors = state.get("validation_errors", [])
        result = state.get("result")
        if errors or result is None:
            raise RuntimeError("Could not evaluate answer: " + "; ".join(errors or ["unknown error"]))
        return result


class MCQGraphState(TypedDict, total=False):
    month_label: str
    chunks: list[dict[str, object]]
    questions: list
    validation_errors: list[str]
    failed_chunks: list[str]
    progress_callback: Any
    error: str | None


class CurrentAffairsMCQWorkflow:
    """LangGraph workflow that converts extracted current-affairs PDF chunks into MCQs.

    A monthly PDF is usually far larger than a single reliable structured-output
    response. The workflow therefore performs one generation pass over page-aware
    chunks inside a single upload operation, then validates and deduplicates all
    generated questions before returning them.
    """

    def __init__(self, client_factory: GeminiClientFactory):
        parser = PydanticOutputParser(pydantic_object=MCQGenerationBatch)
        llm = client_factory.create(temperature=0.2, max_tokens=12288)
        prompt = ChatPromptTemplate.from_messages(
            [
                (
                    "system",
                    "You are an expert current-affairs MCQ item writer for RBI Grade B, IBPS, and SBI PO exams. "
                    "Create factual, unambiguous, exam-quality multiple-choice questions strictly grounded in the supplied PDF text. "
                    "Do not use outside knowledge. Do not invent facts. Every question must be independently answerable from the source excerpt.",
                ),
                (
                    "human",
                    "Create as many useful MCQs as possible from this current-affairs material for {month_label}, up to 25 questions.\n\n"
                    "PDF CHUNK:\n{chunk_text}\n\n"
                    "Mandatory rules:\n"
                    "- Cover all distinct facts, schemes, reports, indices, appointments, awards, summits, sports, economy/banking updates, dates, numbers, organizations, and places in the chunk.\n"
                    "- Do not create duplicate or near-duplicate questions.\n"
                    "- Each question must have exactly four plausible options labelled implicitly as A, B, C, D in the options array.\n"
                    "- correct_option must be exactly one of A, B, C, D.\n"
                    "- Distractors should be realistic, but only one option can be correct.\n"
                    "- source_excerpt must be copied verbatim from the PDF chunk and contain the evidence needed to verify the answer. Keep it between 15 and 70 words.\n"
                    "- source_page must be the page number shown in the nearest [Page N] marker before the evidence.\n"
                    "- Prefer direct fact-recall and application-style exam questions over trivial wording transformations.\n"
                    "- explanation should be concise and cite the key fact.\n"
                    "- Assign a short topic label such as Economy, Banking, Schemes, Reports, Appointments, Sports, Awards, International, or Miscellaneous.\n"
                    "- If the chunk is repetitive, avoid repeating the same fact in multiple questions.\n\n"
                    "{format_instructions}",
                ),
            ]
        )
        self.chain = prompt | llm | parser
        coverage_prompt = ChatPromptTemplate.from_messages(
            [
                (
                    "system",
                    "You are a strict coverage auditor for banking-exam current-affairs MCQ creation. "
                    "Your only job is to find factual points in the supplied PDF text that are not already covered by existing questions "
                    "and convert those missing points into additional source-grounded MCQs.",
                ),
                (
                    "human",
                    "Month: {month_label}\n\n"
                    "PDF CHUNK:\n{chunk_text}\n\n"
                    "QUESTIONS ALREADY CREATED:\n{existing_questions}\n\n"
                    "Find important facts in the PDF chunk that are NOT covered above. Create additional MCQs only for those missing facts, up to 15 questions. "
                    "If coverage is already complete, return an empty questions array. Follow the same rules: exactly four distinct options, one correct_option, "
                    "verbatim source_excerpt of 15-70 words, nearest source_page, concise explanation, and no duplicates.\n\n"
                    "{format_instructions}",
                ),
            ]
        )
        self.coverage_chain = coverage_prompt | llm | parser
        self.format_instructions = parser.get_format_instructions()
        self.graph = self._build_graph()

    def _prepare(self, state: MCQGraphState) -> dict[str, Any]:
        return {"questions": [], "validation_errors": [], "failed_chunks": [], "error": None}

    def _generate(self, state: MCQGraphState) -> dict[str, Any]:
        generated = []
        failed: list[str] = []
        chunks = state["chunks"]
        for index, chunk in enumerate(chunks, start=1):
            try:
                batch = None
                primary_error: Exception | None = None
                # Retry malformed/truncated structured output once per chunk. Network
                # retries are already handled by the model client; this primarily
                # protects coverage from parser failures.
                for _ in range(2):
                    try:
                        batch = self.chain.invoke(
                            {
                                "month_label": state["month_label"],
                                "chunk_text": chunk["text"],
                                "format_instructions": self.format_instructions,
                            }
                        )
                        break
                    except Exception as exc:
                        primary_error = exc
                if batch is None:
                    raise primary_error or RuntimeError("primary MCQ generation failed")
                generated.extend(batch.questions)
                # Coverage-auditing pass: ask the model to identify facts missed by the
                # first pass and convert only those into additional MCQs. This makes the
                # upload coverage-oriented rather than a single shallow extraction pass.
                existing = "\n".join(f"- {item.question}" for item in batch.questions) or "- none"
                try:
                    supplemental = self.coverage_chain.invoke(
                        {
                            "month_label": state["month_label"],
                            "chunk_text": chunk["text"],
                            "existing_questions": existing,
                            "format_instructions": self.format_instructions,
                        }
                    )
                    generated.extend(supplemental.questions)
                except Exception:
                    # Supplemental coverage is valuable but should not discard the primary batch.
                    pass
                callback = state.get("progress_callback")
                if callback is not None:
                    try:
                        callback(index, len(chunks), len(generated))
                    except Exception:
                        pass
            except Exception as exc:
                failed.append(f"chunk {index}: {exc}")
                callback = state.get("progress_callback")
                if callback is not None:
                    try:
                        callback(index, len(chunks), len(generated))
                    except Exception:
                        pass
        return {"questions": generated, "failed_chunks": failed}

    @staticmethod
    def _normalized_key(text: str) -> str:
        return "".join(ch for ch in text.casefold() if ch.isalnum())

    def _validate(self, state: MCQGraphState) -> dict[str, Any]:
        valid = []
        seen: set[str] = set()
        errors: list[str] = []
        chunk_texts = [str(chunk.get("text", "")) for chunk in state["chunks"]]
        combined_raw = "\n".join(chunk_texts)

        for question in state.get("questions", []):
            key = self._normalized_key(question.question)
            if not key or key in seen:
                continue
            seen.add(key)
            # Re-anchor citations to exact PDF text using punctuation-insensitive
            # word matching. This keeps the source excerpt verifiable even when the
            # model slightly changes punctuation or whitespace while copying it.
            aligned = align_excerpt_to_source(question.source_excerpt, combined_raw)
            if aligned:
                exact_excerpt, detected_page = aligned
                updates = {"source_excerpt": exact_excerpt}
                if detected_page is not None:
                    updates["source_page"] = detected_page
                question = question.model_copy(update=updates)
            valid.append(question)

        if not valid:
            errors.append("No valid MCQs were generated from the PDF.")
        if state.get("failed_chunks") and len(state["failed_chunks"]) == len(state["chunks"]):
            errors.append("All generation chunks failed: " + " | ".join(state["failed_chunks"][:2]))
        return {"questions": valid, "validation_errors": errors}

    def _build_graph(self):
        workflow = StateGraph(MCQGraphState)
        workflow.add_node("prepare", self._prepare)
        workflow.add_node("generate", self._generate)
        workflow.add_node("validate", self._validate)
        workflow.add_edge(START, "prepare")
        workflow.add_edge("prepare", "generate")
        workflow.add_edge("generate", "validate")
        workflow.add_edge("validate", END)
        return workflow.compile()

    def generate(self, month_label: str, chunks: list[dict[str, object]], progress_callback=None) -> list:
        state = self.graph.invoke({"month_label": month_label, "chunks": chunks, "progress_callback": progress_callback})
        errors = state.get("validation_errors", [])
        questions = state.get("questions", [])
        self.failed_chunks = list(state.get("failed_chunks", []))
        self.chunk_count = len(chunks)
        if errors or not questions:
            raise RuntimeError("Could not generate valid MCQs: " + "; ".join(errors or ["unknown error"]))
        return questions


class GeminiCoachService:
    """Facade used by the UI for question generation, evaluation, and key validation."""

    def __init__(self, api_key: str, model: str):
        self.factory = GeminiClientFactory(api_key=api_key, model=model)
        self.model = model

    def generate_question(self, request: QuestionRequest) -> GeneratedQuestion:
        return QuestionGenerationWorkflow(self.factory).generate(request)

    def evaluate_answer(self, context: EvaluationContext) -> EvaluationResult:
        return EvaluationWorkflow(self.factory).evaluate(context)

    def generate_current_affairs_mcqs(self, month_label: str, chunks: list[dict[str, object]], progress_callback=None):
        workflow = CurrentAffairsMCQWorkflow(self.factory)
        questions = workflow.generate(month_label, chunks, progress_callback=progress_callback)
        return {
            "questions": questions,
            "failed_chunks": getattr(workflow, "failed_chunks", []),
            "chunk_count": getattr(workflow, "chunk_count", len(chunks)),
        }

    def validate_api_key(self) -> bool:
        llm = self.factory.create(temperature=0, max_tokens=512, json_output=False)
        response = llm.invoke("Reply with the single word: ready")
        content = getattr(response, "content", "")
        if isinstance(content, list):
            return any(part.get("text", "").strip() for part in content if isinstance(part, dict))
        return bool(str(content).strip())
