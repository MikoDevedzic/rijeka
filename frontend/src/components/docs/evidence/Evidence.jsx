// EVIDENCE: what stands behind each figure, by product and by measure, and the cards that state a claim with its
// level of evidence. The data is written by the backend (python -m scripts.build_evidence) from evidence/cards.py
// and evidence/coverage.json and committed beside this page: the hosted API does not run the checks.
import { useState } from 'react'
import '../Docs.css'
import './Evidence.css'
import data from './evidence.json'
import { KIND_LABEL, KIND_ORDER, LEVEL_LABEL, cellOf, countByKind, figure, named } from './evidence-data'

const cls = (k) => k.toLowerCase().replace(/_/g, '-')

function List({ title, items, none }) {
  return (
    <div className="ev-list">
      <h4>{title}</h4>
      {items.length ? <ul>{items.map((s, i) => <li key={i}>{s}</li>)}</ul> : <p className="ev-none">{none}</p>}
    </div>
  )
}

function Card({ card }) {
  const run = data.runs[card.id] || {}
  const [open, setOpen] = useState(false)
  const worst = named(run.measurements)
  return (
    <article className={`ev-card ${cls(card.level)}`} data-card={card.id}>
      <header>
        <span className={`ev-level ${cls(card.level)}`}>{LEVEL_LABEL[card.level]}</span>
        <span className={`ev-state ${run.state === 'READY' ? 'ready' : 'held'}`}>{run.state === 'READY' ? 'READY' : 'HELD'}</span>
      </header>
      <p className="ev-claim">{card.claim}</p>
      {run.state !== 'READY' && <p className="ev-held">Held, not shown outside this page: {(run.held_for || []).join('; ')}.</p>}
      {run.measured != null && (
        <p className="ev-run">
          <b>{run.within}</b> of <b>{run.measured}</b> measurements within tolerance{run.reference ? <> against {run.reference}</> : null}, run {run.ran_at} (UTC) on {run.version}.
          {worst && <> {worst.passed ? 'Nearest its tolerance' : 'Outside its tolerance'}: <span className="ev-fig">{figure(worst.difference)}</span> {worst.unit} (tolerance <span className="ev-fig">{figure(worst.tolerance)}</span>).</>}
        </p>
      )}
      {card.check?.basis?.length > 0 && (
        <div className="ev-proof ev-basis">
          <h4>WHERE THE TOLERANCES COME FROM</h4>
          {card.check.basis.map((b, i) => (
            <div key={i} className="ev-basis-one">
              {b.metrics.length > 0 && <p className="ev-meta">{b.metrics.join(' · ')}</p>}
              <p>{b.rule}</p>
              <p>{b.measured}</p>
              <p className="ev-meta">Source: {b.source}</p>
            </div>
          ))}
          {card.check.tolerances_signed && (
            <p className="ev-signed">Accepted by {card.check.tolerances_signed.by} on {card.check.tolerances_signed.on}{card.check.tolerances_signed.note ? ` (${card.check.tolerances_signed.note})` : ''}.</p>
          )}
        </div>
      )}
      {card.proof && (
        <div className="ev-proof">
          <h4>THE PROOF</h4>
          <p>{card.proof.statement}</p>
          <p className="ev-meta">{card.proof.theorem} · {card.proof.checker} · <a href={`https://github.com/MikoDevedzic/rijeka/blob/${card.proof.commit}/${card.proof.source}`} target="_blank" rel="noopener noreferrer">{card.proof.source} ↗</a></p>
          <h4>HOW THE CODE IS TIED TO IT</h4>
          <p>{card.proof.bridge}</p>
        </div>
      )}
      {card.rationale && <div className="ev-proof"><h4>WHY THIS CHOICE</h4><p>{card.rationale}</p></div>}
      <div className="ev-limits">
        <h4>WHAT THIS DOES NOT SHOW</h4>
        <ul>{card.does_not_show.map((s, i) => <li key={i}>{s}</li>)}</ul>
      </div>
      {run.measurements?.length > 0 && (
        <>
          <button type="button" className="doc-btn rj-btn ev-more" onClick={() => setOpen(o => !o)} aria-expanded={open}>{open ? 'HIDE' : 'SHOW'} THE {run.measured} MEASUREMENTS</button>
          {open && (
            <div className="ev-table-wrap">
              <table className="ev-table">
                <thead><tr><th>CASE</th><th>WHAT IS MEASURED</th><th className="r">DIFFERENCE</th><th className="r">TOLERANCE</th><th>UNIT</th><th>RESULT</th></tr></thead>
                <tbody>
                  {run.measurements.map((m, i) => (
                    <tr key={i}>
                      <td>{m.case}</td><td>{m.metric}{m.kind === 'convention' ? ' (a stated difference of convention, bounded)' : ''}{m.note ? <span className="ev-rownote">{m.note}</span> : null}</td>
                      <td className="r ev-fig">{figure(m.difference)}</td><td className="r ev-fig">{figure(m.tolerance)}</td><td>{m.unit}</td>
                      <td className={m.passed ? 'ev-ok' : 'ev-bad'}>{m.passed ? 'WITHIN' : 'OUTSIDE'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
      <p className="ev-meta">{card.product} · {card.module} · methodology §{card.methodology}</p>
    </article>
  )
}

export default function Evidence() {
  const [at, setAt] = useState({ product: 'irs', measure: 'npv' })
  const cell = cellOf(at.product, at.measure)
  const counts = countByKind()
  const name = (list, id) => list.find(x => x.id === id)?.name
  const cards = (cell?.cards || []).map(id => data.cards.find(c => c.id === id)).filter(Boolean)
  return (
    <div className="doc ev">
      <header className="doc-head">
        <h1>EVIDENCE</h1>
        <p>What stands behind each figure, by product and by measure. A cell says what kind of evidence exists, lists it, and says what it does
           not cover. <b>Not covered</b> means nothing independent of the engine has checked that figure for that product: those cells are the
           work still to do, and they are shown for that reason. A kind is not a grade: a benchmarked figure may be benchmarked on one case in one currency,
           and <b>in part</b> marks a cell whose evidence reaches only part of the figure. Open a cell before relying on its word.</p>
      </header>

      <section className="ev-legend" aria-label="Kinds of evidence">
        {KIND_ORDER.map(k => (
          <div key={k} className={`ev-kind ${cls(k)}`}>
            <span className="ev-count">{counts[k]}</span>
            <div><span className="ev-kind-name">{KIND_LABEL[k]}</span><p>{data.kinds[k]}</p></div>
          </div>
        ))}
      </section>

      <div className="ev-table-wrap">
        <table className="ev-matrix">
          <thead><tr><th />{data.measures.map(m => <th key={m.id} scope="col">{m.name.toUpperCase()}</th>)}</tr></thead>
          <tbody>
            {data.products.map(p => (
              <tr key={p.id}>
                <th scope="row">{p.name}</th>
                {data.measures.map(m => {
                  const c = cellOf(p.id, m.id)
                  const on = at.product === p.id && at.measure === m.id
                  return (
                    <td key={m.id}>
                      <button type="button" className={`ev-cell rj-press ${cls(c.kind)}${on ? ' on' : ''}`} aria-pressed={on}
                              aria-label={`${p.name}, ${m.name}: ${KIND_LABEL[c.kind].toLowerCase()}${c.in_part ? ', in part' : ''}`} onClick={() => setAt({ product: p.id, measure: m.id })}>
                        <span className="ev-word">{KIND_LABEL[c.kind]}{c.in_part ? <span className="ev-part">IN PART</span> : null}</span>{c.cards.length > 0 && <span className="ev-dot" title={`${c.cards.length} card${c.cards.length > 1 ? 's' : ''}`} />}
                      </button>
                    </td>
                  )
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {cell && (
        <section className="ev-detail" aria-live="polite">
          <h2>{name(data.products, cell.product)} · {name(data.measures, cell.measure)} <span className={`ev-level ${cls(cell.kind)}`}>{KIND_LABEL[cell.kind]}{cell.in_part ? ' · IN PART' : ''}</span></h2>
          {cell.in_part && <p className="ev-partly">In part: {cell.in_part}</p>}
          <div className="ev-lists">
            <List title="COMPARED WITH AN INDEPENDENT IMPLEMENTATION" items={cell.reference} none="Nothing." />
            <List title="RECOMPUTED IN A WORKBOOK" items={cell.replication} none="Nothing." />
            <List title="HELD TO A HAND CALCULATION" items={cell.by_hand} none="Nothing." />
          </div>
          <div className="ev-limits"><h4>WHAT THE EVIDENCE DOES NOT COVER</h4><p>{cell.limits}</p></div>
          {cards.length > 0 && <div className="ev-cards">{cards.map(c => <Card key={c.id} card={c} />)}</div>}
        </section>
      )}

      <section className="ev-all">
        <h2>THE CARDS</h2>
        <p className="ev-note">A card states one claim, the level of its evidence, the run of its check and what it does not show. A card is held until
           the tolerances its check is judged by have been accepted by the project's owner. The four levels are different in kind, not steps of one ladder.</p>
        <div className="ev-levels">{Object.entries(data.levels).map(([k, v]) => <div key={k}><span className={`ev-level ${cls(k)}`}>{LEVEL_LABEL[k]}</span><p>{v}</p></div>)}</div>
        <div className="ev-cards">{data.cards.map(c => <Card key={c.id} card={c} />)}</div>
      </section>
      <footer className="doc-foot">The checks are run with the developer requirements (QuantLib is not on the hosted service) and their figures are committed with this page. The proofs are in <code>proofs/</code>.</footer>
    </div>
  )
}
