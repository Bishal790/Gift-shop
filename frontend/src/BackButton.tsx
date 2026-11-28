import { ArrowLeft } from 'lucide-react'
import { useLocation, useNavigate } from 'react-router-dom'

export function BackButton({ fallback = '/', label = 'Back' }: { fallback?: string; label?: string }) {
  const navigate = useNavigate()
  const location = useLocation()
  const canGoBack = location.key !== 'default' && Number(window.history.state?.idx ?? 0) > 0
  return <button type="button" className="customer-back-button" onClick={() => canGoBack ? navigate(-1) : navigate(fallback)}>
    <ArrowLeft size={17} aria-hidden="true"/><span>{label}</span>
  </button>
}
