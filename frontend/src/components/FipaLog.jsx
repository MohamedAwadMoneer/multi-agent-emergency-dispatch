import { useState } from 'react'

const BORDER = {
  query: '#0E5A57',
  request: '#6B675F',
  propose: '#2F6B4F',
  refuse: '#A62B1F',
  agree: '#0E5A57',
  inform: '#B25E09',
}

export default function FipaLog({ messages }) {
  const [open, setOpen] = useState(null)
  const log = [...(messages ?? [])].reverse()
  const total = log.length

  if (!log.length) return <div className="text-[12.5px] text-muted">No messages yet.</div>

  return (
    <div className="space-y-1.5">
      {log.map((message, index) => {
        const id = `${message.conversation_id}-${message.step}-${index}`
        const color = BORDER[message.performative] ?? '#6B675F'
        return (
          <div key={id} className="rounded border border-hair bg-surface"
            style={{ borderLeft: `3px solid ${color}` }}>
            <button className="w-full px-3 py-2 text-left" onClick={() => setOpen(open === id ? null : id)}>
              <div className="flex items-baseline justify-between">
                <span className="text-[11.5px] font-medium" style={{ color }}>{message.performative}</span>
                <span className="label num">#{total - index} · step {message.step}</span>
              </div>
              <div className="mt-0.5 text-[11.5px] text-muted">
                {message.sender} → {message.receiver}
              </div>
            </button>
            {open === id && (
              <pre className="mx-3 mb-2 max-h-56 overflow-auto rounded bg-paper p-2 text-[10.5px] leading-relaxed text-ink">
{JSON.stringify(message, null, 2)}
              </pre>
            )}
          </div>
        )
      })}
    </div>
  )
}
