import { useMemo } from 'react'

const ROAD = '#D8D3C8'
const ROAD_MUTED = '#A8A29A'
const PRIMARY = '#0E5A57'
const CRITICAL = '#A62B1F'

const roadStyle = (level, closed) => {
  if (closed) return { stroke: CRITICAL, width: 2.2, dash: '5 4' }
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
  (ids ?? []).filter((id) => nodes[id])
    .map((id) => `${nodes[id].x},${nodes[id].y}`).join(' ')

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
        d={d} fill="none" stroke={style.stroke} strokeWidth={style.width}
        strokeDasharray={style.dash ?? undefined} strokeLinecap="round"
        className="cursor-pointer"
        onClick={() => onClick?.(edge)}
      >
        <title>{`${edge.u}-${edge.v} · ${edge.road_class ?? ''} · ${edge.traffic_level.toFixed(2)}x${edge.is_closed ? ' · closed' : ''}`}</title>
      </path>
      {edge.is_closed && mid && (
        <g pointerEvents="none">
          <rect x={mid[0] - 4} y={mid[1] - 4} width="8" height="8"
            fill="#FFFFFF" stroke={CRITICAL} strokeWidth="1.6"
            transform={`rotate(45 ${mid[0]} ${mid[1]})`} />
        </g>
      )}
    </g>
  )
}

