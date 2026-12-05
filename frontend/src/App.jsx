import React, { useCallback, useEffect, useState } from 'react'

const PAGES = ["址笺眉", "网段匣", "发现笺", "租牒本", "续命轨", "争址阱", "主机谱", "址核位"]
const LIST_MAP = {
  网段匣: '网段匣',
  发现笺: '发现笺',
  租牒本: '租牒本',
  续命轨: '续命轨',
  争址阱: '争址阱',
  主机谱: '主机谱',
  址核位: null,
  址笺眉: null,
}

function 读错(err) {
  let raw = err?.message || String(err || '')
  if (raw.startsWith('Error: ')) raw = raw.slice(7)
  try {
    const j = JSON.parse(raw)
    const d = j.detail
    if (typeof d === 'string') {
      if (d === 'Not Found') return '接口不存在或路径写错了'
      return d
    }
    if (Array.isArray(d) && d[0]?.msg) return d.map((x) => x.msg).join('；')
    if (j.错码) return String(j.错码)
  } catch (_) { /* 非 JSON */ }
  if (/not found/i.test(raw)) return '接口不存在或路径写错了'
  return raw || '请求失败'
}

async function api(path, opts) {
  const r = await fetch(path, {
    headers: { 'Content-Type': 'application/json' },
    ...opts,
  })
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

function 回执文案(path, r) {
  if (!r || typeof r !== 'object') return String(r)
  if (r.ok === false) return `未成：${r.错码 || '未知原因'}`
  if (path.includes('址面卸净')) return '址面已卸净。租牒与主机谱归空。'
  if (path.includes('开匣划段')) return `网段 ${r.段号 || ''} 已开。`
  if (path.includes('塞入发现笺')) return `发现笺 ${r.笺号 || ''} 待应答。`
  if (path.includes('签发租牒')) return `已发租 ${r.牒号 || ''} → ${r.地址 || '—'}`
  if (path.includes('延牒加代')) return `续成世代 ${r.租约世代 ?? '—'}。`
  if (path.includes('收牒还址')) return `已释放 ${r.牒号 || ''}。`
  if (path.includes('记入争址阱')) return `争址阱 ${r.阱号 || ''} 已开。`
  if (path.includes('合阱收址')) return `争址已收 ${r.阱号 || ''}。`
  if (path.includes('发址砍半票')) return '已打砍半脏票，址核位会未齐。'
  return '操作完成。'
}

export default function App() {
  const [page, setPage] = useState('址笺眉')
  const [概, set概] = useState(null)
  const [rows, setRows] = useState([])
  const [核, set核] = useState(null)
  const [msg, setMsg] = useState('')
  const [bad, setBad] = useState(false)

  const refresh = useCallback(async () => {
    const g = await api('/api/址况览')
    set概(g)
    if (page === '址核位') {
      set核(await api('/api/址核位'))
      setRows([])
    } else if (LIST_MAP[page]) {
      setRows(await api('/api/列表/' + LIST_MAP[page]))
      set核(null)
    } else {
      setRows([])
      set核(null)
    }
  }, [page])

  useEffect(() => {
    refresh()
      .then(() => { setBad(false) })
      .catch((e) => { setBad(true); setMsg(读错(e)) })
  }, [refresh])

  async function act(path, body) {
    setMsg('')
    setBad(false)
    try {
      const r = await api(path, { method: 'POST', body: body ? JSON.stringify(body) : undefined })
      setMsg(回执文案(path, r))
      await refresh()
    } catch (e) {
      setBad(true)
      setMsg(读错(e))
    }
  }

  const cols = rows[0] ? Object.keys(rows[0]) : []

  return (
    <div className="app">
      <header className="hero">
        <h1 className="brand">址钉</h1>
        <p className="tagline">划池、签发租牒、续释与争址收回；租牒与在线主机同票可核。</p>
      </header>

      <nav className="chips" aria-label="主链导航">
        {PAGES.map((p) => (
          <button key={p} className={`chip${page === p ? ' active' : ''}`} onClick={() => setPage(p)}>
            {p}
          </button>
        ))}
      </nav>

      <main className="main">
        <section className="panel">
          <h2>水位</h2>
          <div className="stats">
            <div className="stat"><b>{概?.段开 ?? '—'}</b><span>段开</span></div>
            <div className="stat"><b>{概?.笺答 ?? '—'}</b><span>笺答</span></div>
            <div className="stat"><b>{概?.牒活 ?? '—'}</b><span>牒活</span></div>
            <div className="stat"><b>{概?.续成 ?? '—'}</b><span>续成</span></div>
            <div className="stat"><b>{概?.阱收 ?? '—'}</b><span>阱收</span></div>
            <div className="stat"><b>{概?.机在 ?? '—'}</b><span>机在</span></div>
          </div>
        </section>

        <section className="panel">
          <h2>{page}</h2>
          <div className="actions">
            <button className="act" onClick={() => act('/api/址面卸净')}>址面卸净</button>
            <button className="act" onClick={() => act('/api/开匣划段', { 段号: '段甲' })}>开匣划段</button>
            <button className="act" onClick={() => act('/api/塞入发现笺', { 主机指纹: '机甲' })}>塞入发现笺</button>
            <button className="act" onClick={() => act('/api/签发租牒')}>签发租牒</button>
            <button className="act" onClick={() => act('/api/延牒加代')}>延牒加代</button>
            <button className="act" onClick={() => act('/api/收牒还址')}>收牒还址</button>
            <button className="act" onClick={() => act('/api/记入争址阱')}>记入争址阱</button>
            <button className="act" onClick={() => act('/api/合阱收址')}>合阱收址</button>
            <button className="act warn" onClick={() => act('/api/发址砍半票')}>发址砍半票</button>
          </div>
          {msg ? <div className={`msg${bad ? ' bad' : ' ok'}`}>{msg}</div> : null}

          {page === '址核位' && 核 ? (
            <div className="核格">
              <div className="cell">核对位 <strong>{核.核对位}</strong></div>
              <div className="cell">段开 <strong>{核.段开}</strong></div>
              <div className="cell">牒活 <strong>{核.牒活}</strong></div>
              <div className="cell">机在 <strong>{核.机在}</strong></div>
              <div className="cell">砍半脏 <strong>{核.砍半脏 ? '是' : '否'}</strong></div>
            </div>
          ) : null}

          {page === '址笺眉' ? (
            <p className="empty">从开匣划段开始，再塞入发现笺、签发租牒；址核位看同票是否齐。</p>
          ) : null}

          {LIST_MAP[page] ? (
            rows.length ? (
              <table>
                <thead>
                  <tr>{cols.map((c) => <th key={c}>{c}</th>)}</tr>
                </thead>
                <tbody>
                  {rows.map((r, i) => (
                    <tr key={i}>{cols.map((c) => <td key={c}>{String(r[c])}</td>)}</tr>
                  ))}
                </tbody>
              </table>
            ) : <p className="empty">尚无行。</p>
          ) : null}
        </section>
      </main>
    </div>
  )
}
