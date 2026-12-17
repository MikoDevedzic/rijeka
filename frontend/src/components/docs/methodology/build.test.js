// The methodology's pages are the LaTeX source's, and the evidence beside them the model inventory's: this test
// runs the builder and holds the committed file to what the two sources give today. When it fails, the source or
// the inventory moved on: run `npm run methodology` in frontend/ and commit the file with the change.
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { build } from '../../../../scripts/build-methodology.mjs'

const HERE = path.dirname(fileURLToPath(import.meta.url))
const committed = JSON.parse(fs.readFileSync(path.resolve(HERE, 'methodology.json'), 'utf8'))
const built = build()

describe('the methodology in the app', () => {
  it('is made from the source as it stands: run `npm run methodology` after changing the .tex or the inventory', () => {
    expect(committed.source).toBe(built.source)
    expect(JSON.stringify(committed)).toBe(JSON.stringify(built))
  })
  it('has the document\'s nineteen sections, numbered as the PDF numbers them, each with text', () => {
    expect(built.sections.map(s => s.n)).toEqual(Array.from({ length: 19 }, (_, i) => String(i + 1)))
    for (const s of built.sections) expect(s.blocks.length, `§${s.n}`).toBeGreaterThan(0)
    expect(built.sections[9].title).toBe('The XVA waterfall')
    expect(built.sections[16].blocks.filter(b => b.t === 'h3').map(b => b.n)).toEqual(['17.1', '17.2', '17.3', '17.4', '17.5'])
  })
  it('numbers the displays as the PDF does, and leaves no LaTeX on the page', () => {
    const text = JSON.stringify(built.sections)
    // read off the PDF (v1.12, §12 again at v1.13, and all of them again at v1.14, whose new display in §9.2 is (12) and
    // moves every later one up by one): the waterfall's four lines are (15) to (18), wrong-way risk (19) and (20), the
    // parity forward of §12 is (21) and the forward beyond the last quote (22)
    const tags = (sec) => built.sections[sec - 1].blocks.filter(b => b.t === 'eq').flatMap(b => [...b.html.matchAll(/<span class="mord">\(<\/span><span class="mord"><span class="mord">(\d+)<\/span>/g)].map(m => Number(m[1])))
    // v1.15: three displays in the new §9.3 (the day's vol, a chain's two levels, the step on the clock) are (13) to
    // (15) and move every later one up by three
    expect(tags(9)).toContain(12)                    // v1.14: the bridge in logs
    expect(tags(9)).toEqual(expect.arrayContaining([13, 14, 15]))
    // v1.31: the first-to-default display in §10 is (22) and moves every later one up by one (read off the PDF: §10 is
    // (18) to (24), wrong-way risk now (23) and (24); §12 is (25) to (31))
    // v1.43: two displays in §9 (the variance of a period's growth on the paths, the caplet on it) move every later
    // one up by two (read off the PDF: §10 is (20) to (26), §12 is (27) to (33))
    // v1.46: two displays in §9 (a step's vol from the surface, the option on a path) move every later one up by two
    // (read off the PDF: §10 is (22) to (28), §12 is (29) to (35))
    // v1.53: one display in §6 (a caplet's option time) moves every later one up by one (read off the PDF: §10 is (23)
    // to (29), §12 is (30) to (36))
    // v1.54: two displays in §7 (a bond at a state, a Bermudan between two dates) move every later one up by two
    // v1.56: one display in §9 (a step's interest with the rate's move) moves every later number by one
    // v1.55: one display opening §10 (the hazard of a CDS) moves every later one up by one (read off the PDF)
    expect(tags(10)).toEqual([26, 27, 28, 29, 30, 31, 32, 33])
    expect(tags(12)).toEqual([34, 35, 36, 37, 38, 39, 40])
    // prose with the maths taken out: no backslash command, no stray brace or dollar
    // the text with each formula taken out whole (a formula's own spans nest: counted, not guessed)
    const strip = (h) => {
      let out = '', i = 0
      for (;;) {
        const a = h.indexOf('<span class="katex">', i)
        if (a < 0) return out + h.slice(i)
        out += h.slice(i, a) + ' '
        let depth = 0, k = a
        const tag = /<(\/?)span\b[^>]*>/g; tag.lastIndex = a
        for (let m; (m = tag.exec(h));) { depth += m[1] ? -1 : 1; k = tag.lastIndex; if (!depth) break }
        i = k
      }
    }
    // every piece of text the page shows: paragraphs, list items, table cells, headings, the history, the references
    const all = []
    const walk = (x) => { if (typeof x === 'string') all.push(x); else if (Array.isArray(x)) x.forEach(walk); else if (x && typeof x === 'object') for (const [k, v] of Object.entries(x)) { if (k !== 't' && k !== 'id' && k !== 'n' && k !== 'evidence') walk(v) } }
    walk(built.sections); walk(built.history); walk(built.references); walk(built.howto)
    expect(all.length).toBeGreaterThan(600)
    for (const h of all) {
      if (h.includes('class="katex-display"')) continue          // a display is all maths
      const prose = strip(h).replace(/<code>[\s\S]*?<\/code>/g, ' ').replace(/<[^>]+>/g, ' ')
      expect(prose, prose.slice(0, 80)).not.toMatch(/\\[A-Za-z]+|[{}]/)          // (a dollar sign is the document's own: "$3 on a $10m"; an unclosed one stops the build)
    }
    // a reference in the text is a link with an address
    expect(JSON.stringify(built.sections)).toMatch(/<a href=\\"\/methodology\/13\\" data-sec=\\"s13\\">/)
    expect(text).not.toContain('??')
  })
  it('puts every row of the model inventory beside a section the document has', () => {
    const rows = built.sections.reduce((n, s) => n + s.evidence.length, 0)
    const inventory = fs.readFileSync(path.resolve(HERE, '../../../../../docs/model_inventory.md'), 'utf8').split('\n').filter(l => l.startsWith('| ') && !l.startsWith('| Model |')).length
    expect(rows).toBe(inventory)
    for (const s of built.sections) for (const r of s.evidence) expect(typeof r.ok).toBe('boolean')
  })
})
