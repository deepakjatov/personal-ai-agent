import type { NextConfig } from 'next'
import { PHASE_DEVELOPMENT_SERVER } from 'next/constants.js'

export default function nextConfig(phase: string): NextConfig {
  const turbopack = { root: import.meta.dirname }

  // FastAPI serves the exported site and /api from the same origin in production.
  if (phase !== PHASE_DEVELOPMENT_SERVER) {
    return { turbopack, output: 'export', distDir: 'dist' }
  }

  return {
    turbopack,
    allowedDevOrigins: ['*.trycloudflare.com'],
    devIndicators: false,
    logging: { incomingRequests: false },
    experimental: {
      // Allow Orbit's full file uploads and slow first tokens from local models.
      proxyClientMaxBodySize: '100mb',
      proxyTimeout: 300_000,
    },
    async rewrites() {
      return [{ source: '/api/:path*', destination: 'http://127.0.0.1:8000/api/:path*' }]
    },
  }
}
