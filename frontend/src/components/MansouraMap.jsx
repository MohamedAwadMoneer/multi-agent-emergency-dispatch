import { useMemo } from 'react'
import { AGENT_COLORS, hospitalColor } from '../theme'

const ROAD = '#D8D3C8'
const ROAD_MUTED = '#A8A29A'
const PRIMARY = AGENT_COLORS.AMB
const CRITICAL = '#B42318'

// Offset H2 and H3 labels so their nearby nodes (273.7, 214.2) and (255.8, 224.8) never collide.
const HOSPITAL_LABEL_OFFSET = {
  H2: { dx: 12, dy: -6, anchor: 'start', bedDx: 12, bedDy: 7 },
  H3: { dx: -12, dy: 4, anchor: 'end', bedDx: -12, bedDy: 16 },
}

const roadStyle = (level, closed) => {
  if (closed) return { stroke: CRITICAL, width: 2.3, dash: '5 4' }
  if (level >= 3.0) return { stroke: '#C9BBA6', width: 2.4, dash: null }
  if (level >= 2.0) return { stroke: '#D2C8B6', width: 2.1, dash: null }
  return { stroke: ROAD, width: 1.6, dash: null }
}

const closedEdges = (edges) => {
  const set = new Set()
  for (const edge of edges ?? []) {
    if (!edge.is_closed) continue
    set.add(`${edge.u}|${edge.v}`)
    set.add(`${edge.v}|${edge.u}`)
  }
  return set
}

const pathIsOpen = (ids, closed) => {
  for (let i = 0; i + 1 < ids.length; i += 1) {
    if (closed.has(`${ids[i]}|${ids[i + 1]}`)) return false
  }
  return true
}

const pointsOf = (ids, nodes) =>
  (ids ?? []).filter((id) => nodes[id]).map((id) => `${nodes[id].x},${nodes[id].y}`).join(' ')

function Road({ edge, nodes, onClick }) {
  const style = roadStyle(edge.traffic_level, edge.is_closed)
  const geometry = edge.geometry ?? []
  const d = geometry.length > 1
    ? geometry.map((p, i) => `${i === 0 ? 'M' : 'L'}${p[0]},${p[1]}`).join(' ')
    : (nodes[edge.u] && nodes[edge.v]
      ? `M${nodes[edge.u].x},${nodes[edge.u].y} L${nodes[edge.v].x},${nodes[edge.v].y}`
      : '')
  if (!d) return null
  const mid = geometry.length > 1 ? geometry[Math.floor(geometry.length / 2)] : null
  return (
    <g>
      <path
        d={d}
        fill="none"
        stroke={style.stroke}
        strokeWidth={style.width}
        strokeDasharray={style.dash ?? undefined}
        strokeLinecap="round"
        className="cursor-pointer"
        onClick={() => onClick?.(edge)}
      >
        <title>{`${edge.u}-${edge.v} · ${edge.traffic_level.toFixed(2)}x${edge.is_closed ? ' · closed' : ''}`}</title>
      </path>
      {edge.is_closed && mid && (
        <rect
          x={mid[0] - 4}
          y={mid[1] - 4}
          width="8"
          height="8"
          fill="#FFFFFF"
          stroke={CRITICAL}
          strokeWidth="1.6"
          pointerEvents="none"
          transform={`rotate(45 ${mid[0]} ${mid[1]})`}
        />
      )}
    </g>
  )
}

