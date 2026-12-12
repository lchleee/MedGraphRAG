"""生成论文示意图的 HTML（随后用 Chrome 截图成 PNG）。

设计约束：最终以 15cm 宽度排入 A4 正文，故画布固定 1400px 宽，
正文字号不小于 24px（约 8pt），元素间距充足，避免文字挤压与标注重叠。
"""

from pathlib import Path

OUT = Path(__file__).resolve().parent / "html"
OUT.mkdir(parents=True, exist_ok=True)

BASE_CSS = """
* { box-sizing: border-box; }
body { margin: 0; background: #ffffff; font-family: "Microsoft YaHei", "SimHei", sans-serif;
       color: #111827; -webkit-font-smoothing: antialiased; }
.stage { width: 1400px; padding: 34px 40px; }
.layer { display: flex; align-items: center; gap: 26px; border: 2px solid #0e7c7b;
         border-radius: 14px; background: #eef5f5; padding: 18px 24px; }
.layer .name { flex: none; width: 128px; font-size: 24px; font-weight: 700; color: #0e7c7b; }
.layer .items { font-size: 25px; line-height: 1.5; }
.layer .items .s { font-size: 21px; color: #4b5563; }
.down { width: 3px; height: 34px; background: #9aa5b1; margin: 4px auto 8px; position: relative; }
.down::after { content: ""; position: absolute; left: -7px; bottom: -10px; width: 0; height: 0;
               border: 8px solid transparent; border-top: 13px solid #9aa5b1; }
.flow { display: flex; align-items: center; }
.step { flex: 1; border: 2px solid #0e7c7b; border-radius: 14px; background: #eef5f5;
        padding: 18px 14px; text-align: center; }
.step .t { font-size: 24px; font-weight: 700; }
.step .s { font-size: 20px; color: #4b5563; margin-top: 8px; line-height: 1.4; }
.to { flex: none; width: 52px; text-align: center; font-size: 34px; color: #9aa5b1; }
.row { display: flex; gap: 40px; align-items: flex-start; }
.col { flex: 1; }
.node { border: 2px solid #0e7c7b; border-radius: 14px; background: #eef5f5;
        padding: 18px 22px; text-align: center; font-size: 25px; line-height: 1.45; }
.node .t { font-weight: 700; }
.node .s { font-size: 21px; color: #4b5563; margin-top: 6px; }
.caption { font-size: 21px; color: #4b5563; text-align: center; margin-top: 10px; }
.vertical { display: flex; flex-direction: column; align-items: stretch; }
.vdown { width: 3px; height: 30px; background: #9aa5b1; margin: 0 auto; position: relative; }
.vdown::after { content: ""; position: absolute; left: -7px; bottom: -10px; width: 0; height: 0;
                border: 8px solid transparent; border-top: 13px solid #9aa5b1; }
"""


def page(body: str, extra_css: str = "") -> str:
    return f"""<!doctype html><html><head><meta charset="utf-8">
<style>{BASE_CSS}{extra_css}</style></head><body><div class="stage">{body}</div></body></html>"""


# ---------------------------------------------------------------- 图3-1 架构
def fig_architecture() -> str:
    layers = [
        ("展示层", "医学问答 · 知识图谱 · 实验对比 · 健康评估",
         "Vue 3 + TypeScript + Element Plus + ECharts"),
        ("接口层", "21 个 REST 接口", "/api/qa · /api/graph · /api/evaluation · /api/health-assessment"),
        ("服务层", "问答调度 · 实体匹配 · 证据对齐 · 图谱查询 · 向量检索 · 规则引擎 · 报告生成", ""),
        ("数据层", "Neo4j（233 实体 / 404 关系） · ChromaDB（160 条片段） · SQLite（会话与报告） · 配置文件", ""),
        ("外部服务", "DeepSeek deepseek-chat · 本地嵌入模型 bge-small-zh-v1.5", ""),
    ]
    parts = []
    for i, (name, items, sub) in enumerate(layers):
        sub_html = f'<div class="s">{sub}</div>' if sub else ""
        parts.append(
            f'<div class="layer"><div class="name">{name}</div>'
            f'<div class="items">{items}{sub_html}</div></div>'
        )
        if i < len(layers) - 1:
            parts.append('<div class="down"></div>')
    return page("".join(parts), ".down { margin: 4px auto 10px; }")


