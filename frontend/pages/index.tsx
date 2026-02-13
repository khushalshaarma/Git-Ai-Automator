import Head from 'next/head'
import Link from 'next/link'

export default function Home() {
  return (
    <div className="min-h-screen p-8">
      <Head>
        <title>GIT AI</title>
      </Head>
      <div className="max-w-3xl mx-auto glass p-10 rounded-xl text-center">
        <h1 className="text-4xl font-bold neon-title">GIT AI <span className="typing-cursor" /></h1>
        <p className="mt-4 muted">Make code changes across repositories with AI and push them back.</p>
        <div className="mt-6 space-x-3">
          <a href="/login" className="btn-primary">Login with GitHub</a>
          <Link href="/dashboard" className="btn-ghost">Dashboard</Link>
        </div>
      </div>
    </div>
  )
}
