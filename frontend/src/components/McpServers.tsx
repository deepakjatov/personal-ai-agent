import { useEffect, useRef, useState, type FormEvent } from 'react'
import {
  BookOpen,
  Calendar,
  CheckSquare,
  FileText,
  FolderKanban,
  GitBranch,
  Hash,
  Layers,
  LoaderCircle,
  MessageCircle,
  PenTool,
  Plus,
  Presentation,
  RefreshCw,
  Table2,
  Trash2,
  type LucideIcon,
} from 'lucide-react'
import {
  addMcpServer,
  listMcpServers,
  refreshMcpServer,
  removeMcpServer,
  updateMcpServer,
  type McpServer,
} from '../lib/integrations'
import { MCP_PRESETS, type McpCategory, type McpPreset } from '../lib/mcpCatalog'
import { DriveMark, GmailMark } from './GoogleIcons'
import { IconButton, Toggle } from './Ui'

const presetIcons: Record<string, LucideIcon> = {
  docs: FileText,
  sheets: Table2,
  calendar: Calendar,
  slides: Presentation,
  tasks: CheckSquare,
  chat: MessageCircle,
  github: GitBranch,
  notion: BookOpen,
  slack: Hash,
  linear: FolderKanban,
  figma: PenTool,
  atlassian: Layers,
}

function PresetIcon({ id }: { id: string }) {
  if (id === 'drive') return <DriveMark />
  if (id === 'gmail') return <GmailMark />
  const Icon = presetIcons[id] ?? Layers
  return <Icon />
}

