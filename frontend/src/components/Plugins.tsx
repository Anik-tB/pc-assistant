import { Box, Chip, Paper, Typography } from '@mui/material'
import type { Plugin } from '../api'

export function Plugins({ plugins }: { plugins: Plugin[] }) {
  return (
    <Box sx={{ display: 'grid', gridTemplateColumns: 'minmax(0,1fr)', gap: 1.5 }}>
      {plugins.length === 0 && <Typography color="text.secondary">Plugins are switched off.</Typography>}
      {plugins.map((p) => (
        <Paper key={p.key} sx={{ p: 1.5 }}>
          <Box sx={{ display: 'flex', gap: 1, alignItems: 'center' }}>
            <Typography sx={{ fontWeight: 600, flex: 1 }}>{p.name}</Typography>
            <Chip size="small" variant="outlined" color={p.active ? 'success' : 'default'} label={p.active ? '✓ On' : 'Off'} />
          </Box>
          <Typography variant="body2" color="text.secondary">{p.active ? p.description : p.reason}</Typography>
          {p.active && <Typography variant="caption" color="text.secondary">{p.tools.join(', ')}</Typography>}
        </Paper>
      ))}
    </Box>
  )
}
