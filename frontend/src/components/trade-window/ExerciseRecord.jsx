// trade-window/ExerciseRecord.jsx
// EXERCISE, on the CONFIRM tab of a booked swaption that has reached an exercise date: what the trade is read as and
// on whose word, and the desk's record of what happened. Until something is recorded the API reads the market of the
// last exercise date. The rule is the API's (backend/settlement/exercise.py); the helpers are in exercise.js.
import { useEffect, useState } from 'react'
import { exerciseState } from './booking'
import { alreadySaid, canRecordExercise, exerciseParts } from './exercise'

export default function ExerciseRecord({ trade, busy = false, error = '', onSubmit }) {
  const [state, setState] = useState(null)
  const [readErr, setReadErr] = useState('')
  const [on, setOn] = useState('')
  const id = canRecordExercise(trade) && onSubmit ? trade.id : null
  // 'Not Found' is an API older than this page, which has no exercise record: no line then, as before there was one
  useEffect(() => {
    if (!id) return
    let live = true
    exerciseState(id).then(s => { if (live) { setState(s); setOn(s.exercise?.on || s.come?.at(-1) || '') } })
      .catch(e => { if (live && e?.message !== 'Not Found') setReadErr(e?.message || 'The exercise dates could not be read') })
    return () => { live = false }
  }, [id])
  if (!id) return null
  if (readErr) return <div className="tbw-error" data-testid="exercise-error" style={{ marginTop: 12 }}>{readErr}</div>
  if (!state?.come?.length) return null          // no exercise date has come: nothing to say yet
  const x = state.exercise, ended = state.come.length === state.dates.length
  return (
    <div data-testid="exercise-record" style={{ marginTop: 12, maxWidth: 520 }}>
      <div className="tbw-lbl">EXERCISE</div>
      <div className="tbw-mut" data-testid="exercise-line" style={{ color: x?.recorded ? 'var(--text)' : undefined, marginBottom: 10, lineHeight: 1.5 }}>
        {exerciseParts(state).map(([s, figure], i) => figure ? <span key={i} className="tbw-mono">{s}</span> : s)}
      </div>
      <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'flex-end' }}>
        {state.dates.length > 1 && (
          <label>
            <div className="tbw-lbl">EXERCISED ON</div>
            <select className="tbw-mono" data-testid="exercise-date" value={on} disabled={busy} onChange={e => setOn(e.target.value)}>
              {state.come.map(d => <option key={d} value={d}>{d}</option>)}
            </select>
          </label>
        )}
        <button className="tbw-btn" data-testid="exercise-exercised" disabled={busy || alreadySaid(state, 'EXERCISED', on)} onClick={() => onSubmit({ outcome: 'EXERCISED', on: on || null })}>EXERCISED</button>
        {ended && <button className="tbw-btn" data-testid="exercise-lapsed" disabled={busy || alreadySaid(state, 'LAPSED')} onClick={() => onSubmit({ outcome: 'LAPSED' })}>LAPSED</button>}
        {x?.recorded && <button className="tbw-btn" data-testid="exercise-clear" disabled={busy} onClick={() => onSubmit({ outcome: null })}>TAKE THE RECORD OFF</button>}
      </div>
      {error && <div className="tbw-error" data-testid="exercise-error" style={{ marginTop: 8 }}>{error}</div>}
    </div>
  )
}
