import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import './components/complianceDashboard.css'
import './components/pageTabs.css'
import './components/complianceSummary.css'
import './styles/insurance.css'
import './components/insuranceSummary.css'
import './components/adminOverview.css'
import App from './App.tsx'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
