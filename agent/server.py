"""FastAPI 后端 —— 连接 React 前端和 LangChain Agent"""

import sys
from pathlib import Path

# 确保 agent 目录在 path 中，这样 tools 和 model 能正常 import
sys.path.insert(0, str(Path(__file__).parent))

from fastapi import FastAPI, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from langchain_core.messages import HumanMessage
import shutil
import json

from model import agent

app = FastAPI(title="Finsight API")

# 允许前端跨域
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

UPLOAD_DIR = Path(__file__).parent / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)


@app.post("/api/chat")
async def chat(
    message: str = Form(""),
    file: UploadFile | None = File(None),
    file_path: str = Form(""),
):
    """接收用户消息 + 可选文件，返回 AI 回复和图表数据"""

    resolved_path = file_path  # 追问题时前端传过来的

    # ===== 1. 处理上传文件 =====
    if file and file.filename:
        resolved_path = str(UPLOAD_DIR / file.filename)
        with open(resolved_path, "wb") as f:
            shutil.copyfileobj(file.file, f)

    # ===== 2. 构造发给 Agent 的消息 =====
    if resolved_path:
        user_content = f"数据文件路径：{resolved_path}\n\n用户的问题：{message}"
    else:
        user_content = message

    # ===== 3. 调用 Agent =====
    reply = ""
    charts = []
    try:
        result = agent.invoke({"messages": [HumanMessage(content=user_content)]})

        # ===== 4. 解析 Agent 返回值 =====
        messages = result.get("messages", [])
        for msg in messages:
            msg_type = msg.__class__.__name__

            if msg_type == "ToolMessage" and hasattr(msg, "content"):
                try:
                    data = json.loads(msg.content) if isinstance(msg.content, str) else msg.content
                    if isinstance(data, dict) and "chart_type" in data and "datasets" in data:
                        charts.append(data)
                except (json.JSONDecodeError, TypeError):
                    pass

        # 取最后一条 AIMessage 作为回复（优先没有 tool_calls 的，其次有内容的）
        for msg in reversed(messages):
            if msg.__class__.__name__ == "AIMessage":
                content = (msg.content or "").strip()
                # 优先：没有 tool_calls 且有实质内容
                if not hasattr(msg, "tool_calls") and len(content) > 5:
                    reply = content
                    break
                # 其次：有内容但不是废话
                if content and len(content) > 5 and reply == "":
                    if "读取文件" not in content and "parse_file" not in content:
                        reply = content

        if not reply:
            for msg in reversed(messages):
                if msg.__class__.__name__ == "AIMessage" and (msg.content or "").strip():
                    reply = (msg.content or "").strip()
                    break
    except Exception as e:
        reply = f"AI 分析出错（已用规则兜底）：{str(e)}"

    # ===== 4.5 回复太短或是废话 → 从图表数据自动生成 =====
    if len(reply) < 10 or "读取文件" in reply or "parse_file" in reply or "调用" in reply:
        reply = _summarize_charts(charts, reply)

    # ===== 5. 图表裁剪 + 兜底补全 =====
    group_chart = None
    trend_chart = None
    for c in charts:
        if c["chart_type"] in ("pie", "bar") and group_chart is None:
            group_chart = c
        elif c["chart_type"] == "line" and trend_chart is None:
            trend_chart = c

    # 如果 AI 没生成某张图，自动补上
    if resolved_path and (group_chart is None or trend_chart is None):
        try:
            missing = _auto_generate_missing(resolved_path, group_chart, trend_chart)
            if group_chart is None:
                group_chart = missing.get("group")
            if trend_chart is None:
                trend_chart = missing.get("trend")
        except Exception:
            pass  # 兜底失败就算了

    # ===== 6. 确保折线图有"总计" =====
    if trend_chart:
        labels = [d["label"] for d in trend_chart.get("datasets", [])]
        if "总计" not in labels and len(trend_chart.get("datasets", [])) > 1:
            # 多线但没有总计 → 按位置求和补上
            total_data = [round(sum(vals), 2) for vals in zip(*[d["data"] for d in trend_chart["datasets"]])]
            trend_chart["datasets"].append({"label": "总计", "data": total_data})

    final_charts = [c for c in (group_chart, trend_chart) if c is not None]

    # ===== 7. 生成 KPI 摘要 + 推荐问题 =====
    summary = _compute_summary(group_chart)
    suggestions = _generate_suggestions(resolved_path) if resolved_path else []

    return {
        "reply": reply,
        "charts": final_charts,
        "summary": summary,
        "suggestions": suggestions,
        "file_path": resolved_path or "",
    }


