// trade-window/exercise.js
// What the ticket says about a swaption's exercise (ExerciseRecord.jsx). The rule itself is the API's
// (backend/settlement/exercise.py): GET /api/trade-events/exercise/{id} gives the dates, those that have come, and
// what the trade is read as.

// Whether pressing this would say what the record already says: the button is then not pressable.
export function alreadySaid({ exercise: x }, outcome, on = null) {
  return !!x?.recorded && x.outcome === outcome && (outcome !== 'EXERCISED' || !on || x.on === on)
}

// A booked swaption still open. Whether an exercise date has come is the API's answer.
export function canRecordExercise(trade) {
  return !!trade && String(trade.instrument_type || '').toUpperCase() === 'IR_SWAPTION' && ['PENDING', 'CONFIRMED'].includes(trade.status)
}

const amount = (x, ccy) => `${ccy} ${Math.abs(Math.round(x)).toLocaleString('en-US')}`

// [text, isFigure] parts: a figure is set in the mono face (docs/design.md, a figure in a sentence).
export function exerciseParts({ exercise: x, come = [], side, ccy = 'USD' }) {
  const who = side === 'SOLD' ? 'the buyer' : 'we'
  if (!x) return [['No exercise recorded on the dates that have come, the last ', false], [come.at(-1), true], [': still an option', false]]
  if (x.recorded) return x.outcome === 'EXERCISED'
    ? [[`Exercised by ${side === 'SOLD' ? 'the buyer' : 'us'} on `, false], [x.on, true], [': valued as the swap delivered', false]]
    : [['Lapsed on ', false], [x.on, true], [': nothing is outstanding', false]]
  if (x.worth_to_holder == null) return [['Exercise not recorded. No market is saved for ', false], [x.on, true], [', so it is treated as lapsed until you say', false]]
  const worth = x.worth_to_holder > 0
  return [['Exercise not recorded. On ', false], [x.on, true], [` the swap was worth ${worth ? '' : 'minus '}`, false], [amount(x.worth_to_holder, ccy), true],
    [` to the holder, so it is treated as ${worth ? 'exercised' : 'lapsed'} until you say what ${who} did`, false]]
}
