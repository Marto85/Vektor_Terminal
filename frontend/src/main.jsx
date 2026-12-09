import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import App from './App.jsx'
import ErrorBoundary from './components/ErrorBoundary.jsx'
import { AuthProvider } from './context/AuthContext.jsx'
import { ThemeProvider } from './context/ThemeContext.jsx'
import './index.css' // ESTO ES VITAL PARA QUE TOME TAILWIND

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <BrowserRouter>
      <ErrorBoundary>
        <ThemeProvider>
          <AuthProvider>
            <App />
          </AuthProvider>
        </ThemeProvider>
      </ErrorBoundary>
    </BrowserRouter>
  </StrictMode>,
)

if (typeof window !== "undefined") {
  window.addEventListener("vite:preloadError", () => {
    const lastReload = Number(sessionStorage.getItem("vektor_chunk_reload_ts") || 0);
    if (Date.now() - lastReload > 10000) {
      sessionStorage.setItem("vektor_chunk_reload_ts", String(Date.now()));
      window.location.reload();
    }
  });
}

if ("serviceWorker" in navigator && import.meta.env.PROD) {
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("/sw.js").catch((err) => {
      console.error("Error al registrar Service Worker:", err);
    });
  });
}