import { useEffect } from 'react'

export default function Login() {
  useEffect(() => {
    window.location.href = `${process.env.NEXT_PUBLIC_BACKEND_URL || 'http://localhost:8000'}/login`
  }, [])
  return <div className="p-8">Redirecting to GitHub...</div>
}
