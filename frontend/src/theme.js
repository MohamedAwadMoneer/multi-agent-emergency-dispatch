// Shared color tokens for agents, priorities, and performatives across Map, BDI, and FIPA.

export const PRIORITY_STYLE = {
  CRITICAL: { color: '#B42318', bg: '#FDECEA', border: '#F2B8B5', label: 'CRITICAL' },
  HIGH:     { color: '#B5500B', bg: '#FEF0E2', border: '#F4CEAA', label: 'HIGH' },
  MEDIUM:   { color: '#8A6100', bg: '#FBF3D9', border: '#E9D79B', label: 'MEDIUM' },
  LOW:      { color: '#2F7D4F', bg: '#E6F4EA', border: '#B7DFC4', label: 'LOW' },
}

export const AGENT_COLORS = {
  AMB: '#0E5A57',
  TRI: '#6D4AAE',
  TRF: '#A23B72',
  OP:  '#3B4252',
  H1:  '#2B6CB0',
  H2:  '#4C51BF',
  H3:  '#566F1B',
  H4:  '#8A5A2B',
  H5:  '#0B7A9B',
  ALL: '#6B675F',
}

export function agentBadge(rawName) {
  if (!rawName) return { code: '?', color: '#6B675F', label: '—' }
  const s = String(rawName)
  if (s === 'Ambulance_1' || s.startsWith('Ambulance')) return { code: 'AMB', color: AGENT_COLORS.AMB, label: s }
  if (s === 'TriageAgent' || s.startsWith('Triage')) return { code: 'TRI', color: AGENT_COLORS.TRI, label: s }
  if (s === 'TrafficAgent' || s.startsWith('Traffic')) return { code: 'TRF', color: AGENT_COLORS.TRF, label: s }
  if (s === 'Operator') return { code: 'OP', color: AGENT_COLORS.OP, label: s }
  if (s === 'ALL_HOSPITALS') return { code: 'ALL', color: AGENT_COLORS.ALL, label: 'All Hospitals' }
  const match = s.match(/(H[1-5])/)
  if (match) {
    const code = match[1]
    return { code, color: AGENT_COLORS[code] ?? '#6B675F', label: s }
  }
  return { code: s.slice(0, 3).toUpperCase(), color: '#6B675F', label: s }
}

export function hospitalColor(hospitalId) {
  return AGENT_COLORS[hospitalId] ?? '#0E5A57'
}
