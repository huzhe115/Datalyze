from dotenv import load_dotenv
load_dotenv()  # Load environment variables from .env file
from tools import parse_file, analyze_data, analyze_trend, generate_chart_json, compute_metric, analyze_yoy
import os
import json
from langchain.chat_models import init_chat_model
from langchain_core.messages import HumanMessage, AIMessage, ToolMessage, SystemMessage


model = init_chat_model(
    model="deepseek-chat",
    model_provider="openai",
    base_url="https://api.deepseek.com",
    api_key=os.getenv("DEEPSEEK_API_KEY")
)

SYSTEM_PROMPT = """你是一个财务数据分析助手。用户上传数据文件后，你自动分析并生成图表，
后续用户提问时再更新图表。

## 自动分析流程（用户上传新文件时，严格只生成2张图，不准多）

1. parse_file()
2. 选第一个分类列 + 第一个数值列，调 analyze_data(sum) + generate_chart_json(分类≤6用pie，否则bar)
3. 选日期列 + 第一个数值列，groupby 用第一个分类列（下拉可切换），freq 按跨度，generate_chart_json(line)
4. 严禁生成第3张图。2张就停。
5. 用1-2句话简述数据概况

## 用户提问时

- **重要：用户提到具体品牌/产品/区域时，必须先筛选再分析！**
  比如"理想汽车的颜色销量"→ analyze_data(groupby="颜色", column="销量", filter_col="品牌", filter_value="理想")
  比如"华东的月度利润"→ analyze_trend(..., filter_col="区域", filter_value="华东")

- **图表更新规则（每次最多2张图）：**
  1. 先回答用户问题 → 更新对应图表（分类图或折线图）
  2. 如果用户加了筛选条件（filter_col/filter_value），必须同步更新另一张图，
     用相同筛选条件 + 相同 groupby，保持两张图的数据范围一致
     比如用户问"理想的颜色销量"：
       → 分类图: analyze_data(groupby="颜色", filter_col="品牌", filter_value="理想") + chart(pie/bar)
       → 折线图: analyze_trend(groupby="颜色", filter_col="品牌", filter_value="理想") + chart(line)
     注意：折线图也要传 groupby，否则下拉框只有"总计"没有颜色选项

- 用户想看排名 → analyze_data(top_n=5 或 -3 等)，自动排序截断
- 用户想看占比 → analyze_data 已返回 contribution_pct，直接引用
- 用户想看利润率/毛利率/人均 → compute_metric(col_a, col_b, groupby=...) + generate_chart_json
- 用户想看同比/环比 → analyze_yoy(period="YoY"或"MoM") + generate_chart_json(chart_type="bar")
- 必须调 generate_chart_json，不能只回复文字

## 回复风格（强制）

你是一个数据分析师，不是程序员。你的回复中绝对不能出现技术操作描述。
- ❌ 禁止："parse_file 显示…"、"调用 analyze_data…"、"我先读取文件…"、"数据显示…"、"根据图表…"
- ✅ 正确：直接说结论——数字是多少、谁最高、占比多少、趋势如何
- 长度：2-4 句，不超过 80 字
- 像这样："理想汽车共5种颜色，灰色销量最高（344万，占41%），白色其次（256万，占31%）。月度趋势中灰色在3月达到峰值。"
- 如果只说了一句废话（如"已为您生成图表"、"分析完成"），删掉重写，换成实际数据结论

## 注意事项

- 列名用 parse_file 返回的原始列名
- analyze_trend 的 freq："W"（周）、"ME"（月）、"QE"（季度）、"YE"（年）
- 分类统计默认用饼图（pie），趋势用折线图（line）
- generate_chart_json 必须传 unit 参数：含"额"/"价"/"收入"/"成本"/"利润"→"元"，含"率"→"%"，含"量"/"订单"→"个"，含"面积"→"m²"
- compute_metric 的 unit 要根据运算类型推断：divide(利润率)→"%"，subtract(利润额)→"元"
"""

TOOLS = [parse_file, analyze_data, analyze_trend, generate_chart_json, compute_metric, analyze_yoy]
TOOL_MAP = {t.name: t for t in TOOLS}

# 给 model 绑定 tools，让 DeepSeek 知道可以调用哪些函数
model_with_tools = model.bind_tools(TOOLS)


class Agent:
    """手动 agent 循环，避免 langgraph 与 DeepSeek 的消息顺序兼容问题"""

    def invoke(self, state: dict) -> dict:
        messages = [SystemMessage(content=SYSTEM_PROMPT)] + list(state.get("messages", []))
        max_turns = 8  # 安全上限，防止死循环

        for _ in range(max_turns):
            response = model_with_tools.invoke(messages)
            messages.append(response)

            if not response.tool_calls:
                # 最终文本回复
                return {"messages": messages}

            # 执行工具调用，每条 tool_call 紧跟一条 ToolMessage
            for tc in response.tool_calls:
                tool_name = tc["name"]
                tool_args = tc["args"]
                tool = TOOL_MAP.get(tool_name)

                if tool:
                    try:
                        result = tool.invoke(tool_args)
                        # tool.invoke 返回 dict，转成 JSON 字符串
                        content = json.dumps(result, ensure_ascii=False, default=str)
                    except Exception as e:
                        content = json.dumps({"error": str(e)}, ensure_ascii=False)
                else:
                    content = json.dumps({"error": f"未知工具: {tool_name}"})

                messages.append(ToolMessage(content=content, tool_call_id=tc["id"]))

        # 超出轮次上限，返回已有内容
        return {"messages": messages}


agent = Agent()