# ---------------------------------------------------------------- 图3-2 流水线
def fig_pipeline() -> str:
    steps = [
        ("种子数据", "seed_data.py"),
        ("规范化", "实体 / 关系 / 片段 / 别名"),
        ("结构校验", "唯一性 · 关系方向 · 引用"),
        ("图谱导入", "import_to_neo4j.py"),
        ("向量化", "build_vector_store.py"),
    ]
    parts = []
    for i, (title, sub) in enumerate(steps):
        parts.append(f'<div class="step"><div class="t">{title}</div><div class="s">{sub}</div></div>')
        if i < len(steps) - 1:
            parts.append('<div class="to">→</div>')
    body = f'<div class="flow">{"".join(parts)}</div>'
    body += (
        '<div style="display:flex;gap:40px;margin-top:26px;justify-content:center">'
        '<div class="node" style="flex:0 0 420px">Neo4j 知识图谱</div>'
        '<div class="node" style="flex:0 0 420px">ChromaDB 向量库</div>'
        "</div>"
    )
    return page(body)


# ---------------------------------------------------------------- 图3-3 图谱模式
def fig_schema() -> str:
    svg = """
<svg width="1320" height="700" viewBox="0 0 1320 700" xmlns="http://www.w3.org/2000/svg"
     font-family="Microsoft YaHei, SimHei, sans-serif">
  <defs>
    <marker id="arrow" markerWidth="14" markerHeight="14" refX="11" refY="7" orient="auto">
      <path d="M0,0 L14,7 L0,14 z" fill="#6b7280"/>
    </marker>
    <marker id="arrowRed" markerWidth="14" markerHeight="14" refX="11" refY="7" orient="auto">
      <path d="M0,0 L14,7 L0,14 z" fill="#c0504d"/>
    </marker>
  </defs>

  <!-- 疾病 -->
  <rect x="510" y="150" width="300" height="118" rx="14" fill="#fde8e8" stroke="#c0504d" stroke-width="2.5"/>
  <text x="660" y="196" text-anchor="middle" font-size="30" font-weight="700" fill="#111827">疾病 Disease</text>
  <text x="660" y="238" text-anchor="middle" font-size="25" fill="#4b5563">40 个</text>

  <!-- 症状 -->
  <rect x="120" y="430" width="280" height="112" rx="14" fill="#fdf3e0" stroke="#d98500" stroke-width="2.5"/>
  <text x="260" y="474" text-anchor="middle" font-size="29" font-weight="700" fill="#111827">症状 Symptom</text>
  <text x="260" y="514" text-anchor="middle" font-size="24" fill="#4b5563">88 个</text>

  <!-- 药品 -->
  <rect x="920" y="430" width="280" height="112" rx="14" fill="#e6eef8" stroke="#2f6fb3" stroke-width="2.5"/>
  <text x="1060" y="474" text-anchor="middle" font-size="29" font-weight="700" fill="#111827">药品 Drug</text>
  <text x="1060" y="514" text-anchor="middle" font-size="24" fill="#4b5563">60 个</text>

  <!-- 检查 -->
  <rect x="510" y="560" width="300" height="112" rx="14" fill="#e6f4ea" stroke="#2e7d32" stroke-width="2.5"/>
  <text x="660" y="604" text-anchor="middle" font-size="29" font-weight="700" fill="#111827">检查 Examination</text>
  <text x="660" y="644" text-anchor="middle" font-size="24" fill="#4b5563">45 个</text>

  <!-- 关系：疾病→症状 -->
  <line x1="512" y1="268" x2="352" y2="424" stroke="#6b7280" stroke-width="2.5" marker-end="url(#arrow)"/>
  <text x="360" y="330" font-size="24" fill="#b45309" text-anchor="middle"
        paint-order="stroke" stroke="#ffffff" stroke-width="7">HAS_SYMPTOM</text>

  <!-- 关系：疾病→检查 -->
  <line x1="660" y1="270" x2="660" y2="552" stroke="#6b7280" stroke-width="2.5" marker-end="url(#arrow)"/>
  <text x="668" y="430" font-size="24" fill="#2e7d32" text-anchor="start"
        paint-order="stroke" stroke="#ffffff" stroke-width="7">REQUIRES_TEST</text>

  <!-- 关系：药品→疾病（适应证） -->
  <line x1="998" y1="428" x2="812" y2="272" stroke="#6b7280" stroke-width="2.5" marker-end="url(#arrow)"/>
  <text x="1062" y="318" font-size="24" fill="#1d4ed8" text-anchor="middle"
        paint-order="stroke" stroke="#ffffff" stroke-width="7">INDICATED_FOR</text>
  <text x="1062" y="350" font-size="20" fill="#4b5563" text-anchor="middle"
        paint-order="stroke" stroke="#ffffff" stroke-width="7">（药品 → 疾病）</text>

  <!-- 自环：疾病→疾病 -->
  <path d="M 548 148 C 520 34, 800 34, 772 148" fill="none" stroke="#c0504d" stroke-width="2.5"
        marker-end="url(#arrowRed)"/>
  <text x="660" y="52" font-size="24" fill="#c0504d" text-anchor="middle"
        paint-order="stroke" stroke="#ffffff" stroke-width="7">HAS_COMPLICATION（疾病 → 疾病）</text>
</svg>
"""
    note = ('<div class="caption" style="margin-top:16px">'
            "图谱采用单标签 Entity + type 属性建模，关系统一为 RELATES + type 属性</div>")
    return page(svg + note)


