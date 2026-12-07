const STATUS_CLASS = {
  arrived: 'pill-ok',
  stuck: 'pill-bad',
  timeout: 'pill-bad',
  running: 'pill-run',
}

export default function ControlBar({
  state, scenarios, scenarioId, onScenario, onStep, onReset,
  playing, onTogglePlay, busy, showPheromone, onTogglePheromone,
  showGhost, onToggleGhost,
}) {
  const obstacles = state?.obstacles
  return (
    <section className="panel">
      <div className="border-b border-hair px-4 py-3">
        <div className="flex items-center gap-2">
          <button className="btn btn-primary" onClick={onTogglePlay} disabled={busy}>
            {playing ? 'Pause' : 'Run'}
          </button>
          <button className="btn" onClick={onStep} disabled={busy}>Step</button>
          <button className="btn" onClick={onReset} disabled={busy}>Reset</button>
        </div>
        <div className="mt-2.5 flex items-center justify-between">
          <span className={`pill ${STATUS_CLASS[state?.status] ?? ''}`}>
            <span className="pill-dot" />
            {state?.status ?? 'idle'}
          </span>
          <span className="label num">
            step {state?.step ?? 0} · {state?.elapsed_min ?? 0} min
          </span>
        </div>
      </div>

      <div className="flex flex-wrap gap-1.5 px-4 py-3">
        {scenarios.map((scenario) => (
          <button key={scenario.id} onClick={() => onScenario(scenario.id)} disabled={busy}
            title={scenario.description}
            className={`rounded border px-2.5 py-1 text-[11.5px] ${
              scenarioId === scenario.id
                ? 'border-primary bg-tint text-primary'
                : 'border-hair bg-surface text-muted hover:text-ink'}`}>
            {scenario.name.replace('Scenario ', 'S')}
          </button>
        ))}
      </div>

      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 border-t border-hair px-4 py-2.5 text-[11.5px] text-muted">
        <label className="flex items-center gap-1.5">
          <input type="checkbox" checked={showPheromone} onChange={onTogglePheromone} />
          pheromone
        </label>
        <label className="flex items-center gap-1.5">
          <input type="checkbox" checked={showGhost} onChange={onToggleGhost} />
          old route
        </label>
        <span className="num">seed {state?.seed ?? '—'}</span>
        <span className="num">
          obstacles {obstacles?.enabled ? `${obstacles.fired.length}/${obstacles.plan.length}` : 'off'}
        </span>
      </div>
    </section>
  )
}
