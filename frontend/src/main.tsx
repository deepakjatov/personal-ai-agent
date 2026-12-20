import { createRoot } from 'react-dom/client'
import '@fontsource-variable/inter/index.css'
import './styles/base.css'
import './styles/chat.css'
import './styles/panels.css'
import './styles/files.css'
import './styles/auth.css'
import { Authentication } from './components/Authentication'

createRoot(document.getElementById('root')!).render(<Authentication />)
