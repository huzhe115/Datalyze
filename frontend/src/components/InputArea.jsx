import { useRef } from 'react'

export default function InputArea({ onSend, uploadedFile, onFileAttach, isDragOver, loading, suggestions, onClearSuggestions }) {
  const inputRef = useRef(null)
  const fileInputRef = useRef(null)

  const handleSubmit = (e) => {
    e?.preventDefault()
    const text = inputRef.current.value.trim()
    if (!text && !uploadedFile) return
    onSend(text, uploadedFile)
    inputRef.current.value = ''
  }

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      handleSubmit()
    }
  }

  return (
    <div className={`input-area ${isDragOver ? 'drag-over' : ''}`}>
      {uploadedFile && (
        <div className="upload-preview">
          <span className="preview-icon">📄</span>
          <span className="preview-name">{uploadedFile.name}</span>
          <span className="preview-size">{formatSize(uploadedFile.size)}</span>
          <button className="preview-remove" onClick={() => onFileAttach(null)}>✕</button>
        </div>
      )}

      {suggestions.length > 0 && (
        <div className="suggestions-row">
          {suggestions.map((s, i) => (
            <button
              key={i}
              className="suggestion-chip"
              onClick={() => {
                onSend(s, null)
                onClearSuggestions?.()
              }}
            >
              {s}
            </button>
          ))}
        </div>
      )}

      <form className="input-row" onSubmit={handleSubmit}>
        <button
          type="button"
          className="upload-btn"
          onClick={() => fileInputRef.current?.click()}
          title="上传文件"
        >
          📎
        </button>
        <input
          ref={fileInputRef}
          type="file"
          accept=".csv,.xlsx,.xls"
          style={{ display: 'none' }}
          onChange={e => {
            const f = e.target.files[0]
            if (f) onFileAttach(f)
          }}
        />
        <input
          ref={inputRef}
          className="chat-input"
          placeholder="输入你的问题，比如「按地区统计收入」..."
          onKeyDown={handleKeyDown}
        />
        <button type="submit" className="send-btn" disabled={loading}>
          {loading ? '分析中...' : '发送'}
        </button>
      </form>

      <div className="input-hint">
        支持 .csv / .xlsx / .xls · 支持拖拽上传 · Enter 发送，Shift+Enter 换行
      </div>
    </div>
  )
}

function formatSize(bytes) {
  if (!bytes) return ''
  if (bytes < 1024) return bytes + 'B'
  if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + 'KB'
  return (bytes / (1024 * 1024)).toFixed(1) + 'MB'
}
