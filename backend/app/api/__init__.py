"""API 蓝图注册。"""

from app.api import evaluation, graph, health_assessment, qa, system


def register_blueprints(app):
    app.register_blueprint(system.bp)
    app.register_blueprint(qa.bp)
    app.register_blueprint(graph.bp)
    app.register_blueprint(evaluation.bp)
    # 新增模块：健康风险评估（独立蓝图，不影响既有接口）
    app.register_blueprint(health_assessment.bp)
