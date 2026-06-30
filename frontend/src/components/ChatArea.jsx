export default function ChatArea({ messages, loading }) {
  return (
    <div className="chat-area">
      {messages.length === 0 ? (
        <div className="welcome">
          <div className="welcome-icon">◆</div>
          <div className="welcome-title">有什么可以帮你的？</div>
          <div className="welcome-hint">拖拽或上传 Excel / CSV 文件，然后输入你的问题</div>
          <div className="welcome-examples">
            <span className="example-tag">按地区统计收入</span>
            <span className="example-tag">看每月利润趋势</span>
            <span className="example-tag">各产品成本对比</span>
          </div>
        </div>
      ) : (
        messages.map(msg => (
          <div key={msg.id} className={`message ${msg.role}`}>
            <div className="message-avatar">
              {msg.role === 'user' ? '👤' : '◆'}
            </div>
            <div className="message-body">
              {msg.file && (
                <div className="file-badge">
                  📎 {msg.file.name} ({msg.file.size})
                </div>
              )}
              <div className="message-text" dangerouslySetInnerHTML={{ __html: mdToHtml(msg.content) }} />
            </div>
          </div>
        ))
      )}
      {loading && (
        <div className="message assistant">
          <div className="message-avatar">◆</div>
          <div className="message-body">
            <div className="typing-dots">
              <span /><span /><span />
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

function mdToHtml(text) {
  return text
    .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
    .replace(/\n/g, '<br/>')
}
