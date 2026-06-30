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

            if msg_type == "AIMessage" and msg.content and not hasattr(msg, "tool_calls"):
                reply = msg.content
            elif msg_type == "AIMessage" and msg.content:
                if not reply:
                    reply = msg.content

            if msg_type == "ToolMessage" and hasattr(msg, "content"):
                try:
                    data = json.loads(msg.content) if isinstance(msg.content, str) else msg.content
                    if isinstance(data, dict) and "chart_type" in data and "datasets" in data:
                        charts.append(data)
                except (json.JSONDecodeError, TypeError):
                    pass

        if not reply:
            for msg in reversed(messages):
                if msg.__class__.__name__ == "AIMessage" and msg.content:
                    reply = msg.content
                    break
    except Exception as e:
        reply = f"AI 分析出错（已用规则兜底）：{str(e)}"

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

    final_charts = [c for c in (group_chart, trend_chart) if c is not None]

    return {
        "reply": reply,
        "charts": final_charts,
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
                chart = generate_chart_json.invoke({
                    "data": data, "chart_type": chart_type,
                    "title": f"各{cat}{num}分布", "label_name": cat, "value_name": num,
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
                chart = generate_chart_json.invoke({
                    "data": data, "chart_type": "line",
                    "title": f"{num}月度趋势", "label_name": "日期", "value_name": num,
                })
                if "error" not in chart:
                    result["trend"] = chart
        except Exception:
            pass

    return result


@app.get("/api/health")
async def health():
    return {"status": "ok"}
