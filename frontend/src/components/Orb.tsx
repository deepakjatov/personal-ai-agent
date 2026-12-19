import { useEffect, useRef } from 'react'

const { sin, cos, PI } = Math

// A deformed latitude mesh, projected and lit by depth. No remote imagery or GPU required.
export function Orb({ animate, light }: { animate: boolean; light: boolean }) {
  const canvas = useRef<HTMLCanvasElement>(null)
  useEffect(() => {
    const node = canvas.current!
    const ctx = node.getContext('2d')!
    const dpr = Math.min(2, Math.max(1.5, window.devicePixelRatio))
    const w = 640, h = 204
    node.width = w * dpr
    node.height = h * dpr
    ctx.scale(dpr, dpr)
    ctx.translate(w / 2, h / 2)
    const motion = window.matchMedia('(prefers-reduced-motion: reduce)')
    let seed = 2
    const random = () => {
      seed = (seed * 16807) % 2147483647
      return seed / 2147483647
    }
    const stars = Array.from({ length: 1100 }, () => {
      const x = (random() - .5) * 622
      const y = (random() - .5) * 170 * (.36 + random() * .64)
      return {x, y, alpha: random() ** 2 * (1 - Math.abs(x) / 315) ** 1.4, radius: .35 + random() * 1.12}
    })
    const grid: number[][] = []
    for (let i = 0; i <= 78; i++) {
      const a = PI * (i / 78 - .5)
      const samples = Math.round(168 * cos(a))
      for (let j = 0; j < samples; j++) {
        const b = j * 2 * PI / samples
        grid.push([cos(a) * sin(b), sin(a), cos(a) * cos(b)])
      }
    }
    const lightColors = ['#d95a27', '#ed6835', '#f95b1a', '#e8410f', '#da3707']
    const colors = light ? lightColors : ['#ff531c', '#ff6829', '#ff894c', '#ffb583', '#ffe1c7']
    const glow = ctx.createRadialGradient(0, 0, 2, 0, 0, 105)
    glow.addColorStop(0, light ? '#ff994a22' : '#ff520019')
    glow.addColorStop(.62, '#ff570012')
    glow.addColorStop(1, '#ff570000')
    let frame = 0
    let prev = -100
    function draw(now: number) {
      if (animate && !motion.matches && !document.hidden) frame = requestAnimationFrame(draw)
      if (now - prev < 48 && now !== 0) return
      prev = now
      const t = now * .00038
      ctx.globalAlpha = 1
      ctx.clearRect(-320, -102, w, h)
      ctx.fillStyle = glow
      ctx.fillRect(-110, -102, 220, 204)
      ctx.fillStyle = colors[1]
      for (const p of stars) {
        ctx.globalAlpha = p.alpha * (.68 + .29 * sin(p.x + t * 2))
        ctx.fillRect(p.x + 3 * cos(t + p.y), p.y + 3 * sin(t + p.x), p.radius, p.radius)
      }
      ctx.globalCompositeOperation = light ? 'source-over' : 'lighter'
      // A subtle sweep of dust following the equator outside the main silhouette.
      for (let n = 0; n < 15; n++) {
        for (let i = -95; i <= 95; i++) {
          const x = i * 3
          const amp = Math.exp(-Math.abs(x) / 118)
          const y = 40 * amp * sin(x / 44 + n * .2 + t * .6) + 8 * sin(x / 51 - t * .5) + (n - 7) * 1.6
          ctx.globalAlpha = Math.max(0, .35 * (1 - Math.abs(x) / 285) ** 2 * (1 - Math.abs(n - 7) / 8))
          ctx.fillRect(x, y, 1, 1)
        }
      }
      for (const [u, v, z] of grid) {
        const wave = sin(u * 4 + v * 3 + t) * cos(z * 3 - v * 2 + t * .8)
        const ripple = sin(z * 4 - u * 2.6 - t * .7)
        const r = 75 + 10 * wave + 6 * ripple
        const x = u * r + 12 * sin(v * 3 + z * 1.2 + .47 * sin(t))
        const y = v * r + 8 * cos(4 * u + 2 * z + t)
        const xx = x * .84 + y * .54
        const yy = y * .84 - x * .54
        const shine = (.5 + .5 * sin(v * 8 + u * 2 + z * 3 - t)) ** 2
        const depth = (z + 1) * .5
        const size = .86 + depth * .57 + .32 * shine
        ctx.fillStyle = colors[Math.floor(1.9 * depth + 2.25 * shine)]
        ctx.globalAlpha = .17 + depth * .47 + .22 * shine
        ctx.fillRect(xx, yy, size, size)
      }
      ctx.globalCompositeOperation = 'source-over'
    }
    function restart() {
      cancelAnimationFrame(frame)
      draw(0)
    }
    restart()
    document.addEventListener('visibilitychange', restart)
    motion.addEventListener('change', restart)
    return () => {
      cancelAnimationFrame(frame)
      document.removeEventListener('visibilitychange', restart)
      motion.removeEventListener('change', restart)
    }
  }, [animate, light])
  return <canvas ref={canvas} className="orb" aria-hidden />
}
