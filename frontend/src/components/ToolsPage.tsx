import { useEffect, useState } from 'react'
import {
  FolderSearch,
  HardDrive,
  LoaderCircle,
  Mail,
  Plug,
  RefreshCw,
  Search,
  Wrench,
} from 'lucide-react'
import type { Workspace } from '../hooks/useWorkspace'
import { listAgentTools } from '../lib/api'
import type { AgentToolInfo, AgentToolsResponse, Page } from '../lib/types'
import { IconButton } from './Ui'

const SOURCE_TABS = [
  { id: 'all', label: 'All' },
  { id: 'storage', label: 'Orbit Storage' },
  { id: 'gmail', label: 'Gmail' },
  { id: 'drive', label: 'Google Drive' },
  { id: 'mcp', label: 'MCP' },
] as const

const ACCESS_LABELS: Record<string, string> = {
  read: 'Read-only',
  draft: 'Confirmation required',
  external: 'External MCP',
}

function sourceIcon(source: string) {
  if (source === 'storage') return FolderSearch
  if (source === 'gmail') return Mail
  if (source === 'drive') return HardDrive
  if (source === 'mcp') return Plug
  return Wrench
}

function sourceEnabled(ws: Workspace, source: string): boolean {
  if (source === 'storage') return ws.settings.fileTools
  if (source === 'gmail') return ws.settings.emailTools
  if (source === 'drive') return ws.settings.driveTools
  if (source === 'mcp') return ws.settings.mcpTools
  return true
}

function formatType(type?: string | string[]): string {
  if (!type) return 'any'
  return Array.isArray(type) ? type.join(' | ') : type
}

export function ToolsPage({ ws, openPage }: { ws: Workspace; openPage: (page: Page) => void }) {
  const [data, setData] = useState<AgentToolsResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [filter, setFilter] = useState<string>('all')
  const [query, setQuery] = useState('')

  async function load() {
    setLoading(true)
    setError('')
    try {
      setData(await listAgentTools())
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { void load() }, [])

  const tools = data?.tools ?? []
  const term = query.trim().toLowerCase()
  const visible = tools.filter(tool => {
    if (filter !== 'all' && tool.source !== filter) return false
    if (!term) return true
    return (
      tool.name.toLowerCase().includes(term) ||
      tool.source_label.toLowerCase().includes(term) ||
      tool.description.toLowerCase().includes(term)
    )
  })

  function statusFor(tool: AgentToolInfo) {
    const enabled = sourceEnabled(ws, tool.source)
    if (!tool.available) return { label: 'Connect required', tone: 'muted' }
    if (!enabled) return { label: 'Disabled in Settings', tone: 'warn' }
    return { label: 'Ready', tone: 'ok' }
  }

  return <section className="module-page" aria-label="Agent tools">
    <div className="module-page-inner tools-page">
      <div className="tools-kpis">
        <div className="tools-kpi">
          <small>Total tools</small>
          <strong>{data?.summary.total ?? '—'}</strong>
        </div>
        <div className="tools-kpi">
          <small>Ready to use</small>
          <strong className="mint">
            {data ? tools.filter(t => t.available && sourceEnabled(ws, t.source)).length : '—'}
          </strong>
        </div>
        <div className="tools-kpi">
          <small>Built-in</small>
          <strong>{data?.summary.builtin ?? '—'}</strong>
        </div>
        <div className="tools-kpi">
          <small>MCP tools</small>
          <strong>{data?.summary.mcp ?? '—'}</strong>
        </div>
      </div>

      <div className="tools-toolbar">
        <div className="mcp-tabs" role="tablist" aria-label="Filter tools by source">
          {SOURCE_TABS.map(tab => (
            <button
              key={tab.id}
              type="button"
              role="tab"
              aria-selected={filter === tab.id}
              className={'mcp-tab' + (filter === tab.id ? ' active' : '')}
              onClick={() => setFilter(tab.id)}
            >
              {tab.label}
            </button>
          ))}
        </div>
        <div className="tools-actions">
          <div className="search tools-search">
            <Search size={15} />
            <input
              aria-label="Search tools"
              placeholder="Search tools…"
              value={query}
              onChange={e => setQuery(e.target.value)}
            />
          </div>
          <IconButton icon={RefreshCw} className={loading ? 'spin' : ''} label="Refresh tools" onClick={() => void load()} />
        </div>
      </div>

      {loading && !data && <p className="waiting" role="status"><LoaderCircle className="turning" size={14} /> Loading tools…</p>}
      {error && <p className="danger" role="alert">{error}</p>}

      <div className="tools-grid">
        {visible.map(tool => {
          const Icon = sourceIcon(tool.source)
          const st = statusFor(tool)
          const props = tool.parameters?.properties ?? {}
          const required = new Set(tool.parameters?.required ?? [])
          const propEntries = Object.entries(props)

          return <article className="tool-card" key={`${tool.source}:${tool.name}`}>
            <div className="tool-card-head">
              <span className="tool-card-icon"><Icon size={18} /></span>
              <div className="tool-card-title">
                <code>{tool.name}</code>
                <small>{tool.source_label}</small>
              </div>
              <span className={'tool-status ' + st.tone}>{st.label}</span>
            </div>

            <p className="tool-card-desc">{tool.description || 'No description provided.'}</p>

            <div className="tool-card-tags">
              <span className="tool-tag">{ACCESS_LABELS[tool.access] ?? tool.access}</span>
              <span className="tool-tag">{tool.kind === 'mcp' ? 'MCP' : 'Built-in'}</span>
              {tool.supports_direct && <span className="tool-tag accent-tag">Direct command</span>}
            </div>

            <details className="tool-schema">
              <summary>Parameters ({propEntries.length})</summary>
              {propEntries.length > 0 ? (
                <div className="tool-params">
                  {propEntries.map(([name, spec]) => (
                    <div className="tool-param" key={name}>
                      <div className="tool-param-head">
                        <code>{name}</code>
                        <span className="tool-param-type">{formatType(spec.type)}</span>
                        {required.has(name) && <span className="tool-param-req">required</span>}
                      </div>
                      {spec.description && <small>{spec.description}</small>}
                    </div>
                  ))}
                </div>
              ) : (
                <small className="muted">No parameters required.</small>
              )}
              <pre className="tool-json">{JSON.stringify(tool.parameters, null, 2)}</pre>
            </details>

            {!tool.available && (tool.source === 'gmail' || tool.source === 'drive') && (
              <div className="tool-card-footer">
                <button type="button" className="outlined compact" onClick={() => openPage('integrations')}>
                  Connect {tool.source_label}
                </button>
              </div>
            )}
            {tool.available && !sourceEnabled(ws, tool.source) && (
              <div className="tool-card-footer">
                <button type="button" className="outlined compact" onClick={() => openPage('settings')}>
                  Enable in Settings
                </button>
              </div>
            )}
          </article>
        })}
      </div>

      {!loading && !error && visible.length === 0 && (
        <div className="home-empty">
          <p>No matching tools found.</p>
          <small>
            {filter === 'mcp'
              ? 'Connect an MCP server and enable tools in Integrations to see them here.'
              : 'Try clearing your search or switching the source filter.'}
          </small>
        </div>
      )}
    </div>
  </section>
}
