"""条件表达式求值（问卷条件显隐与规则引擎共用）。

表达式采用 JSON 描述，支持三种组合与若干比较运算：

    {"question": "q1", "op": "eq", "value": "yes"}
    {"all": [expr, expr]}
    {"any": [expr, expr]}
    {"not": expr}

未作答的问题默认使条件为假（``answered`` / ``unanswered`` 例外），
这样可以保证「缺答案 → 不命中规则」，而不是把缺失当成阳性。
"""

OPERATORS = (
    "eq",
    "ne",
    "in",
    "not_in",
    "gt",
    "gte",
    "lt",
    "lte",
    "answered",
    "unanswered",
    "contains",
    "not_contains",
)

COMPARABLE_OPS = ("gt", "gte", "lt", "lte")


class ConditionError(Exception):
    """条件表达式不合法。"""


def evaluate(expression: dict, answers: dict, context: dict | None = None) -> bool:
    """对单个条件表达式求值。"""
    if not isinstance(expression, dict):
        raise ConditionError("条件必须是 JSON 对象")

    if "all" in expression:
        items = expression["all"]
        if not isinstance(items, list) or not items:
            raise ConditionError("all 必须是非空数组")
        return all(evaluate(item, answers, context) for item in items)

    if "any" in expression:
        items = expression["any"]
        if not isinstance(items, list) or not items:
            raise ConditionError("any 必须是非空数组")
        return any(evaluate(item, answers, context) for item in items)

    if "not" in expression:
        return not evaluate(expression["not"], answers, context)

    question_id = expression.get("question")
    op = expression.get("op")
    if not question_id or op not in OPERATORS:
        raise ConditionError(f"条件缺少合法的 question/op：{expression!r}")

    if question_id in answers:
        actual = answers[question_id]
        answered = actual is not None
    elif context and question_id in context:
        actual = context[question_id]
        answered = actual is not None
    else:
        actual = None
        answered = False

    if op == "answered":
        return answered
    if op == "unanswered":
        return not answered
    if not answered:
        return False

    expected = expression.get("value")

    if op == "eq":
        return actual == expected
    if op == "ne":
        return actual != expected
    if op == "in":
        return _ensure_list(expected) and actual in expected
    if op == "not_in":
        return _ensure_list(expected) and actual not in expected
    if op == "contains":
        return isinstance(actual, list) and expected in actual
    if op == "not_contains":
        return isinstance(actual, list) and expected not in actual
    if op in COMPARABLE_OPS:
        return _compare(actual, expected, op)

    raise ConditionError(f"未实现的条件运算符：{op}")


def _ensure_list(value) -> bool:
    if not isinstance(value, list):
        raise ConditionError("in / not_in 的 value 必须是数组")
    return True


def _compare(actual, expected, op: str) -> bool:
    try:
        left = float(actual)
        right = float(expected)
    except (TypeError, ValueError) as exc:
        raise ConditionError(f"运算符 {op} 需要可比较的数值：{actual!r} / {expected!r}") from exc

    if op == "gt":
        return left > right
    if op == "gte":
        return left >= right
    if op == "lt":
        return left < right
    return left <= right


def references(expression: dict) -> set[str]:
    """收集表达式引用的问题 ID（用于配置校验）。"""
    found: set[str] = set()
    if not isinstance(expression, dict):
        return found
    for key in ("all", "any"):
        for item in expression.get(key) or []:
            found |= references(item)
    if "not" in expression:
        found |= references(expression["not"])
    if expression.get("question"):
        found.add(expression["question"])
    return found
