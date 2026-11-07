import '@mantine/core/styles.css'
import '@mantine/notifications/styles.css'
import './i18n' // sets the language and page direction before the first render

import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'

import App from './App'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