export default function MansouraMap({ state, originNode, onSelectNode,
                                     showPheromone, showGhost, onRoadClick }) {
  const graph = state?.graph
  const nodes = useMemo(() => {
    const map = {}
    for (const node of graph?.nodes ?? []) map[node.id] = node
    return map
  }, [graph])

  if (!graph) return <div className="panel p-6 text-sm text-muted">Loading the map…</div>

  const hospitalsByNode = {}
  for (const hospital of graph.hospitals ?? []) hospitalsByNode[hospital.node] = hospital
  const landmarksByNode = {}
  for (const landmark of graph.landmarks ?? []) landmarksByNode[landmark.node] = landmark

  const routes = state?.routes ?? {}
  const ambulance = state?.ambulance
  // The selection is the source of truth; the backend copy is only a fallback
  // for a state loaded before the graph arrived.
  const markerNode = (originNode && nodes[originNode] ? originNode : state?.emergency?.node) ?? null
  // The node of the case already dispatched, kept visible if the operator has
  // since picked a different point for the next one.
  const caseNode = state?.emergency?.node ?? null

  return (
    <div className="panel p-0">
      <div className="flex items-baseline justify-between border-b border-hair px-4 py-2.5">
        <div>
          <div className="text-[13px] font-medium">Mansoura · university-hospital district</div>
          <div className="label">المنصورة · {graph.nodes.length} nodes · {graph.edges.length} roads</div>
        </div>
        <div className="label num">
          {state?.scenario_info?.name ?? 'custom'} · seed {state?.seed}
        </div>
      </div>

      <div className="bg-[#FCFAF6] px-2 pt-1">
        <svg viewBox="0 0 800 520" className="h-auto w-full">
          {graph.edges.map((edge) => (
            <Road key={`${edge.u}-${edge.v}`} edge={edge} nodes={nodes} onClick={onRoadClick} />
          ))}

          {(graph.nodes ?? []).map((node) => (
            <g key={`pick-${node.id}`} className="node-pick"
              onClick={() => onSelectNode?.(node.id)}>
              <circle className="node-hit" cx={node.x} cy={node.y} r="8" fill="transparent" />
              <circle className="node-dot" cx={node.x} cy={node.y} r="2.1"
                fill={node.id === originNode ? PRIMARY : '#CFC9BC'} pointerEvents="none" />
              <title>{`${node.id}${node.nearest_landmark ? ` · ${node.nearest_landmark}` : ''}`}</title>
            </g>
          ))}

          {showPheromone && graph.edges.map((edge) => {
            const trail = graph.pheromone_map?.[`${edge.u}|${edge.v}`]
              ?? graph.pheromone_map?.[`${edge.v}|${edge.u}`] ?? 0
            const a = nodes[edge.u]
            const b = nodes[edge.v]
            if (!a || !b) return null
            return (
              <line key={`ph-${edge.u}-${edge.v}`} x1={a.x} y1={a.y} x2={b.x} y2={b.y}
                stroke={PRIMARY} strokeOpacity={0.05 + trail * 0.35}
                strokeWidth={1 + trail * 4} strokeLinecap="round" />
            )
          })}

          {showGhost && (routes.aco_old ?? []).length > 1 && (
            <polyline points={pointsOf(routes.aco_old, nodes)} fill="none"
              stroke={ROAD_MUTED} strokeWidth="1.6" strokeDasharray="4 5" />
          )}

          {(() => {
            const planned = routes.planned_hospital ?? []
            if (planned.length < 2) return null
            if (!pathIsOpen(planned, closedEdges(graph.edges))) return null
            return (
              <polyline points={pointsOf(planned, nodes)} fill="none"
                stroke={PRIMARY} strokeOpacity="0.38" strokeWidth="1.8"
                strokeDasharray="6 5" strokeLinejoin="round" strokeLinecap="round">
                <title>planned leg to the chosen hospital</title>
              </polyline>
            )
          })()}

          {(routes.dijkstra ?? []).length > 1 && (
            <polyline points={pointsOf(routes.dijkstra, nodes)} fill="none"
              stroke={ROAD_MUTED} strokeWidth="1.8" strokeDasharray="6 5" opacity="0.9" />
          )}

          {(routes.aco ?? []).length > 1 && (
            <polyline points={pointsOf(routes.aco, nodes)} fill="none"
              stroke={PRIMARY} strokeWidth="3" strokeLinejoin="round" strokeLinecap="round" />
          )}

          {Object.entries(landmarksByNode).map(([nodeId, landmark]) => {
            const node = nodes[nodeId]
            if (!node) return null
            return (
              <g key={landmark.id} className="node-pick"
                onClick={() => onSelectNode?.(nodeId)}>
                <circle className="node-hit" cx={node.x} cy={node.y} r="9" fill="transparent" />
                <circle className="node-dot" cx={node.x} cy={node.y} r="2.6" fill={ROAD_MUTED} />
                <text x={node.x} y={node.y + 15} textAnchor="middle" fontSize="8.5" fill="#6B675F">
                  {landmark.name_ar || landmark.name}
                </text>
              </g>
            )
          })}

          {Object.entries(hospitalsByNode).map(([nodeId, hospital]) => {
            const node = nodes[nodeId]
            if (!node) return null
            const full = hospital.available_beds <= 0
            const stroke = full ? CRITICAL : hospital.is_pediatric ? '#5B4B8A' : PRIMARY
            return (
              <g key={hospital.id} className="node-pick"
                onClick={() => onSelectNode?.(nodeId)}>
                <circle className="node-hit" cx={node.x} cy={node.y} r="10" fill="transparent" />
                <rect x={node.x - 5} y={node.y - 5} width="10" height="10" rx="2"
                  fill="#FFFFFF" stroke={stroke} strokeWidth="1.8" />
                <text x={node.x} y={node.y - 10} textAnchor="middle" fontSize="9.5"
                  fontWeight="600" fill={stroke}>{hospital.id}</text>
                <text x={node.x} y={node.y + 16} textAnchor="middle" fontSize="8.5" fill="#6B675F"
                  className="num">{hospital.available_beds}/{hospital.max_beds}</text>
              </g>
            )
          })}

          {caseNode && caseNode !== markerNode && nodes[caseNode] && (
            <g pointerEvents="none">
              <circle cx={nodes[caseNode].x} cy={nodes[caseNode].y} r="5.5" fill="none"
                stroke={CRITICAL} strokeWidth="1.2" strokeDasharray="2 2" opacity="0.85" />
              <title>{`dispatched case · ${caseNode}`}</title>
            </g>
          )}

          {markerNode && (
            <g pointerEvents="none">
              <rect x={nodes[markerNode].x - 6} y={nodes[markerNode].y - 6}
                width="12" height="12" fill="none" stroke={CRITICAL} strokeWidth="1.8"
                transform={`rotate(45 ${nodes[markerNode].x} ${nodes[markerNode].y})`} />
              <text x={nodes[markerNode].x + 12} y={nodes[markerNode].y - 8}
                fontSize="9" fill={CRITICAL}>
                {state?.triage ? state.triage.priority : 'emergency point'}
              </text>
            </g>
          )}

          {ambulance && (
            <circle cx={ambulance.position[0]} cy={ambulance.position[1]} r="6.5"
              fill={PRIMARY} stroke="#FFFFFF" strokeWidth="2" />
          )}
        </svg>
      </div>

      <div className="flex flex-wrap items-center gap-x-5 gap-y-1 border-t border-hair px-4 py-2 text-[11px] text-muted">
        <span className="flex items-center gap-1.5"><span className="inline-block h-[2px] w-4" style={{ background: ROAD }} /> road</span>
        <span className="flex items-center gap-1.5"><span className="inline-block h-[2px] w-4" style={{ background: '#C9BBA6' }} /> congested</span>
        <span className="flex items-center gap-1.5"><span className="inline-block h-[2px] w-4" style={{ background: CRITICAL }} /> closed</span>
        <span className="flex items-center gap-1.5"><span className="inline-block h-[3px] w-4" style={{ background: PRIMARY }} /> ACO route (current leg)</span>
        <span className="flex items-center gap-1.5">
          <span className="inline-block h-[2px] w-4 border-t border-dashed" style={{ borderColor: PRIMARY, opacity: 0.5 }} /> planned leg to hospital
        </span>
        <span className="flex items-center gap-1.5"><span className="inline-block h-[2px] w-4 border-t border-dashed" style={{ borderColor: ROAD_MUTED }} /> Dijkstra</span>
        <span className="flex items-center gap-1.5"><span className="inline-block h-2 w-2 border" style={{ borderColor: '#5B4B8A' }} /> pediatric</span>
        <span className="ml-auto">Click any node to set the emergency point</span>
      </div>

      <p className="border-t border-hair px-4 py-2 text-[10.5px] leading-relaxed text-muted">
        Map data © OpenStreetMap contributors, ODbL 1.0. Bed counts, specialties and
        wait times are curated simulation data, not live hospital feeds.
      </p>
    </div>
  )
}
