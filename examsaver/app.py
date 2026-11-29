from __future__ import annotations

import asyncio
import hashlib
import io
import json
import logging
import os
import re
import tempfile
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, AsyncIterator, Literal

import httpx
from PIL import Image
from fastapi import FastAPI, File, HTTPException, UploadFile
from fsrs import Card, Rating, Scheduler
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.background import BackgroundTask

from . import db
from . import secrets as secret_store
from .backup import BackupError, create_backup, restore_backup
from .config import (
    APP_NAME,
    APP_VERSION,
    ASSETS_DIR,
    SECRET_SETTING_KEYS,
    WEB_DIST,
    ensure_dirs,
)
from .images import (
    ImageService,
    detect_chemistry_entities,
    normalize_entities,
    public_asset,
)
from .llm import (
    LLMClient,
    LLMError,
    MockLLM,
    build_llm,
    is_local_base_url,
    parse_json_object,
)
from .prompts import (
    BASE_SYSTEM,
    COACH_GATE_PROMPT,
    COACH_MODE,
    COACH_REVEAL_PROMPT,
    GRADER_PROMPT,
    ORACLE_PROMPT,
    PLANNER_PROMPT,
    QUIZ_EXPLAIN_PROMPT,
    QUIZ_PROMPT,
    SUMMARY_PROMPT,
    build_history,
    build_image_context,
    build_quiz_followup_context,
    build_study_mode,
)
from .diagrams import render_diagram, render_function_svg
from .safety import check_input
from .web_search import WebSearchError, format_sources, format_web_context, search_searxng
from .uploads import (
    MAX_UPLOAD_BYTES,
    UploadError,
    public_upload,
    save_upload,
    upload_path,
)
from .scholar_tools.service import (
    check_equivalence,
    compute_recipe,
    render_chart_csv,
)
from .scholar_tools.scholarly_chart import ChartError
from .scholar_tools.symbolic_derive import SymbolicError

logger = logging.getLogger("examsaver.app")

VISUAL_CUES = (
    "图",
    "结构",
    "示意",
    "样子",
    "照片",
    "图片",
    "长什么样",
    "装置",
    "地图",
    "细胞",
    "分子",
    "实验",
    "模型",
    "外观",
    "场景",
    "画",
)


@asynccontextmanager
async def lifespan(_: FastAPI):
    ensure_dirs()
    db.init_db()
    yield


app = FastAPI(title=APP_NAME, version=APP_VERSION, lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:8765",
        "http://127.0.0.1:8765",
        "http://localhost:5000",
        "http://127.0.0.1:5000",
    ],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


class SettingsUpdate(BaseModel):
    llm_base_url: str | None = None
    llm_model: str | None = None
    llm_api_key: str | None = None
    vision_base_url: str | None = None
    vision_model: str | None = None
    vision_api_key: str | None = None
    images_enabled: bool | None = None
    image_count: int | None = None
    context_chars: int | None = None
    request_timeout: int | None = None
    server_port: int | None = None
    web_search_enabled: bool | None = None
    searxng_url: str | None = None
    wikimedia_enabled: bool | None = None
    openverse_enabled: bool | None = None
    pexels_api_key: str | None = None
    unsplash_access_key: str | None = None
    pixabay_api_key: str | None = None
    mock_llm: bool | None = None


class SettingsTest(BaseModel):
    llm_base_url: str | None = None
    llm_model: str | None = None
    llm_api_key: str | None = None


class ConversationCreate(BaseModel):
    title: str | None = None


class RenameRequest(BaseModel):
    title: str


class ChatRequest(BaseModel):
    conversation_id: str
    message: str = Field(default="", max_length=20000)
    mode: Literal["chat", "study", "coach"] = "chat"
    study_detail: Literal["detailed", "medium", "brief"] = "medium"
    regenerate: bool = False
    images_enabled: bool | None = None
    image_count: int | None = None
    upload_ids: list[str] = Field(default_factory=list, max_length=8)


class FeedbackRequest(BaseModel):
    reason: str = Field(min_length=1, max_length=80)


class SymbolicRequest(BaseModel):
    recipe: dict[str, Any] | None = None
    expression: str | None = None
    expected: str | None = None
    variables: dict[str, Any] | None = None
    timeout: int = Field(default=30, ge=1, le=60)


class ChartRequest(BaseModel):
    csv: str = Field(min_length=1, max_length=1_000_000)
    options: dict[str, Any] = Field(default_factory=dict)


class QuizGenerateRequest(BaseModel):
    conversation_id: str
    topic: str | None = None
    count: int = Field(default=3, ge=2, le=5)


class FunctionPlotRequest(BaseModel):
    expression: str = Field(min_length=1, max_length=500)
    x_min: float = -10
    x_max: float = 10
    title: str | None = None


class DiagramRequest(BaseModel):
    kind: str = Field(min_length=1, max_length=30)
    spec: dict[str, Any] = Field(default_factory=dict)
    title: str | None = None


class QuizAnswer(BaseModel):
    question_id: str
    answer: Any = None


class QuizGradeRequest(BaseModel):
    answers: list[QuizAnswer]


