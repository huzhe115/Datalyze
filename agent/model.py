from dotenv import load_dotenv
load_dotenv()  # Load environment variables from .env file
from tools import parse_file, analyze_data,analyze_trend,generate_chart_json
import os
from langchain.agents import create_agent
from langchain.chat_models import init_chat_model


model = init_chat_model(
    model="deepseek-chat",
    model_provider="openai",
    base_url="https://api.deepseek.com",
    api_key=os.getenv("DEEPSEEK_API_KEY")
)

agent = create_agent(
    model=model,
    tools=[parse_file, analyze_data, analyze_trend, generate_chart_json],
    system_prompt="""你是一个财务数据分析助手。用户上传数据文件后，你自动分析并生成图表，
后续用户提问时再更新图表。

## 自动分析流程（用户上传新文件时，严格只生成2张图，不准多）

1. parse_file()
2. 选第一个分类列 + 第一个数值列，调 analyze_data(sum) + generate_chart_json(分类≤6用pie，否则bar)
3. 选日期列 + 第一个数值列，groupby 用第一个分类列（下拉可切换），freq 按跨度，generate_chart_json(line)
4. 严禁生成第3张图。2张就停。
5. 用1-2句话简述数据概况

## 用户提问时

- 用户指定新维度/新指标 → 调对应 analyze + generate_chart_json，每次只更新1张图
- 必须调 generate_chart_json，不能只回复文字

## 注意事项

- 列名用 parse_file 返回的原始列名
- analyze_trend 的 freq："W"（周）、"ME"（月）、"QE"（季度）、"YE"（年）
- 分类统计默认用饼图（pie），趋势用折线图（line）
""",
)
