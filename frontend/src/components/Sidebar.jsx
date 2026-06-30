export default function Sidebar({ fileHistory, activeFile, onSelectFile }) {
  return (
    <aside className="sidebar">
      <div className="sidebar-brand">
        <span className="brand-icon">◆</span>
        <span className="brand-text">Finsight</span>
      </div>

      <div className="sidebar-section">
        <div className="sidebar-label">历史文件</div>
        {fileHistory.length === 0 ? (
          <div className="sidebar-empty">暂无文件，拖拽上传开始分析</div>
        ) : (
          fileHistory.map(f => (
            <div
              key={f.name}
              className={`sidebar-item file-item ${f.name === activeFile ? 'active' : ''}`}
              onClick={() => onSelectFile(f)}
            >
              <span className="item-icon">📄</span>
              <span className="file-name">{f.name}</span>
            </div>
          ))
        )}
      </div>
    </aside>
  )
}
