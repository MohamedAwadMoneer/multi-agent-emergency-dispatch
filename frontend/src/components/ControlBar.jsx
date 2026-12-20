const STATUS_PILL = {
  ready: 'pill-ready',
  run: 'pill-run',
  paused: 'pill-paused',
  ok: 'pill-ok',
  bad: 'pill-bad',
}

export default function ControlBar({
  state,
  scenarios,
  scenarioId,
  onScenario,
  routerType,
  onRouterChange,
  onStep,
  onReset,
  playing,
  onTogglePlay,
  uiStatus,
  busy,
}) {
  const isDone = state?.status === 'arrived' || state?.status === 'stuck' || state?.status === 'timeout'

  return (
    <header className="shrink-0 border-b border-hair bg-surface px-4 py-2.5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        {/* Title */}
        <div className="flex items-center gap-3">
          <div className="flex h-7 w-7 items-center justify-center rounded-md text-[12px] font-bold text-white"
            style={{ background: '#0E5A57' }}>
            MAS
          </div>
          <div>
            <h1 className="text-[14px] font-semibold leading-tight text-ink">
              Emergency Dispatch Control Room
            </h1>
            <p className="label">Mansoura District · Multi-Agent Routing</p>
          </div>
        </div>

        {/* Scenario selector */}
        <div className="flex items-center gap-2">
          <label htmlFor="scenario-select" className="label hidden sm:inline">Scenario</label>
          <select
            id="scenario-select"
            className="field !w-auto !py-1.5 text-[13px]"
            value={scenarioId ?? ''}
            disabled={busy}
            onChange={(e) => e.target.value && onScenario(e.target.value)}
          >
            {!scenarioId && <option value="">Custom Dispatch</option>}
            {scenarios.map((s) => (
              <option key={s.id} value={s.id}>{s.name}</option>
            ))}
          </select>
        </div>

        {/* Segmented Router Toggle: [ Dijkstra | ACO ] */}
        <div className="flex items-center gap-1 rounded-md border border-hair bg-paper p-0.5"
          role="group" aria-label="Routing algorithm">
          <button
            type="button"
            disabled={busy}
            onClick={() => onRouterChange('dynamic_dijkstra')}
            className={`rounded px-2.5 py-1 text-[12.5px] font-medium transition-colors ${
              routerType === 'dynamic_dijkstra'
                ? 'bg-primary text-white shadow-sm'
                : 'text-muted hover:text-ink'
            }`}
          >
            Dijkstra
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => onRouterChange('aco')}
            className={`rounded px-2.5 py-1 text-[12.5px] font-medium transition-colors ${
              routerType === 'aco'
                ? 'bg-primary text-white shadow-sm'
                : 'text-muted hover:text-ink'
            }`}
          >
            ACO
          </button>
        </div>

        {/* Playback Controls + Status Pill */}
        <div className="flex items-center gap-2">
          <button className="btn btn-primary" onClick={onTogglePlay} disabled={busy || isDone}>
            {playing ? 'Pause' : 'Run'}
          </button>
          <button className="btn" onClick={onStep} disabled={busy || isDone}>
            Step
          </button>
          <button className="btn" onClick={onReset} disabled={busy}>
            Reset
          </button>

          <span className="label num hidden md:inline px-1" dir="ltr">
            step {state?.step ?? 0} · {state?.elapsed_min ?? 0} min
          </span>

          <span className={`pill ${STATUS_PILL[uiStatus?.key] ?? 'pill-ready'}`}>
            <span className="pill-dot" />
            {uiStatus?.label ?? 'Ready'}
          </span>
        </div>
      </div>
    </header>
  )
}
