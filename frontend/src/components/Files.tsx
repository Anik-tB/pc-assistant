import { useState } from 'react'
import { Alert, Box, Button, Table, TableBody, TableCell, TableHead, TableRow, TextField, Typography } from '@mui/material'
import { api, errorText, when, type FoundFile } from '../api'

export function Files() {
  const [search, setSearch] = useState({ name: '', extension: '', path: '' })
  const [found, setFound] = useState<FoundFile[] | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const go = async (event: React.FormEvent) => {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      setFound((await api<{ files: FoundFile[] }>('POST', '/files/search', search)).files)
    } catch (e) {
      setFound(null)
      setError(errorText(e))
    } finally {
      setBusy(false)
    }
  }
  const field = (name: keyof typeof search, label: string, width: number) => (
    <TextField size="small" label={label} value={search[name]} onChange={(e) => setSearch({ ...search, [name]: e.target.value })} sx={{ flex: `1 1 ${width}px` }} />
  )
  return (
    <Box sx={{ display: 'grid', gridTemplateColumns: 'minmax(0,1fr)', gap: 1.5 }}>
      <Box component="form" onSubmit={go} sx={{ display: 'flex', gap: 1, flexWrap: 'wrap' }}>
        {field('name', 'Name', 160)}{field('extension', 'Ending, e.g. pdf', 110)}{field('path', 'Folder', 140)}
        <Button type="submit" variant="contained" disabled={busy || !(search.name || search.extension)}>{busy ? 'Searching…' : 'Search'}</Button>
      </Box>
      {error && <Alert severity="error">{error}</Alert>}
      {found?.length === 0 && <Typography color="text.secondary">Nothing found.</Typography>}
      {!!found?.length && (
        <Table size="small" sx={{ "& .MuiTableCell-root": { px: { xs: 0.5, sm: 2 } } }}>
          <TableHead><TableRow><TableCell>File</TableCell><TableCell align="right">Size</TableCell><TableCell align="right">Changed</TableCell></TableRow></TableHead>
          <TableBody>
            {found.map((f) => (
              <TableRow key={f.path}>
                <TableCell sx={{ overflowWrap: 'anywhere' }}>{f.path}</TableCell>
                <TableCell align="right" sx={{ whiteSpace: 'nowrap' }}>{f.size_mb.toFixed(1)} MB</TableCell>
                <TableCell align="right" sx={{ whiteSpace: 'nowrap' }}>{when(f.modified)}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
    </Box>
  )
}
