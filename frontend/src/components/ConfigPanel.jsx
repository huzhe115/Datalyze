import ReactECharts from 'echarts-for-react'

export default function ConfigPanel({
  summary,
  groupChart,
  trendChart,
  filteredTrend,
  trendMetric,
  trendMetrics,
  onTrendMetricChange,
}) {
  return (
    <aside className="config-panel">
      {/* ===== KPI 摘要卡片 ===== */}
      {summary && summary.length > 0 && (
        <div className="kpi-row">
          {summary.map((item, i) => (
            <div key={i} className={`kpi-card${item.highlight ? ' highlight' : ''}`}>
              <div className="kpi-label">{item.label}</div>
              <div className="kpi-value">
                {fmtNum(item.value)}
                {item.unit && <span className="kpi-unit"> {item.unit}</span>}
              </div>
            </div>
          ))}
        </div>
      )}

      {/* ===== 上半：饼图/柱状图 ===== */}
      <div className="panel-section" style={{ minHeight: '42%' }}>
        <div className="panel-header">
          <span className="panel-title">分类统计</span>
          {groupChart && <span className="panel-badge">{typeLabel(groupChart.chart_type)}</span>}
        </div>
        <div className="panel-chart-box">
          {groupChart ? (
            <ChartRenderer chart={groupChart} />
          ) : (
            <EmptyHint text="暂无分类数据" />
          )}
        </div>
      </div>

      {/* 分隔 */}
      <div className="panel-divider" />

      {/* ===== 下半：折线图趋势 ===== */}
      <div className="panel-section flex-1">
        <div className="panel-header">
          <span className="panel-title">趋势分析</span>
          {trendChart && <span className="panel-badge">折线图</span>}
        </div>

        {trendChart ? (
          <>
            <select
              className="config-select"
              value={trendMetric}
              onChange={e => onTrendMetricChange(e.target.value)}
            >
              {trendMetrics.map(m => (
                <option key={m} value={m}>{m}</option>
              ))}
            </select>
            <div className="panel-chart-box">
              <ChartRenderer chart={filteredTrend} />
            </div>
          </>
        ) : (
          <EmptyHint text="暂无趋势数据" />
        )}
      </div>
    </aside>
  )
}

function EmptyHint({ text }) {
  return (
    <div className="chart-empty">
      <div className="empty-icon-sm">📊</div>
      <div>{text}</div>
    </div>
  )
}

function ChartRenderer({ chart }) {
  const isPie = chart.chart_type === 'pie'
  const dataset = chart.datasets?.[0] || {}
  const unit = chart.unit || ''
  const unitSuffix = unit ? ` ${unit}` : ''

  const option = isPie
    ? {
        tooltip: {
          trigger: 'item',
          formatter: (p) => `${p.name}: ${fmtNum(p.value)}${unitSuffix} (${p.percent}%)`,
        },
        legend: { bottom: 0, textStyle: { color: '#6e6e73', fontSize: 10 } },
        series: [{
          type: 'pie',
          radius: ['35%', '58%'],
          center: ['50%', '43%'],
          itemStyle: { borderRadius: 3, borderColor: '#ffffff', borderWidth: 2 },
          label: {
            color: '#1d1d1f',
            fontSize: 11,
            formatter: (p) => `${p.name}\n${fmtNum(p.value)}${unitSuffix}`,
          },
          data: chart.labels.map((l, i) => ({ name: l, value: dataset.data[i] })),
        }],
        color: ['#4f8cff', '#34d399', '#fbbf24', '#f87171', '#a78bfa', '#f472b6'],
      }
    : {
        tooltip: {
          trigger: 'axis',
          formatter: (params) => {
            const p = Array.isArray(params) ? params[0] : params
            return `${p.name}<br/>${p.marker || ''} <strong>${fmtNum(p.value)}${unitSuffix}</strong>`
          },
        },
        legend: { show: false },
        grid: { left: 52, right: 16, top: 14, bottom: chart.labels.length > 12 ? 44 : 28 },
        xAxis: {
          type: 'category',
          data: chart.labels,
          axisLine: { lineStyle: { color: '#e5e5ea' } },
          axisLabel: { color: '#6e6e73', fontSize: 10, rotate: chart.labels.length > 12 ? 45 : 0 },
        },
        yAxis: {
          type: 'value',
          splitLine: { lineStyle: { color: '#f0f0f5' } },
          axisLabel: { color: '#6e6e73', fontSize: 10, formatter: fmtNum },
          name: unitLabel(chart, unit),
          nameTextStyle: { color: '#aeaeb2', fontSize: 10 },
        },
        series: chart.datasets.map(ds => ({
          name: ds.label,
          type: chart.chart_type,
          data: ds.data,
          ...(chart.chart_type === 'line'
            ? { smooth: true, symbol: 'circle', symbolSize: 3, lineStyle: { width: 2 } }
            : { barWidth: '50%' }),
        })),
        color: ['#4f8cff', '#34d399', '#fbbf24', '#f87171', '#a78bfa', '#f472b6'],
      }

  return <ReactECharts option={option} style={{ height: 240 }} opts={{ renderer: 'svg' }} />
}

// 智能格式化数字，加单位
function fmtNum(v) {
  if (v == null) return ''
  if (Math.abs(v) >= 1e8) return (v / 1e8).toFixed(1) + '亿'
  if (Math.abs(v) >= 1e4) return (v / 1e4).toFixed(1) + '万'
  return v.toLocaleString()
}

// Y 轴单位：优先用图表的 unit，结合量级自动缩放
function unitLabel(chart, unit) {
  const allValues = chart.datasets.flatMap(d => d.data)
  const max = Math.max(...allValues)
  if (!unit) {
    if (max >= 1e8) return '单位：亿'
    if (max >= 1e4) return '单位：万'
    return ''
  }
  if (max >= 1e8) return `单位：亿${unit}`
  if (max >= 1e4) return `单位：万${unit}`
  return `单位：${unit}`
}

function typeLabel(t) {
  return { pie: '饼图', bar: '柱状图', line: '折线图' }[t] || t
}
