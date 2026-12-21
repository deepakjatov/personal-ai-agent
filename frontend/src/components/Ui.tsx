import { Check, Copy, X, type LucideIcon } from 'lucide-react'
import { useEffect, useRef, useState, type ButtonHTMLAttributes, type ReactNode } from 'react'

export function IconButton({ icon: Icon, label, className = '', ...props }:
  { icon: LucideIcon; label: string } & ButtonHTMLAttributes<HTMLButtonElement>) {
  return <button type="button" className={'icon-btn ' + className} title={label} aria-label={label} {...props}><Icon /></button>
}

export function CopyButton({text}: {text: string}) {
  const [copied, setCopied] = useState(false)
  const [failed, setFailed] = useState(false)
  return <IconButton label={failed ? 'Clipboard unavailable' : copied ? 'Copied' : 'Copy'} icon={copied ? Check : Copy}
    onClick={async () => {
      try { await navigator.clipboard.writeText(text); setCopied(true) }
      catch { setFailed(true) }
      setTimeout(() => { setCopied(false); setFailed(false) }, 1500)
    }} />
}

export function Modal({ title, close, children, className, asPage }: {
  title: string
  close: () => void
  children: ReactNode
  className?: string
  asPage?: boolean
}) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    if (asPage) return
    const node = ref.current!
    node.showModal()
    return () => node.close()
  }, [asPage])
  if (asPage) {
    return <section className={'module-page ' + (className ?? '')} aria-label={title}>
      <div className="module-page-inner">
        {children}
      </div>
    </section>
  }
  return <dialog ref={ref} className={className} aria-label={title} onCancel={close}
    onClick={e => { if (e.target === ref.current) close() }}>
    <div className="dialog-inner">
      <header><h2>{title}</h2><IconButton icon={X} label="Close dialog" onClick={close} /></header>
      {children}
    </div>
  </dialog>
}

export function Toggle({ label, value, change }: {label: string; value: boolean; change: (value: boolean) => void}) {
  return <label className="toggle">{label}
    <input type="checkbox" role="switch" checked={value} onChange={e => change(e.target.checked)} />
  </label>
}

export function Llama() {
  return <svg className="llama" width="24" height="24" viewBox="0 0 28 28" fill="none" stroke="currentColor"
    strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
    <path d="M5.8 13.6C4 9.4 4.2 2.7 6.2 2.2c1.6-.4 3.1 3.8 3.7 6.2 2.7-1 5.7-1 8.3 0 .5-2.4 2.1-6.6 3.7-6.2 2 .5 2.2 7.2.3 11.4 1.3 1.5 2.1 3.2 2.1 5.2 0 4.9-5.5 6.6-10.3 6.6S3.7 23.7 3.7 18.8c0-2 .8-3.7 2.1-5.2Z"/>
    <path d="M9.3 22c0-2.5 2.1-4.3 4.7-4.3s4.7 1.8 4.7 4.3M12.9 20.4 14 21l1.1-.6M14 21v1.3"/>
    <path d="M9.3 15h.1m9.2 0h.1" strokeWidth="2.6"/>
  </svg>
}
