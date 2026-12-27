import { useCallback, useEffect, useState } from 'react'
import { Alert, Box, Button, Checkbox, FormControlLabel, MenuItem, Paper, Switch, TextField, Typography } from '@mui/material'
import { api, errorText, when, type Routine, type Task } from '../api'

const KINDS = { once: 'Once', daily: 'Every day', interval: 'Every … minutes', cron: 'Cron expression' }
const EMPTY = { name: '', command: '', kind: 'daily' as keyof typeof KINDS, value: '08:00', approved: false }
const START = { once: '', daily: '08:00', interval: '60', cron: '0 8 * * 1-5' }

function plan(kind: keyof typeof KINDS, value: string) {
  if (kind === 'once') return { kind, value: String(new Date(value).getTime() / 1000) }
  if (kind === 'interval') return { kind, value: String(Math.round(Number(value) * 60)) }
  if (kind === 'daily') { const [hour, minute] = value.split(':'); return { kind: 'cron', value: `${Number(minute)} ${Number(hour)} * * *` } }
  return { kind, value }
}
function describe(task: Task) {
  if (task.kind === 'interval') return `every ${Math.round(Number(task.value) / 60)} minutes`
  if (task.kind === 'once') return `once, ${when(Number(task.value))}`
  const daily = /^(\d+) (\d+) \* \* \*$/.exec(task.value)
  return daily ? `every day at ${daily[2].padStart(2, '0')}:${daily[1].padStart(2, '0')}` : `cron ${task.value}`
}

export function Tasks() {
  const [tasks, setTasks] = useState<Task[]>([])
  const [routines, setRoutines] = useState<Routine[]>([])
  const [form, setForm] = useState(EMPTY)
  const [routine, setRoutine] = useState({ name: '', steps: '' })
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    try {
      const [t, r] = await Promise.all([api<Task[]>('GET', '/tasks'), api<Routine[]>('GET', '/routines')])
      setTasks(t)
      setRoutines(r)
    } catch (e) { setError(errorText(e)) }
  }, [])
  useEffect(() => { void load(); window.addEventListener('command', load); return () => window.removeEventListener('command', load) }, [load])

  const act = async (request: Promise<unknown>, then?: () => void) => {
    setError('')
    try { await request; then?.() } catch (e) { setError(errorText(e)) }
    void load()
    window.dispatchEvent(new Event('routines'))
  }

  return (
    <Box sx={{ display: 'grid', gridTemplateColumns: 'minmax(0,1fr)', gap: 2 }}>
      {error && <Alert severity="error" onClose={() => setError('')}>{error}</Alert>}
      <Typography variant="h6" component="h3">Schedule</Typography>
      {tasks.length === 0 && <Typography color="text.secondary">Nothing planned.</Typography>}
      {tasks.map((task) => (
        <Paper key={task.id} sx={{ p: 1.5, display: 'flex', gap: 1, alignItems: 'center' }}>
          <Box sx={{ flex: 1, minWidth: 0 }}>
            <Typography sx={{ fontWeight: 600, overflowWrap: 'anywhere' }}>{task.name}</Typography>
            <Typography variant="body2" color="text.secondary" sx={{ overflowWrap: 'anywhere' }}>
              {task.command}, {describe(task)}{task.next_run && task.kind !== 'once' ? `, next ${when(task.next_run)}` : ''}
            </Typography>
            {task.last_run && (
              <Typography variant="body2" color={task.last_success ? 'text.secondary' : 'error'}>
                {task.last_success ? '✓' : '✗'} {when(task.last_run)}: {task.last_message}
              </Typography>
            )}
          </Box>
          <Switch checked={task.enabled} onChange={(_, enabled) => void act(api('PATCH', `/tasks/${task.id}`, { enabled }))} slotProps={{ input: { 'aria-label': `${task.name} on` } }} />
          <Button size="small" color="error" onClick={() => void act(api('DELETE', `/tasks/${task.id}`))} aria-label={`Delete ${task.name}`}>Delete</Button>
        </Paper>
      ))}
      <Box component="form" sx={{ display: 'flex', gap: 1, flexWrap: 'wrap', alignItems: 'center' }}
        onSubmit={(e: React.FormEvent) => {
          e.preventDefault()
          void act(api('POST', '/tasks', { name: form.name || form.command, command: form.command, approved: form.approved, ...plan(form.kind, form.value) }), () => setForm(EMPTY))
        }}>
        <TextField size="small" label="Command" required value={form.command} onChange={(e) => setForm({ ...form, command: e.target.value })} sx={{ flex: '2 1 200px' }} />
        <TextField size="small" label="Name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} sx={{ flex: '1 1 130px' }} />
        <TextField size="small" select label="When" value={form.kind} sx={{ width: 170 }}
          onChange={(e) => { const kind = e.target.value as keyof typeof KINDS; setForm({ ...form, kind, value: START[kind] }) }}>
          {Object.entries(KINDS).map(([key, label]) => <MenuItem key={key} value={key}>{label}</MenuItem>)}
        </TextField>
        <TextField size="small" required value={form.value} onChange={(e) => setForm({ ...form, value: e.target.value })} sx={{ width: 200 }}
          type={{ once: 'datetime-local', daily: 'time', interval: 'number', cron: 'text' }[form.kind]} slotProps={{ htmlInput: { 'aria-label': 'Time', min: 1 } }} />
        <FormControlLabel sx={{ flexBasis: '100%' }} control={<Checkbox checked={form.approved} onChange={(_, approved) => setForm({ ...form, approved })} />}
          label="May run without asking me, also things like shutdown (fixed commands only)" />
        <Button type="submit" variant="contained">Add</Button>
      </Box>

      <Typography variant="h6" component="h3">Routines</Typography>
      {routines.map((r) => (
        <Paper key={r.name} sx={{ p: 1.5, display: 'flex', gap: 1, alignItems: 'center' }}>
          <Box sx={{ flex: 1, minWidth: 0 }}>
            <Typography sx={{ fontWeight: 600 }}>{r.name}</Typography>
            <Typography variant="body2" color="text.secondary" sx={{ overflowWrap: 'anywhere' }}>{r.steps.join(' → ')}</Typography>
          </Box>
          <Button size="small" onClick={() => setRoutine({ name: r.name, steps: r.steps.join('\n') })}>Edit</Button>
          <Button size="small" color="error" onClick={() => void act(api('DELETE', `/routines/${encodeURIComponent(r.name)}`))} aria-label={`Delete ${r.name}`}>Delete</Button>
        </Paper>
      ))}
      <Box component="form" sx={{ display: 'grid', gridTemplateColumns: 'minmax(0,1fr)', gap: 1 }}
        onSubmit={(e: React.FormEvent) => { e.preventDefault(); void act(api('PUT', '/routines', { name: routine.name, steps: routine.steps.split('\n').filter((s) => s.trim()) }), () => setRoutine({ name: '', steps: '' })) }}>
        <TextField size="small" label="Name of the routine" required value={routine.name} onChange={(e) => setRoutine({ ...routine, name: e.target.value })} />
        <TextField size="small" label="One command per line" required multiline minRows={3} value={routine.steps} onChange={(e) => setRoutine({ ...routine, steps: e.target.value })} />
        <Button type="submit" variant="contained" sx={{ justifySelf: 'start' }}>Save routine</Button>
      </Box>
    </Box>
  )
}
