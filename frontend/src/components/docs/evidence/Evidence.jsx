// EVIDENCE: what stands behind each figure, by product and by measure, and the cards that state a claim with its
// level of evidence. The data is written by the backend (python -m scripts.build_evidence) from evidence/cards.py
// and evidence/coverage.json and committed beside this page: the hosted API does not run the checks.
// The page is open to everyone, with no account (App.jsx): its content comes from no API, and what it shows is in the
// repository.
import { useRef, useState } from 'react'
import '../Docs.css'
import './Evidence.css'
import data from './evidence.json'
import { KIND_LABEL, KIND_ORDER, LEVEL_LABEL, MEASURE_SHORT, METHODOLOGY_PDF, REPO, cellOf, countByKind, fileName, fileUrl, figure, named } from './evidence-data'

const cls = (k) => k.toLowerCase().replace(/_/g, '-')

function List({ title, items, none }) {
  return (
    <div className="ev-list">
      <h4>{title}</h4>
      {items.length ? <ul>{items.map((s, i) => <li key={i}>{s}</li>)}</ul> : <p className="ev-none">{none}</p>}
    </div>
  )
}

// the files a claim rests on, each opened where anyone can read it
function Files({ title, files }) {
  if (!files?.length) return null
  return (
    <p className="ev-meta ev-files">{title}{files.map(f => <a key={f} href={fileUrl(f)} target="_blank" rel="noopener noreferrer" title={f}>{fileName(f)} ↗</a>)}</p>
  )
}

