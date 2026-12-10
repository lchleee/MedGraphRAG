"""医学问答接口。"""

from flask import Blueprint, request

from app.services import qa_service
from app.utils.responses import fail, success

bp = Blueprint("qa", __name__, url_prefix="/api/qa")

MAX_QUESTION_LENGTH = 2000


@bp.post("/ask")
def ask():
    """提交医学问题并返回回答（API-01）。

    请求体：{"question": str, "method": "llm" | "rag" | "graphrag"}
    """
    payload = request.get_json(silent=True) or {}
    question = (payload.get("question") or "").strip()
    method = (payload.get("method") or "").strip()

    if not question:
        return fail("问题内容不能为空", code="INVALID_PARAMS")
    if len(question) > MAX_QUESTION_LENGTH:
        return fail(f"问题内容不能超过 {MAX_QUESTION_LENGTH} 个字符", code="INVALID_PARAMS")
    if method not in qa_service.METHODS:
        return fail("问答方式必须是 llm、rag 或 graphrag", code="INVALID_PARAMS")

    try:
        result = qa_service.ask(question, method)
    except qa_service.QAError as exc:
        return fail(str(exc), code="QA_ERROR")

    return success(result)


@bp.get("/history")
def history():
    """获取问答记录（API-02，P1 功能，后续实现）。"""
    return fail("问答历史功能将在后续步骤实现", code="NOT_IMPLEMENTED")
