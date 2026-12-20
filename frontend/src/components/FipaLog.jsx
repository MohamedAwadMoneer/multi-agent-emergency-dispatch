import { useState } from 'react'
import { agentBadge } from '../theme'

const PERF_STYLE = {
  CFP:     { color: '#0E5A57', bg: '#E8F1EF', border: '#B7D7D3' },
  QUERY:   { color: '#0E5A57', bg: '#E8F1EF', border: '#B7D7D3' },
  REQUEST: { color: '#6D4AAE', bg: '#F2EEFA', border: '#D7C9EE' },
  PROPOSE: { color: '#2F7D4F', bg: '#E6F4EA', border: '#B7DFC4' },
  AGREE:   { color: '#0E5A57', bg: '#E8F1EF', border: '#9CCAC4' },
  REFUSE:  { color: '#B42318', bg: '#FDECEA', border: '#F2B8B5' },
  INFORM:  { color: '#8A6100', bg: '#FBF3D9', border: '#E9D79B' },
}

function perfLabel(message) {
  if (message.performative === 'query' && message.content?.cfp) return 'CFP'
  return String(message.performative || '').toUpperCase()
}

function summarizeMessage(message) {
  const c = message.content ?? {}
  if (c.cfp) return `${c.specialty ?? ''} · ${c.priority ?? ''} · age ${c.age ?? '—'}`
  if (c.action === 'reserve_bed') return `U=${c.utility_score} · ETA ${c.eta_min} min`
  if (message.performative === 'propose') return `${c.available_beds} beds · ${c.specialty_match ? 'match' : 'general'}`
  if (message.performative === 'refuse') return c.reason === 'pediatric_facility_adult_case' ? 'مستشفى أطفال' : c.reason === 'capacity_full' ? 'لا أسرّة' : c.reason
  if (c.event === 'priority_override') return `${c.previous} → ${c.updated}`
  if (c.event === 'operator_confirmation') return `confirmed ${c.priority}`
  if (c.event === 'road_closed') return `closed ${c.edge?.join('-') ?? ''}`
  if (c.event === 'traffic_update') return `traffic ${c.traffic_level}x`
  if (c.event === 'capacity_full') return `${c.hospital_id} full`
  if (c.case) return `${c.case.specialty} · ${c.case.priority}`
  if (c.accepted) return 'accepted'
  return ''
}

function AgentPill({ name }) {
  const badge = agentBadge(name)
  return (
    <span
      title={badge.label}
      className="inline-flex items-center rounded px-1.5 py-0.5 text-[11px] font-bold text-white num"
      dir="ltr"
      style={{ background: badge.color }}
    >
      {badge.code}
    </span>
  )
}

export default function FipaLog({ messages }) {
  const [openIdx, setOpenIdx] = useState(null)
  const log = messages ?? []

  if (!log.length) {
    return <div className="text-[13px] text-muted">No FIPA ACL messages yet.</div>
  }

  let cfpCounter = 0

  return (
    <div className="space-y-2">
      {log.map((message, index) => {
        const isCfp = message.performative === 'query' && message.content?.cfp
        let dividerLabel = null
        if (isCfp) {
          cfpCounter += 1
          const round = message.content?.round ?? cfpCounter
          dividerLabel = round === 1
            ? 'Round 1 — Initial Contract Net'
            : `Round ${round} — Re-bid (${message.content?.reason ?? 're-open'})`
        }

        const pLabel = perfLabel(message)
        const pStyle = PERF_STYLE[pLabel] ?? PERF_STYLE.INFORM
        const summary = summarizeMessage(message)
        const isOpen = openIdx === index

        return (
          <div key={`${message.conversation_id}-${message.step}-${index}`}>
            {dividerLabel && (
              <div className="my-2.5 flex items-center gap-2">
                <div className="h-px flex-1 bg-hair" />
                <span className="label whitespace-nowrap text-[11.5px] font-semibold text-primary">
                  {dividerLabel}
                </span>
                <div className="h-px flex-1 bg-hair" />
              </div>
            )}

            <div className="rounded-md border border-hair bg-surface">
              <button
                type="button"
                className="flex w-full items-center justify-between gap-2 px-2.5 py-2 text-left hover:bg-[#FAF8F4]"
                onClick={() => setOpenIdx(isOpen ? null : index)}
              >
                <div className="flex min-w-0 items-center gap-1.5">
                  <AgentPill name={message.sender} />
                  <span className="text-[12px] text-muted">→</span>
                  <AgentPill name={message.receiver} />
                  <span
                    className="ml-1 rounded border px-1.5 py-0.5 text-[11px] font-semibold num"
                    dir="ltr"
                    style={{ color: pStyle.color, background: pStyle.bg, borderColor: pStyle.border }}
                  >
                    {pLabel}
                  </span>
                </div>
                <span className="label num shrink-0" dir="ltr">s{message.step}</span>
              </button>

              {summary && !isOpen && (
                <div className="px-2.5 pb-2 text-[12px] text-muted" dir="ltr">
                  {summary}
                </div>
              )}

              {isOpen && (
                <pre
                  dir="ltr"
                  className="mx-2.5 mb-2.5 max-h-56 overflow-auto rounded border border-hair bg-paper p-2 text-[11.5px] leading-relaxed text-ink"
                >
                  {JSON.stringify(message, null, 2)}
                </pre>
              )}
            </div>
          </div>
        )
      })}
    </div>
  )
}
