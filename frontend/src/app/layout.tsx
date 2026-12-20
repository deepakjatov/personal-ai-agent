import type { Metadata, Viewport } from 'next'
import type { ReactNode } from 'react'
import '@fontsource-variable/inter/index.css'
import '../styles/base.css'
import '../styles/chat.css'
import '../styles/panels.css'
import '../styles/files.css'
import '../styles/auth.css'
import '../styles/integrations.css'

export const metadata: Metadata = {
  title: 'Orbit · Local AI',
  icons: { icon: '/orbit.svg' },
}

export const viewport: Viewport = { themeColor: '#101113' }

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  )
}
