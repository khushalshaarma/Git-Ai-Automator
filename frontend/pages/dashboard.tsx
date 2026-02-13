import { useState, useEffect } from 'react'
import { useRouter } from 'next/router'
import useSWR from 'swr'

const fetcher = async (url: string) => {
  const r = await fetch(url)
  const text = await r.text()
  // Try parse JSON, fall back to text
  try {
    const j = JSON.parse(text)
    if (!r.ok) throw new Error(JSON.stringify(j))
    return j
  } catch (e) {
    if (!r.ok) throw new Error(text || String(e))
    try { return JSON.parse(text) } catch { return text }
  }
}

export default function Dashboard() {
  const [token, setToken] = useState('')
  const [selected, setSelected] = useState<any>(null)
  const [prompt, setPrompt] = useState('')
  const [runResult, setRunResult] = useState<any>(null)

  const { data: repos, error } = useSWR(() => token ? `/api/proxy/repos?token=${encodeURIComponent(token)}` : null, fetcher)

  const router = useRouter()

  // Read token from query (set by backend oauth-callback) and auto-load repos.
  useEffect(() => {
    if (!router.isReady) return
    const t = (router.query.token as string) || ''
    if (t) {
      setToken(t)
      // remove token from URL for cleanliness
      const { pathname, query } = router
      const q = { ...query }
      delete q.token
      router.replace({ pathname, query: q }, undefined, { shallow: true })
    }
  }, [router.isReady])

  const BACKEND = process.env.NEXT_PUBLIC_BACKEND_URL || 'http://localhost:8000'

  // helper to parse responses that may be JSON or plain text
  async function parseResponse(res: Response) {
    const text = await res.text()
    try {
      const j = JSON.parse(text)
      if (!res.ok) throw new Error(j?.detail || j?.message || JSON.stringify(j))
      return j
    } catch (e) {
      if (!res.ok) throw new Error(text || String(e))
      return text
    }
  }

  return (
    <div className="p-8 min-h-screen">
      <div className="max-w-6xl mx-auto grid grid-cols-3 gap-8">
        <aside className="col-span-1 glass p-4 rounded-lg">
          <div className="flex items-center justify-between mb-4">
            <div>
        <h1 className="text-lg font-semibold neon-title">OpenCode AI</h1>
               <div className="text-sm muted">Repo assistant</div>
            </div>
            <div>
              {!token ? (
                <a href={`${BACKEND}/login`} className="btn-primary">Sign in</a>
              ) : (
                <button className="btn-ghost" onClick={() => { setToken(''); setSelected(null); }}>Sign out</button>
              )}
            </div>
          </div>

          <div className="mb-4">
            <label className="text-sm muted mb-2 block">Access Token</label>
            <input className="input w-full" value={token} onChange={e => setToken(e.target.value)} placeholder="paste token here" />
          </div>

          <div>
            <h4 className="font-medium mb-2">Repositories</h4>
            <div className="max-h-72 overflow-auto scrollbar">
              {!repos && !error && <div className="text-sm muted">Enter token to load repos</div>}
              {error && <div className="text-sm text-red-400">Error loading repos: {String(error.message || error)}</div>}
              {Array.isArray(repos) && repos.map((r: any) => (
                <div key={r.full_name} onClick={() => setSelected(r)} className={`repo-item p-3 mb-2 rounded cursor-pointer ${selected?.full_name === r.full_name ? 'repo-selected' : 'glass-2'}`}>
                  <div className="font-medium">{r.full_name}</div>
                  <div className="text-xs muted">{r.clone_url}</div>
                </div>
              ))}
            </div>
          </div>
        </aside>

        <main className="col-span-2">
          <div className="glass p-6 rounded-lg">
            <h2 className="text-xl font-semibold">Repository Dashboard</h2>
            {!selected ? (
              <div className="mt-6 muted">Select a repository on the left to start.</div>
            ) : (
              <div className="mt-4">
                <div className="flex items-start justify-between">
                  <div>
                    <div className="text-sm muted">Selected</div>
                    <div className="text-lg font-semibold">{selected.full_name}</div>
                  </div>
                </div>

                <div className="mt-4">
                  <label className="block text-sm muted mb-2">AI Prompt</label>
                  <textarea className="textarea w-full" rows={6} value={prompt} onChange={e => setPrompt(e.target.value)} />
                </div>

                <div className="mt-4 flex gap-3">
                  <button className="btn-primary" onClick={async () => {
                    try {
                      const res = await fetch('/api/proxy/run-ai', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ owner: selected.full_name.split('/')[0], repo: selected.name, clone_url: selected.clone_url, prompt, token })
                      })
                      const j = await parseResponse(res)
                      setRunResult(j)
                    } catch (err: any) {
                      alert('Run AI failed: ' + String(err.message || err))
                    }
                  }}>Run AI</button>

                  <button className="btn-ghost" onClick={() => { setPrompt(''); setRunResult(null); }}>Reset</button>
                </div>
              </div>
            )}
          </div>

          {runResult && (
            <div className="mt-6 glass p-6 rounded-lg">
              <div className="flex items-center justify-between">
                <h3 className="font-semibold">AI Result</h3>
                <div className="text-sm muted">Local path: <span className="text-xs">{runResult.local_path}</span></div>
              </div>

              <div className="mt-4 grid grid-cols-2 gap-4">
                <div>
                  <div className="font-medium">Changed files</div>
                  <ul className="list-disc pl-6 mt-2 text-sm">{runResult.changed_files.map((f: string) => <li key={f}>{f}</li>)}</ul>
                </div>
                <div>
                  <div className="font-medium">Diff</div>
                  <pre className="text-xs whitespace-pre-wrap p-3 mt-2" style={{maxHeight: 300, overflow: 'auto'}}>{runResult.diff}</pre>
                </div>
              </div>

                <div className="mt-4 flex gap-3">
                 <button className="btn-primary" onClick={async () => {
                   try {
                     // If the backend returned a suggested commit message, prompt the
                     // user with a message box so they can edit it before committing.
                     let commitMsg = ''
                     if (runResult.commit_message_suggestion) {
                       // Simple browser prompt; in a real app replace with a proper modal
                       commitMsg = window.prompt('Edit commit message:', runResult.commit_message_suggestion) || ''
                     } else {
                       commitMsg = window.prompt('Commit message:', `AI: ${prompt}`) || ''
                     }
                     if (!commitMsg) {
                       alert('Push cancelled: empty commit message')
                       return
                     }

                     const res = await fetch('/api/proxy/push', {
                       method: 'POST',
                       headers: { 'Content-Type': 'application/json' },
                       body: JSON.stringify({ owner: selected.full_name.split('/')[0], repo: selected.name, local_path: runResult.local_path, branch: 'main', commit_message: commitMsg, token })
                     })
                     const j = await parseResponse(res)
                     alert('Push response: ' + (typeof j === 'string' ? j : JSON.stringify(j)))
                   } catch (err: any) {
                     alert('Push failed: ' + String(err.message || err))
                   }
                 }}>Push</button>

                 <button className="btn-ghost" onClick={() => setRunResult(null)}>Close</button>
               </div>
              </div>
          )}
        </main>
      </div>
    </div>
  )
}
