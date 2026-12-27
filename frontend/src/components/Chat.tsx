import { useEffect, useRef, useState } from 'react'
import { Box, Button, Chip, CircularProgress, Paper, TextField, Typography } from '@mui/material'
import { api, errorText, type CommandResult, type Routine } from '../api'

interface Entry { id: number; who: 'you' | 'pc'; text: string; bad?: boolean; question?: string; answered?: 'yes' | 'no' }

interface Recognition { lang: string; start(): void; stop(): void; onresult: (e: { results: { 0: { transcript: string } }[] }) => void; onend: () => void }
const browser = window as unknown as Record<string, (new () => Recognition) | undefined>
const Speech = browser.SpeechRecognition ?? browser.webkitSpeechRecognition

export function Chat({ aiMissing }: { aiMissing: string | null }) {
  const [entries, setEntries] = useState<Entry[]>([])
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [listening, setListening] = useState(false)
  const [routines, setRoutines] = useState<Routine[]>([])
  const sent = useRef<string[]>([])
  const place = useRef(0)
  const next = useRef(1)
  const list = useRef<HTMLDivElement>(null)

  const loadRoutines = () => void api<Routine[]>('GET', '/routines').then(setRoutines).catch(() => {})
  useEffect(() => {
    loadRoutines()
    window.addEventListener('routines', loadRoutines)
    return () => window.removeEventListener('routines', loadRoutines)
  }, [])
  useEffect(() => { list.current?.scrollTo({ top: list.current.scrollHeight }) }, [entries, busy])

  const add = (entry: Omit<Entry, 'id'>) => setEntries((old) => [...old.slice(-199), { id: next.current++, ...entry }])

  const run = async (request: () => Promise<CommandResult>) => {
    setBusy(true)
    try {
      const result = await request()
      if (result.state === 'question') add({ who: 'pc', text: result.question, question: result.id })
      else add({ who: 'pc', text: result.message, bad: !result.success })
      window.dispatchEvent(new Event('command'))
    } catch (e) {
      add({ who: 'pc', text: errorText(e), bad: true })
    } finally {
      setBusy(false)
    }
  }
  const send = (text: string) => {
    text = text.trim()
    if (!text || busy) return
    add({ who: 'you', text })
    sent.current = [...sent.current, text]
    place.current = sent.current.length
    setInput('')
    void run(() => api('POST', '/command', { input: text }))
  }
  const answer = (entry: Entry, agree: boolean) => {
    setEntries((old) => old.map((e) => (e.id === entry.id ? { ...e, answered: agree ? 'yes' : 'no' } : e)))
    void run(() => api('POST', '/command/answer', { id: entry.question, agree }))
  }
  const keys = (event: React.KeyboardEvent) => {
    if (event.key !== 'ArrowUp' && event.key !== 'ArrowDown') return
    const to = place.current + (event.key === 'ArrowUp' ? -1 : 1)
    if (to < 0 || to > sent.current.length) return
    event.preventDefault()
    place.current = to
    setInput(sent.current[to] ?? '')
  }
  const listen = () => {
    if (!Speech) return
    const recognition = new Speech()
    recognition.lang = navigator.language
    recognition.onresult = (e) => setInput(e.results[0][0].transcript)
    recognition.onend = () => setListening(false)
    setListening(true)
    recognition.start()
  }

  return (
    <Paper sx={{ p: 2, display: 'flex', flexDirection: 'column', height: 570 }}>
      <Typography variant="h6" component="h2">Say what to do</Typography>
      {routines.length > 0 && (
        <Box sx={{ display: 'flex', gap: 1, flexWrap: 'wrap', mt: 1 }}>
          {routines.map((r) => <Chip key={r.name} label={`▶ ${r.name}`} size="small" title={r.steps.join(' → ')} disabled={busy} onClick={() => send(`run routine ${r.name}`)} />)}
        </Box>
      )}
      <Box ref={list} role="log" aria-label="Conversation" sx={{ flex: 1, overflowY: 'auto', py: 2, display: 'flex', flexDirection: 'column', gap: 1.5 }}>
        {entries.length === 0 && (
          <Typography color="text.secondary" sx={{ m: 'auto', textAlign: 'center', maxWidth: 360 }}>
            Try “status”, “open chrome”, “find pdf files in Downloads” or “remind me in 20 minutes to drink water”.
            {aiMissing ? ` ${aiMissing}, so only fixed commands work. “help” shows them.` : ' You can also write in your own words.'}
          </Typography>
        )}
        {entries.map((entry) => (
          <Box key={entry.id} sx={{
            alignSelf: entry.who === 'you' ? 'flex-end' : 'flex-start', maxWidth: '88%', px: 1.75, py: 1.25, borderRadius: 2,
            bgcolor: entry.who === 'you' ? 'primary.main' : 'action.hover', color: entry.who === 'you' ? 'primary.contrastText' : 'text.primary',
            border: entry.question && !entry.answered ? 2 : 0, borderColor: 'warning.main',
          }}>
            <Typography variant="body2" sx={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>
              {entry.bad && <Box component="span" sx={{ color: 'error.main', fontWeight: 700 }}>✗ </Box>}{entry.text}
            </Typography>
            {entry.question && (entry.answered
              ? <Typography variant="caption" color="text.secondary">You said {entry.answered}</Typography>
              : <Box sx={{ display: 'flex', gap: 1, mt: 1 }}>
                  <Button size="small" variant="contained" color="warning" disabled={busy} onClick={() => answer(entry, true)}>Yes, do it</Button>
                  <Button size="small" variant="outlined" disabled={busy} onClick={() => answer(entry, false)}>No</Button>
                </Box>)}
          </Box>
        ))}
        {busy && <Box sx={{ display: 'flex', gap: 1, alignItems: 'center' }}><CircularProgress size={16} /><Typography variant="body2" color="text.secondary">Working…</Typography></Box>}
      </Box>
      <Box component="form" onSubmit={(e: React.FormEvent) => { e.preventDefault(); send(input) }} sx={{ display: 'flex', gap: 1 }}>
        <TextField fullWidth size="small" value={input} onChange={(e) => setInput(e.target.value)} onKeyDown={keys} autoComplete="off"
          placeholder="open firefox" slotProps={{ htmlInput: { 'aria-label': 'Command', maxLength: 4000 } }} />
        {Speech && <Button variant="outlined" onClick={listen} disabled={listening} title="Your browser sends the sound to its maker to understand it">{listening ? '…' : 'Speak'}</Button>}
        <Button type="submit" variant="contained" disabled={busy || !input.trim()}>Send</Button>
      </Box>
    </Paper>
  )
}