// What writing the evidence down has found: what was believed, what was so, what it was worth, what changed.
function Finding({ finding, rows, onOpen }) {
  return (
    <section className="ev-finding" data-finding={finding.id}>
      <h4>FOUND BY THIS WORK · {finding.found}</h4>
      <h2>{finding.title}</h2>
      <div className="ev-finding-text">
        <div><h4>WHAT WE BELIEVED</h4><p>{finding.believed}</p></div>
        <div><h4>WHAT WAS SO</h4><p>{finding.found_that}</p></div>
        <div><h4>WHAT CHANGED</h4><p>{finding.changed}</p><p>{finding.then}</p></div>
      </div>
      <table className="ev-table ev-was">
        <thead><tr><th>CASE</th><th className="r">WAS</th><th className="r">IS</th><th className="r">CHANGE</th></tr></thead>
        <tbody>
          {rows.map(r => (
            <tr key={r.case}>
              <td>{r.case}</td>
              <td className="r ev-fig" data-label="WAS">{r.was.toLocaleString('en-US')}</td>
              <td className="r ev-fig" data-label="IS">{r.is.toLocaleString('en-US')}</td>
              <td className="r ev-fig" data-label="CHANGE">{figure(r.change_pct)}%</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="ev-meta">Source: {finding.source}</p>
      <Files title="Open the code and its tests: " files={finding.files} />
      <button type="button" className="doc-btn rj-btn ev-more" onClick={onOpen}>SEE WHAT CHECKS A CAP NOW</button>
    </section>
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
                      <td className="r ev-fig" data-label="DIFFERENCE">{figure(m.difference)}</td><td className="r ev-fig" data-label="TOLERANCE">{figure(m.tolerance)}</td><td data-label="UNIT">{m.unit}</td>
                      <td className={m.passed ? 'ev-ok' : 'ev-bad'} data-label="RESULT">{m.passed ? 'WITHIN' : 'OUTSIDE'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
      <Files title="Open: " files={card.files} />
      <p className="ev-meta">{card.product} · <a href={METHODOLOGY_PDF} target="_blank" rel="noopener noreferrer">methodology §{card.methodology} (PDF) ↗</a></p>
    </article>
  )
}

export default function Evidence() {
  const [at, setAt] = useState({ product: 'irs', measure: 'npv' })
  const cell = cellOf(at.product, at.measure)
  const counts = countByKind()
  const name = (list, id) => list.find(x => x.id === id)?.name
  const cards = (cell?.cards || []).map(id => data.cards.find(c => c.id === id)).filter(Boolean)
  const detail = useRef(null)
  // choosing a cell shows its evidence below the matrix: where that is off the screen (a phone), go to it
  const open = (product, measure) => {
    setAt({ product, measure })
    requestAnimationFrame(() => {
      const el = detail.current
      if (el && el.getBoundingClientRect().top > window.innerHeight * 0.6) el.scrollIntoView({ block: 'start', behavior: 'smooth' })
    })
  }
  return (
    <div className="doc ev">
      <header className="doc-head">
        <h1>EVIDENCE</h1>
        <p className="ev-lead">Every figure Rijeka computes, and what has checked it: an independent implementation, a workbook anyone can open,
           a hand calculation, a machine-checked proof, or nothing yet. The cells with nothing are shown too.</p>
      </header>

      {data.findings.map(f => <Finding key={f.id} finding={f} rows={data.found[f.id] || []} onOpen={() => open(f.product, 'npv')} />)}

      <section className="ev-legend" aria-label="Kinds of evidence">
        {KIND_ORDER.map(k => (
          <div key={k} className={`ev-kind ${cls(k)}`}>
            <span className="ev-count">{counts[k]}</span>
            <div><span className="ev-kind-name">{KIND_LABEL[k]}</span><p>{data.kinds[k]}</p></div>
          </div>
        ))}
      </section>

      <p className="ev-how"><b>Press a cell</b> to see what stands behind that figure and what does not. <b>Not covered</b> means nothing independent of
         the engine has checked that figure for that product: those cells are the work still to do. A kind is not a grade: a benchmarked figure may be
         benchmarked on one case in one currency, and <b>in part</b> marks a cell whose evidence reaches only part of the figure.</p>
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
                              aria-label={`${p.name}, ${m.name}: ${KIND_LABEL[c.kind].toLowerCase()}${c.in_part ? ', in part' : ''}`} onClick={() => open(p.id, m.id)}>
                        <span className="ev-m" aria-hidden="true">{MEASURE_SHORT[m.id]}</span><span className="ev-word">{KIND_LABEL[c.kind]}{c.in_part ? <span className="ev-part">IN PART</span> : null}</span>{c.cards.length > 0 && <span className="ev-dot" title={`${c.cards.length} card${c.cards.length > 1 ? 's' : ''}`} />}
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
        <section className="ev-detail" aria-live="polite" ref={detail}>
          <h2>{name(data.products, cell.product)} · {name(data.measures, cell.measure)} <span className={`ev-level ${cls(cell.kind)}`}>{KIND_LABEL[cell.kind]}{cell.in_part ? ' · IN PART' : ''}</span></h2>
          {cell.in_part && <p className="ev-partly">In part: {cell.in_part}</p>}
          <div className="ev-lists">
            <List title="COMPARED WITH AN INDEPENDENT IMPLEMENTATION" items={cell.reference} none="Nothing." />
            <List title="RECOMPUTED IN A WORKBOOK" items={cell.replication} none="Nothing." />
            <List title="HELD TO A HAND CALCULATION" items={cell.by_hand} none="Nothing." />
          </div>
          <Files title="Open the tests named here: " files={cell.files} />
          <div className="ev-limits"><h4>WHAT THE EVIDENCE DOES NOT COVER</h4><p>{cell.limits}</p></div>
          {cards.length > 0 && <div className="ev-cards">{cards.map(c => <Card key={c.id} card={c} />)}</div>}
        </section>
      )}

      <section className="ev-all">
        <h2>THE CARDS</h2>
        <p className="ev-note">A card states one claim, the level of its evidence, the run of its check and what it does not show. A card is held until
           the tolerances its check is judged by have been accepted by the project's maintainer. The four levels are different in kind, not steps of one ladder.</p>
        <div className="ev-levels">{Object.entries(data.levels).map(([k, v]) => <div key={k}><span className={`ev-level ${cls(k)}`}>{LEVEL_LABEL[k]}</span><p>{v}</p></div>)}</div>
        <div className="ev-cards">{data.cards.map(c => <Card key={c.id} card={c} />)}</div>
      </section>
      <footer className="doc-foot">
        The checks are run with the developer requirements (QuantLib is not on the hosted service) and their figures are committed with this page.
        Everything here can be run again from the <a href={REPO} target="_blank" rel="noopener noreferrer">repository ↗</a>: the checks
        with <code>python -m scripts.build_evidence</code>, the proofs with <code>lake build</code> in <a href={`${REPO}/tree/main/proofs`} target="_blank" rel="noopener noreferrer">proofs/ ↗</a>.
        The formulas are in the <a href={METHODOLOGY_PDF} target="_blank" rel="noopener noreferrer">methodology (PDF) ↗</a>.
      </footer>
    </div>
  )
}
