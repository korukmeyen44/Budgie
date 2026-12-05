import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router'
import App from './App'
import './index.css'

const kok = document.getElementById('root')

if (!kok) {
  throw new Error('Uygulamanın kök öğesi bulunamadı.')
}

createRoot(kok).render(
  <StrictMode>
    <BrowserRouter>
      <App />
    </BrowserRouter>
  </StrictMode>,
)
