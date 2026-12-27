import { useCallback, useEffect, useState } from 'react'
import { Alert, Box, Button, Dialog, DialogActions, DialogContent, DialogTitle, Table, TableBody, TableCell, TableHead, TableRow, TableSortLabel, TextField } from '@mui/material'
import { api, errorText, type Process } from '../api'

export function Processes() {
  const [list, setList] = useState<Process[]>([])
  const [sort, setSort] = useState<'memory' | 'cpu'>('memory')
  const [filter, setFilter] = useState('')
  const [chosen, setChosen] = useState<Process | null>(null)
  const [note, setNote] = useState<{ text: string; bad: boolean } | null>(null)

  const load = useCallback(() => api<Process[]>('GET', `/processes?sort=${sort}`).then(setList).catch((e) => setNote({ text: errorText(e), bad: true })), [sort])
  useEffect(() => {
    void load()
    const timer = setInterval(() => { if (!document.hidden) void load() }, 5000)
    return () => clearInterval(timer)
  }, [load])

  const end = async () => {
    const process = chosen!
    setChosen(null)
    try {
      setNote({ text: (await api<{ message: string }>('POST', `/processes/${process.pid}/end`)).message, bad: false })
    } catch (e) {
      setNote({ text: errorText(e), bad: true })
    }
    void load()
  }
  const shown = list.filter((p) => p.name.toLowerCase().includes(filter.toLowerCase()))
  return (
    <Box sx={{ display: 'grid', gridTemplateColumns: 'minmax(0,1fr)', gap: 1.5 }}>
      <TextField size="small" label="Filter by name" value={filter} onChange={(e) => setFilter(e.target.value)} />
      {note && <Alert severity={note.bad ? 'error' : 'success'} onClose={() => setNote(null)}>{note.text}</Alert>}
      <Table size="small" sx={{ "& .MuiTableCell-root": { px: { xs: 0.5, sm: 2 } } }}>
        <TableHead>
          <TableRow>
            <TableCell>Name</TableCell>
            <TableCell align="right"><TableSortLabel active={sort === 'memory'} direction="desc" onClick={() => setSort('memory')}>Memory</TableSortLabel></TableCell>
            <TableCell align="right"><TableSortLabel active={sort === 'cpu'} direction="desc" onClick={() => setSort('cpu')}>Processor</TableSortLabel></TableCell>
            <TableCell />
          </TableRow>
        </TableHead>
        <TableBody>
          {shown.map((p) => (
            <TableRow key={p.pid}>
              <TableCell title={`${p.user}, process ${p.pid}`} sx={{ overflowWrap: 'anywhere' }}>{p.name}</TableCell>
              <TableCell align="right" sx={{ whiteSpace: 'nowrap' }}>{p.memory_mb.toFixed(0)} MB</TableCell>
              <TableCell align="right">{p.cpu_percent.toFixed(1)}%</TableCell>
              <TableCell align="right"><Button size="small" color="error" onClick={() => setChosen(p)} aria-label={`End ${p.name} (${p.pid})`}>End</Button></TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
      <Dialog open={!!chosen} onClose={() => setChosen(null)}>
        <DialogTitle>End {chosen?.name}?</DialogTitle>
        <DialogContent>Unsaved work in this program is lost.</DialogContent>
        <DialogActions>
          <Button onClick={() => setChosen(null)}>Keep it</Button>
          <Button color="error" variant="contained" onClick={() => void end()}>End it</Button>
        </DialogActions>
      </Dialog>
    </Box>
  )
}