export default function MansouraMap({
  state,
  originNode,
  onSelectNode,
  routerType,
  showPheromone,
  onTogglePheromone,
  onRoadClick,
}) {
  const graph = state?.graph
  const nodes = useMemo(() => {
    const map = {}
    for (const node of graph?.nodes ?? []) map[node.id] = node
    return map
  }, [graph])

  if (!graph) {
    return <div className="panel flex flex-1 items-center justify-center p-6 text-muted">Loading Mansoura map…</div>
  }

  const hospitalsByNode = {}
  for (const h of graph.hospitals ?? []) hospitalsByNode[h.node] = h
  const landmarksByNode = {}
  for (const l of graph.landmarks ?? []) landmarksByNode[l.node] = l

  const routes = state?.routes ?? {}
  const ambulance = state?.ambulance
  const markerNode = (originNode && nodes[originNode] ? originNode : state?.emergency?.node) ?? null
  const caseNode = state?.emergency?.node ?? null
  const isACO = routerType === 'aco'
  const lastAlert = state?.alerts?.[state.alerts.length - 1]

  return (
    <div className="panel flex min-h-0 flex-1 flex-col overflow-hidden">
      {/* Map Header */}
      <div className="flex shrink-0 items-center justify-between gap-2 border-b border-hair px-4 py-2.5">
        <div>
          <div className="text-[13.5px] font-semibold text-ink">
            Mansoura · University-Hospital District
          </div>
          <div className="label num" dir="ltr">
            {graph.nodes.length} nodes · {graph.edges.length} roads · seed {state?.seed ?? 42}
          </div>
        </div>
        {lastAlert && (
          <div className="max-w-[50%] truncate rounded-md border border-hair bg-paper px-2.5 py-1 text-[12px] text-muted"
            title={lastAlert.message}>
            <span className="font-semibold" style={{ color: '#B5500B' }}>{lastAlert.type}:</span>{' '}
            {lastAlert.message}
          </div>
        )}
      </div>

      {/* SVG Map Canvas + Floating Pheromone Toggle */}
      <div className="relative flex min-h-0 flex-1 items-center justify-center overflow-hidden bg-[#FCFAF6] p-2">
        {/* Pheromone Toggle Overlay (enabled only for ACO) */}
        <label
          title={isACO ? 'Show ACO pheromone trails' : 'Pheromone trails are only available when ACO is active'}
          className={`absolute right-3 top-3 z-10 inline-flex items-center gap-2 rounded-full border px-3 py-1 text-[12px] font-medium shadow-sm ${
            isACO
              ? 'cursor-pointer border-hair bg-surface text-ink'
              : 'cursor-not-allowed border-hair bg-paper text-muted opacity-60'
          }`}
        >
          <input
            type="checkbox"
            checked={isACO && showPheromone}
            disabled={!isACO}
            onChange={onTogglePheromone}
          />
          Pheromone
        </label>

        <svg viewBox="0 0 800 520" className="h-full max-h-full w-full" preserveAspectRatio="xMidYMid meet">
          {graph.edges.map((edge) => (
            <Road key={`${edge.u}-${edge.v}`} edge={edge} nodes={nodes} onClick={onRoadClick} />
          ))}

          {(graph.nodes ?? []).map((node) => (
            <g key={`pick-${node.id}`} className="node-pick" onClick={() => onSelectNode?.(node.id)}>
              <circle className="node-hit" cx={node.x} cy={node.y} r="8" fill="transparent" />
              <circle className="node-dot" cx={node.x} cy={node.y} r="2.2"
                fill={node.id === originNode ? PRIMARY : '#CFC9BC'} pointerEvents="none" />
              <title>{`${node.id}${node.nearest_landmark ? ` · ${node.nearest_landmark}` : ''}`}</title>
            </g>
          ))}

          {isACO && showPheromone && graph.edges.map((edge) => {
            const trail = graph.pheromone_map?.[`${edge.u}|${edge.v}`]
              ?? graph.pheromone_map?.[`${edge.v}|${edge.u}`] ?? 0
            const a = nodes[edge.u]
            const b = nodes[edge.v]
            if (!a || !b) return null
            return (
              <line key={`ph-${edge.u}-${edge.v}`} x1={a.x} y1={a.y} x2={b.x} y2={b.y}
                stroke={PRIMARY} strokeOpacity={0.08 + trail * 0.42}
                strokeWidth={1.2 + trail * 4} strokeLinecap="round" />
            )
          })}

          {(() => {
            const planned = routes.planned_hospital ?? []
            if (planned.length < 2) return null
            if (!pathIsOpen(planned, closedEdges(graph.edges))) return null
            return (
              <polyline points={pointsOf(planned, nodes)} fill="none"
                stroke={PRIMARY} strokeOpacity="0.4" strokeWidth="2"
                strokeDasharray="6 5" strokeLinejoin="round" strokeLinecap="round" />
            )
          })()}

          {(routes.dijkstra ?? []).length > 1 && (
            <polyline points={pointsOf(routes.dijkstra, nodes)} fill="none"
              stroke={ROAD_MUTED} strokeWidth="1.8" strokeDasharray="6 5" opacity="0.85" />
          )}

          {(routes.aco ?? []).length > 1 && (
            <polyline points={pointsOf(routes.aco, nodes)} fill="none"
              stroke={PRIMARY} strokeWidth="3.2" strokeLinejoin="round" strokeLinecap="round" />
          )}

          {/* Landmarks */}
          {Object.entries(landmarksByNode).map(([nodeId, landmark]) => {
            const node = nodes[nodeId]
            if (!node) return null
            return (
              <g key={landmark.id} className="node-pick" onClick={() => onSelectNode?.(nodeId)}>
                <circle className="node-hit" cx={node.x} cy={node.y} r="9" fill="transparent" />
                <circle className="node-dot" cx={node.x} cy={node.y} r="2.8" fill={ROAD_MUTED} />
                <text x={node.x} y={node.y + 15} textAnchor="middle" fontSize="9.5" fill="#6B675F">
                  {landmark.name_ar || landmark.name}
                </text>
              </g>
            )
          })}

          {/* Hospitals with consistent agent colors, P badge for H5, and H2/H3 offset */}
          {Object.entries(hospitalsByNode).map(([nodeId, hospital]) => {
            const node = nodes[nodeId]
            if (!node) return null
            const full = hospital.available_beds <= 0
            const color = full ? CRITICAL : hospitalColor(hospital.id)
            const off = HOSPITAL_LABEL_OFFSET[hospital.id] ?? {
              dx: 0, dy: -11, anchor: 'middle', bedDx: 0, bedDy: 17,
            }
            return (
              <g key={hospital.id} className="node-pick" onClick={() => onSelectNode?.(nodeId)}>
                <circle className="node-hit" cx={node.x} cy={node.y} r="11" fill="transparent" />
                <rect x={node.x - 6} y={node.y - 6} width="12" height="12" rx="2.5"
                  fill="#FFFFFF" stroke={color} strokeWidth="2.2" />
                {hospital.is_pediatric && (
                  <g pointerEvents="none">
                    <circle cx={node.x + 7} cy={node.y - 7} r="5" fill={color} />
                    <text x={node.x + 7} y={node.y - 4.2} textAnchor="middle"
                      fontSize="7" fontWeight="700" fill="#FFFFFF">P</text>
                  </g>
                )}
                <text x={node.x + off.dx} y={node.y + off.dy} textAnchor={off.anchor}
                  fontSize="10.5" fontWeight="700" fill={color}>
                  {hospital.id}
                </text>
                <text x={node.x + off.bedDx} y={node.y + off.bedDy} textAnchor={off.anchor}
                  fontSize="9" fill="#6B675F" className="num">
                  {hospital.available_beds}/{hospital.max_beds}
                </text>
              </g>
            )
          })}

          {caseNode && caseNode !== markerNode && nodes[caseNode] && (
            <circle cx={nodes[caseNode].x} cy={nodes[caseNode].y} r="6" fill="none"
              stroke={CRITICAL} strokeWidth="1.4" strokeDasharray="2 2" pointerEvents="none" />
          )}

          {markerNode && (
            <g pointerEvents="none">
              <rect x={nodes[markerNode].x - 6} y={nodes[markerNode].y - 6}
                width="12" height="12" fill="none" stroke={CRITICAL} strokeWidth="2"
                transform={`rotate(45 ${nodes[markerNode].x} ${nodes[markerNode].y})`} />
              <text x={nodes[markerNode].x + 12} y={nodes[markerNode].y - 8}
                fontSize="10" fontWeight="600" fill={CRITICAL}>
                {state?.triage ? state.triage.priority : 'Emergency'}
              </text>
            </g>
          )}

          {ambulance && (
            <circle cx={ambulance.position[0]} cy={ambulance.position[1]} r="7"
              fill={PRIMARY} stroke="#FFFFFF" strokeWidth="2.2" />
          )}
        </svg>
      </div>

      {/* Minimal Map Footer Legend */}
      <div className="flex shrink-0 flex-wrap items-center gap-x-4 gap-y-1 border-t border-hair px-4 py-2 text-[12px] text-muted">
        <span className="flex items-center gap-1.5">
          <span className="inline-block h-[3px] w-4 rounded" style={{ background: PRIMARY }} />
          Active route ({isACO ? 'ACO' : 'Dijkstra'})
        </span>
        <span className="flex items-center gap-1.5">
          <span className="inline-block h-[2px] w-4 border-t border-dashed" style={{ borderColor: ROAD_MUTED }} />
          Static baseline
        </span>
        <span className="flex items-center gap-1.5">
          <span className="inline-block h-[2px] w-4" style={{ background: CRITICAL }} />
          Closed road
        </span>
        <span className="flex items-center gap-1.5">
          <span className="inline-flex h-4 w-4 items-center justify-center rounded-full text-[9px] font-bold text-white"
            style={{ background: AGENT_COLORS.H5 }}>P</span>
          Pediatric (H5)
        </span>
        <span className="ml-auto hidden sm:inline">Click road to close/open · Click node to set scene</span>
      </div>
    </div>
  )
}
