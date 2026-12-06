import React, { useCallback, useEffect, useState } from 'react'

const PAGES = ["址笺眉", "网段匣", "发现笺", "租牒本", "续命轨", "争址阱", "主机谱", "址核位"]
const GENERIC_LIST = {
  网段匣: '网段匣',
  续命轨: '续命轨',
  争址阱: '争址阱',
}

const 牒态文案 = { 活: '活牒', 释: '已释', 夺: '被夺', 砍: '砍半作废' }
const 笺态文案 = { 待: '待答', 答: '已答' }
const 证态文案 = { 立: '立案待清', 清: '已清结', 废: '收废留痕', 半: '半截' }

const STEPS = [
  ['1', '开匣划段', '段甲 10.8.0.10–40 入网段匣（fixtures/预置段.json）'],
  ['2', '塞入发现笺', '待答笺落册，主机指纹如「机甲」，址笺眉灯初始不画绿'],
  ['3', '签发中途杀进程', 'scripts/签发中途双杀.py 拉起子进程并 SIGKILL（returncode=-9）'],
  ['4', '醒后读砍半证', '四要件同屏可翻：段号 / 笺号 / 砍半世代 / 证号（01 袋 bag_cut_ok）'],
  ['5', '邻指纹对照', '段乙/机邻合成票 sha256 对不上；邻票强清整拒、零写入'],
  ['6', '本票清残回滚', '权威轴＝租牒本活行清残当家：残牒置「砍」、笺归待、机下线、证结清'],
  ['7', '清残后再签', 'grant_half_gate 闸内签发转绿，一牒一答账平，址核位=通过'],
  ['8', '导出砍半世代', 'exports/砍半世代.json：世代与笺号同屏；半截袋另跑 砍半证半截注入.py'],
]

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
    if (j.错码) return `${j.错码}${j.原因 ? `：${j.原因}` : ''}`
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
  if (r.ok === false) return `未成：${r.错码 || '未知原因'}${r.原因 ? `（${r.原因}）` : ''}`
  if (path.includes('址面卸净')) return '址面已卸净。租牒与主机谱归空，砍半证表已卸。'
  if (path.includes('开匣划段')) return `网段 ${r.段号 || ''} 已开。`
  if (path.includes('塞入发现笺')) return `发现笺 ${r.笺号 || ''} 待应答。`
  if (path.includes('签发租牒')) return `已发租 ${r.牒号 || ''} → ${r.地址 || '—'}（grant_half_gate 闸放签）`
  if (path.includes('延牒加代')) return `续成世代 ${r.租约世代 ?? '—'}。`
  if (path.includes('收牒还址')) return `已释放 ${r.牒号 || ''}。`
  if (path.includes('记入争址阱')) return `争址阱 ${r.阱号 || ''} 已开。`
  if (path.includes('合阱收址')) return `争址已收 ${r.阱号 || ''}。`
  if (path.includes('发址砍半票')) return '已打砍半脏票，址核位会未齐、可签灯转红。'
  return '操作完成。'
}

function Badge({ text, tone }) {
  return <span className={`badge tone-${tone || 'mute'}`}>{text}</span>
}

function StateBadge({ kind, value }) {
  if (kind === '牒') return <Badge text={牒态文案[value] || value} tone={`牒-${value}`} />
  if (kind === '笺') return <Badge text={笺态文案[value] || value} tone={`笺-${value}`} />
  if (kind === '证') return <Badge text={证态文案[value] || value} tone={`证-${value}`} />
  if (kind === '在线') return <Badge text={value === '是' ? '在线' : '离线'} tone={value === '是' ? 'on' : 'off'} />
  return <Badge text={String(value)} tone="mute" />
}

function Field({ label, value, mono, big }) {
  return (
    <div className={`field${big ? ' field-big' : ''}`}>
      <span className="field-label">{label}</span>
      <b className={mono ? 'mono' : ''}>{value === null || value === undefined || value === '' ? '—' : String(value)}</b>
    </div>
  )
}

function Verdict({ 判 }) {
  if (!判) return null
  return (
    <div className={`verdict ${判.可抬本段 ? 'verdict-ok' : 'verdict-bad'}`}>
      <b>邻指纹对照：{判.判定}</b>
      <div className="verdict-grid">
        <span>同段号：{String(!!判.同段)}</span>
        <span>同主机指纹：{String(!!判.同指纹)}</span>
        <span>同票据：{String(!!判.同票据)}</span>
        <span>可抬本段：<b>{判.可抬本段 ? '是' : '否'}</b></span>
      </div>
    </div>
  )
}

