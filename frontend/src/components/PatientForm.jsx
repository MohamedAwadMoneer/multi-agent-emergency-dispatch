import { useMemo, useState } from 'react'
import { api } from '../api/client'

const PRIORITIES = ['CRITICAL', 'HIGH', 'MEDIUM']
const PRIORITY_TEXT = { CRITICAL: '#A62B1F', HIGH: '#B25E09', MEDIUM: '#3F6B8A' }

export default function PatientForm({ graph, busy, onSubmit, triage, onTriage,
                                      nodeId, onNodeChange }) {
  const [caseText, setCaseText] = useState('مش بيتنفس وكحة شديدة')
  const [age, setAge] = useState(72)
  const [bleeding, setBleeding] = useState(false)
  const [unconscious, setUnconscious] = useState(false)
  const [seed, setSeed] = useState(42)
  const [randomObstacles, setRandomObstacles] = useState(true)
  const [priority, setPriority] = useState('CRITICAL')
  const [reason, setReason] = useState('')
  const [error, setError] = useState(null)

  const places = useMemo(() => {
    if (!graph) return []
    const out = []
    for (const landmark of graph.landmarks ?? []) {
      out.push({ id: landmark.node, name: landmark.name,
        label: `${landmark.name_ar} — ${landmark.name}` })
    }
    for (const hospital of graph.hospitals ?? []) {
      out.push({ id: hospital.node, name: hospital.name,
        label: `${hospital.name_ar} — ${hospital.name}` })
    }
    return out
  }, [graph])

  // Quiet readout of what is actually selected: the same node id the triage
  // request and the dispatch carry.
  const selectedName = useMemo(() => {
    if (!nodeId) return ''
    const place = places.find((item) => item.id === nodeId)
    if (place) return place.name
    const node = (graph?.nodes ?? []).find((item) => item.id === nodeId)
    return node?.nearest_landmark ? `${node.nearest_landmark} area` : 'road junction'
  }, [places, graph, nodeId])

  const runTriage = async () => {
    setError(null)
    try {
      const result = await api.triage({ case_text: caseText, age, bleeding, unconscious, node_id: nodeId })
      onTriage(result.triage)
      setPriority(result.triage.priority)
      setReason('')
    } catch (err) {
      setError(err.message)
    }
  }

  const dispatch = () => {
    onSubmit({
      patient: { node_id: nodeId, case_text: caseText, age, bleeding, unconscious },
      seed: Number(seed) || 42,
      enable_random_obstacles: randomObstacles,
      priority_override: triage && priority !== triage.priority ? priority : null,
      override_reason: priority !== triage?.priority ? (reason || 'operator judgement') : '',
    })
  }

  const overridden = Boolean(triage && priority !== triage.priority)

  return (
    <section className="panel">
      <div className="border-b border-hair px-4 py-3">
        <h2 className="text-[13px] font-medium">Patient intake</h2>
        <p className="label mt-0.5">Location and case, then triage</p>
      </div>

      <div className="space-y-4 px-4 py-4">
        <div>
          <label className="label block" htmlFor="place">Emergency location</label>
          <select id="place" className="field mt-1.5" value={nodeId ?? ''}
            onChange={(event) => onNodeChange(event.target.value)}>
            {nodeId && !places.some((place) => place.id === nodeId) && (
              <option value={nodeId}>{`node ${nodeId} — ${selectedName}`}</option>
            )}
            {places.map((place) => (
              <option key={place.id} value={place.id}>{place.label}</option>
            ))}
          </select>
          <div className="label num mt-1.5 flex items-baseline justify-between gap-2">
            <span>{nodeId ? `node ${nodeId}` : 'no node'}</span>
            <span className="truncate text-right" title={selectedName}>{selectedName}</span>
          </div>
        </div>

        <div>
          <label className="label block" htmlFor="case">Case description</label>
          <textarea id="case" className="field mt-1.5" rows={3} dir="rtl" value={caseText}
            onChange={(event) => setCaseText(event.target.value)} />
        </div>

        <div className="grid grid-cols-2 gap-4">
          <div>
            <label className="label block" htmlFor="age">Age</label>
            <input id="age" type="number" min="0" max="120" className="field num mt-1.5"
              value={age} onChange={(event) => setAge(Number(event.target.value))} />
          </div>
          <div className="pt-5">
            <label className="flex items-center gap-2 text-[12.5px]">
              <input type="checkbox" checked={bleeding} onChange={(e) => setBleeding(e.target.checked)} />
              Bleeding
            </label>
            <label className="mt-1.5 flex items-center gap-2 text-[12.5px]">
              <input type="checkbox" checked={unconscious} onChange={(e) => setUnconscious(e.target.checked)} />
              Unconscious
            </label>
          </div>
        </div>

        <button className="btn btn-primary w-full" onClick={runTriage} disabled={busy}>
          Run TriageAgent
        </button>

        {error && (
          <p className="rounded border border-hair bg-[#FBF1F0] px-3 py-2 text-[11.5px]" style={{ color: '#A62B1F' }}>
            {error}
          </p>
        )}

        {triage && (
          <div className="border-t border-hair pt-4">
            <div className="flex items-baseline justify-between">
              <span className="label">Specialty</span>
              <span className="text-[13px] font-medium">{triage.specialty}</span>
            </div>
            <div className="mt-2 rounded border border-hair px-3 py-2.5">
              <div className="flex items-baseline justify-between">
                <span className="text-[12.5px]">
                  Priority{' '}
                  <strong className="num" style={{ color: PRIORITY_TEXT[triage.priority] }}>
                    {triage.priority}
                  </strong>
                </span>
                <span className="label num">
                  {(triage.matched_keywords?.length ?? 0) === 1
                    ? '1 keyword'
                    : `${triage.matched_keywords?.length ?? 0} keywords`}
                </span>
              </div>
              <p className="mt-1.5 text-[11.5px] leading-relaxed text-muted" dir="ltr">
                {triage.rationale}
              </p>
              {triage.age_effect && (
                <p className="mt-1.5 text-[11.5px]" style={{ color: '#B25E09' }}>
                  age rule fired: <span className="num">{triage.age_effect}</span>
                </p>
              )}
            </div>

            <div className="mt-3">
              <label className="label block" htmlFor="op-priority">Operator priority</label>
              <select id="op-priority" className="field mt-1.5" value={priority}
                onChange={(event) => setPriority(event.target.value)}>
                {PRIORITIES.map((value) => <option key={value} value={value}>{value}</option>)}
              </select>
            </div>

            {overridden && (
              <div className="mt-3">
                <label className="label block" htmlFor="reason">Override reason (logged)</label>
                <input id="reason" className="field mt-1.5" value={reason} placeholder="e.g. cardiac history reported"
                  onChange={(event) => setReason(event.target.value)} />
              </div>
            )}
          </div>
        )}

        <div className="grid grid-cols-2 gap-4 border-t border-hair pt-4">
          <div>
            <label className="label block" htmlFor="seed">Seed</label>
            <input id="seed" type="number" className="field num mt-1.5" value={seed}
              onChange={(event) => setSeed(event.target.value)} />
          </div>
          <label className="mt-5 flex items-center gap-2 text-[12.5px]">
            <input type="checkbox" checked={randomObstacles}
              onChange={(e) => setRandomObstacles(e.target.checked)} />
            Seeded obstacles
          </label>
        </div>

        <button className="btn btn-ok w-full" onClick={dispatch} disabled={busy || !triage}>
          Dispatch ambulance
        </button>
      </div>
    </section>
  )
}