def _auto_generate_missing(file_path: str, group_chart, trend_chart) -> dict:
    """AI 没生成某张图时，调用 tool 自动补上"""
    from tools import parse_file, analyze_data, analyze_trend, generate_chart_json
    import pandas as pd

    result = {}

    # 读文件结构
    info = parse_file.invoke({"file_path": file_path})
    if "error" in info:
        return result
    columns = info.get("columns", [])

    # 找日期列（先算，cat_cols 要排除它）
    date_cols = [c["name"] for c in columns if "date" in c["name"].lower() or "日期" in c["name"] or "时间" in c["name"]]
    if not date_cols:
        str_cols = [c["name"] for c in columns if c["dtype"] == "str" and "unique_values" in c]
        date_cols = sorted(str_cols, key=lambda n: -columns[[c["name"] for c in columns].index(n)]["unique_values"])[:1]

    # 分类列：排除日期列，否则 date 会被当成分类列导致按 200 个日期分组
    cat_cols = [c["name"] for c in columns if "unique_values" in c and c["name"] not in date_cols]
    num_cols = [c["name"] for c in columns if "min" in c and "mean" in c]

    if not cat_cols or not num_cols:
        return result

    cat = cat_cols[0]
    num = num_cols[0]
    date_col = date_cols[0] if date_cols else cat

    # 补分类图
    if group_chart is None and cat and num:
        try:
            data = analyze_data.invoke({"file_path": file_path, "groupby": cat, "column": num, "agg_func": "sum"})
            if "error" not in data:
                chart_type = "pie" if len(data["groups"]) <= 6 else "bar"
                unit = _guess_unit(num)
                chart = generate_chart_json.invoke({
                    "data": data, "chart_type": chart_type,
                    "title": f"各{cat}{num}分布", "label_name": cat, "value_name": num,
                    "unit": unit,
                })
                if "error" not in chart:
                    result["group"] = chart
        except Exception:
            pass

    # 补趋势图
    if trend_chart is None and date_col and num:
        try:
            data = analyze_trend.invoke({
                "file_path": file_path, "date_column": date_col,
                "value_column": num, "groupby": cat, "freq": "ME",
            })
            if "error" not in data:
                unit = _guess_unit(num)
                chart = generate_chart_json.invoke({
                    "data": data, "chart_type": "line",
                    "title": f"{num}月度趋势", "label_name": "日期", "value_name": num,
                    "unit": unit,
                })
                if "error" not in chart:
                    result["trend"] = chart
        except Exception:
            pass

    return result


def _compute_summary(group_chart) -> list:
    """从分类图表提取 KPI 摘要卡片"""
    if not group_chart:
        return []
    labels = group_chart.get("labels", [])
    datasets = group_chart.get("datasets", [])
    if not datasets or not labels:
        return []
    values = datasets[0].get("data", [])
    if not values:
        return []
    unit = group_chart.get("unit", "")

    total = round(sum(values), 2)
    avg = round(total / len(values), 2) if values else 0
    max_idx = values.index(max(values))
    max_label = labels[max_idx] if max_idx < len(labels) else ""
    max_val = values[max_idx]

    cards = [
        {"label": "合计", "value": total, "unit": unit, "highlight": True},
        {"label": "均值", "value": avg, "unit": unit},
        {"label": f"最高: {max_label}", "value": max_val, "unit": unit},
    ]
    return cards


def _generate_suggestions(file_path: str) -> list:
    """根据文件结构生成3个推荐问题"""
    try:
        from tools import parse_file
        info = parse_file.invoke({"file_path": file_path})
        if "error" in info:
            return []
        columns = info.get("columns", [])
        cat_cols = [c for c in columns if c.get("unique_values")]
        num_cols = [c for c in columns if "min" in c and "mean" in c]
        date_cols = [c for c in columns if "date" in c["name"].lower() or "日期" in c["name"]]

        if not cat_cols or not num_cols:
            return []

        cat = cat_cols[0]["name"]
        num = num_cols[0]["name"]
        suggestions = []

        # 问题1: 排名
        suggestions.append(f"{num}最高的前5个{cat}是哪些？")
        # 问题2: 分布
        suggestions.append(f"各{cat}的{num}占比如何？")
        # 问题3: 趋势 or 比率
        if date_cols and len(num_cols) > 1:
            num2 = num_cols[1]["name"]
            suggestions.append(f"{num}和{num2}的月度趋势对比？")
        elif len(num_cols) > 1:
            num2 = num_cols[1]["name"]
            suggestions.append(f"各{cat}的{num}与{num2}比率如何？")
        elif date_cols:
            suggestions.append(f"{num}的月度趋势怎样？")
        else:
            suggestions.append(f"哪个{cat}的{num}最低？")

        return suggestions[:3]
    except Exception:
        return []


def _summarize_charts(charts: list, fallback: str) -> str:
    """当 AI 回复是废话时，从图表数据拼一个摘要"""
    if not charts:
        return fallback or "分析完成，请查看右侧图表。"
    parts = []
    for c in charts:
        ctype = c.get("chart_type", "")
        title = c.get("title", "")
        labels = c.get("labels", [])
        datasets = c.get("datasets", [])
        unit = c.get("unit", "")
        if not datasets or not labels:
            continue
        values = datasets[0].get("data", [])
        if not values:
            continue
        # 找最高最低
        mx_idx = values.index(max(values))
        mn_idx = values.index(min(values))
        label = "趋势" if ctype == "line" else "分布"
        parts.append(
            f"{title or label}：{labels[mx_idx]}最高（{_fmt_chart_val(values[mx_idx])}{unit}），"
            f"{labels[mn_idx]}最低（{_fmt_chart_val(values[mn_idx])}{unit}）"
        )
    if not parts:
        return fallback or "分析完成，请查看右侧图表。"
    return "；".join(parts) + "。"


def _fmt_chart_val(v: float) -> str:
    """格式化图表数值"""
    if abs(v) >= 1e8:
        return f"{v / 1e8:.1f}亿"
    if abs(v) >= 1e4:
        return f"{v / 1e4:.1f}万"
    if v == int(v):
        return str(int(v))
    return f"{v:.1f}"


def _guess_unit(col_name: str) -> str:
    """根据列名推测单位"""
    name = col_name.lower()
    if "率" in name or "margin" in name or "rate" in name:
        return "%"
    if "面积" in name or "area" in name:
        return "m²"
    if "价" in name or "price" in name or "单价" in name:
        return "元"
    if "额" in name or "收入" in name or "revenue" in name or "成本" in name or "cost" in name or "利润" in name or "profit" in name:
        return "元"
    if "量" in name or "销量" in name or "订单" in name or "count" in name or "sales" in name:
        return "辆"
    return ""


@app.get("/api/health")
async def health():
    return {"status": "ok"}


