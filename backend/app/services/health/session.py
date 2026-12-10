"""匿名评估会话。

当前系统没有用户认证体系，评估记录无法绑定真实用户身份。为保证「历史记录」
功能可用，同时不引入虚假的身份体系，这里采用最小方案：

- 首次访问时下发一个随机 ID（uuid4），通过 HttpOnly Cookie 保存；
- 该 ID 只是浏览器会话标识，不是账号，也不代表任何真实身份；
- 清除 Cookie、更换浏览器或换设备后，历史记录无法找回（记录本身仍在数据库中）；
- 同一台机器上使用同一浏览器的人都能看到该会话的历史记录。

上述限制必须在接口文档、页面提示和项目说明中如实写明。
"""

import re
import uuid

from flask import Response, g, request

from app.config import Config

COOKIE_NAME = Config.ASSESSMENT_SESSION_COOKIE or "ha_session"
_SESSION_RE = re.compile(r"^[0-9a-f]{32}$")


def _is_valid(session_id: str | None) -> bool:
    return bool(session_id) and bool(_SESSION_RE.match(session_id))


def get_session_id() -> str | None:
    """读取当前请求的匿名会话 ID（不创建）。"""
    cached = getattr(g, "ha_session_id", None)
    if cached:
        return cached

    from_cookie = (request.cookies.get(COOKIE_NAME) or "").strip()
    if _is_valid(from_cookie):
        g.ha_session_id = from_cookie
        return from_cookie

    from_header = (request.headers.get("X-Assessment-Session") or "").strip().lower()
    if _is_valid(from_header):
        # 允许前端显式携带（例如同一设备的不同标签页），仍视为匿名标识
        g.ha_session_id = from_header
        return from_header

    return None


def ensure_session_id() -> tuple[str, bool]:
    """返回 (会话 ID, 是否新建)。"""
    existing = get_session_id()
    if existing:
        return existing, False
    session_id = uuid.uuid4().hex
    g.ha_session_id = session_id
    return session_id, True


def attach_cookie(response: Response, session_id: str) -> Response:
    response.set_cookie(
        COOKIE_NAME,
        session_id,
        max_age=int(Config.ASSESSMENT_SESSION_DAYS) * 24 * 3600,
        httponly=True,
        samesite="Lax",
        path="/",
    )
    return response


def cookie_name() -> str:
    return COOKIE_NAME
