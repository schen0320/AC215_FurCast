import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.tsx'
import { USE_MOCK } from './config/env'
import { restoreStaffSession } from './services/api'

// Mock mode (see src/config/env.ts): start MSW before the first request is made
async function enableMocking() {
  if (!USE_MOCK) return
  const { worker } = await import('./mocks/browser')
  await worker.start({ onUnhandledRequest: 'bypass' })
}

async function start() {
  await enableMocking()
  await restoreStaffSession().catch(() => {
    // The sign-in page remains usable when the network or Firebase configuration is unavailable.
  })
}

start().then(() => {
  createRoot(document.getElementById('root')!).render(
    <StrictMode>
      <App />
    </StrictMode>,
  )
})
