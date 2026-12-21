import type { Metadata, Viewport } from 'next'
import type { ReactNode } from 'react'
import { PwaRegistration } from '../features/pwa/InstallHelp'
import '@fontsource-variable/inter/index.css'
import '../styles/base.css'
import '../styles/chat.css'
import '../styles/panels.css'
import '../styles/files.css'
import '../styles/auth.css'
import '../styles/integrations.css'
import '../styles/notifications.css'
import '../styles/voice.css'

export const metadata: Metadata = {
  title: 'Orbit - Personal AI',
  manifest: '/manifest.webmanifest',
  icons: { icon: '/orbit.svg', apple: '/icons/icon-180.png' },
  appleWebApp: { capable: true, title: 'Orbit', statusBarStyle: 'default' },
}

export const viewport: Viewport = { themeColor: '#101113' }

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body><PwaRegistration />{children}</body>
    </html>
  )
}
