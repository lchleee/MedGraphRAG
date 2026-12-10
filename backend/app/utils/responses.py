"""统一响应结构。

所有接口统一返回 {success, code, message, data, traceId}，
字段约定见需求说明书 7.1 节。
"""

import uuid

from flask import jsonify


def success(data=None, message: str = "请求成功", code: str = "SUCCESS"):
    return jsonify(
        {
            "success": True,
            "code": code,
            "message": message,
            "data": data if data is not None else {},
            "traceId": uuid.uuid4().hex,
        }
    )


def fail(message: str = "请求失败", code: str = "ERROR"):
    return jsonify(
        {
            "success": False,
            "code": code,
            "message": message,
            "data": {},
            "traceId": uuid.uuid4().hex,
        }
    )
