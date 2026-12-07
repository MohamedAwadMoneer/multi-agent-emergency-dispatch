const Section = ({ title, children }) => (
  <section className="mb-5">
    <h3 className="label mb-2">{title}</h3>
    {children}
  </section>
)

const Row = ({ label, children }) => (
  <div className="flex items-baseline justify-between gap-3 border-b border-hair py-1.5 last:border-b-0">
    <span className="text-[12px] text-muted">{label}</span>
    <span className="text-right text-[12px]">{children}</span>
  </div>
)

export default function BDIInspector({ state, triage: triageProp }) {
  const bdi = state?.bdi
  const table = state?.utility_table ?? []
  const triage = triageProp ?? state?.triage
  if (!bdi) return <div className="text-[12.5px] text-muted">No agent state yet.</div>

  const beliefs = bdi.beliefs ?? {}
  const intentions = bdi.intentions ?? {}

  return (
    <div>
      <Section title="Triage agent">
        {triage ? (
          <div>
            <Row label="Specialty">{triage.specialty}</Row>
            <Row label="Priority">{triage.priority}</Row>
            <Row label="Age effect">
              <span style={{ color: triage.age_effect ? '#B25E09' : undefined }}>
                {triage.age_effect || 'none'}
              </span>
            </Row>
            <Row label="Keywords">
              <span dir="rtl">{(triage.matched_keywords ?? []).join('، ') || '—'}</span>
            </Row>
            <p className="mt-2 text-[11.5px] leading-relaxed text-muted" dir="ltr">
              {triage.rationale}
            </p>
            {state?.override && (
              <p className="mt-1.5 text-[11.5px]" style={{ color: '#B25E09' }}>
                operator override {state.override.previous} → {state.override.updated}
                {state.override.reason ? ` · ${state.override.reason}` : ''}
              </p>
            )}
          </div>
        ) : <p className="text-[12px] text-muted">No case yet.</p>}
      </Section>

      <Section title="Beliefs">
        <Row label="Current node">{beliefs.current_node}</Row>
        <Row label="Phase">{intentions.phase}</Row>
        <Row label="Route">{(intentions.active_route ?? []).join(' → ') || '—'}</Row>
        <Row label="Known road changes">{Object.keys(beliefs.known_graph_state ?? {}).length}</Row>
      </Section>

      <Section title="Desires">
        <ul className="space-y-1 text-[12px] text-muted">
          {(bdi.desires ?? []).map((d) => <li key={d}>{d.replace(/_/g, ' ')}</li>)}
        </ul>
      </Section>

      <Section title="Intentions">
        <Row label="Hospital">{intentions.selected_hospital_id ?? '—'}</Row>
        <Row label="Bed reserved">{String(intentions.reserved_bed_confirmed)}</Row>
        <Row label="Route length">{(intentions.active_route ?? []).length}</Row>
      </Section>

      <Section title="Hospital comparison">
        <table className="grid">
          <thead>
            <tr>
              <th className="text-left">Hospital</th>
              <th>ETA</th>
              <th>Beds</th>
              <th>Spec</th>
              <th>Ped</th>
              <th>U</th>
            </tr>
          </thead>
          <tbody>
            {table.map((row) => (
              <tr key={row.hospital_id}
                className={row.hospital_id === intentions.selected_hospital_id ? 'winner' : ''}>
                <td className="text-left" title={row.hospital_name_ar || row.hospital_name}>
                  {row.hospital_id}
                </td>
                <td>{row.eta_min}</td>
                <td>{row.available_beds}</td>
                <td>{row.specialty_match ? 'yes' : 'no'}</td>
                <td>{row.is_pediatric ? `+${(row.pediatric_bonus ?? 0).toFixed(2)}` : '—'}</td>
                <td className="font-medium">{row.utility.toFixed(3)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {table.length > 0 && (
          <p className="mt-2 text-[10.5px] leading-relaxed text-muted">
            U = w₁·time + w₂·capacity + w₃·specialty − w₄·congestion + pediatric bonus.
            Weights follow the triage priority.
          </p>
        )}
      </Section>
    </div>
  )
}
