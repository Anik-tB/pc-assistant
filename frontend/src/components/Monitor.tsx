import { Box, LinearProgress, Paper, Typography, useColorScheme, useMediaQuery } from '@mui/material'
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { Stats } from '../api'
import { SERIES } from '../theme'

export interface Point { time: number; cpu: number; ram: number }

const level = (value: number, warn: number, bad: number) => (value >= bad ? 'error' : value >= warn ? 'warning' : 'primary')
const NOTE = { error: '▲ very high', warning: '▲ high', primary: '' }

function Card({ title, value, detail, percent, color = 'primary', note }: {
  title: string; value: string; detail: string; percent?: number; color?: 'primary' | 'warning' | 'error'; note?: string
}) {
  const text = note ?? NOTE[color]
  return (
    <Paper sx={{ p: 2 }}>
      <Typography variant="body2" color="text.secondary">{title}</Typography>
      <Typography variant="h5" component="p" sx={{ fontWeight: 700 }}>{value}</Typography>
      {percent !== undefined && (
        <LinearProgress variant="determinate" value={Math.min(100, percent)} color={color} aria-label={title} sx={{ my: 1, height: 6, borderRadius: 3 }} />
      )}
      <Typography variant="body2" color="text.secondary">
        {detail}{text && <Box component="span" sx={{ color: `${color}.main`, ml: 1 }}>{text}</Box>}
      </Typography>
    </Paper>
  )
}

export function Monitor({ stats, points }: { stats: Stats | null; points: Point[] }) {
  const prefersDark = useMediaQuery('(prefers-color-scheme: dark)')
  const { mode } = useColorScheme()
  const colors = SERIES[(mode === 'system' || !mode ? prefersDark : mode === 'dark') ? 'dark' : 'light']
  if (!stats) return null
  const hours = Math.floor(stats.uptime_seconds / 3600)
  const time = (t: number) => new Date(t).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })
  return (
    <Box sx={{ display: 'grid', gap: 2, gridTemplateColumns: { xs: 'minmax(0,1fr)', lg: 'minmax(0,5fr) minmax(0,7fr)' } }}>
      <Box sx={{ display: 'grid', gap: 2, gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))' }}>
        <Card title="Processor" value={`${stats.cpu_percent.toFixed(0)}%`} percent={stats.cpu_percent}
          color={stats.cpu_temp !== null ? level(stats.cpu_temp, 80, 90) : 'primary'}
          detail={stats.cpu_temp !== null ? `${stats.cpu_temp} °C` : `on for ${hours} hours`} />
        <Card title="Memory" value={`${stats.ram_percent.toFixed(0)}%`} percent={stats.ram_percent} color={level(stats.ram_percent, 80, 92)}
          detail={`${stats.ram_used_gb} of ${stats.ram_total_gb} GB`} />
        <Card title="Disk" value={`${stats.disk_percent.toFixed(0)}%`} percent={stats.disk_percent} color={level(stats.disk_percent, 80, 92)}
          detail={`${stats.disk_free_gb} GB free`} />
        {stats.battery_percent !== null
          ? <Card title="Battery" value={`${stats.battery_percent}%`} percent={stats.battery_percent}
              color={stats.battery_charging ? 'primary' : stats.battery_percent <= 15 ? 'error' : stats.battery_percent <= 30 ? 'warning' : 'primary'}
              detail={stats.battery_charging ? 'Charging' : 'Not charging'} note={!stats.battery_charging && stats.battery_percent <= 30 ? '▼ low' : ''} />
          : <Card title="On for" value={`${hours} h`} detail="since the last start" />}
      </Box>
      <Paper sx={{ p: 2, minWidth: 0 }}>
        <Typography variant="h6" component="h2">Last minutes, in %</Typography>
        <Box role="img" aria-label={`Processor ${stats.cpu_percent.toFixed(0)}%, memory ${stats.ram_percent.toFixed(0)}%`}>
          <ResponsiveContainer width="100%" height={210}>
            <LineChart data={points} margin={{ top: 8, right: 8, left: -20, bottom: 0 }}>
              <CartesianGrid vertical={false} stroke="var(--mui-palette-divider)" />
              <XAxis dataKey="time" tickFormatter={time} minTickGap={60} tick={{ fill: 'var(--mui-palette-text-secondary)', fontSize: 12 }} stroke="var(--mui-palette-divider)" />
              <YAxis domain={[0, 100]} tick={{ fill: 'var(--mui-palette-text-secondary)', fontSize: 12 }} stroke="transparent" />
              <Tooltip labelFormatter={(t) => time(Number(t))} formatter={(v) => `${Number(v).toFixed(0)}%`}
                contentStyle={{ background: 'var(--mui-palette-background-paper)', border: '1px solid var(--mui-palette-divider)', borderRadius: 8 }}
                itemStyle={{ color: 'var(--mui-palette-text-primary)' }} />
              <Legend formatter={(name) => <span style={{ color: 'var(--mui-palette-text-primary)' }}>{name}</span>} />
              <Line dataKey="cpu" name="Processor" stroke={colors.cpu} strokeWidth={2} dot={false} isAnimationActive={false} />
              <Line dataKey="ram" name="Memory" stroke={colors.ram} strokeWidth={2} dot={false} isAnimationActive={false} />
            </LineChart>
          </ResponsiveContainer>
        </Box>
      </Paper>
    </Box>
  )
}
