"""工具函数"""

from pathlib import Path
from langchain.tools import tool
import pandas as pd


@tool
def parse_file(file_path: str) -> dict:
    """读取用户上传的 Excel (.xlsx/.xls) 或 CSV (.csv) 文件，
    返回列名、数据类型、统计摘要和前5行样本。
    调用时机：用户上传文件后，必须先调此工具了解文件结构。
    """
    path = Path(file_path)
    suffix = path.suffix.lower()

    # 1. 读文件
    if suffix == ".csv":
        df = pd.read_csv(file_path)
    elif suffix in (".xlsx", ".xls"):
        df = pd.read_excel(file_path)
    else:
        return {"error": f"不支持的文件类型: {suffix}，仅支持 .csv / .xlsx / .xls"}

    # 2. 解析每一列
    columns_info = []
    for col in df.columns:
        col_data = df[col]
        info = {"name": col, "dtype": str(col_data.dtype)}

        if pd.api.types.is_numeric_dtype(col_data):
            info["min"] = round(float(col_data.min()), 2)
            info["max"] = round(float(col_data.max()), 2)
            info["mean"] = round(float(col_data.mean()), 2)
        elif pd.api.types.is_datetime64_any_dtype(col_data):
            info["min"] = str(col_data.min())
            info["max"] = str(col_data.max())
        else:
            info["unique_values"] = int(col_data.nunique())

        info["missing_pct"] = round(col_data.isna().mean() * 100, 1)
        columns_info.append(info)

    # 3. 样本
    sample = df.head(5).to_dict(orient="records")

    return {
        "file_name": path.name, #文件路径
        "row_count": len(df),   #行数
        "column_count": len(df.columns), #列数 
        "columns": columns_info, #列信息
        "sample": sample, #前5行样本
    }


@tool
def analyze_data(
    file_path: str,
    groupby: str,
    column: str,
    agg_func: str = "sum",
) -> dict:
    """对数据文件的某一数值列做分组聚合计算，全部计算在 pandas 中完成，
    返回的是计算结果（不是原始数据）。

    调用时机：已经调用过 parse_file 了解了列名，需要按某个维度统计数值时。

    参数：
    - file_path: 数据文件路径
    - groupby: 按哪个列分组（如 "region"、"product"、"channel"）
    - column: 要统计的数值列名（如 "revenue"、"profit"、"cost"）
    - agg_func: 聚合方式："sum"（求和）、"mean"（平均值）、"count"（计数）、
                "min"（最小值）、"max"（最大值），默认 "sum"

    返回示例：
    {"groups": {"华东": 1234567.0, "华南": 987654.0}, "total": 2222221.0}
    """
    # ===== 1. 读文件 =====
    path = Path(file_path)
    suffix = path.suffix.lower()

    if suffix == ".csv":
        df = pd.read_csv(file_path)
    elif suffix in (".xlsx", ".xls"):
        df = pd.read_excel(file_path)
    else:
        return {"error": f"不支持的文件类型: {suffix}"}

    # ===== 2. 参数校验 =====
    if groupby not in df.columns:
        return {"error": f"分组列 '{groupby}' 不存在，可用: {list(df.columns)}"}
    if column not in df.columns:
        return {"error": f"数值列 '{column}' 不存在，可用: {list(df.columns)}"}

    # 检查 agg_func 是否合法
    allowed_aggs = {"sum", "mean", "count", "min", "max"}
    if agg_func not in allowed_aggs:
        return {"error": f"不支持的聚合方式 '{agg_func}'，可用: {list(allowed_aggs)}"}

    # ===== 3. 检查是否为数值列（字符串列不能 sum） =====
    if not pd.api.types.is_numeric_dtype(df[column]):
        return {"error": f"列 '{column}' 不是数值类型 (dtype={df[column].dtype})，不能做 {agg_func}"}

    # ===== 4. 处理缺失值 =====
    before = len(df)
    df_clean = df.dropna(subset=[column])
    dropped = before - len(df_clean)
    if dropped > 0:
        print(f"[analyze_data] '{column}' 有 {dropped} 个空值，已自动跳过")

    # ===== 5. 分组聚合 =====
    # 用 getattr 把字符串 "sum" 转成真正的 pandas 方法
    agg_method = getattr(df_clean.groupby(groupby)[column], agg_func)
    result_series = agg_method()  # 返回一个 pandas Series

    # ===== 6. 组装返回值 =====
    # to_dict() 把 Series 变成 {"华东": 123, "华南": 456}
    groups = result_series.to_dict()

    # 把 numpy 类型转成 Python 原生类型（否则 JSON 序列化会报错）
    groups = {str(k): round(float(v), 2) for k, v in groups.items()}

    total = round(float(df_clean[column].agg(agg_func)), 2)

    return {
        "groups": groups,          # 分组结果
        "total": total,            # 总计
        "missing_dropped": dropped,  # 跳过了多少空值
    }