export function McpServers() {
  const [servers, setServers] = useState<McpServer[]>([])
  const [loading, setLoading] = useState(true)
  const [busyId, setBusyId] = useState<string>()
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [category, setCategory] = useState<'all' | McpCategory>('all')
  const [adding, setAdding] = useState(false)
  const [selectedPreset, setSelectedPreset] = useState<McpPreset | null>(null)
  const [name, setName] = useState('')
  const [url, setUrl] = useState('')
  const [token, setToken] = useState('')
  const tokenInput = useRef<HTMLInputElement>(null)
  const formRef = useRef<HTMLFormElement>(null)

  async function load() {
    setLoading(true)
    setError('')
    try {
      const result = await listMcpServers()
      setServers(result.servers)
    } catch (e) { setError((e as Error).message) }
    finally { setLoading(false) }
  }

  useEffect(() => { void load() }, [])

  function pickPreset(preset: McpPreset) {
    setSelectedPreset(preset)
    setName(preset.name)
    setUrl(preset.url)
    setToken('')
    setAdding(true)
    setError('')
    setNotice('')
    requestAnimationFrame(() => {
      formRef.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
      tokenInput.current?.focus()
    })
  }

  function startCustom() {
    setSelectedPreset(null)
    setName('')
    setUrl('')
    setToken('')
    setAdding(v => !v)
    setError('')
    setNotice('')
  }

  async function handleAdd(e: FormEvent) {
    e.preventDefault()
    setBusyId('new')
    setError('')
    setNotice('')
    try {
      const created = await addMcpServer({
        name: name.trim(),
        url: url.trim(),
        token: token.trim() || undefined,
      })
      setServers(prev => [...prev, created].sort((a, b) => a.name.localeCompare(b.name)))
      setNotice(`Connected ${created.name} · discovered ${created.cached_tools.length} tool${created.cached_tools.length === 1 ? '' : 's'}. Enable only the tools you want the agent to use.`)
      setName('')
      setUrl('')
      setToken('')
      setSelectedPreset(null)
      setAdding(false)
    } catch (err) { setError((err as Error).message) }
    finally { setBusyId(undefined) }
  }

  async function toggleServer(server: McpServer, enabled: boolean) {
    setBusyId(server.id)
    setError('')
    try {
      const updated = await updateMcpServer(server.id, { enabled })
      setServers(prev => prev.map(s => s.id === updated.id ? updated : s))
    } catch (err) { setError((err as Error).message) }
    finally { setBusyId(undefined) }
  }

  async function toggleTool(server: McpServer, toolName: string, checked: boolean) {
    const next = checked
      ? [...server.enabled_tools, toolName]
      : server.enabled_tools.filter(t => t !== toolName)
    setBusyId(server.id)
    setError('')
    try {
      const updated = await updateMcpServer(server.id, { enabled_tools: next })
      setServers(prev => prev.map(s => s.id === updated.id ? updated : s))
    } catch (err) { setError((err as Error).message) }
    finally { setBusyId(undefined) }
  }

  async function handleRefresh(server: McpServer) {
    setBusyId(server.id)
    setError('')
    setNotice('')
    try {
      const updated = await refreshMcpServer(server.id)
      setServers(prev => prev.map(s => s.id === updated.id ? updated : s))
      setNotice(`Refreshed ${updated.name} (${updated.cached_tools.length} tools found).`)
    } catch (err) { setError((err as Error).message) }
    finally { setBusyId(undefined) }
  }

  async function handleRemove(server: McpServer) {
    if (!window.confirm(`Remove MCP server “${server.name}” from this workspace?`)) return
    setBusyId(server.id)
    setError('')
    setNotice('')
    try {
      await removeMcpServer(server.id)
      setServers(prev => prev.filter(s => s.id !== server.id))
    } catch (err) { setError((err as Error).message) }
    finally { setBusyId(undefined) }
  }

  const normalize = (value: string) => value.replace(/\/+$/, '').toLowerCase()
  const connectedUrls = new Set(servers.map(s => normalize(s.url)))
  const visiblePresets = category === 'all' ? MCP_PRESETS : MCP_PRESETS.filter(p => p.category === category)

  return <section className="mcp-section">
    <p>Choose an official MCP server preset below or add any custom Streamable HTTP endpoint (<code>initialize</code> → <code>tools/list</code> → <code>tools/call</code>). Enable only the tools you need so local models stay accurate.</p>

    <div className="mcp-filter-row">
      <div className="mcp-tabs" role="tablist" aria-label="MCP catalog filter">
        {([
          ['all', `All (${MCP_PRESETS.length})`],
          ['google', 'Google Workspace'],
          ['apps', 'Apps & Dev'],
        ] as const).map(([key, label]) => (
          <button key={key} type="button" role="tab" aria-selected={category === key}
            className={category === key ? 'mcp-tab active' : 'mcp-tab'}
            onClick={() => setCategory(key)}>{label}</button>
        ))}
      </div>
      <div className="row">
        <button type="button" className="outlined" disabled={!!busyId} onClick={startCustom}>
          <Plus />{adding && !selectedPreset ? 'Cancel' : 'Custom server'}
        </button>
        <IconButton label="Reload MCP servers" icon={loading ? LoaderCircle : RefreshCw} className={loading ? 'turning' : ''}
          disabled={loading || !!busyId} onClick={() => void load()} />
      </div>
    </div>

    <div className="mcp-catalog" aria-label="MCP server catalog">
      {visiblePresets.map(preset => {
        const added = connectedUrls.has(normalize(preset.url))
        const active = adding && selectedPreset?.id === preset.id
        return <button type="button" key={preset.id}
          className={`mcp-preset${active ? ' selected' : ''}${added ? ' connected' : ''}`}
          disabled={!!busyId}
          onClick={() => pickPreset(preset)}>
          <span className="mcp-preset-icon"><PresetIcon id={preset.id} /></span>
          <span className="mcp-preset-copy">
            <strong>{preset.name.replace(/ MCP$/, '')}</strong>
            <small>{added ? 'Added' : preset.short}</small>
          </span>
        </button>
      })}
    </div>

    {adding && <form ref={formRef} className="mcp-form" onSubmit={e => void handleAdd(e)}>
      <div className="row">
        <strong>{selectedPreset ? selectedPreset.name : 'Custom MCP server'}</strong>
        <button type="button" className="quiet" onClick={() => { setAdding(false); setSelectedPreset(null) }}>Close</button>
      </div>
      {selectedPreset && <small className="mcp-note">{selectedPreset.note}</small>}
      <label>Name
        <input value={name} onChange={e => setName(e.target.value)} maxLength={60} placeholder="My MCP Server" required />
      </label>
      <label>Server URL (HTTPS, or http://127.0.0.1 for local dev)
        <input type="url" value={url} onChange={e => setUrl(e.target.value)} maxLength={500}
          placeholder="https://drivemcp.googleapis.com/mcp/v1" required />
      </label>
      <label>Bearer token (optional, encrypted)
        <input ref={tokenInput} type="password" value={token} onChange={e => setToken(e.target.value)} maxLength={4096}
          placeholder={selectedPreset?.tokenHint ?? 'OAuth access token or API key'} autoComplete="off" />
      </label>
      <div className="form-actions">
        <button type="submit" className="primary" disabled={busyId === 'new'}>
          {busyId === 'new' && <LoaderCircle className="turning" />}Discover tools
        </button>
      </div>
    </form>}

    {error && <p role="alert" className="danger">{error}</p>}
    {notice && <p role="status" className="mint">{notice}</p>}
    {!loading && !servers.length && !adding && <p>No MCP servers connected yet. Pick a preset above to get started.</p>}

    {servers.length > 0 && <div className="mcp-list">
      {servers.map(server => {
        const busy = busyId === server.id
        return <article className="mcp-card" key={server.id}>
          <div className="mcp-card-head">
            <div className="integration-label">
              <strong>{server.name}</strong>
              <small>{server.url}</small>
              <small>{server.enabled_tools.length}/{server.cached_tools.length} tools enabled{server.has_token ? ' · Token saved' : ''}</small>
            </div>
            <Toggle label="Enabled" value={server.enabled} change={v => void toggleServer(server, v)} />
            <IconButton icon={busy ? LoaderCircle : RefreshCw} className={busy ? 'turning' : ''}
              label={'Refresh ' + server.name} disabled={busy} onClick={() => void handleRefresh(server)} />
            <IconButton icon={Trash2} label={'Remove ' + server.name} disabled={busy} onClick={() => void handleRemove(server)} />
          </div>
          {server.last_error && <p className="danger">{server.last_error}</p>}
          {server.cached_tools.length > 0 && <details className="mcp-tools">
            <summary>Choose tools ({server.enabled_tools.length} enabled)</summary>
            <div className="mcp-tool-list">
              {server.cached_tools.map(tool => {
                const checked = server.enabled_tools.includes(tool.name)
                return <label key={tool.name} className="mcp-tool-item">
                  <input type="checkbox" checked={checked} disabled={busy}
                    onChange={e => void toggleTool(server, tool.name, e.target.checked)} />
                  <span>
                    <strong>{tool.name}</strong>
                    {tool.description && <small>{tool.description}</small>}
                  </span>
                </label>
              })}
            </div>
          </details>}
        </article>
      })}
    </div>}
  </section>
}
