import { useCallback, useEffect, useRef, useState } from 'react'
import { Alert, Box, Button, Chip, Container, Paper, Snackbar, Tab, Tabs, TextField, Typography } from '@mui/material'
import { api, errorText, session, type Alert as Warning, type Overview, type Stats } from './api'
import { Activity } from './components/Activity'
import { Chat } from './components/Chat'
import { Files } from './components/Files'
import { Monitor, type Point } from './components/Monitor'
import { Plugins } from './components/Plugins'
import { Processes } from './components/Processes'
import { Tasks } from './components/Tasks'

const TABS = ['Processes', 'Files', 'Schedule', 'History', 'Plugins'] as const

function SignIn({ done, note }: { done: () => void; note: string }) {
  const [token, setToken] = useState('')
  const [error, setError] = useState(note)
  const send = async (event: React.FormEvent) => {
    event.preventDefault()
    try {
      await api('POST', '/login', { token })
      done()
    } catch (e) {
      setError(errorText(e))
    }
  }
  return (
    <Box sx={{ minHeight: '100dvh', display: 'grid', placeItems: 'center', p: 2 }}>
      <Paper component="form" onSubmit={send} sx={{ p: 4, width: '100%', maxWidth: 420, display: 'grid', gap: 2 }}>
        <Typography variant="h5" component="h1">PC Assistant</Typography>
        <Typography color="text.secondary">
          Enter the token. It is in the address that the program shows when it starts, and in the file data/web-token.txt.
        </Typography>
        <TextField label="Token" type="password" autoComplete="current-password" autoFocus value={token} onChange={(e) => setToken(e.target.value)} />
        {error && <Alert severity="error">{error}</Alert>}
        <Button type="submit" variant="contained" disabled={!token.trim()}>Sign in</Button>
      </Paper>
    </Box>
  )
}

export default function App() {
  const [state, setState] = useState<'loading' | 'out' | 'in'>('loading')
  const [note, setNote] = useState('')
  const [overview, setOverview] = useState<Overview | null>(null)
  const [stats, setStats] = useState<Stats | null>(null)
  const [points, setPoints] = useState<Point[]>([])
  const [connected, setConnected] = useState(false)
  const [message, setMessage] = useState<{ text: string; bad: boolean } | null>(null)
  const [tab, setTab] = useState(0)
  const started = useRef(false)

  const load = useCallback(async () => {
    try {
      const data = await api<Overview>('GET', '/overview')
      setOverview(data)
      setStats(data.stats)
      setState('in')
    } catch (e) {
      setNote(e instanceof Error && 'status' in e && e.status === 401 ? '' : errorText(e))
      setState('out')
    }
  }, [])

  useEffect(() => {
    session.ended = () => setState('out')
    if (started.current) return
    started.current = true
    // The part after # is never sent to a server. It is removed so that it does not stay in the address bar.
    const token = new URLSearchParams(location.hash.slice(1)).get('token')
    if (token) history.replaceState(null, '', location.pathname)
    void (token ? api('POST', '/login', { token }).catch(() => {}) : Promise.resolve()).then(load)
  }, [load])

  useEffect(() => {
    if (state !== 'in') return
    let socket: WebSocket | undefined
    let timer: ReturnType<typeof setTimeout> | undefined
    let wait = 1000
    let closed = false
    const open = () => {
      socket = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/ws`)
      socket.onopen = () => { setConnected(true); wait = 1000 }
      socket.onclose = () => {
        setConnected(false)
        if (closed) return
        timer = setTimeout(open, wait)
        wait = Math.min(wait * 2, 30000)
      }
      socket.onmessage = (event) => {
        const news = JSON.parse(event.data)
        if (news.type === 'stats') {
          setStats(news.data)
          setPoints((old) => [...old.slice(-89), { time: Date.now(), cpu: news.data.cpu_percent, ram: news.data.ram_percent }])
        } else if (news.type === 'alert') {
          const warning = news.data as Warning
          setMessage({ text: warning.text, bad: true })
          setOverview((old) => old && { ...old, alerts: [warning, ...old.alerts].slice(0, 20) })
        } else if (news.type === 'task') {
          setMessage({ text: `${news.data.name}: ${news.data.message}`, bad: !news.data.success })
        }
      }
    }
    open()
    return () => { closed = true; clearTimeout(timer); socket?.close() }
  }, [state])

  if (state === 'loading') return null
  if (state === 'out') return <SignIn done={load} note={note} />

  return (
    <Container maxWidth="xl" sx={{ py: 3, display: 'grid', gap: 2 }}>
      <Box component="header" sx={{ display: 'flex', alignItems: 'center', gap: 1.5, flexWrap: 'wrap' }}>
        <Typography variant="h5" component="h1" sx={{ fontWeight: 700, mr: 'auto' }}>PC Assistant</Typography>
        <Chip size="small" variant="outlined" label={overview?.ai.missing ?? `${overview?.ai.provider}: ${overview?.ai.model}`} />
        <Chip size="small" variant="outlined" color={connected ? 'success' : 'error'} label={connected ? '● Live' : '○ Not connected'} />
        <Button size="small" onClick={() => void api('POST', '/logout').finally(() => setState('out'))}>Sign out</Button>
      </Box>

      <Monitor stats={stats} points={points} />

      <Box sx={{ display: 'grid', gap: 2, gridTemplateColumns: { xs: 'minmax(0,1fr)', lg: 'minmax(0,5fr) minmax(0,7fr)' }, alignItems: 'start' }}>
        <Chat aiMissing={overview?.ai.missing ?? null} />
        <Paper sx={{ minWidth: 0 }}>
          <Tabs value={tab} onChange={(_, value) => setTab(value)} variant="scrollable" sx={{ borderBottom: 1, borderColor: 'divider' }}>
            {TABS.map((name) => <Tab key={name} label={name} />)}
          </Tabs>
          <Box role="tabpanel" aria-label={TABS[tab]} sx={{ p: 2, height: 520, overflow: 'auto' }}>
            {tab === 0 && <Processes />}
            {tab === 1 && <Files />}
            {tab === 2 && <Tasks />}
            {tab === 3 && <Activity />}
            {tab === 4 && <Plugins plugins={overview?.plugins ?? []} />}
          </Box>
        </Paper>
      </Box>

      <Snackbar open={!!message} autoHideDuration={8000} onClose={(_, reason) => reason !== 'clickaway' && setMessage(null)}>
        <Alert severity={message?.bad ? 'warning' : 'success'} variant="filled" onClose={() => setMessage(null)}
          sx={{ whiteSpace: 'pre-wrap', maxWidth: 480 }}>{message?.text}</Alert>
      </Snackbar>
    </Container>
  )
}