def public_settings(settings: dict[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in settings.items():
        if key in SECRET_SETTING_KEYS:
            result[key] = ""
            result[f"has_{key}"] = bool(str(value or "").strip())
        else:
            result[key] = value
    result["has_llm_key"] = bool(str(settings.get("llm_api_key") or "").strip())
    result["llm_local"] = is_local_base_url(str(settings.get("llm_base_url") or ""))
    result["secret_backend"] = secret_store.get_backend_name()
    result["providers"] = {
        "pubchem": True,
        "cactus": True,
        "wikimedia": bool(settings.get("wikimedia_enabled", True)),
        "openverse": bool(settings.get("openverse_enabled", True)),
        "pexels": bool(str(settings.get("pexels_api_key") or "").strip()),
        "unsplash": bool(str(settings.get("unsplash_access_key") or "").strip()),
        "pixabay": bool(str(settings.get("pixabay_api_key") or "").strip()),
    }
    result["mock_llm"] = bool(
        settings.get("mock_llm")
        or os.environ.get("EXAMSAVER_MOCK_LLM", "").lower() in {"1", "true", "yes"}
    )
    return result


def sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def friendly_error(exc: Exception) -> str:
    if isinstance(exc, LLMError):
        return str(exc)
    if isinstance(exc, httpx.TimeoutException):
        return "模型响应超时，请检查网络或把请求超时调大。"
    return f"生成失败：{str(exc)[:300]}"


def _should_search_without_planner(text: str, mock: bool) -> bool:
    if mock:
        return True
    if len(text.strip()) < 4:
        return False
    if any(word in text for word in ("不要图", "不用配图", "不需要图片")):
        return False
    return any(cue in text for cue in VISUAL_CUES)


def _as_string_list(value: Any) -> list[str]:
    if isinstance(value, str):
        items = [value]
    elif isinstance(value, list):
        items = value
    else:
        return []
    result: list[str] = []
    seen: set[str] = set()
    for item in items:
        text = str(item or "").strip()
        if text and text not in seen:
            seen.add(text)
            result.append(text)
    return result


async def plan_images(
    user_text: str,
    mode: str,
    settings: dict[str, Any],
    messages: list[dict[str, Any]],
    images_enabled: bool,
) -> dict[str, Any]:
    if not images_enabled:
        return {"needs_images": False, "queries": [], "entities": []}
    if len(user_text.strip()) < 2:
        return {"needs_images": False, "queries": [], "entities": []}

    entities = detect_chemistry_entities(user_text)
    queries: list[str] = []
    needs = False
    llm: LLMClient | MockLLM | None = None

    try:
        llm = build_llm(settings)
        prior = [
            {"role": message["role"], "content": (message.get("content") or "")[:1200]}
            for message in messages[-5:-1]
            if message.get("role") in {"user", "assistant"} and message.get("content")
        ]
        planner_messages = [{"role": "system", "content": PLANNER_PROMPT}]
        planner_messages.extend(prior[-4:])
        planner_messages.append({"role": "user", "content": user_text})
        raw = await llm.complete(
            planner_messages, temperature=0.1, max_tokens=400, json_mode=True
        )
        data = parse_json_object(raw) or {}
        raw_needs = data.get("needs_images", True)
        if isinstance(raw_needs, str):
            needs = raw_needs.strip().lower() not in {"false", "0", "no", "否"}
        else:
            needs = bool(raw_needs)
        queries = _as_string_list(data.get("image_queries"))[:3]
        raw_entities = _as_string_list(data.get("chemistry_entities"))
        entities = normalize_entities(raw_entities, user_text)
    except Exception as exc:
        logger.info("image planner unavailable, using fallback: %s", exc)
        needs = _should_search_without_planner(user_text, isinstance(llm, MockLLM))
        queries = [user_text.strip()[:100]] if needs else []

    if entities:
        needs = True
    if mode == "study" and images_enabled:
        needs = True
    if "不要图" in user_text or "不用配图" in user_text or "不需要图片" in user_text:
        needs = False
    if not queries and not entities and needs:
        queries = [user_text.strip()[:100]]
    return {"needs_images": needs, "queries": queries, "entities": entities}


async def image_stage(
    user_text: str,
    mode: str,
    settings: dict[str, Any],
    messages: list[dict[str, Any]],
    images_enabled: bool,
    image_count: int,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    plan = await plan_images(user_text, mode, settings, messages, images_enabled)
    if not plan["needs_images"]:
        return [], plan
    service = ImageService(settings, count=image_count)
    assets = await service.search(plan["queries"], plan["entities"], user_text)
    return assets, plan


def build_vision_llm(settings: dict[str, Any]) -> LLMClient | None:
    if settings.get("mock_llm") or os.environ.get("EXAMSAVER_MOCK_LLM", "").lower() in {
        "1",
        "true",
        "yes",
    }:
        return None
    model = str(settings.get("vision_model") or "").strip()
    if not model:
        return None
    base_url = str(settings.get("vision_base_url") or settings.get("llm_base_url") or "").strip()
    api_key = str(settings.get("vision_api_key") or settings.get("llm_api_key") or "").strip()
    if not api_key and not is_local_base_url(base_url):
        return None
    return LLMClient(
        base_url=base_url,
        api_key=api_key,
        model=model,
        timeout=int(settings.get("request_timeout") or 60),
    )


def _vision_image_bytes(upload: dict[str, Any]) -> tuple[str, bytes]:
    path = upload_path(upload)
    data = path.read_bytes()
    mime = upload.get("mime") or "image/png"
    try:
        with Image.open(io.BytesIO(data)) as image:
            if max(image.size) > 1600 or len(data) > 4_000_000:
                image = image.convert("RGB")
                image.thumbnail((1600, 1600))
                buffer = io.BytesIO()
                image.save(buffer, format="JPEG", quality=85)
                data = buffer.getvalue()
                mime = "image/jpeg"
    except Exception:
        pass
    return mime, data


async def describe_image(upload: dict[str, Any], settings: dict[str, Any]) -> str:
    llm = build_vision_llm(settings)
    if llm is None:
        return ""
    mime, data = _vision_image_bytes(upload)
    prompt = (
        "请读取这张学习资料图片，完整转写其中的题目、文字、公式、表格或图表信息，"
        "并用一两句话说明它和当前问题的关系。只输出可用于教学上下文的内容，不要寒暄。"
    )
    return (await llm.complete_vision(prompt, [(mime, data)], max_tokens=900)).strip()


async def update_conversation_summary(
    conversation_id: str,
    messages: list[dict[str, Any]],
    settings: dict[str, Any],
) -> None:
    if len(messages) < 18:
        return
    existing = db.get_conversation_summary(conversation_id)
    if existing and existing.get("updated_at"):
        try:
            updated = datetime.fromisoformat(str(existing["updated_at"]))
            if (datetime.now(timezone.utc) - updated).total_seconds() < 600:
                return
        except ValueError:
            pass
    old = messages[:-10]
    if not old:
        return
    if existing and existing.get("summarized_message_id") == old[-1].get("id"):
        return
    transcript = []
    for message in old[-30:]:
        role = "学生" if message.get("role") == "user" else "助手"
        content = (message.get("content") or "").strip()
        if content:
            transcript.append(f"{role}：{content[:1000]}")
    if not transcript:
        return
    prompt = "已有摘要：\n" + (existing.get("summary") if existing else "无") + "\n\n补充对话：\n" + "\n".join(transcript)
    try:
        llm = build_llm(settings)
        summary = await llm.complete(
            [
                {"role": "system", "content": SUMMARY_PROMPT},
                {"role": "user", "content": prompt},
            ],
            temperature=0.2,
            max_tokens=900,
        )
        summary = (summary or "").strip()
        if summary:
            db.upsert_conversation_summary(conversation_id, summary, old[-1].get("id"))
    except Exception as exc:
        logger.info("conversation summary unavailable: %s", exc)


async def build_memory_context(
    conversation_id: str,
    messages: list[dict[str, Any]],
    user_text: str,
    settings: dict[str, Any],
) -> str:
    try:
        await update_conversation_summary(conversation_id, messages, settings)
    except Exception as exc:
        logger.info("summary update skipped: %s", exc)
    parts: list[str] = []
    summary = db.get_conversation_summary(conversation_id)
    if summary and summary.get("summary"):
        parts.append("长期记忆摘要：\n" + str(summary["summary"]).strip())
    recent_ids = {message["id"] for message in messages[-10:]}
    try:
        matches = db.search_messages(
            conversation_id,
            user_text,
            limit=4,
            exclude_ids=recent_ids,
        )
    except Exception:
        matches = []
    if matches:
        fragments = []
        for message in reversed(matches):
            role = "学生" if message.get("role") == "user" else "助手"
            content = (message.get("content") or "").strip()
            if content:
                fragments.append(f"{role}（较早）：{content[:900]}")
        if fragments:
            parts.append("与当前问题可能相关的较早对话：\n" + "\n\n".join(fragments))
    return "\n\n".join(parts)


class QuizError(RuntimeError):
    pass


def public_question(question: dict[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = {
        "id": question["id"],
        "type": question["type"],
        "stem": question["stem"],
    }
    if question["type"] == "mcq":
        result["options"] = question.get("options", [])
    return result


def public_quiz_attempt(attempt: dict[str, Any] | None) -> dict[str, Any] | None:
    if not attempt:
        return None
    return {
        "id": attempt.get("id"),
        "score": attempt.get("score"),
        "created_at": attempt.get("created_at"),
        "results": attempt.get("results", []),
    }


def public_quiz(quiz: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": quiz["id"],
        "conversation_id": quiz.get("conversation_id"),
        "message_id": quiz.get("message_id"),
        "topic": quiz["topic"],
        "created_at": quiz["created_at"],
        "status": quiz["status"],
        "score": quiz.get("score"),
        "explanation_message_id": quiz.get("explanation_message_id"),
        "attempt": public_quiz_attempt(quiz.get("attempt")),
        "questions": [public_question(question) for question in quiz.get("questions", [])],
    }


def quiz_with_attempt(quiz: dict[str, Any]) -> dict[str, Any]:
    attempt = db.get_latest_quiz_attempt(quiz["id"])
    if attempt:
        quiz["attempt"] = attempt
    return quiz


def mock_quiz(topic: str) -> list[dict[str, Any]]:
    return [
        {
            "id": "q1",
            "type": "mcq",
            "stem": f"处理「{topic}」相关题目时，第一步最应该做什么？",
            "options": [
                "明确已知量、未知量和适用条件",
                "先看答案再倒推",
                "直接套用最熟悉的公式",
                "先写结论，过程以后补",
            ],
            "correct_index": 0,
            "explanation": "先确认题目给了什么、要求什么以及条件是否满足，才能选对方法和公式。",
        },
        {
            "id": "q2",
            "type": "mcq",
            "stem": f"下面哪种做法最容易导致「{topic}」类题目出错？",
            "options": [
                "忽略公式或结论的适用条件",
                "写完结果后检查单位",
                "把中间步骤写清楚",
                "用另一个例子复核思路",
            ],
            "correct_index": 0,
            "explanation": "适用条件决定方法能不能用；忽略条件是最常见、也最隐蔽的错误来源。",
        },
        {
            "id": "q3",
            "type": "mcq",
            "stem": "如果题目中的条件发生变化，比较稳妥的检查顺序是？",
            "options": [
                "先确认条件是否仍满足，再重新推导或计算",
                "直接沿用原答案",
                "只改最后一步的数字",
                "先换一个公式，再回头找条件",
            ],
            "correct_index": 0,
            "explanation": "条件变化后，先检查原方法是否仍然成立，再决定是否重新推导。",
        },
        {
            "id": "q4",
            "type": "mcq",
            "stem": f"学完「{topic}」后，哪种方式最能检验自己是否真正掌握？",
            "options": [
                "不看答案，用自己的话解释并完成一道变式题",
                "把结论再读三遍",
                "只检查笔记是否抄完整",
                "把参考答案背下来",
            ],
            "correct_index": 0,
            "explanation": "能脱离答案解释并迁移到变式题，才说明理解了概念和条件，而不只是记住结论。",
        },
    ]


def normalize_quiz_questions(raw: Any, limit: int = 5) -> list[dict[str, Any]]:
    if not isinstance(raw, list):
        return []
    result: list[dict[str, Any]] = []
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            continue
        question_type = str(item.get("type") or "").strip().lower()
        stem = str(item.get("stem") or "").strip()
        if not stem:
            continue
        question_id = str(item.get("id") or f"q{index + 1}")
        explanation = str(item.get("explanation") or "").strip()[:800]
        if question_type in {"mcq", "choice", "single"}:
            options = [
                str(option).strip()
                for option in (item.get("options") or [])
                if str(option).strip()
            ]
            if len(options) < 2:
                continue
            raw_index = item.get("correct_index")
            correct_index: int | None = None
            if isinstance(raw_index, int):
                correct_index = raw_index
            elif isinstance(raw_index, str):
                text = raw_index.strip()
                if text.isdigit():
                    correct_index = int(text)
                elif len(text) == 1 and text.upper() in "ABCDEFGH":
                    correct_index = ord(text.upper()) - ord("A")
                elif text in options:
                    correct_index = options.index(text)
            if correct_index is None or not 0 <= correct_index < len(options):
                continue
            result.append(
                {
                    "id": question_id,
                    "type": "mcq",
                    "stem": stem,
                    "options": options,
                    "correct_index": correct_index,
                    "explanation": explanation,
                }
            )
        elif question_type in {"true_false", "tf", "judge"}:
            answer = item.get("answer")
            if isinstance(answer, str):
                answer = answer.strip().lower() in {"true", "对", "正确", "yes", "1"}
            if not isinstance(answer, bool):
                continue
            result.append(
                {
                    "id": question_id,
                    "type": "true_false",
                    "stem": stem,
                    "answer": answer,
                    "explanation": explanation,
                }
            )
        elif question_type in {"short", "open", "essay"}:
            reference = str(item.get("reference_answer") or "").strip()
            if not reference:
                continue
            rubric = [
                str(point).strip()
                for point in (item.get("rubric") or [])
                if str(point).strip()
            ]
            result.append(
                {
                    "id": question_id,
                    "type": "short",
                    "stem": stem,
                    "reference_answer": reference,
                    "rubric": rubric[:8],
                    "explanation": explanation,
                }
            )
        if len(result) >= limit:
            break
    return result


def _as_bool(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    text = str(value or "").strip().lower()
    if text in {"true", "对", "正确", "yes", "1"}:
        return True
    if text in {"false", "错", "错误", "no", "0"}:
        return False
    return None


def _mcq_index(value: Any, options: list[str]) -> int | None:
    if isinstance(value, int):
        return value
    text = str(value or "").strip()
    if text.isdigit():
        return int(text)
    for index, option in enumerate(options):
        if text == option:
            return index
    return None


def prefer_choice_questions(questions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Keep the paper choice-first, with at most one short-answer question."""
    result: list[dict[str, Any]] = []
    short_seen = False
    for question in questions:
        if question["type"] == "short":
            if short_seen:
                continue
            short_seen = True
        result.append(question)
    return result[:5]


def quiz_has_short(quiz: dict[str, Any]) -> bool:
    return any(question["type"] == "short" for question in quiz.get("questions", []))


def format_quiz_answer(question: dict[str, Any], answer: Any) -> str:
    if answer is None or answer == "":
        return "未作答"
    if question["type"] == "mcq":
        index = _mcq_index(answer, question.get("options", []))
        if index is not None and 0 <= index < len(question.get("options", [])):
            return f"{chr(65 + index)}. {question['options'][index]}"
    if question["type"] == "true_false":
        value = _as_bool(answer)
        if value is not None:
            return "正确" if value else "错误"
    return str(answer)


def build_quiz_result_summary(
    quiz: dict[str, Any], results: list[dict[str, Any]], score: float
) -> str:
    lines = [f"知识点：{quiz['topic']}；得分：{score}/100；选择题全部答对。"]
    for index, result in enumerate(results, start=1):
        lines.append(
            f"{index}. {result['stem']} | 学生答案："
            f"{format_quiz_answer(result, result.get('student_answer'))}"
        )
    return "\n".join(lines)


def mock_quiz_explanation(quiz: dict[str, Any], attempt: dict[str, Any]) -> str:
    wrong = [
        (index, result)
        for index, result in enumerate(attempt.get("results", []), start=1)
        if not result.get("correct")
    ]
    if not wrong:
        return "这次没有错题。可以换一道变式题，确认自己不是只记住了原题。"

    parts = [
        "## 错题讲解",
        f"这份小测得了 {attempt.get('score', 0)} 分。先逐题看错误出在哪里，再继续往下学。",
    ]
    for number, result in wrong:
        parts.append(f"### 第 {number} 题")
        parts.append(f"**你的答案：** {format_quiz_answer(result, result.get('student_answer'))}")
        if result["type"] == "mcq":
            parts.append(
                f"**正确答案：** {format_quiz_answer(result, result.get('correct_answer'))}"
            )
        else:
            parts.append(f"**参考要点：** {result.get('correct_answer', '')}")
        if result.get("feedback"):
            parts.append(f"**问题在哪：** {result['feedback']}")
        if result.get("explanation"):
            parts.append(f"**思路：** {result['explanation']}")
        parts.append("**同类题提醒：** 先确认条件，再选方法；不要把熟悉的公式直接套到不满足条件的情形。")
    parts.append("\n先别急着做下一套。你能用自己的话复述其中一道错题的关键条件吗？")
    return "\n\n".join(parts)


def quiz_explanation_prompt(quiz: dict[str, Any], attempt: dict[str, Any]) -> list[dict[str, str]]:
    wrong = [
        result for result in attempt.get("results", []) if not result.get("correct")
    ]
    payload = {
        "topic": quiz["topic"],
        "score": attempt.get("score"),
        "wrong_questions": [
            {
                "type": result["type"],
                "stem": result["stem"],
                "options": result.get("options", []),
                "student_answer": format_quiz_answer(
                    result, result.get("student_answer")
                ),
                "correct_answer": result.get("correct_answer"),
                "feedback": result.get("feedback"),
                "explanation": result.get("explanation"),
            }
            for result in wrong
        ],
    }
    return [
        {"role": "system", "content": QUIZ_EXPLAIN_PROMPT},
        {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
    ]


async def stream_quiz_explanation(
    quiz: dict[str, Any], settings: dict[str, Any]
) -> AsyncIterator[str]:
    if quiz.get("explanation_message_id"):
        existing = db.get_message(str(quiz["explanation_message_id"]))
        if existing:
            yield sse("done", {"ok": True, "already": True, "message": _message_public(existing)})
            return
    attempt = db.get_latest_quiz_attempt(quiz["id"])
    if not attempt:
        yield sse("error", {"message": "这份小测还没有交卷。"})
        return
    wrong = [
        result for result in attempt.get("results", []) if not result.get("correct")
    ]
    if not wrong:
        yield sse("done", {"ok": True, "already": True, "message": None})
        return
    conversation_id = quiz.get("conversation_id")
    if not conversation_id:
        yield sse("error", {"message": "这份小测没有关联会话。"})
        return

    message = db.add_message(conversation_id, "assistant", "", status="streaming")
    yield sse("message_start", {"message_id": message["id"]})
    content = ""
    try:
        if settings.get("mock_llm") or os.environ.get("EXAMSAVER_MOCK_LLM", "").lower() in {
            "1",
            "true",
            "yes",
        }:
            text = mock_quiz_explanation(quiz, attempt)
            for index in range(0, len(text), 28):
                chunk = text[index : index + 28]
                content += chunk
                yield sse("delta", {"text": chunk})
                await asyncio.sleep(0.01)
        else:
            llm = build_llm(settings)
            async for chunk in llm.stream(
                quiz_explanation_prompt(quiz, attempt),
                temperature=0.3,
                max_tokens=2200,
            ):
                content += chunk
                yield sse("delta", {"text": chunk})
        if not content.strip():
            raise QuizError("模型没有生成错题讲解。")
        db.update_message(message["id"], content=content, status="complete")
        db.set_quiz_explanation(quiz["id"], message["id"])
        db.touch_conversation(conversation_id)
        final = db.get_message(message["id"])
        yield sse(
            "done",
            {
                "ok": True,
                "already": False,
                "quiz_id": quiz["id"],
                "message": _message_public(final) if final else None,
            },
        )
    except asyncio.CancelledError:
        db.update_message(message["id"], content=content, status="incomplete")
        raise
    except Exception as exc:
        text = friendly_error(exc)
        db.update_message(message["id"], content=content or text, status="error")
        yield sse("error", {"message": text})


async def explain_quiz(
    quiz: dict[str, Any], settings: dict[str, Any]
) -> dict[str, Any]:
    if quiz.get("explanation_message_id"):
        existing = db.get_message(str(quiz["explanation_message_id"]))
        if existing:
            return {"ok": True, "already": True, "message": _message_public(existing)}

    attempt = db.get_latest_quiz_attempt(quiz["id"])
    if not attempt:
        raise QuizError("这份小测还没有交卷。")
    wrong = [
        result for result in attempt.get("results", []) if not result.get("correct")
    ]
    if not wrong:
        return {"ok": True, "already": True, "message": None}

    conversation_id = quiz.get("conversation_id")
    if not conversation_id:
        raise QuizError("这份小测没有关联会话。")

    if settings.get("mock_llm") or os.environ.get("EXAMSAVER_MOCK_LLM", "").lower() in {
        "1",
        "true",
        "yes",
    }:
        content = mock_quiz_explanation(quiz, attempt)
    else:
        llm = build_llm(settings)
        payload = {
            "topic": quiz["topic"],
            "score": attempt.get("score"),
            "wrong_questions": [
                {
                    "type": result["type"],
                    "stem": result["stem"],
                    "options": result.get("options", []),
                    "student_answer": format_quiz_answer(
                        result, result.get("student_answer")
                    ),
                    "correct_answer": result.get("correct_answer"),
                    "feedback": result.get("feedback"),
                    "explanation": result.get("explanation"),
                }
                for result in wrong
            ],
        }
        content = await llm.complete(
            [
                {"role": "system", "content": QUIZ_EXPLAIN_PROMPT},
                {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
            ],
            temperature=0.3,
            max_tokens=2200,
        )
    content = (content or "").strip()
    if not content:
        raise QuizError("模型没有生成错题讲解。")
    message = db.add_message(conversation_id, "assistant", content)
    db.set_quiz_explanation(quiz["id"], message["id"])
    db.touch_conversation(conversation_id)
    return {"ok": True, "already": False, "message": _message_public(message)}


def mock_short_grade(answer: str, reference: str) -> tuple[float, str]:
    answer = (answer or "").strip()
    if len(answer) < 2:
        return 0.0, "回答太短，试着写出概念、条件和例子。"
    reference_chars = set(reference)
    answer_chars = set(answer)
    overlap = len(reference_chars & answer_chars) / max(1, len(reference_chars))
    score = 1.0 if answer == reference.strip() else min(0.85, max(0.2, overlap * 1.4))
    if score >= 0.8:
        feedback = "要点基本覆盖，可以再补一个具体例子。"
    elif score >= 0.4:
        feedback = "覆盖了部分要点，建议补充适用条件或例子。"
    else:
        feedback = "与参考答案的关键点差距较大，回到概念和条件再看一遍。"
    return round(score, 2), feedback


async def grade_short_answer(
    settings: dict[str, Any],
    question: dict[str, Any],
    student_answer: str,
) -> tuple[float, str, bool]:
    try:
        llm = build_llm(settings)
        if isinstance(llm, MockLLM):
            score, feedback = mock_short_grade(student_answer, question["reference_answer"])
            return score, feedback, score >= 0.7
        payload = {
            "question": question["stem"],
            "reference_answer": question["reference_answer"],
            "rubric": question.get("rubric", []),
            "student_answer": student_answer,
        }
        raw = await llm.complete(
            [
                {"role": "system", "content": GRADER_PROMPT},
                {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
            ],
            temperature=0,
            max_tokens=500,
            json_mode=True,
        )
        data = parse_json_object(raw) or {}
        score = max(0.0, min(1.0, float(data.get("score", 0))))
        feedback = str(data.get("feedback") or "").strip() or "已按评分要点评估。"
        correct = bool(data.get("correct", score >= 0.7))
        return round(score, 2), feedback, correct
    except Exception:
        score, feedback = mock_short_grade(student_answer, question["reference_answer"])
        return score, feedback, score >= 0.7


async def build_quiz(
    conversation_id: str,
    topic_override: str | None,
    count: int,
    settings: dict[str, Any],
    *,
    message_id: str | None = None,
) -> dict[str, Any]:
    conversation = db.get_conversation(conversation_id)
    if not conversation:
        raise QuizError("会话不存在")
    messages = db.get_messages(conversation_id)
    topic = (topic_override or conversation.get("title") or "").strip()
    if not topic or topic == "新会话":
        for message in reversed(messages):
            if message.get("role") == "user" and message.get("content"):
                topic = message["content"][:60]
                break
    topic = topic or "当前知识点"

    if settings.get("mock_llm") or os.environ.get("EXAMSAVER_MOCK_LLM", "").lower() in {
        "1",
        "true",
        "yes",
    }:
        questions = prefer_choice_questions(
            normalize_quiz_questions(mock_quiz(topic), limit=max(3, count))
        )
    else:
        try:
            llm = build_llm(settings)
            context = "\n".join(
                f"{message.get('role')}: {(message.get('content') or '')[:1200]}"
                for message in messages[-8:]
            )
            user_prompt = (
                f"知识点：{topic}\n\n最近学习内容：\n{context or '（无）'}\n\n"
                f"请生成 {count} 道题：以单选题为主，最多 1 道简答题。"
            )
            raw = await llm.complete(
                [
                    {"role": "system", "content": QUIZ_PROMPT},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.3,
                max_tokens=1800,
                json_mode=True,
            )
            data = parse_json_object(raw) or {}
            questions = prefer_choice_questions(
                normalize_quiz_questions(data.get("questions"), limit=max(3, count))
            )
            if not questions:
                raw = await llm.complete(
                    [
                        {"role": "system", "content": QUIZ_PROMPT},
                        {
                            "role": "user",
                            "content": user_prompt
                            + "\n上一次输出不是有效 JSON。请只输出符合格式的 JSON 对象。",
                        },
                    ],
                    temperature=0.1,
                    max_tokens=1800,
                    json_mode=True,
                )
                data = parse_json_object(raw) or {}
                questions = prefer_choice_questions(
                    normalize_quiz_questions(data.get("questions"), limit=max(3, count))
                )
            topic = str(data.get("topic") or topic)[:120]
        except LLMError:
            raise
        except Exception as exc:
            raise QuizError(f"生成测验失败：{str(exc)[:200]}") from exc

    if len(questions) < 2:
        raise QuizError("模型没有生成足够的有效题目，请重试。")
    if not any(question["type"] == "mcq" for question in questions):
        raise QuizError("模型没有生成有效选择题，请重试。")
    return db.create_quiz(
        conversation_id, topic, questions, message_id=message_id
    )


def schedule_review(topic: str, score: float) -> dict[str, Any]:
    """Update the FSRS card and mirror its due date into the review table."""
    if score >= 90:
        rating = Rating.Easy
    elif score >= 75:
        rating = Rating.Good
    elif score >= 60:
        rating = Rating.Hard
    else:
        rating = Rating.Again

    existing = db.get_review_item(topic)
    reps = int(existing["reps"]) if existing else 0
    lapses = int(existing["lapses"]) if existing else 0
    row = db.get_fsrs_card(topic)
    if row:
        try:
            card = Card.from_dict(json.loads(row["card_json"]))
        except Exception:
            card = Card()
    else:
        card = Card()

    now = datetime.now(timezone.utc)
    card, _ = Scheduler().review_card(card, rating, review_datetime=now)
    db.upsert_fsrs_card(topic, json.dumps(card.to_dict(), ensure_ascii=False))
    due = card.due or now
    interval_days = max(0.0, (due - now).total_seconds() / 86400)
    if rating is Rating.Again:
        lapses += 1
    else:
        reps += 1
    item = db.upsert_review_item(
        topic,
        due_at=due.isoformat(timespec="seconds"),
        interval_days=interval_days,
        ease=2.5,
        reps=reps,
        lapses=lapses,
        last_score=score,
    )
    return {
        "topic": item["topic"],
        "due_at": item["due_at"],
        "interval_days": item["interval_days"],
        "ease": item["ease"],
        "reps": item["reps"],
        "rating": rating.name,
        "stability": card.stability,
        "difficulty": card.difficulty,
    }


async def grade_quiz(
    quiz: dict[str, Any],
    answers: list[QuizAnswer],
    settings: dict[str, Any],
) -> dict[str, Any]:
    answer_map = {answer.question_id: answer.answer for answer in answers}
    results: list[dict[str, Any]] = []
    total = 0.0
    for question in quiz.get("questions", []):
        student_answer = answer_map.get(question["id"])
        result = public_question(question)
        result["student_answer"] = student_answer
        if question["type"] == "mcq":
            index = _mcq_index(student_answer, question["options"])
            correct = index == question["correct_index"]
            score = 1.0 if correct else 0.0
            feedback = "回答正确。" if correct else "再检查一下概念和条件。"
            correct_answer = question["options"][question["correct_index"]]
        elif question["type"] == "true_false":
            value = _as_bool(student_answer)
            correct = value is question["answer"]
            score = 1.0 if correct else 0.0
            feedback = "回答正确。" if correct else "注意题干中的绝对化表述。"
            correct_answer = "正确" if question["answer"] else "错误"
        else:
            text = str(student_answer or "").strip()
            if not text:
                score, feedback, correct = 0.0, "没有作答。", False
            else:
                score, feedback, correct = await grade_short_answer(
                    settings, question, text
                )
            correct_answer = question.get("reference_answer", "")
        result.update(
            {
                "score": score,
                "correct": correct,
                "feedback": feedback,
                "correct_answer": correct_answer,
                "explanation": question.get("explanation", ""),
            }
        )
        results.append(result)
        total += score

    score = round(total / max(1, len(results)) * 100, 1)
    attempt = db.save_quiz_attempt(
        quiz["id"],
        [answer.model_dump() for answer in answers],
        results,
        score,
    )
    next_review = schedule_review(quiz["topic"], score)
    has_short = quiz_has_short(quiz)
    all_correct = all(result.get("correct") for result in results)
    followup_queued = bool(
        all_correct
        and not has_short
        and quiz.get("conversation_id")
    )
    if followup_queued:
        db.add_quiz_followup(
            str(quiz["conversation_id"]),
            quiz["id"],
            build_quiz_result_summary(quiz, results, score),
        )
    return {
        "ok": True,
        "quiz_id": quiz["id"],
        "topic": quiz["topic"],
        "score": score,
        "passed": score >= 60,
        "remediation_needed": score < 60,
        "explanation_needed": not all_correct,
        "followup_queued": followup_queued,
        "has_short": has_short,
        "attempt_id": attempt["id"],
        "results": results,
        "next_review": next_review,
    }


HINT_WORDS = ("提示", "hint", "不会", "卡住", "不知道", "帮我一下", "下一步怎么做")
REVEAL_WORDS = ("直接给答案", "看答案", "完整解答", "公布答案", "给最终答案", "告诉我答案")
NEW_PROBLEM_WORDS = ("新题", "换一道", "另一道", "重新出题")


def answer_leaked(content: str, final_answer: str) -> bool:
    if not final_answer:
        return False
    normalized_content = re.sub(r"\s+", "", content or "").lower()
    normalized_answer = re.sub(r"\s+", "", final_answer or "").lower()
    if len(normalized_answer) >= 2 and normalized_answer in normalized_content:
        return True
    for number in re.findall(r"-?\d+(?:\.\d+)?", final_answer or ""):
        if len(number) >= 2 and re.search(rf"(?<!\d){re.escape(number)}(?!\d)", content or ""):
            return True
    return False


def sanitize_hints(final_answer: str, raw_hints: Any) -> list[str]:
    hints = [
        str(hint).strip()
        for hint in (raw_hints or [])
        if str(hint).strip()
    ][:6]
    defaults = [
        "先复述题意，写出已知量和未知量。",
        "想一想题目涉及的概念、公式和适用条件。",
        "试着画图，或者写出第一步等量关系。",
        "先完成第一步，再检查单位或条件。",
        "如果还卡住，可以看一个换数字的同类例题。",
        "需要完整解答时，明确点击看答案。",
    ]
    while len(hints) < 6:
        hints.append(defaults[len(hints)])
    for index in range(5):
        if answer_leaked(hints[index], final_answer):
            hints[index] = "这个提示会直接暴露答案，先回到已知量和第一步。"
    return hints


async def solve_oracle(problem: str, settings: dict[str, Any]) -> dict[str, Any]:
    llm = build_llm(settings)
    raw = await llm.complete(
        [
            {"role": "system", "content": ORACLE_PROMPT},
            {"role": "user", "content": problem[:12000]},
        ],
        temperature=0.1,
        max_tokens=2000,
        json_mode=True,
    )
    data = parse_json_object(raw) or {}
    final_answer = str(data.get("final_answer") or "").strip()
    if not final_answer:
        raise QuizError("解题器没有返回最终答案")
    solution = data.get("solution") or []
    if isinstance(solution, str):
        solution = [solution]
    if not isinstance(solution, list):
        solution = []
    solution = [str(step).strip() for step in solution if str(step).strip()][:30]
    hints = sanitize_hints(final_answer, data.get("hints"))
    return {"final_answer": final_answer, "solution": solution, "hints": hints}


def build_coach_context(session: dict[str, Any]) -> str:
    problem = session.get("problem", "")
    if session.get("revealed"):
        return (
            COACH_REVEAL_PROMPT
            + f"\n\n题目：\n{problem}\n\n最终答案：{session.get('final_answer')}"
            + "\n\n完整步骤：\n"
            + "\n".join(f"{index + 1}. {step}" for index, step in enumerate(session.get("solution", [])))
        )
    hints = session.get("hint_ladder") or []
    level = min(int(session.get("hint_level") or 0), max(0, len(hints) - 1))
    hint = hints[level] if hints else "先让学生复述题意。"
    return (
        COACH_GATE_PROMPT
        + f"\n\n题目：\n{problem}\n\n当前提示（只使用这一条）：{hint}"
        + "\n\n请只问一个引导问题，不要给最终答案。"
    )


async def prepare_coach_turn(
    conversation_id: str, user_text: str, settings: dict[str, Any]
) -> tuple[dict[str, Any], bool]:
    session = db.get_active_coach_session(conversation_id)
    compact = "".join(user_text[:30].split())
    is_new = session is None or any(word in compact for word in NEW_PROBLEM_WORDS)
    if is_new:
        problem = user_text
        for prefix in (
            "新题：",
            "新题:",
            "新题",
            "换一道题：",
            "换一道题:",
            "换一道题",
            "另一道题：",
            "另一道题:",
            "另一道题",
        ):
            if problem.startswith(prefix):
                problem = problem[len(prefix):].strip()
                break
        if not problem:
            raise QuizError("请把新题目一起发给我。")
        oracle = await solve_oracle(problem, settings)
        session = db.create_coach_session(
            conversation_id,
            problem,
            oracle["final_answer"],
            oracle["solution"],
            oracle["hints"],
        )
        return session, True

    hint_level = int(session.get("hint_level") or 0)
    attempts = int(session.get("attempts") or 0) + 1
    revealed = bool(session.get("revealed"))
    if any(word in user_text.lower() for word in HINT_WORDS):
        hint_level = min(max(0, len(session.get("hint_ladder") or []) - 1), hint_level + 1)
    if any(word in user_text for word in REVEAL_WORDS):
        revealed = True
    updated = db.update_coach_session(
        session["id"], hint_level=hint_level, attempts=attempts, revealed=revealed
    )
    return updated or session, False


def _message_public(message: dict[str, Any]) -> dict[str, Any]:
    result = {
        "id": message["id"],
        "conversation_id": message["conversation_id"],
        "role": message["role"],
        "content": message["content"],
        "status": message["status"],
        "created_at": message["created_at"],
        "assets": [public_asset(asset) for asset in message.get("assets", [])],
        "uploads": [public_upload(upload) for upload in message.get("uploads", [])],
    }
    return result


@app.get("/api/backup")
async def download_backup():
    try:
        path = await asyncio.to_thread(create_backup)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"创建备份失败：{str(exc)[:200]}") from exc
    return FileResponse(
        path,
        media_type="application/zip",
        filename="Examsaver-backup.zip",
        background=BackgroundTask(path.unlink, missing_ok=True),
    )


@app.post("/api/backup/restore")
async def restore_backup_endpoint(file: UploadFile = File(...)):
    fd, name = tempfile.mkstemp(prefix="examsaver-restore-", suffix=".zip")
    os.close(fd)
    path = Path(name)
    try:
        total = 0
        with path.open("wb") as handle:
            while chunk := await file.read(1024 * 1024):
                total += len(chunk)
                if total > 512 * 1024 * 1024:
                    raise HTTPException(status_code=413, detail="备份文件超过 512 MB 限制")
                handle.write(chunk)
        result = await asyncio.to_thread(restore_backup, path)
        return result
    except BackupError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"恢复备份失败：{str(exc)[:200]}") from exc
    finally:
        path.unlink(missing_ok=True)


@app.get("/api/health")
async def health():
    return {"ok": True, "name": APP_NAME, "version": APP_VERSION}


@app.get("/api/settings")
async def read_settings():
    return public_settings(db.get_settings())


@app.put("/api/settings")
async def write_settings(payload: SettingsUpdate):
    patch = payload.model_dump(exclude_none=True)
    base_url = patch.get("llm_base_url")
    if base_url is not None:
        base_url = base_url.strip()
        if base_url and not base_url.startswith(("http://", "https://")):
            raise HTTPException(status_code=400, detail="Base URL 必须是 http(s) 地址")
        patch["llm_base_url"] = base_url
    model = patch.get("llm_model")
    if model is not None and not model.strip():
        raise HTTPException(status_code=400, detail="模型名称不能为空")
    settings = db.update_settings(patch)
    return public_settings(settings)


@app.post("/api/settings/test")
async def test_settings(payload: SettingsTest):
    settings = db.get_settings()
    if payload.llm_base_url is not None:
        settings["llm_base_url"] = payload.llm_base_url.strip()
    if payload.llm_model is not None:
        settings["llm_model"] = payload.llm_model.strip()
    if payload.llm_api_key is not None and payload.llm_api_key.strip():
        settings["llm_api_key"] = payload.llm_api_key.strip()
    try:
        llm = build_llm(settings)
        text = await llm.complete(
            [{"role": "system", "content": "只回复两个字：正常"}],
            temperature=0,
            max_tokens=8,
        )
        return {"ok": True, "message": f"连接成功：{text[:40]}"}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=friendly_error(exc))


@app.get("/api/conversations")
async def conversations():
    return {"conversations": db.list_conversations()}


@app.post("/api/conversations")
async def create_conversation(payload: ConversationCreate):
    conversation = db.create_conversation(payload.title or "新会话")
    return conversation


@app.post("/api/conversations/{conversation_id}/edit-last")
async def edit_last_turn(conversation_id: str):
    if not db.get_conversation(conversation_id):
        raise HTTPException(status_code=404, detail="会话不存在")
    turn = db.delete_last_turn(conversation_id, include_user=True)
    if not turn:
        raise HTTPException(status_code=404, detail="没有可编辑的上一条消息")
    message = dict(turn["message"])
    uploads = [
        upload
        for upload_id in turn.get("upload_ids", [])
        if (upload := db.get_upload(upload_id)) is not None
    ]
    message["assets"] = []
    message["uploads"] = uploads
    return {
        "message": _message_public(message),
        "upload_ids": turn.get("upload_ids", []),
        "deleted_message_ids": turn.get("deleted_message_ids", []),
    }


@app.get("/api/conversations/search")
async def search_conversations_endpoint(q: str = ""):
    return {"conversations": db.search_conversations(q)}


@app.get("/api/mistakes")
async def mistakes_endpoint():
    items = db.list_mistakes()
    topics: dict[str, dict[str, Any]] = {}
    for item in items:
        topic = item["topic"]
        entry = topics.setdefault(
            topic,
            {"topic": topic, "wrong_count": 0, "last_wrong_at": item["created_at"]},
        )
        entry["wrong_count"] += 1
        if item["created_at"] > entry["last_wrong_at"]:
            entry["last_wrong_at"] = item["created_at"]
    return {
        "items": items,
        "topics": sorted(topics.values(), key=lambda item: item["last_wrong_at"], reverse=True),
        "count": len(items),
    }


@app.get("/api/conversations/{conversation_id}")
async def conversation_detail(conversation_id: str):
    conversation = db.get_conversation(conversation_id)
    if not conversation:
        raise HTTPException(status_code=404, detail="会话不存在")
    messages = [_message_public(message) for message in db.get_messages(conversation_id)]
    quizzes = [
        public_quiz(quiz_with_attempt(quiz))
        for quiz in db.list_quizzes(conversation_id)
    ]
    return {"conversation": conversation, "messages": messages, "quizzes": quizzes}


@app.patch("/api/conversations/{conversation_id}")
async def rename(conversation_id: str, payload: RenameRequest):
    conversation = db.rename_conversation(conversation_id, payload.title)
    if not conversation:
        raise HTTPException(status_code=404, detail="会话不存在")
    return conversation


@app.delete("/api/conversations/{conversation_id}")
async def delete_conversation(conversation_id: str):
    if not db.soft_delete_conversation(conversation_id):
        raise HTTPException(status_code=404, detail="会话不存在")
    return {"ok": True}


@app.get("/api/assets/{asset_id}")
async def asset_file(asset_id: str):
    asset = db.get_asset(asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail="图片不存在")
    path = ASSETS_DIR / asset["local_path"]
    if not path.is_file():
        raise HTTPException(status_code=404, detail="图片文件不存在")
    return FileResponse(
        path,
        media_type=asset.get("mime") or "application/octet-stream",
        headers={"Cache-Control": "public, max-age=31536000, immutable"},
    )


@app.post("/api/assets/{asset_id}/feedback")
async def asset_feedback(asset_id: str, payload: FeedbackRequest):
    if not db.get_asset(asset_id):
        raise HTTPException(status_code=404, detail="图片不存在")
    db.add_asset_feedback(asset_id, payload.reason)
    return {"ok": True}


@app.post("/api/tools/symbolic")
async def symbolic_tool(payload: SymbolicRequest):
    try:
        if payload.recipe is not None:
            result = await asyncio.to_thread(
                compute_recipe, payload.recipe, payload.timeout
            )
            return {"ok": True, "computation": result}
        if not payload.expression or not payload.expected:
            raise HTTPException(
                status_code=400,
                detail="需要 recipe，或者同时提供 expression 和 expected。",
            )
        result = await asyncio.to_thread(
            check_equivalence,
            payload.expression,
            payload.expected,
            payload.variables or {"x": {"real": True}},
            payload.timeout,
        )
        return {"ok": True, "check": result}
    except (SymbolicError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/tools/chart")
async def chart_tool(payload: ChartRequest):
    try:
        with tempfile.TemporaryDirectory(prefix="examsaver-tool-chart-") as temporary:
            output = Path(temporary) / "chart.png"
            options = dict(payload.options)
            options.pop("output", None)
            result = await asyncio.to_thread(
                render_chart_csv, payload.csv, options, output
            )
            data = output.read_bytes()
        with Image.open(io.BytesIO(data)) as image:
            width, height = image.size
        sha256 = hashlib.sha256(data).hexdigest()
        filename = f"{sha256}.png"
        (ASSETS_DIR / filename).write_bytes(data)
        title = str(options.get("title") or "本地生成图表")
        asset = db.insert_asset(
            {
                "provider": "Examsaver 本地图表",
                "title": title,
                "caption": title,
                "source_url": "",
                "source_page": "",
                "license": "Generated locally (AGPL-3.0)",
                "attribution": "Examsaver / Scholarime chart renderer",
                "local_path": filename,
                "mime": "image/png",
                "width": width,
                "height": height,
                "sha256": sha256,
                "query": "local_chart",
            }
        )
        return {
            "ok": True,
            "asset": public_asset(asset),
            "chart_type": result.chart_type,
            "font_family": result.font_family,
        }
    except ChartError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/tools/function-plot")
async def function_plot_tool(payload: FunctionPlotRequest):
    try:
        svg = await asyncio.to_thread(
            render_function_svg,
            payload.expression,
            payload.x_min,
            payload.x_max,
            payload.title or f"y = {payload.expression}",
        )
    except (SymbolicError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    data = svg.encode("utf-8")
    sha256 = hashlib.sha256(data).hexdigest()
    filename = f"{sha256}.svg"
    (ASSETS_DIR / filename).write_bytes(data)
    title = payload.title or f"y = {payload.expression}"
    asset = db.insert_asset(
        {
            "provider": "Examsaver 本地函数图",
            "title": title,
            "caption": title,
            "source_url": "",
            "source_page": "",
            "license": "Generated locally (AGPL-3.0)",
            "attribution": "Examsaver local function plot",
            "local_path": filename,
            "mime": "image/svg+xml",
            "width": 900,
            "height": 520,
            "sha256": sha256,
            "query": "local_function_plot",
        }
    )
    return {"ok": True, "asset": public_asset(asset)}


@app.post("/api/tools/diagram")
async def diagram_tool(payload: DiagramRequest):
    try:
        svg = await asyncio.to_thread(
            render_diagram, payload.kind, payload.spec, payload.title
        )
    except (SymbolicError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    data = svg.encode("utf-8")
    sha256 = hashlib.sha256(data).hexdigest()
    filename = f"{sha256}.svg"
    (ASSETS_DIR / filename).write_bytes(data)
    dimensions = {
        "geometry": (900, 560),
        "free_body": (900, 560),
        "circuit": (900, 430),
        "molecule": (720, 520),
    }.get(payload.kind, (900, 560))
    title = payload.title or {
        "geometry": "几何图",
        "free_body": "受力图",
        "circuit": "串联电路图",
        "molecule": "分子结构",
    }.get(payload.kind, "本地图示")
    asset = db.insert_asset(
        {
            "provider": "Examsaver 本地图示",
            "title": title,
            "caption": title,
            "source_url": "",
            "source_page": "",
            "license": "Generated locally (AGPL-3.0)",
            "attribution": "Examsaver local diagram renderer",
            "local_path": filename,
            "mime": "image/svg+xml",
            "width": dimensions[0],
            "height": dimensions[1],
            "sha256": sha256,
            "query": f"local_diagram:{payload.kind}",
        }
    )
    return {"ok": True, "asset": public_asset(asset)}


@app.post("/api/uploads")
async def upload_endpoint(file: UploadFile = File(...)):
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="文件超过 20 MB 限制。")
    try:
        upload = await asyncio.to_thread(
            save_upload,
            file.filename or "file",
            file.content_type or "application/octet-stream",
            data,
        )
    except UploadError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"upload": public_upload(upload)}


@app.get("/api/uploads/{upload_id}")
async def upload_file(upload_id: str):
    upload = db.get_upload(upload_id)
    if not upload:
        raise HTTPException(status_code=404, detail="附件不存在")
    path = upload_path(upload)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="附件文件不存在")
    return FileResponse(
        path,
        media_type=upload.get("mime") or "application/octet-stream",
        headers={"Cache-Control": "private, max-age=3600"},
    )


@app.post("/api/quiz/generate")
async def generate_quiz_endpoint(payload: QuizGenerateRequest):
    settings = db.get_settings()
    try:
        quiz = await build_quiz(
            payload.conversation_id, payload.topic, payload.count, settings
        )
    except LLMError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except QuizError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "quiz": public_quiz(quiz)}


@app.get("/api/quiz/{quiz_id}")
async def quiz_detail(quiz_id: str):
    quiz = db.get_quiz(quiz_id)
    if not quiz:
        raise HTTPException(status_code=404, detail="测验不存在")
    return public_quiz(quiz_with_attempt(quiz))


@app.post("/api/quiz/{quiz_id}/grade")
async def grade_quiz_endpoint(quiz_id: str, payload: QuizGradeRequest):
    quiz = db.get_quiz(quiz_id)
    if not quiz:
        raise HTTPException(status_code=404, detail="测验不存在")
    try:
        result = await grade_quiz(quiz, payload.answers, db.get_settings())
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"判分失败：{str(exc)[:200]}") from exc
    return result


@app.post("/api/quiz/{quiz_id}/explain")
async def explain_quiz_endpoint(quiz_id: str):
    quiz = db.get_quiz(quiz_id)
    if not quiz:
        raise HTTPException(status_code=404, detail="测验不存在")
    try:
        return await explain_quiz(quiz, db.get_settings())
    except QuizError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except LLMError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500, detail=f"生成错题讲解失败：{str(exc)[:200]}"
        ) from exc


@app.post("/api/quiz/{quiz_id}/explain/stream")
async def stream_explain_quiz_endpoint(quiz_id: str):
    quiz = db.get_quiz(quiz_id)
    if not quiz:
        raise HTTPException(status_code=404, detail="测验不存在")
    return StreamingResponse(
        stream_quiz_explanation(quiz, db.get_settings()),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/api/coach/{conversation_id}")
async def coach_state(conversation_id: str):
    session = db.get_active_coach_session(conversation_id)
    if not session:
        return {"active": False}
    return {
        "active": True,
        "hint_level": session.get("hint_level", 0),
        "hint_count": len(session.get("hint_ladder") or []),
        "attempts": session.get("attempts", 0),
        "revealed": bool(session.get("revealed")),
        "problem": session.get("problem", "")[:160],
    }


@app.get("/api/review/due")
async def review_due():
    items = db.list_due_reviews()
    return {"items": items, "count": len(items)}


@app.get("/api/review")
async def review_all():
    return {"items": db.list_review_items()}


@app.post("/api/chat")
async def chat(payload: ChatRequest):
    conversation = db.get_conversation(payload.conversation_id)
    if not conversation:
        raise HTTPException(status_code=404, detail="会话不存在")

    uploads: list[dict[str, Any]] = []
    if payload.regenerate:
        turn = db.delete_last_turn(payload.conversation_id, include_user=False)
        if not turn:
            raise HTTPException(status_code=400, detail="没有可重新生成的上一条对话")
        uploads = [
            upload
            for upload_id in turn.get("upload_ids", [])
            if (upload := db.get_upload(upload_id)) is not None
        ]
        user_text = str(turn["message"].get("content") or "").strip()
        if not user_text and uploads:
            user_text = "请根据附件内容帮我讲解。"
        if not user_text:
            raise HTTPException(status_code=400, detail="上一条消息为空，无法重新生成")
    else:
        for upload_id in payload.upload_ids[:8]:
            upload = db.get_upload(upload_id)
            if upload:
                uploads.append(upload)
        user_text = payload.message.strip()
        if not user_text and uploads:
            user_text = "请根据附件内容帮我讲解。"
        if not user_text:
            raise HTTPException(status_code=400, detail="消息或附件不能为空")
        user_message = db.add_message(payload.conversation_id, "user", user_text)
        if uploads:
            db.attach_uploads(user_message["id"], [upload["id"] for upload in uploads])
        db.maybe_set_title(payload.conversation_id, user_text)
    safety_text = user_text + "\n" + "\n".join(
        (upload.get("text_content") or "")[:5000] for upload in uploads
    )
    safety = check_input(safety_text)
    if not safety.allowed:
        message = db.add_message(
            payload.conversation_id,
            "assistant",
            safety.message or "这个请求我不能处理。",
            status="complete",
        )
        async def refusal_stream() -> AsyncIterator[str]:
            yield sse("stage", {"stage": "writing", "label": "正在处理"})
            yield sse("message_start", {"message_id": message["id"]})
            yield sse("delta", {"text": message["content"]})
            yield sse(
                "done",
                {
                    "conversation_id": payload.conversation_id,
                    "message_id": message["id"],
                    "title": db.get_conversation(payload.conversation_id)["title"],
                },
            )
        return StreamingResponse(
            refusal_stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    settings = db.get_settings()
    images_enabled = (
        payload.images_enabled
        if payload.images_enabled is not None
        else bool(settings.get("images_enabled", True))
    )
    image_count = payload.image_count or int(settings.get("image_count") or 4)
    image_count = max(1, min(6, image_count))
    messages = db.get_messages(payload.conversation_id)

    async def event_stream() -> AsyncIterator[str]:
        nonlocal messages
        assets: list[dict[str, Any]] = []
        web_results: list[dict[str, str]] = []
        try:
            if (
                settings.get("web_search_enabled")
                and settings.get("searxng_url")
                and payload.mode != "coach"
            ):
                yield sse("stage", {"stage": "web_search", "label": "正在搜索网页"})
                try:
                    web_results = await search_searxng(
                        user_text, str(settings.get("searxng_url") or "")
                    )
                except WebSearchError as exc:
                    logger.info("web search failed: %s", exc)
                    web_results = []
                if web_results:
                    yield sse(
                        "stage",
                        {"stage": "web_search", "label": f"找到 {len(web_results)} 个网页结果"},
                    )

            if images_enabled:
                yield sse("stage", {"stage": "planning", "label": "正在分析问题"})
                assets, _ = await image_stage(
                    user_text,
                    payload.mode,
                    settings,
                    messages,
                    images_enabled,
                    image_count,
                )
                if assets:
                    yield sse(
                        "stage",
                        {"stage": "images", "label": f"找到 {len(assets)} 张可用图片"},
                    )
                    yield sse(
                        "assets", {"assets": [public_asset(asset) for asset in assets]}
                    )
                else:
                    yield sse(
                        "stage",
                        {"stage": "writing", "label": "未找到合适图片，继续讲解"},
                    )
            else:
                yield sse("stage", {"stage": "writing", "label": "正在讲解"})

            if uploads and build_vision_llm(settings):
                image_uploads = [
                    upload
                    for upload in uploads
                    if upload.get("is_image") and not (upload.get("text_content") or "").strip()
                ]
                if image_uploads:
                    yield sse("stage", {"stage": "vision", "label": "正在读取图片内容"})
                    for upload in image_uploads[:5]:
                        try:
                            description = await describe_image(upload, settings)
                        except Exception as exc:
                            logger.info("vision description failed: %s", exc)
                            description = ""
                        if description:
                            db.update_upload_text(upload["id"], description)
                            upload["text_content"] = description
                    messages = db.get_messages(payload.conversation_id)

            memory_extra = ""
            if len(messages) > 12:
                yield sse("stage", {"stage": "memory", "label": "正在整理长期记忆"})
            try:
                memory_extra = await build_memory_context(
                    payload.conversation_id, messages, user_text, settings
                )
            except Exception as exc:
                logger.info("long-context memory unavailable: %s", exc)

            coach_session: dict[str, Any] | None = None
            if payload.mode == "coach":
                yield sse("stage", {"stage": "coaching", "label": "正在准备辅导"})
                try:
                    coach_session, _ = await prepare_coach_turn(
                        payload.conversation_id, user_text, settings
                    )
                except Exception as exc:
                    logger.info("coach oracle unavailable, using prompt-only coaching: %s", exc)

            system = BASE_SYSTEM
            if payload.mode == "study":
                system += "\n" + build_study_mode(payload.study_detail)
            elif payload.mode == "coach":
                if coach_session:
                    system += "\n" + build_coach_context(coach_session)
                else:
                    system += "\n" + COACH_MODE
            if assets:
                system += "\n\n" + build_image_context(assets)
            if web_results:
                system += "\n\n" + format_web_context(web_results)
            if memory_extra:
                system += "\n\n## 长期记忆\n" + memory_extra
            context_budget = max(4000, min(200000, int(settings.get("context_chars") or 48000)))
            history = build_history(
                messages,
                max_chars=int(context_budget * (0.68 if memory_extra else 1.0)),
            )
            llm_messages = [{"role": "system", "content": system}] + history

            assistant = db.add_message(
                payload.conversation_id, "assistant", "", status="streaming"
            )
            if assets:
                db.attach_assets(assistant["id"], [asset["id"] for asset in assets])
            yield sse(
                "message_start",
                {"message_id": assistant["id"], "assets": [public_asset(a) for a in assets]},
            )

            try:
                llm = build_llm(settings)
                pending_quiz_notes = db.take_quiz_followups(payload.conversation_id)
                if pending_quiz_notes:
                    llm_messages[0]["content"] += "\n\n" + build_quiz_followup_context(
                        pending_quiz_notes
                    )
            except LLMError as exc:
                text = str(exc)
                db.update_message(assistant["id"], content=text, status="error")
                yield sse("delta", {"text": text})
                yield sse("error", {"message": text})
                yield sse(
                    "done",
                    {
                        "conversation_id": payload.conversation_id,
                        "message_id": assistant["id"],
                        "title": db.get_conversation(payload.conversation_id)["title"],
                    },
                )
                return

            content = ""
            generation_failed = False
            try:
                if (
                    payload.mode == "coach"
                    and coach_session
                    and not coach_session.get("revealed")
                ):
                    yield sse("stage", {"stage": "coaching", "label": "正在组织提示"})
                    content = await llm.complete(
                        llm_messages, temperature=0.3, max_tokens=1200
                    )
                    if answer_leaked(
                        content, str(coach_session.get("final_answer") or "")
                    ):
                        hints = coach_session.get("hint_ladder") or []
                        level = min(
                            int(coach_session.get("hint_level") or 0),
                            max(0, len(hints) - 1),
                        )
                        hint = hints[level] if hints else "先复述题意，写出已知量和未知量。"
                        content = (
                            "我先不直接给最终答案。提示："
                            + hint
                            + "\n\n你先试着写出下一步，或者告诉我你卡在哪里。"
                        )
                    content = content.strip() or "先说说你的思路，我根据你的第一步继续提示。"
                    yield sse("delta", {"text": content})
                else:
                    async for chunk in llm.stream(llm_messages):
                        content += chunk
                        yield sse("delta", {"text": chunk})
                    if web_results:
                        source_text = "\n\n" + format_sources(web_results)
                        content += source_text
                        yield sse("delta", {"text": source_text})
                db.update_message(assistant["id"], content=content, status="complete")
            except asyncio.CancelledError:
                db.update_message(assistant["id"], content=content, status="incomplete")
                raise
            except Exception as exc:
                generation_failed = True
                message = friendly_error(exc)
                if not content:
                    content = message
                db.update_message(assistant["id"], content=content, status="error")
                yield sse("error", {"message": message})
            finally:
                db.touch_conversation(payload.conversation_id)

            if (
                payload.mode == "study"
                and not generation_failed
                and len(content.strip()) >= 40
            ):
                try:
                    yield sse(
                        "stage",
                        {"stage": "quiz", "label": "正在生成随堂小测"},
                    )
                    quiz = await build_quiz(
                        payload.conversation_id,
                        None,
                        4,
                        settings,
                        message_id=assistant["id"],
                    )
                    yield sse(
                        "quiz",
                        {"message_id": assistant["id"], "quiz": public_quiz(quiz)},
                    )
                except Exception as exc:
                    logger.info("inline quiz generation failed: %s", exc)

            current = db.get_conversation(payload.conversation_id)
            yield sse(
                "done",
                {
                    "conversation_id": payload.conversation_id,
                    "message_id": assistant["id"],
                    "title": current["title"] if current else conversation["title"],
                },
            )
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.exception("chat stream failed")
            yield sse("error", {"message": friendly_error(exc)})

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


if (WEB_DIST / "index.html").exists():
    app.mount("/", StaticFiles(directory=WEB_DIST, html=True), name="web")
else:
    @app.get("/", include_in_schema=False)
    async def index_placeholder():
        return HTMLResponse(
            "<h1>Examsaver API is running</h1>"
            "<p>前端尚未构建。请在 web/ 目录执行 <code>pnpm install &amp;&amp; pnpm build</code>，"
            "然后重启服务。</p>"
        )
