import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from './api/client'
import MansouraMap from './components/MansouraMap'
import PatientForm from './components/PatientForm'
import ControlBar from './components/ControlBar'
import BDIInspector from './components/BDIInspector'
import FipaLog from './components/FipaLog'
import MetricsChart from './components/MetricsChart'

const TABS = [
  { id: 'bdi', label: 'BDI & Utility' },
  { id: 'fipa', label: 'FIPA Log' },
  { id: 'metrics', label: 'Metrics' },
]

export default function App() {
  const [state, setState] = useState(null)
  const [scenarios, setScenarios] = useState([])
  const [tab, setTab] = useState('bdi')
  const [playing, setPlaying] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const [showPheromone, setShowPheromone] = useState(false)
  const [scenarioId, setScenarioId] = useState('road_closure')
  const [routerType, setRouterType] = useState('aco')
  const [triage, setTriage] = useState(null)
  const [originNode, setOriginNode] = useState(null)
  const lastDispatchRef = useRef(null)
  const timer = useRef(null)

  const guard = useCallback(async (fn) => {
    setBusy(true)
    setError(null)
    try {
      const result = await fn()
      if (result?.state) setState(result.state)
      else if (result?.initial_state) setState(result.initial_state)
      return result
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }, [])

  const loadScenario = useCallback((id, router = routerType) => {
    setPlaying(false)
    setScenarioId(id)
    setTriage(null)
    lastDispatchRef.current = null
    guard(() => api.scenario(id, router))
  }, [guard, routerType])

  const switchRouter = useCallback((nextRouter) => {
    if (nextRouter === routerType) return
    setPlaying(false)
    setRouterType(nextRouter)
    if (nextRouter !== 'aco') setShowPheromone(false)
    if (lastDispatchRef.current) {
      const payload = { ...lastDispatchRef.current, router_type: nextRouter }
      lastDispatchRef.current = payload
      guard(() => api.init(payload))
    } else {
      guard(() => api.scenario(scenarioId || 'road_closure', nextRouter))
    }
  }, [guard, routerType, scenarioId])

  const dispatchPatient = useCallback((payload) => {
    setPlaying(false)
    setScenarioId(null)
    const full = { ...payload, router_type: routerType }
    lastDispatchRef.current = full
    guard(() => api.init(full))
  }, [guard, routerType])

  const step = useCallback(() => guard(() => api.step()), [guard])

  useEffect(() => {
    api.scenarios().then((data) => setScenarios(data.scenarios)).catch(() => setScenarios([]))
    guard(() => api.scenario('road_closure', 'aco'))
  }, [guard])

  useEffect(() => {
    if (!playing) {
      clearInterval(timer.current)
      return undefined
    }
    timer.current = setInterval(() => { step() }, 900)
    return () => clearInterval(timer.current)
  }, [playing, step])

  useEffect(() => {
    if (state?.status && state.status !== 'running') setPlaying(false)
  }, [state?.status])

  useEffect(() => {
    const first = state?.graph?.landmarks?.[0]?.node
    if (!originNode && first) setOriginNode(first)
  }, [state?.graph, originNode])

  const onRoadClick = (edge) => {
    guard(() => api.roadEvent({ u: edge.u, v: edge.v, is_closed: !edge.is_closed }))
  }

  // Derive clean UI status: step 0 shows Ready (not Running).
  const uiStatus = (() => {
    if (!state) return { key: 'ready', label: 'Connecting' }
    if (state.status === 'arrived') return { key: 'ok', label: 'Arrived' }
    if (state.status === 'stuck' || state.status === 'timeout') return { key: 'bad', label: 'Stuck' }
    if (playing) return { key: 'run', label: 'Running' }
    if ((state.step ?? 0) === 0) return { key: 'ready', label: 'Ready' }
    return { key: 'paused', label: 'Paused' }
  })()

  return (
    <div className="flex h-screen flex-col overflow-hidden bg-paper text-ink">
      <ControlBar
        state={state}
        scenarios={scenarios}
        scenarioId={scenarioId}
        onScenario={(id) => loadScenario(id, routerType)}
        routerType={routerType}
        onRouterChange={switchRouter}
        onStep={step}
        onReset={() => {
          if (lastDispatchRef.current) {
            setPlaying(false)
            guard(() => api.init(lastDispatchRef.current))
          } else {
            loadScenario(scenarioId || 'road_closure', routerType)
          }
        }}
        playing={playing}
        onTogglePlay={() => setPlaying((p) => !p)}
        uiStatus={uiStatus}
        busy={busy}
      />

      {error && (
        <div className="mx-4 mt-2 shrink-0 rounded-md border px-3 py-1.5 text-[13px]"
          style={{ background: '#FDECEA', borderColor: '#F2B8B5', color: '#B42318' }}>
          {error} — is the FastAPI backend running on port 8000?
        </div>
      )}

      <main className="grid min-h-0 flex-1 grid-cols-1 gap-3 overflow-hidden p-3 lg:grid-cols-[310px_minmax(0,1fr)_390px]">
        {/* Left Column: Intake & Triage */}
        <div className="min-h-0 overflow-y-auto">
          <PatientForm
            graph={state?.graph}
            nodeId={originNode}
            onNodeChange={setOriginNode}
            busy={busy}
            onSubmit={dispatchPatient}
            triage={triage}
            onTriage={setTriage}
          />
        </div>

        {/* Center Column: Mansoura Map */}
        <div className="flex min-h-0 flex-col overflow-hidden">
          <MansouraMap
            state={state}
            originNode={originNode}
            onSelectNode={setOriginNode}
            routerType={routerType}
            showPheromone={showPheromone}
            onTogglePheromone={() => setShowPheromone((v) => !v)}
            onRoadClick={onRoadClick}
          />
        </div>

        {/* Right Column: Tabs (BDI & Utility / FIPA Log / Metrics) */}
        <section className="panel flex min-h-0 flex-col overflow-hidden">
          <div className="flex shrink-0 gap-2 border-b border-hair px-3">
            {TABS.map((item) => (
              <button key={item.id} onClick={() => setTab(item.id)}
                className={`tab ${tab === item.id ? 'tab-active' : ''}`}>
                {item.label}
              </button>
            ))}
          </div>
          <div className="min-h-0 flex-1 overflow-y-auto p-4">
            {tab === 'bdi' && <BDIInspector state={state} triage={triage} />}
            {tab === 'fipa' && <FipaLog messages={state?.fipa_log} />}
            {tab === 'metrics' && <MetricsChart state={state} />}
          </div>
        </section>
      </main>
    </div>
  )
}