function LampBar({ 闸, on签发, busy }) {
  const loaded = !!闸
  const 可签 = !!闸?.可签
  const cls = !loaded ? 'gray' : 可签 ? 'green' : 'red'
  const title = !loaded ? '核残中…' : 可签 ? '可签绿' : '禁签红'
  const reason = !loaded
    ? '正在向后端 /api/砍半闸态 取闸态；取到之前绝不画绿。'
    : 可签
      ? '残态净、有待答发现笺、有开段，grant_half_gate 放签。'
      : `${闸.错码 || '发址砍半未回滚'}：${(闸.原因 || []).slice(0, 2).join('；') || '砍半残态未回滚'}`
  return (
    <section className={`panel lamp-panel lamp-${cls}`} aria-label="址笺眉可签灯">
      <div className="lamp-wrap">
        <span className={`lamp-dot lamp-dot-${cls}`} aria-hidden="true" />
        <div className="lamp-text">
          <h2>址笺眉 · 可签灯 <span className={`lamp-state lamp-state-${cls}`}>{title}</span></h2>
          <p className="lamp-reason">{reason}</p>
          {loaded && !可签 && 闸?.待答笺号?.length ? (
            <p className="lamp-slips">在案待答笺：{闸.待答笺号.join('、')}</p>
          ) : null}
        </div>
        <button className="act act-primary act-big" onClick={on签发} disabled={busy}>
          签发租牒
        </button>
      </div>
      <p className="lamp-note">
        灯色只认后端闸态（/api/砍半闸态 的 可签）：前端不自行画绿。无证却牒活上涨、
        有效砍半证未清、半截证在案时一律红；此时强签由后端整拒，错码「发址砍半未回滚」。
      </p>
    </section>
  )
}

