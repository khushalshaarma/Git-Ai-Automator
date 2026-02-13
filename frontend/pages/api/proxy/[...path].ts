import { NextApiRequest, NextApiResponse } from 'next'

// Use 127.0.0.1 by default to avoid occasional DNS/IPv6 localhost resolution
// issues when Node's fetch (undici) tries to connect to the backend from
// the dev server. Allow overriding with NEXT_PUBLIC_BACKEND_URL.
const BACKEND = process.env.NEXT_PUBLIC_BACKEND_URL || 'http://127.0.0.1:8000'

export default async function handler(req: NextApiRequest, res: NextApiResponse) {
  const { path } = req.query
  const p = Array.isArray(path) ? path.join('/') : path
  const url = `${BACKEND}/${p}`

  const options: any = { method: req.method, headers: {} }
  if (req.method === 'GET') {
    // pass-through
  } else {
    options.headers['Content-Type'] = 'application/json'
    options.body = JSON.stringify(req.body)
  }

  const fullUrl = url + (req.method === 'GET' && req.url?.split('?')[1] ? `?${req.url.split('?')[1]}` : '')
  try {
    const r = await fetch(fullUrl, options)
    const text = await r.text()
    // Forward response headers from backend where safe
    r.headers.forEach((value, key) => {
      // avoid hop-by-hop headers
      if (['transfer-encoding', 'connection', 'keep-alive', 'proxy-authenticate', 'proxy-authorization', 'te', 'trailer', 'upgrade'].includes(key.toLowerCase())) return
      res.setHeader(key, value as string)
    })
    res.status(r.status).send(text)
  } catch (err: any) {
    // Return a 502 with the error so the frontend dev UI surfaces the root cause
    res.status(502).json({ error: 'backend_fetch_failed', message: String(err) })
  }
}
