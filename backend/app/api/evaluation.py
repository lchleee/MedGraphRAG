"""实验评估接口。

实验数据由 backend/scripts/ 下的脚本产生：
    run_evaluation.py      批量运行三种问答方式，保存原始输出
    build_scoring_sheet.py 生成评分表
    aggregate_metrics.py   汇总为 data/results/metrics.json

本模块读取 metrics.json 对外提供统计结果；数据尚未生成时返回明确的未实现提示，
不返回伪造数据（需求说明书 14.3 节：未验证的内容不得表述为已完成）。
"""

import json
from pathlib import Path

from flask import Blueprint

from app.utils.responses import fail, success

bp = Blueprint("evaluation", __name__, url_prefix="/api/evaluation")

PROJECT_ROOT = Path(__file__).resolve().parents[3]
METRICS_FILE = PROJECT_ROOT / "data" / "results" / "metrics.json"


def _load_metrics() -> dict | None:
    try:
        return json.loads(METRICS_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


@bp.get("/summary")
def summary():
    """实验总体统计（API-08）。"""
    data = _load_metrics()
    if data is None:
        return fail("实验统计数据尚未生成，请先运行对照实验脚本", code="NOT_IMPLEMENTED")

    experiment = data.get("experiment", {})
    return success(
        {
            "total": data.get("test_set", {}).get("questions", 0),
            "finished": experiment.get("calls", 0),
            "failed": experiment.get("failed_calls", 0),
            "generatedAt": data.get("generated_at"),
            "testSet": data.get("test_set", {}),
            "experiment": experiment,
            "metrics": data.get("metrics", []),
        }
    )


@bp.get("/compare")
def compare():
    """三种问答方式的指标对比（API-09）。"""
    data = _load_metrics()
    if data is None:
        return fail("指标对比数据尚未生成，请先运行对照实验脚本", code="NOT_IMPLEMENTED")

    return success(
        {
            "metrics": data.get("metrics", []),
            "generatedAt": data.get("generated_at"),
            "scoring": data.get("scoring", {}),
        }
    )
