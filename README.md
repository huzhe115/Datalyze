# Finsight — 智能财务数据分析 Agent

上传 Excel/CSV，AI 自动分析数据并生成可视化图表。支持自然语言对话交互，说出你想看什么，图表即时更新。

## 功能演示

```
拖拽上传 CSV → 自动出饼图 + 折线图
      ↓
"按产品看利润" → 饼图切换为产品利润分布
      ↓
"看季度趋势" → 折线图切换为季度粒度
```

## 核心特性

- **零操作门槛**：拖拽文件即可自动分析，无需手动配置图表
- **自然语言交互**：像聊天一样提问，AI 理解意图并更新图表
- **双图联动**：分类统计图 + 时间趋势图同时展示，右侧面板可切换维度
- **文件历史**：上传过的文件自动缓存，点击切换即可回溯分析结果
- **多格式支持**：`.csv` / `.xlsx` / `.xls` 均可分析
- **任意数据通用**：不绑定特定列名，财务、电商、房产、汽车数据通吃

## 架构

```
┌──────────┐     HTTP/JSON     ┌─────────────┐     Tool Calls    ┌──────────┐
│  React   │ ◄──────────────► │  FastAPI     │ ◄──────────────► │ DeepSeek │
│  前端     │   /api/chat      │  后端 :8000  │   analyze_data  │   LLM    │
│ :5173    │                   │              │   parse_file    │          │
└──────────┘                   └─────────────┘   generate_...   └──────────┘
```

- **前端**：Vite + React + ECharts，三栏布局（历史/对话/图表面板）
- **后端**：FastAPI 接收文件 + 用户消息，调用 LangChain Agent
- **Agent**：DeepSeek 驱动，4 个专用工具自动编排分析流程

## 四个 Agent 工具

| 工具 | 职责 | 输入 | 输出 |
|------|------|------|------|
| `parse_file` | 读懂文件结构 | 文件路径 | 列名/类型/统计摘要/样本 |
| `analyze_data` | 分组聚合计算 | 文件+分组列+数值列 | 分组结果 dict |
| `analyze_trend` | 时间序列分析 | 文件+日期列+数值列+分组+粒度 | 多线时序数据 |
| `generate_chart_json` | 生成图表 JSON | 分析结果+图表类型+标题 | 前端可直接渲染的 JSON |

LLM 作为"指挥官"理解用户意图，选择合适的工具并编排调用顺序。计算公式由 pandas 在工具内部完成，LLM 不直接接触原始数据。

## 图表 JSON 契约

前后端唯一的数据接口，结构固定：

```json
{
  "chart_type": "pie",
  "title": "各地区收入占比",
  "labels": ["华东", "华中", "华北", "华南", "西南"],
  "datasets": [{ "label": "收入(元)", "data": [10173343, 7506499, ...] }],
  "animation": "grow"
}
```

## 技术栈

| 层 | 技术 |
|----|------|
| 前端框架 | React 18 + Vite |
| 图表库 | ECharts (echarts-for-react) |
| 后端框架 | FastAPI + Uvicorn |
| AI 框架 | LangChain (create_agent) |
| LLM | DeepSeek Chat (openai 兼容) |
| 数据处理 | pandas + openpyxl |
| 语言 | Python 3.13 + JavaScript |

## 环境要求

