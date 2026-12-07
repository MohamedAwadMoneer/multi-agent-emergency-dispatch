import { BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid, ResponsiveContainer, Legend } from 'recharts'

const TEAL = '#0E5A57'
const GREY = '#A8A29A'

export default function MetricsChart({ state }) {
  const metrics = state?.metrics ?? {}
  const data = [
    {
      name: 'Total time (min)',
      'Dynamic ACO': metrics.aco_total_min ?? 0,
      'Static Dijkstra': metrics.dijkstra_total_min ?? 0,
    },
    {
      name: 'Re-routes',
      'Dynamic ACO': metrics.aco_reroutes ?? 0,
      'Static Dijkstra': metrics.dijkstra_reroutes ?? 0,
    },
  ]

  const Stat = ({ label, value, color }) => (
    <div className="border border-hair px-3 py-2">
      <div className="label">{label}</div>
      <div className="num mt-0.5 text-[17px]" style={color ? { color } : undefined}>{value}</div>
    </div>
  )

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-2">
        <Stat label="ACO total" value={`${metrics.aco_total_min ?? '—'} min`} color={TEAL} />
        <Stat label="Dijkstra total" value={`${metrics.dijkstra_total_min ?? '—'} min`} color="#6B675F" />
        <Stat label="Time saved" value={`${metrics.time_saved_pct ?? '—'}%`} />
        <Stat label="Dijkstra arrived" value={String(metrics.dijkstra_arrived)} />
        <Stat label="ACO compute" value={`${metrics.aco_compute_ms ?? '—'} ms`} />
        <Stat label="Dijkstra compute" value={`${metrics.dijkstra_compute_ms ?? '—'} ms`} />
      </div>

      {(metrics.aco_total_min == null && metrics.dijkstra_total_min == null) ? (
        <p className="border border-hair px-3 py-6 text-center text-[11.5px] text-muted">
          Run the simulation to completion to compare total times.
        </p>
      ) : (
      <div className="h-52">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} margin={{ top: 4, right: 4, bottom: 0, left: -18 }}>
            <CartesianGrid stroke="#E3DED4" vertical={false} />
            <XAxis dataKey="name" stroke="#6B675F" fontSize={11} tickLine={false} />
            <YAxis stroke="#6B675F" fontSize={11} tickLine={false} />
            <Tooltip contentStyle={{ background: '#FFFFFF', border: '1px solid #E3DED4', borderRadius: 4, fontSize: 11 }} />
            <Legend wrapperStyle={{ fontSize: 11 }} />
            <Bar dataKey="Dynamic ACO" fill={TEAL} radius={[2, 2, 0, 0]} />
            <Bar dataKey="Static Dijkstra" fill={GREY} radius={[2, 2, 0, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </div>
      )}

      <p className="text-[11px] leading-relaxed text-muted">
        Static Dijkstra plans once at step 0 and never re-plans. When a road on its
        fixed route closes it cannot proceed, which is why the arrival count matters
        as much as the time.
      </p>
    </div>
  )
}