# ---------------------------------------------------------------- 图4-1 问答链路
def fig_qa_flow() -> str:
    body = f"""
<div class="vertical">
  <div class="node"><div class="t">用户问题</div></div>
  <div class="vdown"></div>
  <div class="node"><div class="t">实体识别与意图分析</div>
    <div class="s">别名词典 271 条 · 关键词判断关系类型</div></div>
  <div class="vdown"></div>
  <div class="row">
    <div class="col node"><div class="t">图谱检索</div>
      <div class="s">取实体邻居，按意图过滤</div></div>
    <div class="col node"><div class="t">文本检索</div>
      <div class="s">ChromaDB 余弦相似度 top-k</div></div>
  </div>
  <div class="vdown"></div>
  <div class="node"><div class="t">证据编号与融合</div>
    <div class="s">图谱事实记为 图谱k，文本片段记为 证据k</div></div>
  <div class="vdown"></div>
  <div class="node"><div class="t">提示词组装</div>
    <div class="s">仅依据证据回答 · 逐句标注引用编号</div></div>
  <div class="vdown"></div>
  <div class="node"><div class="t">大语言模型生成回答</div></div>
  <div class="vdown"></div>
  <div class="node" style="border-color:#0e7c7b;background:#dff0f0">
    <div class="t">句子级证据对齐</div>
    <div class="s">模型标注 / 字面高重合 / 部分重合 / 无直接依据</div></div>
</div>
"""
    return page(body)


# ---------------------------------------------------------------- 图4-2 健康评估
def fig_health_flow() -> str:
    steps = [
        ("建立会话", "首次访问下发 Cookie，隔离作答与报告"),
        ("问卷作答", "配置驱动，支持条件显示与必答校验"),
        ("规则引擎", "计分 · 分级 · 红旗判定 · 不适用处理"),
        ("证据组织", "图谱与文本证据；无疾病节点时如实说明"),
        ("报告生成", "模型生成结构化报告；异常时降级为模板"),
        ("存档与历史", "SQLite 保存记录、报告与规则快照"),
    ]
    rows = []
    for i, (title, sub) in enumerate(steps):
        rows.append(
            f'<div class="layer" style="padding:16px 22px">'
            f'<div class="name" style="width:auto;font-size:23px;color:#0e7c7b">'
            f'{i + 1}. {title}</div>'
            f'<div class="items" style="font-size:23px;color:#374151">{sub}</div></div>'
        )
        if i < len(steps) - 1:
            rows.append('<div class="down" style="height:26px;margin:4px auto 8px"></div>')
    return page("".join(rows))


def main():
    files = {
        "fig3-1-architecture.html": fig_architecture(),
        "fig3-2-pipeline.html": fig_pipeline(),
        "fig3-3-schema.html": fig_schema(),
        "fig4-1-qa-flow.html": fig_qa_flow(),
        "fig4-2-health-flow.html": fig_health_flow(),
    }
    for name, content in files.items():
        (OUT / name).write_text(content, encoding="utf-8")
    print("written:", ", ".join(files))


if __name__ == "__main__":
    main()
