import { useEffect, useRef } from 'react'
import type { VoicePhase } from '../lib/voice'

interface Props {
  phase: VoicePhase
  levelRef: { current: number }
  light: boolean
  onClick?: () => void
  label: string
}

const PALETTES: Record<VoicePhase, [string, string, string]> = {
  idle: ['#ff6829', '#ff955c', '#ffd3b0'],
  listening: ['#38bdf8', '#40d598', '#c8fff0'],
  thinking: ['#a78bfa', '#ff8559', '#fde2d0'],
  tool: ['#40d598', '#ff9c6e', '#e7ffef'],
  speaking: ['#ff531c', '#ff9c54', '#ffe8cf'],
}

/** Smooth audio-reactive neural orb rendered on Canvas 2D (no GPU/WebGL dependency). */
export function VoiceOrb({ phase, levelRef, light, onClick, label }: Props) {
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const phaseRef = useRef<VoicePhase>(phase)
  phaseRef.current = phase

  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return
    const ctx = canvas.getContext('2d')
    if (!ctx) return

    const dpr = Math.min(2, window.devicePixelRatio || 1)
    const size = 320
    canvas.width = size * dpr
    canvas.height = size * dpr
    ctx.scale(dpr, dpr)

    const particles = Array.from({ length: 72 }, (_, idx) => ({
      angle: (idx / 72) * Math.PI * 2,
      radiusOffset: (idx % 5) * 4 - 8,
      speed: (idx % 2 === 0 ? 1 : -0.7) * (0.35 + (idx % 7) * 0.08),
      size: 1.1 + (idx % 3) * 0.65,
    }))

    let smoothLevel = 0
    let raf = 0

    function draw(now: number) {
      raf = requestAnimationFrame(draw)
      const current = phaseRef.current
      const t = now * 0.001
      const [c1, c2, c3] = PALETTES[current]

      let target = Math.max(0, Math.min(1, levelRef.current))
      if (current === 'speaking') {
        target = Math.max(target, 0.34 + 0.24 * Math.abs(Math.sin(t * 7.2)) + 0.14 * Math.sin(t * 13.5))
      } else if (current === 'thinking' || current === 'tool') {
        target = 0.22 + 0.1 * Math.sin(t * 3.8)
      } else if (current === 'idle') {
        target = 0.05 + 0.04 * Math.sin(t * 1.8)
      }
      smoothLevel += (target - smoothLevel) * 0.18

      ctx!.clearRect(0, 0, size, size)
      ctx!.save()
      ctx!.translate(size / 2, size / 2)

      // Ambient radial glow
      const glowRadius = 112 + smoothLevel * 44
      const glow = ctx!.createRadialGradient(0, 0, 12, 0, 0, glowRadius)
      glow.addColorStop(0, light ? c1 + '38' : c1 + '44')
      glow.addColorStop(0.55, light ? c2 + '16' : c2 + '20')
      glow.addColorStop(1, c2 + '00')
      ctx!.fillStyle = glow
      ctx!.beginPath()
      ctx!.arc(0, 0, glowRadius, 0, Math.PI * 2)
      ctx!.fill()

      // Outer audio-reactive ripple rings
      for (let ring = 0; ring < 3; ring++) {
        const base = 78 + ring * 20 + smoothLevel * (14 + ring * 10)
        const points = 96
        ctx!.beginPath()
        for (let i = 0; i <= points; i++) {
          const a = (i / points) * Math.PI * 2
          const wobble =
            Math.sin(a * (3 + ring) + t * (current === 'thinking' ? 3.2 : 1.8) * (ring % 2 ? -1 : 1)) *
              (2.2 + smoothLevel * (7 + ring * 3)) +
            Math.cos(a * 5 - t * 2.4) * (1.2 + smoothLevel * 4)
          const r = base + wobble
          const x = Math.cos(a) * r
          const y = Math.sin(a) * r
          if (i === 0) ctx!.moveTo(x, y)
          else ctx!.lineTo(x, y)
        }
        ctx!.closePath()
        ctx!.strokeStyle = ring === 0 ? c2 : c1
        ctx!.globalAlpha = (ring === 0 ? 0.65 : ring === 1 ? 0.35 : 0.18) + smoothLevel * 0.2
        ctx!.lineWidth = ring === 0 ? 2 : 1.25
        ctx!.stroke()
      }

      // Orbiting particle halo
      ctx!.fillStyle = c3
      for (const p of particles) {
        const spin = current === 'thinking' || current === 'tool' ? 2.4 : current === 'speaking' ? 1.45 : 0.65
        const a = p.angle + t * p.speed * spin
        const r = 74 + p.radiusOffset + smoothLevel * 28 + Math.sin(a * 3 + t * 2) * 3
        ctx!.globalAlpha = 0.28 + smoothLevel * 0.55
        ctx!.beginPath()
        ctx!.arc(Math.cos(a) * r, Math.sin(a) * r, p.size, 0, Math.PI * 2)
        ctx!.fill()
      }

      // Core gradient sphere
      const coreR = 54 + smoothLevel * 14
      const core = ctx!.createRadialGradient(-12, -16, 4, 0, 0, coreR)
      core.addColorStop(0, c3)
      core.addColorStop(0.45, c2)
      core.addColorStop(1, c1)
      ctx!.globalAlpha = 0.94
      ctx!.fillStyle = core
      ctx!.beginPath()
      ctx!.arc(0, 0, coreR, 0, Math.PI * 2)
      ctx!.fill()

      // Inner sheen highlight
      ctx!.globalAlpha = light ? 0.28 : 0.22
      ctx!.fillStyle = '#ffffff'
      ctx!.beginPath()
      ctx!.ellipse(-14, -18, coreR * 0.34, coreR * 0.19, -0.55, 0, Math.PI * 2)
      ctx!.fill()

      ctx!.restore()
    }

    raf = requestAnimationFrame(draw)
    return () => cancelAnimationFrame(raf)
  }, [levelRef, light])

  return (
    <button type="button" className={'voice-orb-btn ' + phase} onClick={onClick} aria-label={label}>
      <canvas ref={canvasRef} className="voice-orb-canvas" aria-hidden />
    </button>
  )
}
