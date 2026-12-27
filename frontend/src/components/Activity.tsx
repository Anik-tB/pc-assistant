import { useCallback, useEffect, useState } from 'react'
import { Alert, Box, Button, TextField, Typography } from '@mui/material'
import { api, errorText, when, type HistoryEntry } from '../api'

export function Activity() {
  const [list, setList] = useState<HistoryEntry[] | null>(null)
  const [search, setSearch] = useState('')
  const [sure, setSure] = useState(false)
  const [error, setError] = useState('')

  const load = useCallback(() => {
    api<HistoryEntry[]>('GET', `/history?limit=100&search=${encodeURIComponent(search)}`).then(setList).catch((e) => setError(errorText(e)))
  }, [search])
  useEffect(() => {
    const timer = setTimeout(load, 250)
    window.addEventListener('command', load)
    return () => { clearTimeout(timer); window.removeEventListener('command', load) }
  }, [load])

  const clear = async () => {
    if (!sure) return setSure(true)
    setSure(false)
    try { await api('DELETE', '/history'); load() } catch (e) { setError(errorText(e)) }
  }
  return (
    <Box sx={{ display: 'grid', gridTemplateColumns: 'minmax(0,1fr)', gap: 1.5 }}>
      <Box sx={{ display: 'flex', gap: 1 }}>
        <TextField size="small" fullWidth label="Search" value={search} onChange={(e) => setSearch(e.target.value)} />
        <Button color="error" onClick={() => void clear()} onBlur={() => setSure(false)} sx={{ whiteSpace: 'nowrap' }}>{sure ? 'Really clear?' : 'Clear'}</Button>
      </Box>
      {error && <Alert severity="error">{error}</Alert>}
      {list?.length === 0 && <Typography color="text.secondary">Nothing yet.</Typography>}
      {list?.map((h) => (
        <Box key={h.id} sx={{ borderBottom: 1, borderColor: 'divider', pb: 1 }}>
          <Typography sx={{ overflowWrap: 'anywhere' }}><Box component="span" sx={{ color: h.success ? 'success.main' : 'error.main' }}>{h.success ? '✓' : '✗'}</Box> {h.command}</Typography>
          <Typography variant="body2" color="text.secondary" sx={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{h.message.length > 300 ? h.message.slice(0, 300) + '…' : h.message}</Typography>
          <Typography variant="caption" color="text.secondary">{when(h.time)}, {h.source}</Typography>
        </Box>
      ))}
    </Box>
  )
}
