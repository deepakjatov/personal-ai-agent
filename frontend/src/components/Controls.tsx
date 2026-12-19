import { useState } from 'react'
import { Maximize2, RotateCcw, SlidersHorizontal, X } from 'lucide-react'
import type { Workspace } from '../hooks/useWorkspace'
import { defaults, type Options } from '../lib/types'
import { IconButton } from './Ui'

interface Numeric {
  name: string
  value: number
  min: number
  max: number
  step?: number
  change: (n: number) => void
}

function Slider({name, value, min, max, step = 1, change}: Numeric) {
  const [draft, setDraft] = useState<string>()
  function commit(text: string) {
    const next = +text
    if (text && Number.isFinite(next)) {
      const rounded = Math.round(next / step) * step
      change(Math.min(max, Math.max(min, +rounded.toFixed(3))))
    }
    setDraft(undefined)
  }
  return <div className="slider">
    <div className="row"><label htmlFor={name}>{name}</label>
      <input type="number" aria-label={name + ' value'} min={min} max={max} step={step} value={draft ?? value}
        onChange={e => setDraft(e.target.value)} onBlur={e => commit(e.target.value)}
        onKeyDown={e => {if (e.key === 'Enter') e.currentTarget.blur()}} />
    </div>
    <input type="range" id={name} value={value} min={min} max={max} step={step}
      onChange={e => change(+e.target.value)}
      style={{background: 'linear-gradient(to right, var(--accent) ' + (value-min)*100/(max-min) + '%, var(--line-strong) 0)'}} />
  </div>
}

export function Controls({ws, close, expand}: {ws: Workspace; close: () => void; expand: () => void}) {
  const {options, history, system} = ws.settings
  const patch = (values: Partial<Options>) => ws.patch({options: {...options, ...values}})
  return <aside className="inspector">
    <header><SlidersHorizontal /><h2>Configuration</h2><IconButton icon={X} label="Close configuration" onClick={close} /></header>
    <div className="panel-body">
      <div className="row">
        <label htmlFor="instructions">System prompt</label>
        <IconButton icon={Maximize2} label="Expand prompt" onClick={expand} />
      </div>
      <textarea id="instructions" value={system} maxLength={12000} rows={4} onChange={e => ws.patch({system:e.target.value})} />
      <hr />
      <h3>Generation</h3>
      <Slider name="Temperature" value={options.temperature} min={0} max={2} step={0.01} change={temperature => patch({temperature})} />
      <Slider name="Top P" value={options.top_p} min={0.01} max={1} step={0.01} change={top_p => patch({top_p})} />
      <Slider name="Max output tokens" value={options.num_predict} min={1} max={32768} change={num_predict => patch({num_predict})} />
      <Slider name="Previous turns" value={history} min={0} max={50} change={history => ws.patch({history})} />
      <details>
        <summary>Advanced options</summary>
        <Slider name="Repetition penalty" value={options.repeat_penalty} min={0} max={2} step={0.01} change={repeat_penalty => patch({repeat_penalty})} />
        <label>Context window
          <select value={options.num_ctx} onChange={e => patch({num_ctx:+e.target.value})}>
            {[512,1024,2048,4096,8192,16384,32768,65536,131072].map(n => <option key={n} value={n}>{n.toLocaleString()} tokens</option>)}
          </select>
        </label>
        <label>Seed
          <input type="number" min={0} max={2147483647} placeholder="Random" value={options.seed ?? ''}
            onChange={e => patch({seed: e.target.value ? Math.max(0, Math.min(2147483647, Math.floor(+e.target.value))) : null})} />
        </label>
      </details>
      <p>Changes apply to the next message in any chat. Larger context windows use more memory.</p>
      <button className="outlined wide" onClick={() => ws.patch({options:defaults.options, history:defaults.history, system:defaults.system})}>
        <RotateCcw />Restore defaults
      </button>
    </div>
  </aside>
}
