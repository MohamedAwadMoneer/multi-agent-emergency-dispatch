import { useEffect, useState } from 'react'
import { BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid, ResponsiveContainer, Cell } from 'recharts'
import { api } from '../api/client'

const CONFIGS = [
  { id: 'static_dijkstra_nearest', short: 'A', label: 'Static Dijkstra', color: '#A8A29A' },
  { id: 'dynamic_dijkstra_nearest', short: 'B', label: 'Dynamic Dijkstra', color: '#4F6D8F' },
  { id: 'contract_net_dynamic_dijkstra', short: 'C', label: 'CNP + Dyn. Dij.', color: '#B5500B' },
  { id: 'contract_net_aco', short: 'D', label: 'CNP + ACO', color: '#0E5A57' },
]

const fmt = (value, digits = 2) => (value == null ? 'n/a' : Number(value).toFixed(digits))

export default function MetricsChart() {
  const [bench, setBench] = useState(null)
  const [error, setError] = useState(null)
  const [group, setGroup] = useState('hospital_full')

  useEffect(() => {
    api.benchmarks().then(setBench).catch((err) => setError(err.message))
  }, [])

  if (error) {
    return (
      <p className="rounded-md border border-hair bg-paper p-3 text-[13px] text-muted">
        Benchmark data unavailable: {error}
      </p>
    )
  }
  if (!bench) {
    return <p className="text-[13px] text-muted">Loading 30-seed ablation benchmarks…</p>
  }

  const summary = bench.summary ?? {}
  const pairedMap = bench.paired_aco_vs_dynamic_dijkstra ?? {}
  const groups = Object.keys(summary)
  const activeGroup = summary[group] ? group : groups[0]
  const active = summary[activeGroup] ?? {}

  // Aggregate valid arrivals across all 6 scenario modes (180 total runs per config).
  const totals = CONFIGS.map((cfg) => {
    let valid = 0
    let runs = 0
    for (const g of groups) {
      valid += summary[g]?.[cfg.id]?.valid_arrivals ?? 0
      runs += summary[g]?.[cfg.id]?.runs ?? 0
    }
    return { ...cfg, valid, runs }
  })

  const chartData = CONFIGS.map((cfg) => ({
    name: cfg.short,
    label: cfg.label,
    valid: active[cfg.id]?.valid_arrivals ?? 0,
    color: cfg.color,
  }))

  return (
    <div className="space-y-4">
      {/* 4-Config Total Valid-Arrival KPIs (out of 180) */}
      <div>
        <div className="mb-2 flex items-baseline justify-between">
          <h3 className="text-[13px] font-semibold text-ink">Valid Arrivals (All 6 Modes)</h3>
          <span className="label num" dir="ltr">30 seeds · 720 runs</span>
        </div>
        <div className="grid grid-cols-2 gap-2">
          {totals.map((item) => (
            <div key={item.id} className="rounded-md border border-hair bg-paper px-3 py-2">
              <div className="flex items-center gap-1.5 text-[12px] text-muted">
                <span className="h-2 w-2 rounded-full" style={{ background: item.color }} />
                <span>({item.short}) {item.label}</span>
              </div>
              <div className="mt-0.5 text-[16px] font-bold num" dir="ltr" style={{ color: item.color }}>
                {item.valid}/{item.runs}
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Scenario Selector + Clean Bar Chart (0 / 10 / 20 / 30 ticks) */}
      <div className="space-y-2">
        <div className="flex flex-wrap gap-1.5">
          {groups.map((name) => (
            <button
              key={name}
              type="button"
              onClick={() => setGroup(name)}
              className={`rounded-md border px-2 py-1 text-[11.5px] font-medium ${
                name === activeGroup
                  ? 'border-primary bg-tint text-primary'
                  : 'border-hair bg-surface text-muted hover:text-ink'
              }`}
            >
              {name.replace(' + random obstacles', ' + rnd')}
            </button>
          ))}
        </div>

        <div className="h-40 rounded-md border border-hair bg-surface p-2">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={chartData} margin={{ top: 6, right: 8, bottom: 0, left: -18 }}>
              <CartesianGrid stroke="#E3DED4" vertical={false} />
              <XAxis dataKey="name" stroke="#6B675F" fontSize={12} tickLine={false} />
              <YAxis
                stroke="#6B675F"
                fontSize={12}
                tickLine={false}
                domain={[0, 30]}
                ticks={[0, 10, 20, 30]}
              />
              <Tooltip
                formatter={(val, _name, props) => [`${val}/30`, props.payload.label]}
                contentStyle={{ background: '#FFFFFF', border: '1px solid #E3DED4', borderRadius: 6, fontSize: 12 }}
              />
              <Bar dataKey="valid" radius={[3, 3, 0, 0]}>
                {chartData.map((entry) => (
                  <Cell key={entry.name} fill={entry.color} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Compact Paired Δ (ACO − Dynamic Dijkstra) Table */}
      <div>
        <h3 className="mb-1.5 text-[13px] font-semibold text-ink">
          Paired Δ (ACO − Dynamic Dijkstra)
        </h3>
        <table className="grid">
          <thead>
            <tr>
              <th className="text-left">Scenario</th>
              <th>Δ (min)</th>
              <th>95% CI</th>
              <th>ms/call</th>
            </tr>
          </thead>
          <tbody>
            {groups.map((name) => {
              const p = pairedMap[name]?.diff_min
              const dijMs = summary[name]?.contract_net_dynamic_dijkstra?.avg_compute_ms
              const acoMs = summary[name]?.contract_net_aco?.avg_compute_ms
              const ciText = !p || p.mean == null
                ? 'n/a'
                : p.deterministic
                  ? 'حتمي'
                  : `[${p.ci95_low >= 0 ? '+' : ''}${fmt(p.ci95_low)}, ${p.ci95_high >= 0 ? '+' : ''}${fmt(p.ci95_high)}]`
              return (
                <tr key={name}>
                  <td className="text-left text-[12px]">
                    {name.replace(' + random obstacles', ' + rnd')}
                  </td>
                  <td className="num" dir="ltr">
                    {p?.mean != null ? `${p.mean >= 0 ? '+' : ''}${fmt(p.mean)}` : 'n/a'}
                  </td>
                  <td className="num" dir={p?.deterministic ? 'rtl' : 'ltr'}>
                    {ciText}
                  </td>
                  <td className="num" dir="ltr">
                    {fmt(dijMs, 2)} / {fmt(acoMs, 1)}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>

      {/* Short Honest 1-Line Takeaway */}
      <p dir="rtl" className="rounded-md border border-hair bg-paper px-3 py-2 text-[12.5px] text-ink">
        Contract Net يرفع الوصول الصالح إلى 180/180، بينما يتفوق Dynamic Dijkstra في الزمن والسرعة على 50 عقدة ويبقى ACO بديلاً معيارياً للشبكات الأكبر.
      </p>
    </div>
  )
}