function CertPanel(props) {
  const { 闸, active, 翻证, onSelect, on清残, on收半截, on邻对照, on导出, on装袋, on刷新, 邻判, busy } = props
  const 册 = 闸?.证册 || []
  return (
    <section className="panel cert-panel" aria-label="砍半证栏">
      <div className="cert-head">
        <div>
          <h2>
            砍半证栏
            <span className="axis-chip">权威轴：{闸?.权威轴 || '租牒本活行清残当家'}</span>
          </h2>
          <p className="cert-sub">
            四要件同屏可翻：<b>证号 / 段号 / 笺号 / 砍半世代</b>；票据指纹为 sha256
            （绑权威轴+四要件+残牒身份），邻段、邻机的指纹票抬不起本段。
          </p>
        </div>
        <div className="cert-tools">
          <button className="act" onClick={on刷新} disabled={busy}>核残刷新</button>
          <button className="act" onClick={on导出} disabled={busy}>导出世代 JSON</button>
          <button className="act" onClick={() => on装袋('bag_cut_ok')} disabled={busy}>装 01 袋 bag_cut_ok</button>
          <button className="act act-warn" onClick={() => on装袋('bag_cut_torn')} disabled={busy}>装半截袋 bag_cut_torn</button>
        </div>
      </div>

      <div className="cert-counts">
        <span className="chip-count">证册 <b>{闸?.砍半证数 ?? 0}</b></span>
        <span className="chip-count chip-warn">立证未清 <b>{闸?.未清证数 ?? 0}</b></span>
        <span className="chip-count chip-danger">半截证 <b>{闸?.半截证数 ?? 0}</b></span>
        <span className={`chip-count ${闸?.残净 ? 'chip-ok' : 'chip-danger'}`}>
          残态 {闸 ? (闸.残净 ? '净' : '未净') : '—'}
        </span>
        {闸?.整笔错 ? <span className="chip-count chip-danger">整笔错：无证牒活上涨</span> : null}
      </div>

      {!册.length ? (
        <p className="empty">
          砍半证册为空：当前数据目录翻不到砍半证。点「装 01 袋 bag_cut_ok」可回翻 01 袋残局；
          或在下方作业闸走 开匣划段 → 塞入发现笺 → 签发租牒 的正常流程。
        </p>
      ) : (
        <>
          <div className="cert-flip">
            <button className="act" onClick={() => 翻证(-1)} disabled={!active || active.idx === 0 || busy}>‹ 上一张</button>
            <span className="flip-pos">{active ? `第 ${active.idx + 1} / ${册.length} 张` : '—'}</span>
            <button className="act" onClick={() => 翻证(1)} disabled={!active || active.idx >= 册.length - 1 || busy}>下一张 ›</button>
          </div>

          {active ? (
            <div className="cert-card">
              <div className="cert-fields">
                <Field label="证号" value={active.c.证号} mono />
                <Field label="砍半世代" value={active.c.砍半世代} big />
                <Field label="段号" value={active.c.段号} />
                <Field label="笺号" value={active.c.笺号} mono />
              </div>
              <div className="cert-meta">
                <span>牒号 <b className="mono">{active.c.牒号 || '—'}</b></span>
                <span>地址 <b className="mono">{active.c.地址 || '—'}</b></span>
                <span>主机指纹 <b>{active.c.主机指纹 || '—'}</b></span>
                <span>证态 <StateBadge kind="证" value={active.c.证态} /></span>
                <span>
                  票据验真 {active.c.验真
                    ? <Badge text="真" tone="on" />
                    : <Badge text={`假：${active.c.验因 || '验不过'}`} tone="off" />}
                </span>
              </div>
              <div className="cert-ticket" title={active.c.票据指纹}>
                票据指纹：<code>{active.c.票据指纹}</code>
              </div>
              {active.c.备注文 ? <p className="cert-note">备注：{active.c.备注文}</p> : null}
              <div className="cert-actions">
                <button className="act act-primary" onClick={() => on清残(active.c)} disabled={busy}>本票清残回滚</button>
                <button className="act" onClick={() => on邻对照(active.c)} disabled={busy}>邻指纹对照</button>
                <button className="act act-warn" onClick={on收半截} disabled={busy}>收半截证归零</button>
              </div>
              <Verdict 判={邻判} />
            </div>
          ) : null}

          <div className="table-scroll">
            <table className="cert-table">
              <thead>
                <tr><th>证号</th><th>砍半世代</th><th>段号</th><th>笺号</th><th>牒号</th><th>证态</th><th>票据验真</th></tr>
              </thead>
              <tbody>
                {册.map((c, i) => (
                  <tr
                    key={c.证号}
                    className={active?.c.证号 === c.证号 ? 'row-active' : ''}
                    onClick={() => onSelect(c.证号)}
                    title="点选同屏翻到该证"
                  >
                    <td className="mono">{c.证号}</td>
                    <td>{c.砍半世代}</td>
                    <td>{c.段号}</td>
                    <td className="mono">{c.笺号}</td>
                    <td className="mono">{c.牒号 || '—'}</td>
                    <td><StateBadge kind="证" value={c.证态} /></td>
                    <td>{c.验真 ? <Badge text="真" tone="on" /> : <Badge text="假" tone="off" />}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  )
}

function StatsBar({ 概 }) {
  const items = [
    ['段开', 概?.段开], ['笺答', 概?.笺答], ['牒活', 概?.牒活],
    ['续成', 概?.续成], ['阱收', 概?.阱收], ['机在', 概?.机在],
    ['砍半证', 概?.砍半证], ['立证未清', 概?.砍半立证], ['半截证', 概?.半截证],
  ]
  return (
    <section className="panel">
      <h2>水位</h2>
      <div className="stats">
        {items.map(([k, v]) => (
          <div className={`stat stat-${k}`} key={k}>
            <b>{v ?? '—'}</b><span>{k}</span>
          </div>
        ))}
      </div>
    </section>
  )
}

function ActionBar({ onAct, msg, bad, busy }) {
  const btns = [
    ['址面卸净', '/api/址面卸净', null, ''],
    ['开匣划段', '/api/开匣划段', { 段号: '段甲' }, ''],
    ['塞入发现笺', '/api/塞入发现笺', { 主机指纹: '机甲' }, ''],
    ['签发租牒', '/api/签发租牒', null, 'act-primary'],
    ['延牒加代', '/api/延牒加代', null, ''],
    ['收牒还址', '/api/收牒还址', null, ''],
    ['记入争址阱', '/api/记入争址阱', null, ''],
    ['合阱收址', '/api/合阱收址', null, ''],
    ['发址砍半票（打脏票）', '/api/发址砍半票', null, 'act-warn'],
  ]
  return (
    <section className="panel">
      <h2>作业闸 · 底座流程与事故注入</h2>
      <div className="actions">
        {btns.map(([label, path, body, cls]) => (
          <button key={path} className={`act ${cls}`} onClick={() => onAct(path, body)} disabled={busy}>{label}</button>
        ))}
      </div>
      {msg ? <div className={`msg${bad ? ' bad' : ' ok'}`} role="status">{msg}</div> : null}
    </section>
  )
}

function Stepper() {
  return (
    <section className="panel">
      <h2>01 袋点验动线（scripts/ 双脚本可复跑）</h2>
      <ol className="stepper">
        {STEPS.map(([n, t, d]) => (
          <li key={n}>
            <span className="step-no">{n}</span>
            <div><b>{t}</b><p>{d}</p></div>
          </li>
        ))}
      </ol>
      <p className="empty">
        命令：<code>python3 scripts/签发中途双杀.py</code>（真实 SIGKILL 双轮 + 导出 + 双线程对撞，52 项验收）；
        <code>python3 scripts/砍半证半截注入.py --袋 bag_cut_torn</code>（13 项）；
        验收袋：<code>pytest tests/test_闪退后活牒须空.py tests/test_清残后再签绿.py tests/test_砍半证半截归零.py tests/test_缺砍半证强签红.py</code>
      </p>
    </section>
  )
}

function 租牒本页({ 台账, 闸 }) {
  const 牒 = 台账.租牒本 || []
  const 笺 = 台账.发现笺 || []
  const 机 = 台账.主机谱 || []
  const 证 = 闸?.证册 || []
  const 活 = 牒.filter((r) => r.态 === '活')
  const 对账 = 活.map((L) => ({
    L,
    答笺: 笺.some((s) => s.主机指纹 === L.主机指纹 && s.态 === '答'),
    证盖: 证.find((c) => c.证态 !== '废' && (
      c.牒号 === L.牒号 ||
      (c.地址 === L.地址 && (c.主机指纹 || '') === (L.主机指纹 || '')))),
  }))
  return (
    <section className="panel">
      <h2>租牒本 · 主改表 <span className="axis-chip">权威轴：活行清残当家</span></h2>
      <p className="panel-note">
        清残以本簿活行为准：被砍半回滚的残牒置「砍」，不再计入牒活；清残写入与砍半证结清同事务成败。
      </p>
      <div className="side-grid">
        <div className="main-col">
          {牒.length ? (
            <div className="table-scroll">
              <table className="ledger-table">
                <thead><tr><th>牒号</th><th>地址</th><th>主机指纹</th><th>租约世代</th><th>态</th></tr></thead>
                <tbody>
                  {牒.map((r) => (
                    <tr key={r.牒号} className={`row-牒-${r.态}`}>
                      <td className="mono">{r.牒号}</td>
                      <td className="mono">{r.地址}</td>
                      <td>{r.主机指纹}</td>
                      <td>{r.租约世代}</td>
                      <td><StateBadge kind="牒" value={r.态} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : <p className="empty">租牒本尚无行。</p>}
          <div className="reconcile">
            <h3>活牒背书对账（活 {活.length} 张）</h3>
            {对账.length ? (
              <ul className="recon-list">
                {对账.map(({ L, 答笺, 证盖 }) => (
                  <li key={L.牒号}>
                    <span className="mono">{L.牒号}</span> @ <span className="mono">{L.地址}</span>（{L.主机指纹}）
                    {答笺 ? <Badge text="同机答笺背书" tone="on" /> : <Badge text="无答笺" tone="off" />}
                    {证盖
                      ? <Badge text={`砍半证 ${证盖.证号}·${证盖.证态}${证盖.验真 ? '' : '·验假'}`} tone={证盖.验真 ? '证-立' : '证-半'} />
                      : <Badge text="无砍半证" tone="off" />}
                    {!答笺 && !证盖 ? <b className="warn-text"> → 无证却牒活上涨，整笔错</b> : null}
                  </li>
                ))}
              </ul>
            ) : <p className="empty">无活牒：砍半后对外不得留下活牒。</p>}
          </div>
        </div>
        <aside className="side-col">
          <div className="compare-card">
            <h3>侧栏对照 · 发现笺</h3>
            {笺.length ? (
              <div className="table-scroll">
                <table className="mini-table">
                  <thead><tr><th>笺号</th><th>主机指纹</th><th>态</th></tr></thead>
                  <tbody>
                    {笺.map((s) => (
                      <tr key={s.笺号}>
                        <td className="mono">{s.笺号}</td><td>{s.主机指纹}</td>
                        <td><StateBadge kind="笺" value={s.态} /></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : <p className="empty">无发现笺。</p>}
            <p className="compare-hint">待答 {笺.filter((s) => s.态 === '待').length} · 已答 {笺.filter((s) => s.态 === '答').length}。清残后关联笺归回「待」，水位不得与牒活拧花。</p>
          </div>
          <div className="compare-card">
            <h3>侧栏对照 · 主机谱</h3>
            {机.length ? (
              <div className="table-scroll">
                <table className="mini-table">
                  <thead><tr><th>谱号</th><th>主机指纹</th><th>末址</th><th>在线</th></tr></thead>
                  <tbody>
                    {机.map((m) => (
                      <tr key={m.谱号}>
                        <td className="mono">{m.谱号}</td><td>{m.主机指纹}</td>
                        <td className="mono">{m.末址}</td>
                        <td><StateBadge kind="在线" value={m.在线} /></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : <p className="empty">主机谱无行。</p>}
            <p className="compare-hint">清残同事务把残牒对应主机置「否」；再签成功后主机按新址重新在线。</p>
          </div>
        </aside>
      </div>
    </section>
  )
}

function 发现笺页({ 台账, 闸 }) {
  const 笺 = 台账.发现笺 || []
  const 证 = 闸?.证册 || []
  return (
    <section className="panel">
      <h2>发现笺 · 待答 / 已答</h2>
      <p className="panel-note">事故中发现笺停在「待答」而租牒本已多活牒；本页侧栏把每张笺与砍半证按笺号同屏对照。</p>
      <div className="side-grid">
        <div className="main-col">
          {笺.length ? (
            <div className="table-scroll">
              <table className="ledger-table">
                <thead><tr><th>笺号</th><th>主机指纹</th><th>请求类</th><th>态</th></tr></thead>
                <tbody>
                  {笺.map((s) => (
                    <tr key={s.笺号} className={`row-笺-${s.态}`}>
                      <td className="mono">{s.笺号}</td><td>{s.主机指纹}</td>
                      <td>{s.请求类}</td><td><StateBadge kind="笺" value={s.态} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : <p className="empty">尚无发现笺，先「塞入发现笺」。</p>}
        </div>
        <aside className="side-col">
          <div className="compare-card">
            <h3>侧栏对照 · 笺 ↔ 砍半证（世代+笺号同屏）</h3>
            {笺.length ? (
              <div className="table-scroll">
                <table className="mini-table">
                  <thead><tr><th>笺号</th><th>砍半证号</th><th>世代</th><th>证态</th></tr></thead>
                  <tbody>
                    {笺.map((s) => {
                      const 证s = 证.filter((c) => c.笺号 === s.笺号)
                      if (!证s.length) {
                        return (
                          <tr key={s.笺号}>
                            <td className="mono">{s.笺号}</td>
                            <td colSpan={3}><Badge text="无砍半证" tone="off" /></td>
                          </tr>
                        )
                      }
                      return 证s.map((c) => (
                        <tr key={c.证号}>
                          <td className="mono">{s.笺号}</td>
                          <td className="mono">{c.证号}</td>
                          <td><b>{c.砍半世代}</b></td>
                          <td><StateBadge kind="证" value={c.证态} /></td>
                        </tr>
                      ))
                    })}
                  </tbody>
                </table>
              </div>
            ) : <p className="empty">无笺可对照。</p>}
            <p className="compare-hint">
              「待答笺 + 活牒 + 无有效砍半证」即整笔错，核心错码 <code>发址砍半未回滚</code>；
              砍半证四要件（段号/笺号/世代/证号）在顶部证栏可翻。
            </p>
          </div>
        </aside>
      </div>
    </section>
  )
}

function 主机谱页({ 台账, 闸 }) {
  const 机 = 台账.主机谱 || []
  const 牒 = 台账.租牒本 || []
  const 证 = 闸?.证册 || []
  return (
    <section className="panel">
      <h2>主机谱 · 在线主机</h2>
      <p className="panel-note">主机谱是租牒本的侧栏对照：同主机指纹/末址的活牒与砍半证必须对得上水位。</p>
      <div className="side-grid">
        <div className="main-col">
          {机.length ? (
            <div className="table-scroll">
              <table className="ledger-table">
                <thead><tr><th>谱号</th><th>主机指纹</th><th>末址</th><th>在线</th></tr></thead>
                <tbody>
                  {机.map((m) => (
                    <tr key={m.谱号}>
                      <td className="mono">{m.谱号}</td><td>{m.主机指纹}</td>
                      <td className="mono">{m.末址}</td><td><StateBadge kind="在线" value={m.在线} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : <p className="empty">主机谱尚无行。</p>}
        </div>
        <aside className="side-col">
          <div className="compare-card">
            <h3>侧栏对照 · 主机 ↔ 租牒 / 砍半证</h3>
            {机.length ? (
              <div className="table-scroll">
                <table className="mini-table">
                  <thead><tr><th>主机指纹</th><th>关联活牒</th><th>砍半证</th></tr></thead>
                  <tbody>
                    {机.map((m) => {
                      const 关联牒 = 牒.filter((d) => d.主机指纹 === m.主机指纹 && d.态 === '活')
                      const 关联证 = 证.filter((c) => c.主机指纹 === m.主机指纹)
                      return (
                        <tr key={m.谱号}>
                          <td>{m.主机指纹}</td>
                          <td className="mono">{关联牒.length ? 关联牒.map((d) => d.牒号).join('、') : '—'}</td>
                          <td>{关联证.length
                            ? 关联证.map((c) => <span key={c.证号} className="cert-link">{c.证号}·世{c.砍半世代}·{c.证态}</span>)
                            : '—'}</td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
            ) : <p className="empty">无主机可对照。</p>}
            <p className="compare-hint">邻主机（如「机邻」）的指纹票与本段主机「机甲」不同，永远抬不起本段砍半证。</p>
          </div>
        </aside>
      </div>
    </section>
  )
}

function 核位页({ 核 }) {
  if (!核) return <section className="panel"><h2>址核位</h2><p className="empty">核位取数中…</p></section>
  const 最新 = 核.最新砍半证
  return (
    <section className="panel">
      <h2>址核位 · 吐字契约</h2>
      <div className="核格 核格-gate">
        <div className="cell">核对位 <strong className={核.核对位 === '通过' ? 'text-ok' : 'text-danger'}>{核.核对位}</strong></div>
        <div className="cell">段号 <strong>{核.段号 || '—'}</strong></div>
        <div className="cell">段开 <strong>{核.段开}</strong></div>
        <div className="cell">砍半证有无 <strong className={核.砍半证有无 ? 'text-ok' : 'text-danger'}>{核.砍半证有无 ? '有' : '无'}</strong></div>
        <div className="cell">砍半证数 <strong>{核.砍半证数}</strong><small>未清 {核.砍半证未清} · 半截 {核.半截证数}</small></div>
        <div className="cell cell-wide">最新砍半证
          <strong>{最新 ? `${最新.证号}（世代 ${最新.砍半世代} · 笺 ${最新.笺号} · ${最新.证态}）` : '无'}</strong>
        </div>
        <div className="cell">牒活 <strong>{核.牒活}</strong></div>
        <div className="cell">笺态 <strong>{核.笺态文}</strong><small>{(核.待答笺号 || []).join('、') || '无待答笺'}</small></div>
        <div className="cell">机在 <strong>{核.机在}</strong></div>
        <div className="cell">砍半脏 <strong className={核.砍半脏 ? 'text-danger' : 'text-ok'}>{核.砍半脏 ? '是' : '否'}</strong></div>
        <div className="cell">可签（灯依据） <strong className={核.可签 ? 'text-ok' : 'text-danger'}>{核.可签 ? '是（绿）' : '否（红）'}</strong></div>
        <div className="cell cell-wide">权威轴 <strong>{核.权威轴}</strong></div>
      </div>

      <div className={`reason-box ${核.核残原因?.length ? 'reason-bad' : 'reason-ok'}`}>
        <h3>核残原因（醒后不假定活牒）</h3>
        {核.核残原因?.length ? (
          <ul>{核.核残原因.map((x, i) => <li key={i}>{x}</li>)}</ul>
        ) : <p>无异常原因：残态净，活牒均有答笺或已清证背书。</p>}
      </div>

      {核.残?.length ? (
        <div className="table-scroll">
          <table className="ledger-table">
            <thead><tr><th>牒号</th><th>地址</th><th>主机指纹</th><th>段号</th><th>残类</th><th>砍半证</th><th>世代</th></tr></thead>
            <tbody>
              {核.残.map((r, i) => (
                <tr key={i}>
                  <td className="mono">{r.牒号}</td><td className="mono">{r.地址}</td><td>{r.主机指纹}</td>
                  <td>{r.段号 || '—'}</td>
                  <td>
                    {r.类 === '无证残涨' ? <Badge text={r.类} tone="off" />
                      : r.类 === '半截证残' ? <Badge text={r.类} tone="证-半" />
                        : <Badge text={r.类} tone="证-立" />}
                  </td>
                  <td className="mono">{r.证号 || '—'}</td><td>{r.砍半世代 ?? '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : <p className="empty">残册为空。</p>}
    </section>
  )
}

export default function App() {
  const [page, setPage] = useState('址笺眉')
  const [概, set概] = useState(null)
  const [闸, set闸] = useState(null)
  const [核, set核] = useState(null)
  const [台账, set台账] = useState({ 租牒本: [], 发现笺: [], 主机谱: [] })
  const [genericRows, setGenericRows] = useState([])
  const [msg, setMsg] = useState('')
  const [bad, setBad] = useState(false)
  const [connErr, setConnErr] = useState('')
  const [busy, setBusy] = useState(false)
  const [邻判, set邻判] = useState(null)
  const [active证号, setActive证号] = useState(null)

  const refresh = useCallback(async () => {
    const [g, z, h, die, jian, ji] = await Promise.all([
      api('/api/址况览'),
      api('/api/砍半闸态'),
      api('/api/址核位'),
      api('/api/列表/租牒本'),
      api('/api/列表/发现笺'),
      api('/api/列表/主机谱'),
    ])
    set概(g)
    set闸(z)
    set核(h)
    set台账({ 租牒本: die, 发现笺: jian, 主机谱: ji })
    const gl = GENERIC_LIST[page]
    setGenericRows(gl ? await api('/api/列表/' + gl) : [])
    setConnErr('')
  }, [page])

  useEffect(() => {
    refresh().catch((e) => setConnErr(读错(e)))
  }, [refresh])

  const 证册 = 闸?.证册 || []
  const activeIdx = Math.max(0, 证册.findIndex((c) => c.证号 === active证号))
  useEffect(() => {
    if (!证册.length) {
      if (active证号 !== null) setActive证号(null)
      return
    }
    if (!证册.some((c) => c.证号 === active证号)) {
      setActive证号(证册[证册.length - 1].证号)
    }
  }, [证册, active证号])
  const active = 证册[activeIdx] ? { c: 证册[activeIdx], idx: activeIdx } : null

  function 翻证(d) {
    const i = activeIdx + d
    if (i >= 0 && i < 证册.length) {
      setActive证号(证册[i].证号)
      set邻判(null)
    }
  }
  function 选证(证号) {
    setActive证号(证号)
    set邻判(null)
  }

  async function act(path, body) {
    setBusy(true)
    setMsg('')
    setBad(false)
    try {
      const r = await api(path, { method: 'POST', body: body ? JSON.stringify(body) : undefined })
      setMsg(回执文案(path, r))
      setBad(r?.ok === false)
      await refresh()
    } catch (e) {
      setBad(true)
      setMsg(读错(e))
    } finally {
      setBusy(false)
    }
  }

  async function gatePost(path, body, 文案) {
    setBusy(true)
    setMsg('')
    setBad(false)
    try {
      const r = await api(path, { method: 'POST', body: JSON.stringify(body || {}) })
      if (r?.ok === false) {
        setBad(true)
        setMsg(`未成：${r.错码 || '拒绝'}${r.原因 ? `：${r.原因}` : ''}`)
      } else {
        setBad(false)
        setMsg(文案(r))
      }
      await refresh()
      return r
    } catch (e) {
      setBad(true)
      setMsg(读错(e))
      return null
    } finally {
      setBusy(false)
    }
  }

  const on清残 = (c) => gatePost('/api/砍半证/清残', { 证号: c.证号 }, (r) =>
    `清残回滚完成：作废活牒 ${r.清牒数} 张、回笺 ${r.回笺数}、机下 ${r.机下数}；`
    + `${r.清证明细?.[0]?.证号 || c.证号} 同事务结清为「清」，核后牒活=${r.牒活}、残净=${r.核后残净}`)

  const on收半截 = () => gatePost('/api/砍半证/收半截', {}, (r) =>
    r.收证数
      ? `收半截归零：收废证 ${r.收证数} 张（${(r.半截证 || []).join('、')}），清残牒 ${r.清牒数}，牒活=${r.牒活}，世代归零=${r.世代归零}（${r.砍半世代}）`
      : '当前没有半截证。')

  const on邻对照 = async (c) => {
    setBusy(true)
    setMsg('')
    setBad(false)
    try {
      const r = await api('/api/砍半证/邻对照', {
        method: 'POST',
        body: JSON.stringify({ 本段证号: c.证号 }),
      })
      set邻判(r)
      if (r?.ok === false) {
        setBad(true)
        setMsg(`邻对照未成：${r.错码 || ''}${r.原因 ? `：${r.原因}` : ''}`)
      } else {
        setBad(false)
        setMsg(r.判定)
      }
      await refresh()
    } catch (e) {
      setBad(true)
      setMsg(读错(e))
    } finally {
      setBusy(false)
    }
  }

  const on导出 = async () => {
    setBusy(true)
    setMsg('')
    setBad(false)
    try {
      const p = await api('/api/砍半证/导出世代')
      const blob = new Blob([JSON.stringify(p, null, 2)], { type: 'application/json;charset=utf-8' })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = '砍半世代.json'
      document.body.appendChild(a)
      a.click()
      a.remove()
      URL.revokeObjectURL(url)
      setMsg(`已导出砍半世代册并下载 砍半世代.json：最新世代 ${p.最新砍半世代}，共 ${p.世代册.length} 代，世代与笺号同屏。`)
    } catch (e) {
      setBad(true)
      setMsg(读错(e))
    } finally {
      setBusy(false)
    }
  }

  const on装袋 = (袋名) => gatePost('/api/砍半证/装袋', { 袋名 }, (r) => {
    const 标 = r.清单?.标题 || ''
    const 四 = r.清单?.四要件
    return `已装载夹具袋 ${r.袋名}（${标}）。${四 ? `四要件：${四.段号} / ${四.笺号} / 世代${四.砍半世代} / ${四.证号}。` : ''}`
      + `核残：牒活 ${r.核残?.牒活 ?? '—'}，证数 ${r.核残?.砍半证数 ?? '—'}。`
  })

  const on刷新 = () => refresh().then(() => setMsg('已重新核残刷新砍半证栏。')).catch((e) => { setBad(true); setMsg(读错(e)) })

  const genericCols = genericRows[0] ? Object.keys(genericRows[0]) : []

  return (
    <div className="app">
      <header className="hero">
        <h1 className="brand">址钉</h1>
        <p className="tagline">
          leasepin 01 · 发址砍半回滚闸 grant_half_gate —— 夜班闪退不留活牒，砍半证四要件可翻，
          邻指纹票抬不起本段，清残后再签必须绿。
        </p>
      </header>

      <nav className="chips" aria-label="主链导航">
        {PAGES.map((p) => (
          <button key={p} className={`chip${page === p ? ' active' : ''}`} onClick={() => setPage(p)}>
            {p}
          </button>
        ))}
      </nav>

      <main className="main">
        {connErr ? (
          <div className="conn-err" role="alert">
            <span>连不上后端 /api：{connErr}</span>
            <button className="act" onClick={() => refresh().catch(() => {})}>重试</button>
          </div>
        ) : null}

        {page === '址笺眉' ? <LampBar 闸={闸} on签发={() => act('/api/签发租牒')} busy={busy} /> : null}

        <CertPanel
          闸={闸}
          active={active}
          翻证={翻证}
          onSelect={选证}
          on清残={on清残}
          on收半截={on收半截}
          on邻对照={on邻对照}
          on导出={on导出}
          on装袋={on装袋}
          on刷新={on刷新}
          邻判={邻判}
          busy={busy}
        />

        <StatsBar 概={概} />

        {page === '租牒本' ? <租牒本页 台账={台账} 闸={闸} /> : null}
        {page === '发现笺' ? <发现笺页 台账={台账} 闸={闸} /> : null}
        {page === '主机谱' ? <主机谱页 台账={台账} 闸={闸} /> : null}
        {page === '址核位' ? <核位页 核={核} /> : null}

        {GENERIC_LIST[page] ? (
          <section className="panel">
            <h2>{page}</h2>
            {genericRows.length ? (
              <div className="table-scroll">
                <table>
                  <thead><tr>{genericCols.map((c) => <th key={c}>{c}</th>)}</tr></thead>
                  <tbody>
                    {genericRows.map((r, i) => (
                      <tr key={i}>{genericCols.map((c) => <td key={c}>{String(r[c] ?? '')}</td>)}</tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : <p className="empty">尚无行。</p>}
          </section>
        ) : null}

        <ActionBar onAct={act} msg={msg} bad={bad} busy={busy} />

        {page === '址笺眉' ? <Stepper /> : null}
      </main>

      <footer className="foot">
        模块 grant_half_gate.py · 权威轴「租牒本活行清残当家」· 错码前缀「砍半」/ 核心错码「发址砍半未回滚」
        · 验收袋 fixtures/bag_cut_ok、fixtures/bag_cut_torn 可回翻
      </footer>
    </div>
  )
}
