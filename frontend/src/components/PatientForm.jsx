import { useMemo, useState } from 'react'
import { api } from '../api/client'
import { PRIORITY_STYLE } from '../theme'

const PRIORITIES = ['CRITICAL', 'HIGH', 'MEDIUM', 'LOW']

const REVIEW_REASON_AR = {
  empty_input: 'لم يتم إدخال أعراض',
  empty_input_with_flags: 'لم يتم إدخال نص للحالة (الأولوية من الخيارات المحددة فقط)',
  unrecognized_symptoms: 'أعراض غير مصنّفة تلقائياً',
  only_negated_symptoms: 'النص يحتوي على أعراض منفية فقط',
}

export default function PatientForm({
  graph,
  busy,
  onSubmit,
  triage,
  onTriage,
  nodeId,
  onNodeChange,
}) {
  const [caseText, setCaseText] = useState('مش بيتنفس وكحة شديدة')
  const [age, setAge] = useState(72)
  const [bleeding, setBleeding] = useState(false)
  const [unconscious, setUnconscious] = useState(false)
  const [seed, setSeed] = useState(42)
  const [randomObstacles, setRandomObstacles] = useState(true)
  const [priority, setPriority] = useState('CRITICAL')
  const [showPicker, setShowPicker] = useState(false)
  const [operatorApproved, setOperatorApproved] = useState(false)
  const [error, setError] = useState(null)

  const places = useMemo(() => {
    if (!graph) return []
    const out = []
    for (const landmark of graph.landmarks ?? []) {
      out.push({ id: landmark.node, name: landmark.name, label: `${landmark.name_ar} — ${landmark.name}` })
    }
    for (const hospital of graph.hospitals ?? []) {
      out.push({ id: hospital.node, name: hospital.name, label: `${hospital.name_ar} — ${hospital.name}` })
    }
    return out
  }, [graph])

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
      const result = await api.triage({
        case_text: caseText,
        age,
        bleeding,
        unconscious,
        node_id: nodeId,
      })
      onTriage(result.triage)
      setPriority(result.triage.priority)
      setShowPicker(false)
      setOperatorApproved(!result.triage.needs_operator_review)
    } catch (err) {
      setError(err.message)
    }
  }

  // Backend Priority enum supports CRITICAL / HIGH / MEDIUM; map LOW cleanly to MEDIUM.
  const backendPriority = (p) => (p === 'LOW' ? 'MEDIUM' : p)

  const sendDispatch = (chosenPriority, confirmed = false) => {
    const finalP = backendPriority(chosenPriority)
    const changed = Boolean(triage && finalP !== triage.priority)
    onSubmit({
      patient: { node_id: nodeId, case_text: caseText, age, bleeding, unconscious },
      seed: Number(seed) || 42,
      enable_random_obstacles: randomObstacles,
      priority_override: changed ? finalP : null,
      override_reason: changed ? `operator selected ${chosenPriority}` : '',
      operator_confirmed: confirmed,
    })
  }

  const needsReview = Boolean(triage?.needs_operator_review)
  const gatePending = needsReview && !operatorApproved
  const pStyle = PRIORITY_STYLE[priority] ?? PRIORITY_STYLE.HIGH

  return (
    <section className="panel">
      <div className="border-b border-hair px-4 py-3">
        <h2 className="text-[14px] font-semibold text-ink">Patient Intake & Triage</h2>
        <p className="label mt-0.5">Select location, describe symptoms, run triage</p>
      </div>

      <div className="space-y-3.5 px-4 py-3.5">
        {/* Location */}
        <div>
          <label className="label block" htmlFor="place">Emergency Location</label>
          <select id="place" className="field mt-1" value={nodeId ?? ''}
            onChange={(e) => onNodeChange(e.target.value)}>
            {nodeId && !places.some((p) => p.id === nodeId) && (
              <option value={nodeId}>{`${nodeId} — ${selectedName}`}</option>
            )}
            {places.map((p) => (
              <option key={p.id} value={p.id}>{p.label}</option>
            ))}
          </select>
          <div className="label mt-1 flex items-center justify-between gap-2">
            <span className="num" dir="ltr">{nodeId ?? '—'}</span>
            <span className="truncate text-right" title={selectedName}>{selectedName}</span>
          </div>
        </div>

        {/* Arabic Case Input */}
        <div>
          <label className="label block" htmlFor="case">Case Description (Arabic)</label>
          <textarea
            id="case"
            className="field mt-1"
            rows={3}
            dir="rtl"
            value={caseText}
            onChange={(e) => setCaseText(e.target.value)}
            placeholder="اكتب الأعراض بالعربية..."
          />
        </div>

        {/* Age & Flags */}
        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="label block" htmlFor="age">Age</label>
            <input
              id="age"
              type="number"
              dir="ltr"
              min="0"
              max="120"
              className="field num mt-1"
              value={age}
              onChange={(e) => setAge(Number(e.target.value))}
            />
          </div>
          <div className="flex flex-col justify-end gap-1.5 pb-1">
            <label className="flex items-center gap-2 text-[13px]">
              <input type="checkbox" checked={bleeding} onChange={(e) => setBleeding(e.target.checked)} />
              Bleeding
            </label>
            <label className="flex items-center gap-2 text-[13px]">
              <input type="checkbox" checked={unconscious} onChange={(e) => setUnconscious(e.target.checked)} />
              Unconscious
            </label>
          </div>
        </div>

        <button className="btn btn-primary w-full" onClick={runTriage} disabled={busy}>
          Run TriageAgent
        </button>

        {error && (
          <p className="rounded-md border px-3 py-2 text-[12.5px]"
            style={{ background: '#FDECEA', borderColor: '#F2B8B5', color: '#B42318' }}>
            {error}
          </p>
        )}

        {/* Triage Card */}
        {triage && (
          <div className="space-y-2.5 border-t border-hair pt-3">
            <div className="flex items-center justify-between gap-2">
              <span className="text-[13px] font-semibold text-ink">{triage.specialty}</span>
              <span
                className="rounded-full border px-2.5 py-0.5 text-[12px] font-semibold num"
                dir="ltr"
                style={{ color: pStyle.color, background: pStyle.bg, borderColor: pStyle.border }}
              >
                {priority}
              </span>
            </div>

            <p className="text-[12.5px] leading-relaxed text-muted" dir="ltr">
              {triage.rationale}
            </p>

            {triage.age_effect && (
              <p className="text-[12px] font-medium" style={{ color: '#B5500B' }} dir="ltr">
                Age escalation: <span className="num">{triage.age_effect}</span>
              </p>
            )}

            {(triage.negated_keywords?.length ?? 0) > 0 && (
              <div dir="rtl" className="rounded border border-hair bg-paper px-2.5 py-1.5 text-[12px] text-muted">
                أعراض منفية تم استبعادها: <strong className="text-ink">{triage.negated_keywords.join('، ')}</strong>
              </div>
            )}

            {/* Simple Operator Gate when needs_operator_review is true */}
            {needsReview && (
              <div
                role="alert"
                dir="rtl"
                className="rounded-md border p-3 text-[13px]"
                style={{ borderColor: '#E9D79B', background: '#FBF3D9', color: '#694900' }}
              >
                <div className="font-semibold">مراجعة المشغّل مطلوبة</div>
                <div className="mt-0.5 text-[12px]">
                  {REVIEW_REASON_AR[triage.review_reason] ?? triage.review_reason}
                </div>

                {!operatorApproved ? (
                  <div className="mt-2.5 space-y-2">
                    <div className="flex gap-2">
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => {
                          setOperatorApproved(true)
                          setShowPicker(false)
                          sendDispatch(priority, true)
                        }}
                        className="btn btn-primary flex-1 !py-1.5 text-[12.5px]"
                      >
                        تأكيد وإرسال
                      </button>
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => setShowPicker((v) => !v)}
                        className="btn flex-1 !py-1.5 text-[12.5px]"
                      >
                        تعديل الأولوية
                      </button>
                    </div>

                    {showPicker && (
                      <div className="grid grid-cols-2 gap-1.5 pt-1" dir="ltr">
                        {PRIORITIES.map((p) => {
                          const st = PRIORITY_STYLE[p]
                          const active = priority === p
                          return (
                            <button
                              key={p}
                              type="button"
                              onClick={() => {
                                setPriority(p)
                                setOperatorApproved(true)
                                setShowPicker(false)
                                sendDispatch(p, true)
                              }}
                              className="rounded border px-2 py-1 text-[12px] font-semibold transition-colors"
                              style={{
                                color: st.color,
                                background: active ? st.bg : '#FFFFFF',
                                borderColor: active ? st.color : st.border,
                              }}
                            >
                              {p}
                            </button>
                          )
                        })}
                      </div>
                    )}
                  </div>
                ) : (
                  <div className="mt-1.5 text-[12px] font-medium" style={{ color: '#2F7D4F' }}>
                    ✓ تم تأكيد المشغّل وتسجيل القرار في سجل FIPA
                  </div>
                )}
              </div>
            )}
          </div>
        )}

        {/* Seed & Obstacles */}
        <div className="grid grid-cols-2 gap-3 border-t border-hair pt-3">
          <div>
            <label className="label block" htmlFor="seed">Seed</label>
            <input
              id="seed"
              type="number"
              dir="ltr"
              className="field num mt-1"
              value={seed}
              onChange={(e) => setSeed(e.target.value)}
            />
          </div>
          <label className="mt-5 flex items-center gap-2 text-[13px]">
            <input
              type="checkbox"
              checked={randomObstacles}
              onChange={(e) => setRandomObstacles(e.target.checked)}
            />
            Obstacles
          </label>
        </div>

        <button
          className="btn btn-ok w-full"
          onClick={() => sendDispatch(priority, needsReview)}
          disabled={busy || !triage || gatePending}
          title={gatePending ? 'Confirm or adjust priority in the operator review banner first' : undefined}
        >
          Dispatch Ambulance
        </button>
      </div>
    </section>
  )
}
