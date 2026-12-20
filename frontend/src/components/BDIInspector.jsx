import { AGENT_COLORS, hospitalColor, PRIORITY_STYLE } from '../theme'

const REJECTION_AR = {
  capacity_full: 'لا أسرّة',
  pediatric_facility_adult_case: 'مستشفى أطفال',
  unreachable: 'مفيش طريق',
}

export default function BDIInspector({ state, triage: triageProp }) {
  const bdi = state?.bdi
  const table = [...(state?.utility_table ?? [])].sort((a, b) => b.utility - a.utility)
  const triage = triageProp ?? state?.triage

  if (!bdi) {
    return <div className="text-[13px] text-muted">No agent state yet.</div>
  }

  const beliefs = bdi.beliefs ?? {}
  const intentions = bdi.intentions ?? {}
  const winnerId = intentions.selected_hospital_id
  const allHospitals = state?.graph?.hospitals ?? []

  // Collect refused or unreachable hospitals so they appear with clear red chips.
  const bidIds = new Set(table.map((r) => r.hospital_id))
  const refusalMap = {}
  for (const r of beliefs.refusals ?? []) {
    if (r.hospital_id) refusalMap[r.hospital_id] = r.reason
  }
  const rejectedHospitals = allHospitals
    .filter((h) => !bidIds.has(h.id))
    .map((h) => {
      let reason = refusalMap[h.id]
      if (!reason) {
        reason = h.available_beds <= 0 ? 'capacity_full' : 'unreachable'
      }
      return { hospital: h, reason }
    })

  const pStyle = PRIORITY_STYLE[triage?.priority] ?? PRIORITY_STYLE.HIGH

  return (
    <div className="space-y-4">
      {/* Compact BDI & Triage Summary */}
      <div className="rounded-md border border-hair bg-paper p-3 text-[13px]">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <span className="rounded px-1.5 py-0.5 text-[11px] font-bold text-white"
              style={{ background: AGENT_COLORS.AMB }}>AMB</span>
            <span className="font-semibold text-ink">
              {intentions.phase ?? 'idle'} · <span className="num" dir="ltr">{beliefs.current_node ?? '—'}</span>
            </span>
          </div>
          {triage && (
            <span className="rounded-full border px-2 py-0.5 text-[11.5px] font-semibold num"
              dir="ltr"
              style={{ color: pStyle.color, background: pStyle.bg, borderColor: pStyle.border }}>
              {triage.specialty} · {triage.priority}
            </span>
          )}
        </div>
        <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-[12px] text-muted">
          <span>Hospital: <strong className="text-ink num" dir="ltr">{winnerId ?? '—'}</strong></span>
          <span>Bed reserved: <strong className="text-ink">{intentions.reserved_bed_confirmed ? 'Yes' : 'No'}</strong></span>
          <span>Route hops: <strong className="text-ink num" dir="ltr">{(intentions.active_route ?? []).length}</strong></span>
        </div>
      </div>

      {/* Hospital Utility Breakdown */}
      <div>
        <div className="mb-2 flex items-center justify-between">
          <h3 className="text-[13px] font-semibold text-ink">Hospital Utility Ranking</h3>
          <div className="flex items-center gap-2 text-[11px] text-muted">
            <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-sm" style={{ background: '#4F6D8F' }} />Time</span>
            <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-sm" style={{ background: '#6B8F71' }} />Cap</span>
            <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-sm" style={{ background: '#B0884A' }} />Spec</span>
          </div>
        </div>

        <div className="space-y-2">
          {table.map((row) => {
            const isWinner = row.hospital_id === winnerId
            const hColor = hospitalColor(row.hospital_id)
            const [w1 = 0.4, w2 = 0.2, w3 = 0.3] = row.weights ?? []
            const timePart = Math.max(0, w1 * (row.time_score ?? 0))
            const capPart = Math.max(0, w2 * (row.capacity_score ?? 0))
            const specPart = Math.max(0, w3 * (row.specialty_score ?? 0))
            const maxBar = Math.max(1.0, timePart + capPart + specPart)

            return (
              <div
                key={row.hospital_id}
                className="rounded-md border p-2.5"
                style={{
                  borderColor: isWinner ? '#0E5A57' : '#E3DED4',
                  background: isWinner ? '#E8F1EF' : '#FFFFFF',
                }}
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="flex min-w-0 items-center gap-2">
                    <span className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: hColor }} />
                    <span className="font-semibold text-ink num" dir="ltr">{row.hospital_id}</span>
                    {row.is_pediatric && (
                      <span className="inline-flex h-4 w-4 items-center justify-center rounded-full text-[10px] font-bold text-white"
                        style={{ background: AGENT_COLORS.H5 }}>P</span>
                    )}
                    <span className="truncate text-[12.5px] text-muted" title={row.hospital_name}>
                      {row.hospital_name_ar || row.hospital_name}
                    </span>
                  </div>
                  <div className="flex shrink-0 items-center gap-1.5">
                    {isWinner && (
                      <span className="rounded px-1.5 py-0.5 text-[10.5px] font-bold text-white"
                        style={{ background: '#0E5A57' }}>
                        AWARDED
                      </span>
                    )}
                    <span className="text-[13px] font-bold text-ink num" dir="ltr">
                      U {row.utility.toFixed(3)}
                    </span>
                  </div>
                </div>

                {/* Single Stacked Bar: Time / Capacity / Specialty */}
                <div className="mt-2 flex h-2.5 w-full overflow-hidden rounded-full bg-[#EAE5DC]">
                  <div style={{ width: `${(timePart / maxBar) * 100}%`, background: '#4F6D8F' }}
                    title={`Time: ${timePart.toFixed(3)}`} />
                  <div style={{ width: `${(capPart / maxBar) * 100}%`, background: '#6B8F71' }}
                    title={`Capacity: ${capPart.toFixed(3)}`} />
                  <div style={{ width: `${(specPart / maxBar) * 100}%`, background: '#B0884A' }}
                    title={`Specialty: ${specPart.toFixed(3)}`} />
                </div>

                <div className="mt-1.5 flex items-center justify-between text-[12px] text-muted num" dir="ltr">
                  <span>ETA {row.eta_min} min</span>
                  <span>{row.available_beds} beds</span>
                  <span>{row.specialty_match ? 'Specialty match' : 'General'}</span>
                </div>
              </div>
            )
          })}

          {/* Refused / Unreachable Hospitals */}
          {rejectedHospitals.map(({ hospital, reason }) => (
            <div
              key={hospital.id}
              className="flex items-center justify-between gap-2 rounded-md border border-hair bg-paper px-2.5 py-2 opacity-85"
            >
              <div className="flex min-w-0 items-center gap-2">
                <span className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: hospitalColor(hospital.id) }} />
                <span className="font-semibold text-ink num" dir="ltr">{hospital.id}</span>
                {hospital.is_pediatric && (
                  <span className="inline-flex h-4 w-4 items-center justify-center rounded-full text-[10px] font-bold text-white"
                    style={{ background: AGENT_COLORS.H5 }}>P</span>
                )}
                <span className="truncate text-[12.5px] text-muted">
                  {hospital.name_ar || hospital.name}
                </span>
              </div>
              <span
                dir="rtl"
                className="shrink-0 rounded border px-2 py-0.5 text-[11.5px] font-semibold"
                style={{ color: '#B42318', background: '#FDECEA', borderColor: '#F2B8B5' }}
              >
                {REJECTION_AR[reason] ?? reason}
              </span>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
