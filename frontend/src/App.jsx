import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from './api/client'
import MansouraMap from './components/MansouraMap'
import PatientForm from './components/PatientForm'
import ControlBar from './components/ControlBar'
import BDIInspector from './components/BDIInspector'
import FipaLog from './components/FipaLog'
import MetricsChart from './components/MetricsChart'

const TABS = ['BDI & utility', 'FIPA log', 'Performance']

const STATUS_CLASS = {
  arrived: 'pill-ok',
  stuck: 'pill-bad',
  timeout: 'pill-bad',
  running: 'pill-run',
}

export default function App() {
  const [state, setState] = useState(null)
  const [scenarios, setScenarios] = useState([])
  const [tab, setTab] = useState(TABS[0])
  const [playing, setPlaying] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const [showPheromone, setShowPheromone] = useState(false)
  const [showGhost, setShowGhost] = useState(true)
  const [scenarioId, setScenarioId] = useState('road_closure')
  const [triage, setTriage] = useState(null)
  // The emergency point: the one place the map click, the dropdown, the triage
  // request and the dispatch all read from.
  const [originNode, setOriginNode] = useState(null)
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

  const loadScenario = useCallback((id) => {
    setPlaying(false)
    setScenarioId(id)
    setTriage(null)
    guard(() => api.scenario(id))
  }, [guard])

  const dispatchPatient = useCallback((payload) => {
    setPlaying(false)
    setScenarioId(null)
    guard(() => api.init(payload))
  }, [guard])

  const step = useCallback(() => guard(() => api.step()), [guard])

  useEffect(() => {
    api.scenarios().then((data) => setScenarios(data.scenarios)).catch(() => setScenarios([]))
    loadScenario('road_closure')
  }, [loadScenario])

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

  return (
    <div className="min-h-screen bg-paper">
      <header className="border-b border-hair bg-surface">
        <div className="mx-auto flex max-w-[1840px] flex-wrap items-center justify-between gap-3 px-6 py-3">
          <div>
            <h1 className="text-[15px] font-semibold tracking-tight">
              Multi-Agent Emergency Dispatch System
            </h1>
            <p className="label mt-0.5">
              Agent-Based Systems · System architecture, utility agent, integration
            </p>
          </div>
          <div className="flex items-center gap-3">
            <span className="label num hidden sm:block">
              {state?.scenario_info?.name ?? 'custom'} · seed {state?.seed ?? '—'}
            </span>
            <span className={`pill ${STATUS_CLASS[state?.status] ?? ''}`}>
              <span className="pill-dot" />
              {state?.status ?? 'connecting'}
            </span>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-[1840px] px-6 py-5">
        {error && (
          <div className="mb-4 rounded border border-hair bg-[#FBF1F0] px-3 py-2 text-[12px]"
            style={{ color: '#A62B1F' }}>
            {error} — is the FastAPI backend running on port 8000?
          </div>
        )}

        {state?.alerts?.length > 0 && (
          <div className="mb-4 rounded border border-hair bg-surface px-3 py-2 text-[12px]">
            {state.alerts.slice(-2).map((alert, i) => (
              <div key={i} className="flex gap-2">
                <span className="label" style={{ color: '#B25E09' }}>{alert.type}</span>
                <span className="text-muted">{alert.message}</span>
              </div>
            ))}
          </div>
        )}

        <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-[300px_minmax(0,1fr)_380px]">
          <div className="space-y-4">
            <PatientForm
              graph={state?.graph}
              nodeId={originNode}
              onNodeChange={setOriginNode}
              busy={busy}
              onSubmit={dispatchPatient}
              triage={triage}
              onTriage={setTriage}
            />
            <ControlBar
              state={state}
              scenarios={scenarios}
              scenarioId={scenarioId}
              onScenario={loadScenario}
              onStep={step}
              onReset={() => (scenarioId ? loadScenario(scenarioId) : loadScenario('road_closure'))}
              playing={playing}
              onTogglePlay={() => setPlaying((p) => !p)}
              showPheromone={showPheromone}
              onTogglePheromone={() => setShowPheromone((v) => !v)}
              showGhost={showGhost}
              onToggleGhost={() => setShowGhost((v) => !v)}
              busy={busy}
            />
          </div>

          <MansouraMap
            state={state}
            originNode={originNode}
            onSelectNode={setOriginNode}
            showPheromone={showPheromone}
            showGhost={showGhost}
            onRoadClick={onRoadClick}
          />

          <section className="panel flex flex-col">
            <div className="flex gap-4 border-b border-hair px-4">
              {TABS.map((label) => (
                <button key={label} onClick={() => setTab(label)}
                  className={`tab ${tab === label ? 'tab-active' : ''}`}>
                  {label}
                </button>
              ))}
            </div>
            <div className="max-h-[74vh] overflow-y-auto px-4 py-4">
              {tab === TABS[0] && <BDIInspector state={state} triage={triage} />}
              {tab === TABS[1] && <FipaLog messages={state?.fipa_log} />}
              {tab === TABS[2] && <MetricsChart state={state} />}
            </div>
          </section>
        </div>
      </main>
    </div>
  )
}