@tool
def analyze_trend(
    file_path: str,
    date_column: str,
    value_column: str,
    groupby: str = "",
    agg_func: str = "sum",
    freq: str = "ME",
) -> dict:
    """对时间序列数据做趋势分析：按时间聚合，可再按某个维度拆分多条线。

    调用时机：用户想看"随时间变化的趋势"（如每月销售额走势），
    或想看不同分类的趋势对比（如各地区逐月销售额走势）。

    参数：
    - file_path:    数据文件路径
    - date_column:  日期列名（如 "date"）
    - value_column: 数值列名（如 "revenue"、"sales"）
    - groupby:      可选，按哪个列拆分多条线（如 "region"），不传则只画一条总计线
    - agg_func:     聚合方式，默认 "sum"
    - freq:         时间聚合粒度："W"（周）、"ME"（月，默认）、"QE"（季度）、"YE"（年）

    返回示例（有 groupby）：
    {"labels": ["2024-01", "2024-02"],
     "series": {"华东": [100, 200], "华南": [150, 180], "总计": [250, 380]}}

    返回示例（无 groupby）：
    {"labels": ["2024-01", "2024-02"], "series": {"总计": [250, 380]}}
    """
    # ===== 1. 读文件 =====
    path = Path(file_path)
    suffix = path.suffix.lower()

    if suffix == ".csv":
        df = pd.read_csv(file_path, parse_dates=[date_column] if date_column else False)
    elif suffix in (".xlsx", ".xls"):
        df = pd.read_excel(file_path)
    else:
        return {"error": f"不支持的文件类型: {suffix}"}

    # ===== 2. 参数校验 =====
    if date_column not in df.columns:
        return {"error": f"日期列 '{date_column}' 不存在，可用: {list(df.columns)}"}
    if value_column not in df.columns:
        return {"error": f"数值列 '{value_column}' 不存在，可用: {list(df.columns)}"}
    if groupby and groupby not in df.columns:
        return {"error": f"分组列 '{groupby}' 不存在，可用: {list(df.columns)}"}

    allowed_aggs = {"sum", "mean", "count", "min", "max"}
    if agg_func not in allowed_aggs:
        return {"error": f"不支持的聚合方式 '{agg_func}'，可用: {list(allowed_aggs)}"}

    if not pd.api.types.is_numeric_dtype(df[value_column]):
        return {"error": f"列 '{value_column}' 不是数值类型，不能做 {agg_func}"}

    # freq 校验
    freq_map = {"W": "周", "ME": "月", "QE": "季度", "YE": "年"}
    if freq not in freq_map:
        return {"error": f"不支持的粒度 '{freq}'，可用: {list(freq_map.keys())}"}

    # ===== 3. 处理缺失值 =====
    before = len(df)
    df_clean = df.dropna(subset=[value_column])
    dropped = before - len(df_clean)

    # ===== 4. 尝试把日期列转成 datetime =====
    if not pd.api.types.is_datetime64_any_dtype(df_clean[date_column]):
        df_clean[date_column] = pd.to_datetime(df_clean[date_column])

    # ===== 5. 按时间聚合 + 分组 =====
    # pd.Grouper 把日期按 W/M/Q/Y 桶化，比如 2024-01-07 和 2024-01-14 都算 2024-01
    grouper = pd.Grouper(key=date_column, freq=freq)

    if groupby:
        # 二维分组：时间 × 类别
        agg_method = getattr(
            df_clean.groupby([grouper, groupby])[value_column], agg_func
        )
        pivot = agg_method().unstack(fill_value=0)
        # pivot: 行=时间桶, 列=类别, 值=聚合结果
        series = {
            str(col): [round(float(v), 2) for v in pivot[col].tolist()]
            for col in pivot.columns
        }
    else:
        # 一维分组：只看时间
        agg_method = getattr(df_clean.groupby(grouper)[value_column], agg_func)
        pivot = agg_method()
        series = {}

    # ===== 6. 日期标签 =====
    labels = [str(d).split(" ")[0] for d in pivot.index]

    # ===== 7. 追加"总计"线 =====
    total = df_clean.groupby(grouper)[value_column].agg(agg_func)
    series["总计"] = [round(float(v), 2) for v in total.tolist()]

    return {
        "labels": labels,
        "series": series,
        "missing_dropped": dropped,
        "freq": freq_map[freq],  # LLM 看到中文就知道按什么粒度了
    }


@tool
def generate_chart_json(
    data: dict,
    chart_type: str,
    title: str,
    label_name: str = "类别",
    value_name: str = "数值",
) -> dict:
    """把分析结果转成前端图表 JSON。同时支持两种输入格式：

    格式1（单维分组，来自 analyze_data）：
      {"groups": {"华东": 100, "华南": 200}, "total": 300}
      → datasets 单条

    格式2（时间序列，来自 analyze_trend）：
      {"labels": ["2024-01","2024-02"], "series": {"华东":[100,200], "总计":[250,380]}}
      → datasets 多条（前端下拉切换）

    参数：
    - data:        分析结果，支持格式1（有 "groups"）或格式2（有 "series"）
    - chart_type:  图表类型，支持 "bar"、"pie"、"line"
    - title:       图表标题
    - label_name:  图例名称（格式1才用到），默认 "类别"
    - value_name:  图例名称（格式1才用到），默认 "数值"
    """
    # ===== 1. 参数校验 =====
    allowed_types = {"bar", "pie", "line"}
    if chart_type not in allowed_types:
        return {"error": f"不支持的图表类型 '{chart_type}'，可用: {list(allowed_types)}"}

    # ===== 2. 判断输入格式 =====
    if "series" in data:
        # ---- 格式2：多线时间序列（来自 analyze_trend） ----
        series = data["series"]
        labels = data.get("labels", [])

        datasets = [
            {"label": name, "data": values}
            for name, values in series.items()
        ]

        return {
            "chart_type": chart_type,
            "title": title,
            "labels": labels,
            "datasets": datasets,
            "animation": "grow",
        }

    elif "groups" in data:
        # ---- 格式1：单维分组（来自 analyze_data） ----
        groups = data["groups"]
        if not isinstance(groups, dict) or len(groups) == 0:
            return {"error": "groups 为空或格式错误，无法生成图表"}

        labels = list(groups.keys())
        values = list(groups.values())

        return {
            "chart_type": chart_type,
            "title": title,
            "labels": labels,
            "datasets": [
                {"label": value_name, "data": values}
            ],
            "animation": "grow",
        }

    else:
        return {"error": "data 缺少 'groups' 或 'series' 字段，无法识别格式"}