- Python ≥ 3.10
- Node.js ≥ 18
- DeepSeek API Key（[申请地址](https://platform.deepseek.com)）

## 快速开始

### 1. 克隆并安装依赖

```bash
cd agent_something

# Python 后端
python -m venv .venv
source .venv/Scripts/activate   # Windows Git Bash
# .venv\Scripts\Activate.ps1    # Windows PowerShell
pip install -r requirements.txt

# 前端
cd frontend
npm install
```

### 2. 配置 API Key

在 `agent/` 目录下创建 `.env` 文件：

```
DEEPSEEK_API_KEY=sk-xxxxxxxxxxxxxxxx
```

### 3. 启动

**终端 1 — 后端（PowerShell）：**

```powershell
cd C:\Users\X3257\Desktop\Myproject\agent_something\agent
..\.venv\Scripts\Activate.ps1
uvicorn server:app --port 8000 --reload
```

**终端 2 — 前端（PowerShell）：**

```powershell
cd C:\Users\X3257\Desktop\Myproject\agent_something\frontend
npm run dev
```

浏览器打开 Vite 输出的地址（默认 `http://localhost:5173`）。

### 4. 使用

1. 拖拽（或点击 📎）上传 `mock_sales_data.csv`
2. 等待 5-10 秒，右侧自动出现饼图 + 折线图
3. 在输入框提问，比如：
   - "按产品统计利润"
   - "看季度收入趋势"
   - "北京房价分布"
4. 上传新文件自动加入左侧历史，点击可随时切换

## 测试数据

项目包含三份模拟数据：

| 文件 | 规模 | 内容 |
|------|------|------|
| `mock_sales_data.csv` | 200行 × 9列 | 销售数据：地区/产品/渠道/收入/成本/利润 |
| `mock_car_sales.csv` | 800行 × 12列 | 汽车销售：品牌/车型/能源/城市/单价/利润 |
| `mock_house_data.csv` | 500行 × 12列 | 房产数据：城市/区域/面积/单价/装修/地铁 |

## API 文档

### POST /api/chat

分析数据或对话。

**Content-Type**: `multipart/form-data`

**参数**：

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| message | string | 是 | 用户消息 |
| file | file | 否 | 上传的数据文件 |
| file_path | string | 否 | 后端上次返回的文件路径（追问题时用） |

**返回**：

```json
{
  "reply": "AI 的文字回复...",
  "charts": [
    { "chart_type": "pie", "title": "各地区收入占比", "labels": [...], "datasets": [...] },
    { "chart_type": "line", "title": "月度收入趋势", "labels": [...], "datasets": [...] }
  ],
  "file_path": "C:\\...\\uploads\\data.csv"
}
```

- `reply`: AI 的文字分析结果
- `charts`: 图表数组，每次最多 2 张（1分类图 + 1趋势图）
- `file_path`: 上传后生成的实际路径，后续追问题需回传

### GET /api/health

健康检查，返回 `{"status": "ok"}`。

## 项目结构

```
agent_something/
├── agent/
│   ├── model.py           # LangChain Agent 定义
│   ├── tools.py           # 4 个分析工具
│   ├── server.py          # FastAPI 后端
│   └── uploads/           # 上传文件目录
├── frontend/
│   ├── src/
│   │   ├── App.jsx        # 主组件（状态管理/API 调用）
│   │   ├── App.css        # 全局样式（Apple 风格浅色主题）
│   │   └── components/
│   │       ├── Sidebar.jsx      # 左侧栏（历史文件列表）
│   │       ├── ChatArea.jsx     # 中间对话区
│   │       ├── InputArea.jsx    # 底部输入 + 文件上传
│   │       └── ConfigPanel.jsx  # 右侧图表面板（分类+趋势）
│   └── index.html
├── mock_sales_data.csv    # 测试数据
├── mock_car_sales.csv     # 测试数据
├── mock_house_data.csv    # 测试数据
├── requirements.txt       # Python 依赖
└── README.md
```

## 常见问题

**Q: 上传后只看到文字回复，图表没出现？**

确认后端终端有 `--reload`，保存代码会自动重载。刷新浏览器后重试。

**Q: 提示 "请求失败：Failed to fetch"？**

确认后端 8000 端口已启动（`uvicorn server:app --port 8000`），且前端和后端都是本地运行。

**Q: 折线图只有一个"总计"选项？**

这是 AI 偶尔偷懒没按分类拆分。后端的 `_auto_generate_missing` 函数会自动补上按第一个分类列拆分的趋势图。

## License

MIT
