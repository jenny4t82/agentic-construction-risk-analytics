import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import './components/complianceDashboard.css'
import './styles/insurance.css'
import App from './App.tsx'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
