import { useState, useRef, useEffect } from 'react'
import './App.css'
import Sidebar from './components/Sidebar'
import ChatArea from './components/ChatArea'
import InputArea from './components/InputArea'
import ConfigPanel from './components/ConfigPanel'

const API = 'http://localhost:8000'

export default function App() {
  const [messages, setMessages] = useState([])
  const [isDragOver, setIsDragOver] = useState(false)
  const [uploadedFile, setUploadedFile] = useState(null)
  const [currentFilePath, setCurrentFilePath] = useState(null)
  const [loading, setLoading] = useState(false)

  // 图表状态
  const [groupChart, setGroupChart] = useState(null)
  const [trendChart, setTrendChart] = useState(null)
  const [trendMetric, setTrendMetric] = useState('总计')

  // 历史文件
  const [fileHistory, setFileHistory] = useState([])
  const [activeFile, setActiveFile] = useState(null)
  const [suggestions, setSuggestions] = useState([])
  const [summary, setSummary] = useState([])
  const chatEndRef = useRef(null)

  const filteredTrend = trendChart
    ? { ...trendChart, datasets: trendChart.datasets.filter(d => d.label === trendMetric) }
    : null

  const callAPI = async (text, file) => {
    const formData = new FormData()
    formData.append('message', text)
    if (file) {
      formData.append('file', file)
    } else if (currentFilePath) {
      formData.append('file_path', currentFilePath)
    }

    const res = await fetch(`${API}/api/chat`, {
      method: 'POST',
      body: formData,
    })
    const data = await res.json()

    if (data.file_path) {
      setCurrentFilePath(data.file_path)
    }

    return data
  }

  const handleFileAttach = (file) => {
    setUploadedFile(file)
  }

  const applyCharts = (charts) => {
    if (!charts?.length) return
    const group = charts.find(c => c.chart_type === 'pie' || c.chart_type === 'bar')
    const trend = charts.find(c => c.chart_type === 'line')
    // 只更新响应里有的图表类型，不把另一个清掉
    if (group) setGroupChart(group)
    if (trend) {
      setTrendChart(trend)
      setTrendMetric('总计')
    }
  }

  // 保存当前文件到历史
  const saveToHistory = (fileName, filePath, charts, msgs) => {
    setFileHistory(prev => {
      // 去重：同名文件替换旧的
      const filtered = prev.filter(h => h.name !== fileName)
      return [{ name: fileName, filePath, charts, messages: msgs }, ...filtered].slice(0, 20)
    })
    setActiveFile(fileName)
  }

  // 点击历史文件 → 切换视图
  const handleSelectHistory = (item) => {
    setActiveFile(item.name)
    setMessages(item.messages || [])
    applyCharts(item.charts || [])
    setCurrentFilePath(item.filePath)
  }

  // 拖拽文件 → 自动分析
  const handleFileDrop = async (file) => {
    if (!file) {
      setUploadedFile(null)
      return
    }
    const userMsg = {
      id: Date.now(),
      role: 'user',
      content: '上传文件并自动分析',
      file: { name: file.name, size: formatSize(file.size) },
    }
    setMessages([userMsg])
    setUploadedFile(null)
    setLoading(true)

    try {
      const data = await callAPI('分析这个文件', file)
      applyCharts(data.charts)
      setSummary(data.summary || [])
      setSuggestions(data.suggestions || [])
      const assistantMsg = {
        id: Date.now() + 1,
        role: 'assistant',
        content: data.reply || '（无回复）',
      }
      const msgs = [userMsg, assistantMsg]
      setMessages(msgs)
      saveToHistory(file.name, data.file_path || '', data.charts || [], msgs)
    } catch (err) {
      setMessages(prev => [...prev, {
        id: Date.now() + 1,
        role: 'assistant',
        content: `请求失败：${err.message}`,
      }])
    } finally {
      setLoading(false)
    }
  }

  // 手动发送
  const handleSend = async (text, file) => {
    const userMsg = {
      id: Date.now(),
      role: 'user',
      content: text,
      file: file ? { name: file.name, size: formatSize(file.size) } : null,
    }
    const newMsgs = [...messages, userMsg]
    setMessages(newMsgs)
    setUploadedFile(null)
    setLoading(true)

    try {
      const data = await callAPI(text, file)
      applyCharts(data.charts)
      setSummary(data.summary || [])
      setSuggestions(data.suggestions || [])
      const assistantMsg = {
        id: Date.now() + 1,
        role: 'assistant',
        content: data.reply || '（无回复）',
      }
      const finalMsgs = [...newMsgs, assistantMsg]
      setMessages(finalMsgs)
      // 更新当前活动文件的历史
      if (activeFile) {
        setFileHistory(prev => prev.map(h =>
          h.name === activeFile ? { ...h, charts: data.charts || h.charts, messages: finalMsgs } : h
        ))
      }
    } catch (err) {
      setMessages(prev => [...prev, {
        id: Date.now() + 1,
        role: 'assistant',
        content: `请求失败：${err.message}。请确认后端已启动（http://localhost:8000）`,
      }])
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  return (
    <div
      className="app-layout"
      onDragOver={e => { e.preventDefault(); setIsDragOver(true) }}
      onDragLeave={e => { setIsDragOver(false) }}
      onDrop={e => {
        e.preventDefault()
        setIsDragOver(false)
        const file = e.dataTransfer.files[0]
        if (file) handleFileDrop(file)
      }}
    >
      <Sidebar
        fileHistory={fileHistory}
        activeFile={activeFile}
        onSelectFile={handleSelectHistory}
      />

      <main className="chat-main">
        <ChatArea messages={messages} loading={loading} />
        <div ref={chatEndRef} />
        <InputArea
          onSend={handleSend}
          uploadedFile={uploadedFile}
          onFileAttach={handleFileAttach}
          isDragOver={isDragOver}
          loading={loading}
          suggestions={suggestions}
          onClearSuggestions={() => setSuggestions([])}
        />
      </main>

      <ConfigPanel
        summary={summary}
        groupChart={groupChart}
        trendChart={trendChart}
        filteredTrend={filteredTrend}
        trendMetric={trendMetric}
        trendMetrics={trendChart ? trendChart.datasets.map(d => d.label) : []}
        onTrendMetricChange={setTrendMetric}
      />
    </div>
  )
}

function formatSize(bytes) {
  if (bytes < 1024) return bytes + 'B'
  if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + 'KB'
  return (bytes / (1024 * 1024)).toFixed(1) + 'MB'
}
