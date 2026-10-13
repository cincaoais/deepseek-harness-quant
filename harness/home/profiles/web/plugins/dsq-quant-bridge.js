// 量化系统 ↔ DeepSeek HARNESS 桥接插件（开源版静态化）
// 来源：dsqq-1 动态插件 v13（会话/聊天桥接；牛散 persona 已移除）
// 部署：由 DSH_HOME/profiles/web/cordis.patch.yml 挂载为宿主组合插件行
// inject：声明硬依赖，cordis 在 webServer 等服务就绪后才 apply（避免提前 return 导致路由不注册）
module.exports = {
  inject: ['webServer', 'sessions', 'agents', 'subagents', 'sessionTitle', 'sessionPersistence'],
  apply(ctx) {
    const webServer = ctx.get('webServer')
    const sessions = ctx.get('sessions')
    const agents = ctx.get('agents')
    const sessionTitle = ctx.get('sessionTitle')
    const subagents = ctx.get('subagents')
    const sessionPersistence = ctx.get('sessionPersistence')
    if (webServer === undefined) return

    function cors(res) {
      res.setHeader('Access-Control-Allow-Origin', '*')
      res.setHeader('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
      res.setHeader('Access-Control-Allow-Headers', 'Content-Type')
      res.setHeader('Access-Control-Max-Age', '600')
    }
    function json(res, code, obj) {
      res.writeHead(code, { 'Content-Type': 'application/json; charset=utf-8' })
      res.end(JSON.stringify(obj))
    }
    async function readBody(req) {
      let body = ''
      for await (const chunk of req) body += new TextDecoder().decode(chunk)
      return body
    }
    function parseQuery(url) {
      const out = {}
      const qs = String(url || '').split('?')[1]
      if (!qs) return out
      for (const pair of qs.split('&')) {
        const i = pair.indexOf('=')
        if (i < 0) continue
        try { out[decodeURIComponent(pair.slice(0, i))] = decodeURIComponent(pair.slice(i + 1)) } catch (e) {}
      }
      return out
    }
    function defaultAgentId() {
      if (!agents) return null
      const roots = agents.roots()
      return roots[0] ? String(roots[0].id) : null
    }
    function resolveAgent(sessionId) {
      if (!agents) return null
      const id = sessionId || defaultAgentId()
      if (!id) return null
      return agents.get(id) || agents.roots().find(function (a) { return String(a.id) === id }) || null
    }
    function resolveSession(id) {
      if (sessions) {
        const s = sessions.get(id)
        if (s) return s
      }
      const agent = resolveAgent(id)
      if (agent && agent.session) return agent.session
      return null
    }
    function textOfContent(content) {
      if (typeof content === 'string') return content
      if (!Array.isArray(content)) return ''
      return content.map(function (p) {
        if (p == null) return ''
        if (typeof p === 'string') return p
        if (p.type === 'text') return String(p.text || '')
        return ''
      }).filter(Boolean).join('\n')
    }
    function isNoise(text) {
      const t = String(text || '').trim()
      if (!t) return true
      if (t.indexOf('Current runtime context. This snapshot supersedes') === 0) return true
      if (t.indexOf('【任务】你是「') === 0) return true
      return false
    }
    function extractMessages(eventsArr, limit) {
      const out = []
      const arr = Array.isArray(eventsArr) ? eventsArr : []
      for (let i = arr.length - 1; i >= 0 && out.length < (limit || 20); i--) {
        const ev = arr[i]
        if (!ev) continue
        let role = null, content = null, ts = null
        if (ev.type === 'user/message' || ev.type === 'assistant/message') {
          const d = ev.data || {}
          const m = d.message && d.message.role ? d.message : d
          role = ev.type === 'user/message' ? 'user' : 'assistant'
          content = m.content
          ts = ev.time != null ? ev.time : (d.ts != null ? d.ts : null)
        } else {
          const msg = ev.message || ev
          role = msg && msg.role
          content = msg && msg.content
          ts = (ev.ts != null ? ev.ts : (msg && msg.ts != null ? msg.ts : null))
        }
        if (role !== 'user' && role !== 'assistant') continue
        const text = textOfContent(content)
        if (isNoise(text)) continue
        out.unshift({ role: role, text: text.slice(0, 4000), ts: ts })
      }
      return out
    }
    function liveMessages(session, limit) {
      let messages = []
      if (typeof session.deriveMessages === 'function') messages = session.deriveMessages()
      else if (session.events) messages = session.events
      return extractMessages(messages, limit)
    }
    function fakeSignal() {
      return { aborted: false, reason: undefined, onabort: null, addEventListener: function () {}, removeEventListener: function () {}, dispatchEvent: function () { return true }, throwIfAborted: function () {} }
    }
    async function coldMessages(id, limit) {
      const debug = { tried: false, events: 0, error: null }
      if (!sessionPersistence || typeof sessionPersistence.readFrom !== 'function') {
        debug.error = 'no sessionPersistence'
        return { messages: null, debug: debug }
      }
      try {
        debug.tried = true
        const r = await sessionPersistence.readFrom(id, 0, fakeSignal())
        if (r && Array.isArray(r.events)) {
          debug.events = r.events.length
          return { messages: extractMessages(r.events, limit), debug: debug }
        }
        debug.error = 'no events array'
        return { messages: null, debug: debug }
      } catch (e) {
        debug.error = String((e && e.message) || e).slice(0, 200)
        return { messages: null, debug: debug }
      }
    }
    async function messagesOf(id, limit) {
      const session = resolveSession(id)
      if (session) {
        const live = liveMessages(session, limit)
        if (live.length) return { messages: live, debug: { live: true, count: live.length } }
      }
      const c = await coldMessages(id, limit)
      return { messages: c.messages || [], debug: c.debug }
    }
    function recentTextOf(list) {
      for (let i = list.length - 1; i >= 0; i--) {
        if (list[i] && list[i].text) return { text: list[i].text.slice(0, 120), role: list[i].role }
      }
      return null
    }
    function sessionTitleOf(id) {
      try {
        const session = resolveSession(id)
        if (!session) return null
        if (sessionTitle && typeof sessionTitle.get === 'function') {
          const st = sessionTitle.get(session)
          if (st && st.title) return st.title
        }
        const meta = session.meta || session.header || {}
        if (meta.title) return meta.title
        const cwd = meta.cwd
        if (cwd) {
          const parts = String(cwd).replace(/\\/g, '/').split('/').filter(Boolean)
          return parts[parts.length - 1] || null
        }
      } catch (e) {}
      return null
    }

    // the control page (ui_v2/pages/control.html) calls /quantapi/*; each route also answers its /quant/* alias
    function route(paths, handler) {
      for (const path of paths) ctx.effect(() => webServer.register({ kind: 'exact', path: path, handler: handler }))
    }
    // panel-only hidden/unlocked lists: deleting in the control page never touches HARNESS sessions
    const PANEL_FILE = require('path').join(process.env.DSH_HOME || require('os').homedir() + '/.dsh', 'quantapi_archived.json')
    function readPanel() {
      try {
        const d = JSON.parse(require('fs').readFileSync(PANEL_FILE, 'utf8'))
        return { ids: Array.isArray(d.ids) ? d.ids : [], unlocked: Array.isArray(d.unlocked) ? d.unlocked : [] }
      } catch (e) { return { ids: [], unlocked: [] } }
    }
    function writePanel(panel) {
      require('fs').writeFileSync(PANEL_FILE, JSON.stringify(panel))
    }
    function lockOf(item, panel) {
      const coreLocked = String(item.title || '').indexOf('主系统') >= 0
      return { coreLocked: coreLocked, locked: coreLocked || (item.current === true && panel.unlocked.indexOf(item.id) < 0) }
    }
    async function listPanelSessions() {
      const roots = agents ? agents.roots() : []
      const panel = readPanel()
      const list = []
      for (let idx = 0; idx < roots.length; idx++) {
        const id = roots[idx] && roots[idx].id ? String(roots[idx].id) : null
        if (!id || panel.ids.indexOf(id) >= 0) continue
        const last = recentTextOf((await messagesOf(id, 3)).messages)
        const item = { id: id, title: sessionTitleOf(id) || ('会话 ' + (idx + 1)), preview: last ? last.text : '',
          role: last ? last.role : '', ts: Date.now(), current: idx === 0 }
        list.push(Object.assign(item, lockOf(item, panel)))
      }
      return list
    }
    async function hideSessions(ids) {
      const panel = readPanel()
      const byId = {}
      for (const s of await listPanelSessions()) byId[s.id] = s
      const hidden = [], skipped = []
      for (const id of ids.filter((x) => byId[x])) {
        if (byId[id].locked) skipped.push(id)
        else if (panel.ids.indexOf(id) < 0) { panel.ids.push(id); hidden.push(id) }
      }
      writePanel(panel)
      return { hidden: hidden, skipped: skipped }
    }
    function panelPost(path, apply) {
      route([path], async (req, res) => {
        cors(res)
        if (req.method === 'OPTIONS') { res.writeHead(204); res.end(); return }
        try { json(res, 200, Object.assign({ ok: true }, await apply(JSON.parse((await readBody(req)) || '{}')))) }
        catch (e) { json(res, 500, { ok: false, error: String((e && e.message) || e).slice(0, 200) }) }
      })
    }
    panelPost('/quantapi/delete', async (body) => {
      const r = await hideSessions([String(body.sessionId || '')])
      if (r.skipped.length) throw new Error('locked session')
      return { deleted: r.hidden.length }
    })
    panelPost('/quantapi/delete-batch', async (body) => {
      const r = await hideSessions((body.sessionIds || []).map(String))
      return { deleted: r.hidden.length, skipped: r.skipped }
    })
    panelPost('/quantapi/clear-all', async () => {
      const all = await listPanelSessions()
      const r = await hideSessions(all.filter((s) => !s.locked).map((s) => s.id))
      return { deleted: r.hidden.length, locked: all.filter((s) => s.locked).length }
    })
    panelPost('/quantapi/restore-all', async () => {
      const panel = readPanel()
      writePanel({ ids: [], unlocked: panel.unlocked })
      return { restored: panel.ids.length }
    })
    panelPost('/quantapi/unlock', async (body) => {
      const panel = readPanel()
      const id = String(body.sessionId || '')
      if (panel.unlocked.indexOf(id) < 0) panel.unlocked.push(id)
      writePanel(panel)
      return { unlocked: id }
    })

    route(['/quant/sessions', '/quantapi/sessions'], async (req, res) => {
        cors(res)
        if (req.method === 'OPTIONS') { res.writeHead(204); res.end(); return }
        try {
          json(res, 200, { ok: true, sessions: await listPanelSessions() })
        } catch (e) { json(res, 500, { ok: false, error: String((e && e.message) || e).slice(0, 200) }) }
      })

    route(['/quant/chat2', '/quantapi/chat2'], async (req, res) => {
        cors(res)
        if (req.method === 'OPTIONS') { res.writeHead(204); res.end(); return }
        let text = '', sessionId = null
        try {
          const payload = JSON.parse((await readBody(req)) || '{}')
          text = String(payload.text || '').trim()
          if (payload.sessionId) sessionId = String(payload.sessionId)
        } catch (e) { json(res, 400, { ok: false, error: 'bad json' }); return }
        if (!text) { json(res, 400, { ok: false, error: 'empty text' }); return }
        try {
          const agent = resolveAgent(sessionId)
          if (!agent) { json(res, 404, { ok: false, error: 'no agent', sessionId: sessionId || defaultAgentId() }); return }
          const message = { role: 'user', content: [{ type: 'text', text }], source: { kind: 'user' }, ts: Date.now() }
          if (typeof agent.followup === 'function') agent.followup(message)
          else if (typeof agent.steer === 'function') agent.steer(message)
          else { json(res, 500, { ok: false, error: 'no followup/steer' }); return }
          json(res, 200, { ok: true, accepted: true, sessionId: String(agent.id) })
        } catch (e) { json(res, 500, { ok: false, error: String((e && e.message) || e).slice(0, 200) }) }
      })

    route(['/quant/recent', '/quantapi/recent'], async (req, res) => {
        cors(res)
        if (req.method === 'OPTIONS') { res.writeHead(204); res.end(); return }
        try {
          const q = parseQuery(req.url)
          const sessionId = q.sessionId || defaultAgentId()
          const limit = Math.max(1, Math.min(50, parseInt(q.limit || '20', 10) || 20))
          const r = await messagesOf(sessionId, limit)
          json(res, 200, { ok: true, sessionId: sessionId, messages: r.messages })
        } catch (e) { json(res, 500, { ok: false, error: String((e && e.message) || e).slice(0, 200) }) }
      })

    route(['/quant/agents', '/quantapi/agents'], async (req, res) => {
        cors(res)
        if (req.method === 'OPTIONS') { res.writeHead(204); res.end(); return }
        try {
          const roots = agents ? agents.roots() : []
          json(res, 200, { ok: true, rootIds: roots.map(function (a) { return a && a.id ? String(a.id) : null }).filter(Boolean), ts: Date.now() })
        } catch (e) { json(res, 500, { ok: false, error: String((e && e.message) || e).slice(0, 200) }) }
      })
  },
}
