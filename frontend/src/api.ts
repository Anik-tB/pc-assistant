export interface Stats {
  cpu_percent: number
  cpu_temp: number | null
  ram_percent: number
  ram_used_gb: number
  ram_total_gb: number
  disk_percent: number
  disk_free_gb: number
  disk_total_gb: number
  battery_percent: number | null
  battery_charging: boolean | null
  uptime_seconds: number
}
export interface Alert { key: string; text: string }
export interface Plugin { key: string; name: string; description: string; active: boolean; reason: string; tools: string[] }
export interface Overview {
  stats: Stats
  alerts: Alert[]
  plugins: Plugin[]
  ai: { provider: string; model: string; missing: string | null }
  system: string
}
export interface Process { pid: number; name: string; user: string; memory_mb: number; cpu_percent: number }
export interface FoundFile { path: string; size_mb: number; modified: number }
export interface HistoryEntry { id: number; time: number; source: string; command: string; success: boolean; message: string }
export interface Routine { name: string; steps: string[] }
export interface Task {
  id: number; name: string; command: string; kind: 'cron' | 'interval' | 'once'; value: string; enabled: boolean
  approved: boolean; last_run: number | null; last_success: boolean | null; last_message: string | null; next_run: number | null
}
export type CommandResult =
  | { state: 'question'; id: string; question: string }
  | { state?: 'done'; success: boolean; message: string }

export class ApiError extends Error {
  constructor(message: string, readonly status: number) { super(message) }
}

/** Set by the app: called when the login has ended. */
export const session = { ended: () => {} }

export async function api<T>(method: string, path: string, body?: unknown): Promise<T> {
  let response: Response
  try {
    response = await fetch('/api' + path, {
      method,
      headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw new ApiError('PC Assistant does not answer. Is it still running?', 0)
  }
  const data = await response.json().catch(() => null)
  if (!response.ok) {
    if (response.status === 401 && path !== '/login') session.ended()
    throw new ApiError(typeof data?.detail === 'string' ? data.detail : 'Please check what you entered', response.status)
  }
  return data as T
}

export const errorText = (e: unknown) => (e instanceof Error ? e.message : String(e))
export const when = (seconds: number) =>
  new Date(seconds * 1000).toLocaleString([], { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
