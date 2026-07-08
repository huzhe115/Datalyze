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


def _apply_filter(df, filter_col, filter_value):
    """通用筛选逻辑，多个工具共用"""
    if filter_col and filter_value:
        if filter_col not in df.columns:
            return None, f"筛选列 '{filter_col}' 不存在，可用: {list(df.columns)}"
        df = df[df[filter_col].astype(str).str.contains(str(filter_value), na=False)]
        if len(df) == 0:
            return None, f"筛选 '{filter_col}={filter_value}' 后没有数据"
    return df, None


@tool
def analyze_data(
    file_path: str,
    groupby: str,
    column: str,
    agg_func: str = "sum",
    top_n: int = 0,
    filter_col: str = "",
    filter_value: str = "",
) -> dict:
    """对数据文件的某一数值列做分组聚合计算，全部计算在 pandas 中完成，
    返回的是计算结果（不是原始数据）。

    调用时机：已经调用过 parse_file 了解了列名，需要按某个维度统计数值时。

    参数：
    - file_path:    数据文件路径
    - groupby:      按哪个列分组（如 "region"、"product"、"channel"）
    - column:       要统计的数值列名（如 "revenue"、"profit"、"cost"）
    - agg_func:     聚合方式："sum"（求和）、"mean"（平均值）、"count"（计数）、
                    "min"（最小值）、"max"（最大值），默认 "sum"
    - top_n:        只返回前N名，0=全部。正数=Top N，负数=Bottom N
    - filter_col:   可选，先按此列筛选数据（如 "品牌"）
    - filter_value: 可选，筛选的匹配值（如 "理想"，支持模糊匹配）

    返回示例：
    {"groups": {"华东": 1234567.0, "华南": 987654.0}, "total": 2222221.0,
     "contribution_pct": {"华东": 55.6, "华南": 44.4}}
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

    allowed_aggs = {"sum", "mean", "count", "min", "max"}
    if agg_func not in allowed_aggs:
        return {"error": f"不支持的聚合方式 '{agg_func}'，可用: {list(allowed_aggs)}"}

    if not pd.api.types.is_numeric_dtype(df[column]):
        return {"error": f"列 '{column}' 不是数值类型 (dtype={df[column].dtype})，不能做 {agg_func}"}

    # ===== 3. 筛选 =====
    df, err = _apply_filter(df, filter_col, filter_value)
    if err:
        return {"error": err}

    # ===== 4. 处理缺失值 =====
    before = len(df)
    df_clean = df.dropna(subset=[column])
    dropped = before - len(df_clean)
    if dropped > 0:
        print(f"[analyze_data] '{column}' 有 {dropped} 个空值，已自动跳过")

    # ===== 5. 分组聚合 =====
    agg_method = getattr(df_clean.groupby(groupby)[column], agg_func)
    result_series = agg_method()

    # ===== 6. Top-N / Bottom-N =====
    if top_n > 0:
        result_series = result_series.sort_values(ascending=False).head(top_n)
    elif top_n < 0:
        result_series = result_series.sort_values(ascending=True).head(-top_n)

    # ===== 7. 组装返回值 =====
    groups = result_series.to_dict()
    groups = {str(k): round(float(v), 2) for k, v in groups.items()}

    total = round(sum(groups.values()), 2)

    # 占比
    contribution_pct = {}
    if total > 0:
        contribution_pct = {k: round(v / total * 100, 1) for k, v in groups.items()}

    return {
        "groups": groups,
        "total": total,
        "contribution_pct": contribution_pct,
        "missing_dropped": dropped,
    }



@tool
def analyze_trend(
    file_path: str,
    date_column: str,
    value_column: str,
    groupby: str = "",
    agg_func: str = "sum",
    freq: str = "ME",
    filter_col: str = "",
    filter_value: str = "",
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
    - filter_col:   可选，先按此列筛选（如 "品牌"）
    - filter_value: 可选，筛选匹配值（如 "理想"）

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

    # ===== 1.5. 筛选 =====
    df, err = _apply_filter(df, filter_col, filter_value)
    if err:
        return {"error": err}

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
def compute_metric(
    file_path: str,
    col_a: str,
    col_b: str,
    operation: str = "divide",
    groupby: str = "",
    filter_col: str = "",
    filter_value: str = "",
) -> dict:
    """计算两个数值列的派生指标（如利润率=利润/销售额），可选分组聚合。

    调用时机：用户想看"利润率"、"毛利率"、"单车利润"等派生指标时。
    比如 col_a="利润", col_b="销售额", operation="divide" → 得到利润率。

    参数：
    - file_path:    数据文件路径
    - col_a:        分子列（或被减数/被加数）
    - col_b:        分母列（或减数/加数）
    - operation:    运算类型："divide"（÷）、"subtract"（−）、"add"（+）、"multiply"（×）
    - groupby:      可选，按哪个列分组后计算
    - filter_col:   可选，先按此列筛选（如 "品牌"）
    - filter_value: 可选，筛选匹配值（如 "理想"）

    返回示例（有 groupby）：
    {"groups": {"华东": 0.35, "华南": 0.28}, "total": 0.31,
     "metric_name": "col_a/col_b", "contribution_pct": {...}}
    """
    path = Path(file_path)
    suffix = path.suffix.lower()

    if suffix == ".csv":
        df = pd.read_csv(file_path)
    elif suffix in (".xlsx", ".xls"):
        df = pd.read_excel(file_path)
    else:
        return {"error": f"不支持的文件类型: {suffix}"}

    # 筛选
    df, err = _apply_filter(df, filter_col, filter_value)
    if err:
        return {"error": err}

    if col_a not in df.columns:
        return {"error": f"列 '{col_a}' 不存在，可用: {list(df.columns)}"}
    if col_b not in df.columns:
        return {"error": f"列 '{col_b}' 不存在，可用: {list(df.columns)}"}
    if groupby and groupby not in df.columns:
        return {"error": f"分组列 '{groupby}' 不存在，可用: {list(df.columns)}"}

    if not pd.api.types.is_numeric_dtype(df[col_a]) or not pd.api.types.is_numeric_dtype(df[col_b]):
        return {"error": f"'{col_a}' 和 '{col_b}' 必须都是数值列"}

    ops = {
        "divide": lambda a, b: a / b.replace(0, None),
        "subtract": lambda a, b: a - b,
        "add": lambda a, b: a + b,
        "multiply": lambda a, b: a * b,
    }
    if operation not in ops:
        return {"error": f"不支持的运算 '{operation}'，可用: {list(ops.keys())}"}

    df["__metric__"] = ops[operation](df[col_a], df[col_b])

    metric_name_map = {"divide": f"{col_a}/{col_b}", "subtract": f"{col_a}−{col_b}",
                       "add": f"{col_a}+{col_b}", "multiply": f"{col_a}×{col_b}"}
    metric_name = metric_name_map[operation]

    if groupby:
        groups = df.groupby(groupby)["__metric__"].mean()
        groups = {str(k): round(float(v), 4) for k, v in groups.to_dict().items()}
        total = round(float(df["__metric__"].mean()), 4)
        contribution_pct = {}
        return {
            "groups": groups,
            "total": total,
            "metric_name": metric_name,
            "contribution_pct": contribution_pct,
        }
    else:
        avg = round(float(df["__metric__"].mean()), 4)
        return {
            "total": avg,
            "metric_name": metric_name,
            "description": f"全体{metric_name} = {avg}",
        }


@tool
def analyze_yoy(
    file_path: str,
    date_column: str,
    value_column: str,
    period: str = "YoY",
    agg_func: str = "sum",
) -> dict:
    """同比/环比分析：比较当前周期与对比周期的变化。

    调用时机：用户想看"同比增长"、"环比变化"、"与去年同期对比"时。

    参数：
    - file_path:    数据文件路径
    - date_column:  日期列名
    - value_column: 数值列名
    - period:       对比类型："YoY"（同比，与去年同期比）、"MoM"（环比，与上月比）、"QoQ"（与上季度比）
    - agg_func:     聚合方式，默认 "sum"

    返回示例：
    {"labels": ["2024-01", "2024-02", ...],
     "current": [100, 200, ...],
     "previous": [90, 180, ...],
     "change": [10, 20, ...],
     "change_pct": [11.1, 11.1, ...],
     "period": "YoY"}
    """
    path = Path(file_path)
    suffix = path.suffix.lower()

    if suffix == ".csv":
        df = pd.read_csv(file_path)
    elif suffix in (".xlsx", ".xls"):
        df = pd.read_excel(file_path)
    else:
        return {"error": f"不支持的文件类型: {suffix}"}

    if date_column not in df.columns:
        return {"error": f"日期列 '{date_column}' 不存在，可用: {list(df.columns)}"}
    if value_column not in df.columns:
        return {"error": f"数值列 '{value_column}' 不存在，可用: {list(df.columns)}"}

    if not pd.api.types.is_numeric_dtype(df[value_column]):
        return {"error": f"列 '{value_column}' 不是数值类型"}

    if not pd.api.types.is_datetime64_any_dtype(df[date_column]):
        df[date_column] = pd.to_datetime(df[date_column])

    df_clean = df.dropna(subset=[value_column])

    freq_map = {"YoY": "YE", "MoM": "ME", "QoQ": "QE"}
    if period not in freq_map:
        return {"error": f"不支持的对比类型 '{period}'，可用: {list(freq_map.keys())}"}

    freq = freq_map[period]
    grouper = pd.Grouper(key=date_column, freq=freq)
    agg_method = getattr(df_clean.groupby(grouper)[value_column], agg_func)
    current = agg_method()

    labels = [str(d).split(" ")[0] for d in current.index]
    current_vals = [round(float(v), 2) for v in current.tolist()]

    shift_periods = 1
    prev_vals = [None] * len(current_vals)
    change_vals = [None] * len(current_vals)
    change_pcts = [None] * len(current_vals)

    for i in range(len(current_vals)):
        prev_idx = i - shift_periods
        if prev_idx >= 0:
            prev_vals[i] = current_vals[prev_idx]
            change_vals[i] = round(current_vals[i] - current_vals[prev_idx], 2)
            if current_vals[prev_idx] != 0:
                change_pcts[i] = round((current_vals[i] - current_vals[prev_idx]) / abs(current_vals[prev_idx]) * 100, 1)

    period_labels = {"YoY": "同比", "MoM": "环比", "QoQ": "季环比"}
    return {
        "labels": labels,
        "current": current_vals,
        "previous": prev_vals,
        "change": change_vals,
        "change_pct": change_pcts,
        "period": period_labels.get(period, period),
    }


@tool
def generate_chart_json(
    data: dict,
    chart_type: str,
    title: str,
    label_name: str = "类别",
    value_name: str = "数值",
    unit: str = "",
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
    - unit:        单位（如 "元"、"万元"、"辆"、"%"），会显示在图表上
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
            "unit": unit,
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
            "unit": unit,
            "animation": "grow",
        }

    else:
        return {"error": "data 缺少 'groups' 或 'series' 字段，无法识别格式"}