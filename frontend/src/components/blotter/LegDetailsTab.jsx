import { useState, useEffect, useRef } from 'react'
import { atRest, plain } from './schedule-format'
import { guestStopsHere } from '../../store/useGuestStore'
import { parseNumber } from '../trade-window/fx-ticket'

const API = import.meta.env?.VITE_API_URL || 'http://localhost:8000'

const CCY_CURVE = {
  USD:'USD_SOFR', EUR:'EUR_ESTR', GBP:'GBP_SONIA',
  JPY:'JPY_TONAR', CHF:'CHF_SARON', AUD:'AUD_AONIA', CAD:'CAD_CORRA',
}
const INDEX_CURVE = {
  'SOFR':'USD_SOFR','TERM SOFR 3M':'USD_TSOFR_3M','EFFR':'USD_EFFR',
  'ESTR':'EUR_ESTR','EURIBOR 3M':'EUR_EURIBOR_3M','EURIBOR 6M':'EUR_EURIBOR_6M',
  'SONIA':'GBP_SONIA','TONAR':'JPY_TONAR','SARON':'CHF_SARON',
  'AONIA':'AUD_AONIA','BBSW 3M':'AUD_BBSW_3M','CORRA':'CAD_CORRA',
}
const INDEX_PAY_LAG = { SOFR:2, ESTR:2, SONIA:0, TONAR:2, SARON:2, AONIA:0, CORRA:1 }

const BG_BLACK='000000', BG_PANEL='0C0C0C', BG_PANEL2='141414', BG_HDR='050505'
const TEAL='00D4A8', RED='FF6B6B', AMBER='F5C842', WHITE='F0F0F0', MUTED='666666', DIM='444444', BORDER_C='1E1E1E'

const C = {
  accent:'var(--accent)', red:'var(--red)', blue:'var(--blue)',
  amber:'var(--amber)', panel:'var(--panel)', panel2:'var(--border)',
  border:'var(--border)', text:'var(--text-hi)', muted:'var(--text-dim)', dim:'var(--text-mute)',
}

const S = {
  root:{ flex:1, overflowY:'auto', padding:'12px 16px', display:'flex', flexDirection:'column', gap:'10px', fontFamily:'var(--sans)' },
  banner:{ display:'flex', alignItems:'center', flexWrap:'wrap', gap:'10px', rowGap:'4px', background:C.panel, border:'1px solid '+C.border, borderRadius:'3px', padding:'7px 14px' },
  structLbl:{ fontSize:'12px', color:C.muted, letterSpacing:'0.08em' },
  structVal:{ fontSize:'13px', color:C.accent, fontFamily:'var(--mono)', fontWeight:600 },
  // the schedule's terms in words: the interface face in the text colour (brass is not a typed value's: docs/design.md)
  schedVal:{ fontSize:'12px', color:C.text, letterSpacing:'0.04em' },
  zcWrap:{ marginLeft:'auto', display:'flex', alignItems:'center', gap:'6px', cursor:'pointer', fontSize:'12px', color:C.muted, letterSpacing:'0.07em' },
  zcBox:(on)=>({ width:'13px', height:'13px', border:'1px solid '+(on?C.accent:'var(--border-hi)'), borderRadius:'2px', background:on?'rgba(217,178,92,0.15)':'transparent', display:'flex', alignItems:'center', justifyContent:'center', fontSize: '12px', color:C.accent }),
  grid:{ display:'grid', gridTemplateColumns:'1fr 1fr', gap:'10px' },
  panel:{ background:C.panel, border:'1px solid '+C.border, borderRadius:'3px', padding:'10px 12px', display:'flex', flexDirection:'column', gap:'8px' },
  panelHdr:{ display:'flex', alignItems:'center', gap:'8px', fontSize: '12px', letterSpacing:'0.1em', color:C.muted, fontWeight:600 },
  badge:(pay)=>({ fontSize:'12px', letterSpacing:'0.07em', fontWeight:600, padding:'2px 8px', borderRadius:'2px', background:pay?'rgba(240,130,140,0.12)':'rgba(217,178,92,0.12)', color:pay?C.red:C.accent, border:'1px solid '+(pay?'rgba(240,130,140,0.3)':'rgba(217,178,92,0.3)') }),
  divider:{ height:'1px', background:'var(--border)' },
  secTitle:{ fontSize: '12px', color:C.accent, letterSpacing:'0.08em', fontWeight:600 },
  secHint:{ fontSize:'12px', color:C.dim, marginTop:'2px', marginBottom:'4px' },
  toolbar:{ display:'flex', alignItems:'center', gap:'6px', marginBottom:'4px' },
  toolBtn:(color)=>({ fontSize:'12px', color:color||C.accent, background:color?`rgba(${color===C.red?'240,130,140':color===C.blue?'143,193,230':color===C.amber?'233,151,90':'217,178,92'},0.08)`:'rgba(217,178,92,0.08)', border:`1px solid ${color?`rgba(${color===C.red?'224,80,64':color===C.blue?'74,158,255':color===C.amber?'245,200,66':'0,212,168'},0.25)`:'rgba(217,178,92,0.2)'}`, borderRadius:'2px', padding:'3px 10px', cursor:'pointer', fontFamily:'var(--sans)', letterSpacing:'0.04em' }),
  tbl:{ width:'100%', borderCollapse:'collapse', tableLayout:'fixed' },
  th:{ fontSize:'12px', color:C.dim, letterSpacing:'0.07em', padding:'4px 4px', textAlign:'left', borderBottom:'1px solid '+C.border, fontWeight:400, whiteSpace:'nowrap' },   // a header on two lines pushes its leg's rows below the other leg's
  td:{ padding:'2px 3px', borderBottom:'1px solid var(--border)' },
  cell:{ fontSize: '12px', fontFamily:'var(--mono)', background:C.panel2, border:'1px solid '+C.border, borderRadius:'2px', padding:'3px 5px', width:'100%', boxSizing:'border-box', outline:'none', color:C.text, WebkitAppearance:'none', MozAppearance:'textfield', appearance:'textfield' },
  cellRo:{ fontSize: '12px', fontFamily:'var(--mono)', background:'var(--bg)', border:'1px solid var(--border)', borderRadius:'2px', padding:'3px 5px', width:'100%', boxSizing:'border-box', color:C.muted, userSelect:'none' },
  cellAmber:{ fontSize: '12px', fontFamily:'var(--mono)', background:'rgba(233,151,90,0.06)', border:'1px solid rgba(233,151,90,0.4)', borderRadius:'2px', padding:'3px 5px', width:'100%', boxSizing:'border-box', outline:'none', color:C.amber, WebkitAppearance:'none', MozAppearance:'textfield', appearance:'textfield' },
  del:{ background:'none', border:'none', color:C.red, cursor:'pointer', fontSize:'12px', padding:'0 4px', opacity:0.6 },
  loading:{ fontSize: '12px', color:C.muted, fontStyle:'italic', padding:'8px 2px' },
  emptyRow:{ fontSize:'12px', color:C.dim, fontStyle:'italic', padding:'5px 2px' },
  hintBox:{ fontSize:'12px', color:C.muted, lineHeight:1.6, background:'var(--bg)', border:'1px solid var(--border)', borderRadius:'2px', padding:'6px 9px', marginTop:'4px' },
  coming:{ fontSize:'12px', color:C.dim, border:'1px dashed '+C.border, borderRadius:'2px', padding:'8px', textAlign:'center', letterSpacing:'0.05em' },
  dropZone:(active)=>({ border:'1px dashed '+(active?C.accent:'var(--text-mute)'), borderRadius:'3px', padding:'10px', textAlign:'center', fontSize:'12px', color:active?C.accent:C.dim, background:active?'rgba(217,178,92,0.04)':'transparent', transition:'all 0.15s', cursor:'pointer', letterSpacing:'0.05em' }),
}

// One cell of a period schedule. What is kept is always a plain number as text ("10000000", "3.5"). While it is
// typed in, the field holds the typing itself, read by the ticket's one parser (fx-ticket.js parseNumber): grouping
// commas are understood, a comma used as a decimal ("3,5") is refused and marked, never read as 35. A refused
// typing changes nothing, and leaving the field puts back the figure that is kept.
function EditCell({ value, original, onChange, placeholder='', kind='rate', label, locked=false }) {
  const [typing, setTyping] = useState(null)                 // the text being typed, or null at rest
  const changed = original !== undefined && String(value) !== String(original)
  const refused = typing != null && parseNumber(typing, { signed: true }).state === 'invalid'
  const take = (text) => {
    setTyping(text)
    const p = parseNumber(text, { signed: true })
    if (p.state === 'ok') onChange(String(p.value))
    else if (p.state === 'empty') onChange('')
  }
  return <input type='text' inputMode='decimal' disabled={locked} aria-label={label} aria-invalid={refused || undefined} placeholder={placeholder}
    title={refused ? 'Not a number as the ticket reads one: digits, one point, commas only between thousands' : undefined}
    style={refused ? { ...S.cellAmber, borderColor:'var(--down)', color:'var(--down)' } : changed ? S.cellAmber : S.cell}
    value={typing != null ? typing : atRest(value, kind)} onFocus={()=>setTyping(String(value ?? ''))} onBlur={()=>setTyping(null)}
    onChange={e=>take(e.target.value)} />
}

function parsePaste(text, isFloat=false) {
  return text.trim().split('\n').map(line => {
    const cols = line.split('\t').map(c=>c.trim())
    return isFloat
      ? { period_start:cols[0]||'', period_end:cols[1]||'', payment_date:cols[2]||'', notional:plain(cols[3]), spread_bps:plain(cols[4]||'0'), orig_notional:plain(cols[3]), orig_spread_bps:plain(cols[4]||'0') }
      : { period_start:cols[0]||'', period_end:cols[1]||'', payment_date:cols[2]||'', notional:plain(cols[3]), rate:plain(cols[4]||'0'), orig_notional:plain(cols[3]), orig_rate:plain(cols[4]||'0') }
  }).filter(r=>r.period_start)
}

async function loadExcelJS() {
  const m = await import('exceljs')      // bundled by Vite: nothing is fetched from a CDN at runtime
  return m.default || m
}

async function exportToExcel(fixedRows, floatRows, tradeRef='TRADE', dir='PAY', floatDir='RECEIVE', ccy='USD', index='SOFR') {
  if (guestStopsHere('excel')) return          // the workbook is an account's (store/useGuestStore)
  const ExcelJS = await loadExcelJS()
  const wb = new ExcelJS.Workbook()
  wb.creator = 'Rijeka'; wb.created = new Date()
  const exportDate = new Date().toISOString().slice(0,19).replace('T',' ')
  const border = { top:{style:'thin',color:{argb:'FF'+BORDER_C}}, bottom:{style:'thin',color:{argb:'FF'+BORDER_C}}, left:{style:'thin',color:{argb:'FF'+BORDER_C}}, right:{style:'thin',color:{argb:'FF'+BORDER_C}} }
  const fill = hex=>({ type:'pattern', pattern:'solid', fgColor:{argb:'FF'+hex} })
  const font = (hex,opts={})=>({ name:opts.mono?'Courier New':'Calibri', size:opts.size||9, bold:opts.bold||false, color:{argb:'FF'+hex} })

  const buildSheet = (wb, sheetName, colDefs, dataRows, meta) => {
    const ws = wb.addWorksheet(sheetName, { properties:{tabColor:{argb:'FF00D4A8'}}, views:[{state:'frozen',ySplit:6}] })
    ws.columns = colDefs.map(c=>({width:c.width}))
    const logoRow = ws.addRow([]); logoRow.height=22
    const lc=logoRow.getCell(1); lc.value='RIJEKA'; lc.font=font(TEAL,{mono:true,size:13,bold:true}); lc.fill=fill(BG_BLACK); lc.border=border
    const lb=logoRow.getCell(2); lb.value=meta.label; lb.font=font(MUTED); lb.fill=fill(BG_BLACK); lb.border=border
    for(let i=3;i<=26;i++){const c=logoRow.getCell(i);c.fill=fill(BG_BLACK);c.border=border}
    const metaData=[['TRADE REF',tradeRef,BG_PANEL],['EXPORTED',exportDate,BG_PANEL2],['DIRECTION',meta.direction,BG_PANEL]]
    metaData.forEach(([lbl,val,bg])=>{
      const row=ws.addRow([]); row.height=14
      const lc=row.getCell(1); lc.value=lbl; lc.font=font(MUTED); lc.fill=fill(bg); lc.border=border
      const vc=row.getCell(2); vc.value=val; vc.font=font(WHITE,{mono:true}); vc.fill=fill(bg); vc.border=border
      for(let i=3;i<=26;i++){const c=row.getCell(i);c.fill=fill(bg);c.border=border}
    })
    const spacer=ws.addRow([]); spacer.height=6
    for(let i=1;i<=26;i++){const c=spacer.getCell(i);c.fill=fill(BG_BLACK);c.border=border}
    const hdrRow=ws.addRow(colDefs.map(c=>c.label)); hdrRow.height=16
    colDefs.forEach((col,i)=>{ const c=hdrRow.getCell(i+1); c.font=font(TEAL,{bold:true}); c.fill=fill(BG_HDR); c.border=border; c.alignment={horizontal:col.align||'left',vertical:'middle'} })
    for(let i=colDefs.length+1;i<=26;i++){const c=hdrRow.getCell(i);c.fill=fill(BG_HDR);c.border=border}
    ws.autoFilter={from:{row:6,column:1},to:{row:6,column:colDefs.length}}
    dataRows.forEach((rowData,ri)=>{
      const bg=ri%2===0?BG_PANEL:BG_PANEL2
      const row=ws.addRow([]); row.height=14
      rowData.forEach((cell,ci)=>{ const c=row.getCell(ci+1); c.value=cell.v; c.font=font(cell.color||WHITE,{mono:cell.mono!==false}); c.fill=fill(bg); c.border=border; c.alignment={horizontal:colDefs[ci].align||'left',vertical:'middle'}; if(cell.fmt)c.numFmt=cell.fmt })
      for(let i=rowData.length+1;i<=26;i++){const c=row.getCell(i);c.fill=fill(bg);c.border=border}
    })
    const footer=ws.addRow([]); footer.height=12
    const fc=footer.getCell(1); fc.value='Generated by Rijeka, the open derivatives desk. rijeka.app'; fc.font=font(DIM,{size:8}); fc.fill=fill(BG_BLACK); fc.border=border
    for(let i=2;i<=26;i++){const c=footer.getCell(i);c.fill=fill(BG_BLACK);c.border=border}
  }

  const fixedCols=[{label:'ACCRUAL START',width:14},{label:'ACCRUAL END',width:14},{label:'PAY DATE',width:14},{label:'NOTIONAL',width:16,align:'right'},{label:'COUPON %',width:12,align:'right'},{label:'DIRECTION',width:12}]
  const fixedData=fixedRows.map(r=>[{v:r.period_start},{v:r.period_end},{v:r.payment_date},{v:parseFloat(r.notional)||0,fmt:'#,##0',align:'right',color:dir==='PAY'?RED:TEAL},{v:parseFloat(r.rate)||0,fmt:'0.000000',align:'right',color:String(r.rate)!==String(r.orig_rate)?AMBER:WHITE},{v:dir==='PAY'?'PAY':'RECEIVE',color:dir==='PAY'?RED:TEAL}])
  buildSheet(wb,'FIXED LEG',fixedCols,fixedData,{label:'FIXED LEG '+ccy+' '+(dir==='PAY'?'PAY FIXED':'RECEIVE FIXED'),direction:(dir==='PAY'?'PAY FIXED':'RECEIVE FIXED')+' '+ccy})

  const floatCols=[{label:'ACCRUAL START',width:14},{label:'ACCRUAL END',width:14},{label:'PAY DATE',width:14},{label:'NOTIONAL',width:16,align:'right'},{label:'INDEX',width:12},{label:'SPREAD BP',width:12,align:'right'},{label:'DIRECTION',width:12}]
  const floatData=floatRows.map(r=>[{v:r.period_start},{v:r.period_end},{v:r.payment_date},{v:parseFloat(r.notional)||0,fmt:'#,##0',align:'right',color:floatDir==='PAY'?RED:TEAL},{v:index,color:TEAL},{v:parseFloat(r.spread_bps)||0,fmt:'0.00',align:'right',color:String(r.spread_bps)!==String(r.orig_spread_bps)?AMBER:WHITE},{v:floatDir==='PAY'?'PAY':'RECEIVE',color:floatDir==='PAY'?RED:TEAL}])
  buildSheet(wb,'FLOAT LEG',floatCols,floatData,{label:'FLOAT LEG '+ccy+' '+index,direction:(floatDir==='PAY'?'PAY FLOAT':'RECEIVE FLOAT')+' '+ccy+' '+index})

  const buf=await wb.xlsx.writeBuffer()
  const blob=new Blob([buf],{type:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'})
  const url=URL.createObjectURL(blob); const a=document.createElement('a'); a.href=url; a.download='rijeka_'+tradeRef+'_schedule.xlsx'; a.click(); URL.revokeObjectURL(url)
}

// A cell's plain value: rich text and hyperlinks as text, formulas as their result, dates as YYYY-MM-DD.
function cellValue(c) {
  const v = c.value
  if (v === null || v === undefined) return v
  if (v instanceof Date) return v.toISOString().slice(0, 10)
  if (typeof v === 'object') {
    if (Array.isArray(v.richText)) return v.richText.map(t => t.text).join('')
    if ('result' in v) return v.result
    if ('text' in v) return v.text
    return String(v)
  }
  return v
}

// First row as headers, the rows below as objects keyed by them (the shape SheetJS's
// sheet_to_json gave); empty rows and empty cells are skipped.
function sheetToJson(ws) {
  if (!ws) return []
  const headers = [], out = []
  ws.eachRow((row, n) => {
    if (n === 1) { row.eachCell((c, i) => { headers[i] = String(cellValue(c) ?? '') }); return }
    const o = {}; let any = false
    row.eachCell((c, i) => { const k = headers[i]; if (!k) return; o[k] = cellValue(c); any = true })
    if (any) out.push(o)
  })
  return out
}

// Parsed with ExcelJS (already bundled for the export) rather than SheetJS: the npm
// registry's SheetJS stops at 0.18.5, which carries two unfixed advisories.
async function parseExcelFile(file) {
  const ExcelJS = await loadExcelJS()
  const wb = new ExcelJS.Workbook()
  await wb.xlsx.load(await file.arrayBuffer())
  return { fixed: sheetToJson(wb.getWorksheet('Fixed Leg')), float: sheetToJson(wb.getWorksheet('Float Leg')) }
}

function deriveSchedules(fixedRows, floatRows) {
  return {
    rateSchedule: fixedRows
      .filter(r => r.period_start && String(r.rate) !== String(r.orig_rate) && !isNaN(parseFloat(r.rate)))
      .map(r => ({ date: r.period_start, rate: String(parseFloat(r.rate)) })),
    notionalSchedule: fixedRows
      .filter(r => r.period_start && String(r.notional) !== String(r.orig_notional) && !isNaN(parseFloat(r.notional)))
      .map(r => ({ date: r.period_start, notional: String(parseFloat(r.notional)) })),
    spreadSchedule: floatRows
      .filter(r => r.period_start && String(r.spread_bps) !== String(r.orig_spread_bps) && !isNaN(parseFloat(r.spread_bps)))
      .map(r => ({ date: r.period_start, spread_bps: String(parseFloat(r.spread_bps)) })),
  }
}

export default function LegDetailsTab({
  locked = false,          // a booked trade: every cell, button and drop that changes a schedule is off (REFRESH too: it rebuilds the rows from the terms); EXPORT stays
  struct, dir, floatDir, ccy, index,
  effDate, matDate, valDate,
  notionalRef, rateRef, spreadRef, parRate,
  fixedPayFreq, fixedDc, fixedBdc,
  floatPayFreq, floatDc, floatBdc, floatResetFreq,
  // each leg's calendar and the schedule's own terms: until 0.68.0 this tab asked for its periods without them, so
  // a leg on London, or on two centres, listed New York's payment dates here while the ticket priced its own
  fixedCal = null, floatCal = null,
  scheduleTerms = null, scheduleWords = null,
  zcToggle, setZcToggle,
  setRateSchedule,
  setNotionalSchedule,
  setSpreadSchedule,
  deriveStructLabel, getSession,
  scheduleRef,
  index2, floatDc2, floatPayFreq2, floatResetFreq2,
  inst,
  feeSchedule, setFeeSchedule,
  feeAmount, feeAmountType, feeSettleDate,
  exerciseType,
  // Sprint 12 — CAPPED_FLOATER / FLOORED_FLOATER
  capStrikeSchedule = [], setCapStrikeSchedule = () => {},
  floorStrikeSchedule = [], setFloorStrikeSchedule = () => {},
  capFloorDirection = 'SELL', setCapFloorDirection = () => {},
}) {
  const [fixedRows,  setFixedRows]  = useState([])
  const [floatRows,  setFloatRows]  = useState([])
  const [loading,    setLoading]    = useState(false)
  const [loadErr,    setLoadErr]    = useState('')
  const [dropFixed,  setDropFixed]  = useState(false)
  const [dropFloat,  setDropFloat]  = useState(false)
  const fileInputRef = useRef(null)
  const fileTarget   = useRef(null)
  const prevKey      = useRef('')

  const structLabel = deriveStructLabel ? deriveStructLabel() : struct
  const sched = scheduleTerms || {}
  const schedKey = [sched.stub_type, sched.accrual_bdc, sched.roll_convention].join('/')

  useEffect(() => {
    const rateVal = parRate || parseFloat(rateRef?.current?.value || '0')
    const key = [effDate,matDate,ccy,index,fixedPayFreq,fixedDc,floatPayFreq,floatDc,floatResetFreq,String(rateVal),
                 fixedBdc,floatBdc,fixedCal,floatCal,schedKey].join('|')
    if (!effDate || !matDate) return
    if (!rateVal || rateVal === 0) return
    if (key === prevKey.current) return
    prevKey.current = key
    loadSchedule()
  }, [effDate, matDate, ccy, index, fixedPayFreq, fixedDc, floatPayFreq, floatDc, floatResetFreq, parRate,
      fixedBdc, floatBdc, fixedCal, floatCal, schedKey])

  // Synchronously update scheduleRef + async update parent state for display
  useEffect(() => {
    const schedules = deriveSchedules(fixedRows, floatRows)
    if (scheduleRef) scheduleRef.current = schedules
    setRateSchedule(schedules.rateSchedule)
    setNotionalSchedule(schedules.notionalSchedule)
    setSpreadSchedule(schedules.spreadSchedule)
  }, [fixedRows, floatRows])

  const loadSchedule = async () => {
    if (!effDate || !matDate) return
    setLoading(true); setLoadErr('')
    try {
      const session = await getSession()
      if (!session) { setLoadErr('Not authenticated'); return }
      const h = { Authorization:'Bearer '+session.access_token, 'Content-Type':'application/json' }
      const curveId    = CCY_CURVE[ccy] || 'USD_SOFR'
      const forecastId = INDEX_CURVE[index] || curveId
      const isOIS      = struct === 'OIS'
      const payLag     = INDEX_PAY_LAG[index] != null ? INDEX_PAY_LAG[index] : 2
      const notional   = parseFloat((notionalRef?.current?.value||'10000000').replace(/,/g,''))||10000000
      const rateRaw    = rateRef?.current?.value || (parRate ? String(parRate) : '0')
      const fixedRate  = parseFloat(rateRaw)/100
      const spread     = parseFloat(spreadRef?.current?.value||'0')/10000
      const legs = struct === 'BASIS' ? [
        // BASIS SWAP: two float legs with different indices
        { leg_ref:'FLOAT-1', leg_seq:1, leg_type:'FLOAT', direction:dir, currency:ccy, notional,
          effective_date:effDate, maturity_date:matDate, day_count:floatDc, payment_frequency:floatPayFreq,
          reset_frequency:floatResetFreq, bdc:floatBdc, payment_calendar:floatCal||null, ...sched, payment_lag:payLag,
          fixed_rate:0, spread:0, leverage:1.0,
          discount_curve_id:curveId, forecast_curve_id:curveId, ois_compounding:null },
        { leg_ref:'FLOAT-2', leg_seq:2, leg_type:'FLOAT', direction:dir==='PAY'?'RECEIVE':'PAY', currency:ccy, notional,
          effective_date:effDate, maturity_date:matDate,
          day_count:(floatDc2||floatDc), payment_frequency:(floatPayFreq2||floatPayFreq),
          reset_frequency:(floatResetFreq2||floatResetFreq), bdc:floatBdc, payment_calendar:floatCal||null, ...sched, payment_lag:payLag,
          fixed_rate:0, spread, leverage:1.0,
          discount_curve_id:curveId, forecast_curve_id:INDEX_CURVE[index2||'EFFR']||curveId, ois_compounding:null },
      ] : [
        { leg_ref:'FIXED-1', leg_seq:1, leg_type:zcToggle?'ZERO_COUPON':'FIXED', direction:dir, currency:ccy, notional, effective_date:effDate, maturity_date:matDate, day_count:fixedDc, payment_frequency:zcToggle?'ZERO_COUPON':fixedPayFreq, bdc:fixedBdc, payment_calendar:fixedCal||null, ...sched, payment_lag:payLag, fixed_rate:fixedRate, discount_curve_id:curveId, forecast_curve_id:null, ois_compounding:null },
        { leg_ref:'FLOAT-1', leg_seq:2, leg_type:'FLOAT', direction:dir==='PAY'?'RECEIVE':'PAY', currency:ccy, notional, effective_date:effDate, maturity_date:matDate, day_count:floatDc, payment_frequency:floatPayFreq, reset_frequency:isOIS?'DAILY':floatResetFreq, bdc:floatBdc, payment_calendar:floatCal||null, ...sched, payment_lag:payLag, fixed_rate:0, spread, leverage:1.0, discount_curve_id:curveId, forecast_curve_id:forecastId, ois_compounding:isOIS?'COMPOUNDING':null },
      ]
      const res = await fetch(API+'/price/preview', { method:'POST', headers:h, body:JSON.stringify({legs, valuation_date:valDate||new Date().toISOString().slice(0,10), curves:[{curve_id:curveId,quotes:[]}]}) })
      if (!res.ok) { setLoadErr('Price the trade first to load schedule.'); return }
      const data = await res.json()
      const fixedLeg = struct === 'BASIS'
        ? data.legs?.find(l=>l.leg_ref==='FLOAT-1')
        : data.legs?.find(l=>l.leg_type==='FIXED'||l.leg_type==='ZERO_COUPON')
      const floatLeg = struct === 'BASIS'
        ? data.legs?.find(l=>l.leg_ref==='FLOAT-2')
        : data.legs?.find(l=>l.leg_type==='FLOAT')
      if (fixedLeg?.cashflows) {
        setFixedRows(fixedLeg.cashflows.map(cf=>({ period_start:cf.period_start, period_end:cf.period_end, payment_date:cf.payment_date, notional:String(Math.round(cf.notional||notional)), rate:String((cf.rate*100).toFixed(8)), orig_notional:String(Math.round(cf.notional||notional)), orig_rate:String((cf.rate*100).toFixed(8)) })))
      }
      if (floatLeg?.cashflows) {
        setFloatRows(floatLeg.cashflows.map(cf=>({ period_start:cf.period_start, period_end:cf.period_end, payment_date:cf.payment_date, notional:String(Math.round(cf.notional||notional)), spread_bps:'0', orig_notional:String(Math.round(cf.notional||notional)), orig_spread_bps:'0' })))
      }
    } catch(e) { setLoadErr('Error: '+e.message) }
    finally { setLoading(false) }
  }

  const updateFixed = (i,k,v) => setFixedRows(p=>p.map((r,j)=>j===i?{...r,[k]:v}:r))
  const updateFloat = (i,k,v) => setFloatRows(p=>p.map((r,j)=>j===i?{...r,[k]:v}:r))

  const handlePasteFixed = async () => { try { const text=await navigator.clipboard.readText(); const rows=parsePaste(text,false); if(rows.length)setFixedRows(rows) } catch { /* ignore: clipboard unavailable or denied */ } }
  const handlePasteFloat = async () => { try { const text=await navigator.clipboard.readText(); const rows=parsePaste(text,true); if(rows.length)setFloatRows(rows) } catch { /* ignore: clipboard unavailable or denied */ } }
  const handleExport = () => exportToExcel(fixedRows, floatRows, 'TRADE', dir, floatDir, ccy, index)
  const handleFileImport = async (file) => {
    if (!file) return
    try {
      const {fixed,float} = await parseExcelFile(file)
      if (fixed.length) setFixedRows(fixed.map(r=>({ period_start:r['ACCRUAL START']||'', period_end:r['ACCRUAL END']||'', payment_date:r['PAY DATE']||'', notional:plain(r['NOTIONAL']||''), rate:plain(r['COUPON %']||'0'), orig_notional:plain(r['NOTIONAL']||''), orig_rate:plain(r['COUPON %']||'0') })))
      if (float.length) setFloatRows(float.map(r=>({ period_start:r['ACCRUAL START']||'', period_end:r['ACCRUAL END']||'', payment_date:r['PAY DATE']||'', notional:plain(r['NOTIONAL']||''), spread_bps:plain(r['SPREAD BP']||'0'), orig_notional:plain(r['NOTIONAL']||''), orig_spread_bps:plain(r['SPREAD BP']||'0') })))
    } catch(e) { alert('Import failed: '+e.message) }
  }
  const handleDrop = async (e, isFloat) => { e.preventDefault(); isFloat?setDropFloat(false):setDropFixed(false); if (locked) return; const file=e.dataTransfer.files[0]; if(file)await handleFileImport(file) }   // a booked schedule takes no file, dropped or chosen

  const forceReload = () => { prevKey.current=''; loadSchedule() }

  // Reset overrides: reload schedule from par (clears all amber cells)
  const resetFixed = () => { prevKey.current=''; loadSchedule() }
  const resetFloat = () => { prevKey.current=''; loadSchedule() }

  const hasFixedOverrides = fixedRows.some(r=>String(r.notional)!==String(r.orig_notional)||String(r.rate)!==String(r.orig_rate))
  const hasFloatOverrides = floatRows.some(r=>String(r.spread_bps)!==String(r.orig_spread_bps)||String(r.notional)!==String(r.orig_notional))

  // Sprint 12 — CAPPED_FLOATER / FLOORED_FLOATER
  const isCapped  = struct === 'CAPPED_FLOATER'
  const isFloored = struct === 'FLOORED_FLOATER'
  const isEmbedded = isCapped || isFloored
  // Derive a strike-column value per float row. If a schedule entry exists
  // for this row's period_start, use it. Otherwise blank (falls back server-side
  // to the scalar cap_rate / floor_rate).
  const activeSched = isCapped ? capStrikeSchedule : (isFloored ? floorStrikeSchedule : [])
  const setActiveSched = isCapped ? setCapStrikeSchedule : setFloorStrikeSchedule
  const strikeForRow = (rowDate) => {
    const hit = (activeSched || []).find(e => e.date === rowDate)
    return hit ? String(hit.strike) : ''
  }
  const updateStrikeForRow = (rowDate, strikeStr) => {
    setActiveSched(prev => {
      const others = (prev || []).filter(e => e.date !== rowDate)
      if (strikeStr === '' || isNaN(parseFloat(strikeStr))) return others
      return [...others, { date: rowDate, strike: strikeStr }].sort((a,b) => a.date.localeCompare(b.date))
    })
  }

  return (
    <div className={locked ? 'tbw-no-drag ldt-locked' : 'tbw-no-drag'} style={S.root}>
      <div style={S.banner}>
        <span style={S.structLbl}>DERIVED STRUCTURE</span>
        <span style={S.structVal}>{structLabel}</span>
        {scheduleWords && <>
          <span style={S.structLbl}>SCHEDULE</span>
          <span style={S.schedVal} data-testid="details-schedule-terms">{scheduleWords}</span>
        </>}
        <div style={S.zcWrap} onClick={()=>{ if (!locked) setZcToggle(v=>!v) }}>
          <div style={S.zcBox(zcToggle)}>{zcToggle?'v':''}</div>
          ZERO COUPON
        </div>
      </div>
      <div className="ldt-legs" style={S.grid}>

        {/* FIXED LEG */}
        <div style={S.panel}>
          <div style={S.panelHdr}>
            {struct === 'BASIS' ? 'FLOAT LEG 1' : 'FIXED LEG'}
            <span style={S.badge(dir==='PAY')}>{struct === 'BASIS' ? (dir==='PAY'?'PAY LEG 1':'RECEIVE LEG 1') : (dir==='PAY'?'PAY FIXED':'RECEIVE FIXED')}</span>
            {hasFixedOverrides && (
              <button className="rj-press" disabled={locked} onClick={resetFixed} style={{marginLeft:'auto', fontSize:'12px', color:C.amber, background:'rgba(233,151,90,0.06)', border:'1px solid rgba(233,151,90,0.3)', borderRadius:'2px', padding:'2px 8px', cursor:'pointer', fontFamily:'var(--sans)', letterSpacing:'0.04em'}}>
                RESET TO PAR
              </button>
            )}
          </div>
          <div style={S.divider}/>
          <div style={S.secTitle}>PERIOD SCHEDULE</div>
          <div style={S.secHint}>Edit COUPON % for step-up or NOTIONAL for amortizing. Amber = overridden. Hit PRICE to reprice.</div>
          <div style={S.toolbar}>
            <button className="rj-btn" style={S.toolBtn()} disabled={locked} onClick={forceReload}>REFRESH</button>
            <button className="rj-btn" style={S.toolBtn()} disabled={locked} onClick={handlePasteFixed}>PASTE</button>
            <button className="rj-press" style={S.toolBtn(C.blue)} onClick={handleExport}>EXPORT XLS</button>
            <input ref={fileInputRef} type='file' accept='.xlsx' style={{display:'none'}} onChange={e=>{handleFileImport(e.target.files[0]);e.target.value=''}} />
            <button className="rj-press" style={S.toolBtn(C.blue)} disabled={locked} onClick={()=>{fileTarget.current='fixed';fileInputRef.current?.click()}}>IMPORT XLS</button>
          </div>
          <div onDragOver={e=>{e.preventDefault();if(!locked)setDropFixed(true)}} onDragLeave={()=>setDropFixed(false)} onDrop={e=>handleDrop(e,false)}>
            {dropFixed ? <div style={S.dropZone(true)}>DROP EXCEL FILE TO IMPORT FIXED LEG SCHEDULE</div> : (
              <>
                {loading && <div style={S.loading}>Loading schedule...</div>}
                {loadErr && <div style={{...S.loading,color:C.red}}>{loadErr}</div>}
                {!loading && (
                  <table style={S.tbl}>
                    <thead><tr>
                      <th style={{...S.th,width:'17%'}}>ACCR START</th>
                      <th style={{...S.th,width:'17%'}}>ACCR END</th>
                      <th style={{...S.th,width:'17%'}}>PAY DATE</th>
                      <th style={{...S.th,width:'20%'}}>NOTIONAL</th>
                      <th style={{...S.th,width:'23%'}}>COUPON %</th>
                      <th style={{...S.th,width:'6%'}}></th>
                    </tr></thead>
                    <tbody>
                      {fixedRows.length===0&&<tr><td colSpan={6} style={S.td}><div style={S.emptyRow}>Price the trade first or drag/paste a schedule.</div></td></tr>}
                      {fixedRows.map((row,i)=>(
                        <tr key={i}>
                          <td style={S.td}><div className="ldt-ro" style={S.cellRo}>{row.period_start}</div></td>
                          <td style={S.td}><div className="ldt-ro" style={S.cellRo}>{row.period_end}</div></td>
                          <td style={S.td}><div className="ldt-ro" style={S.cellRo}>{row.payment_date}</div></td>
                          <td style={S.td}><EditCell locked={locked} kind='amount' label={`Fixed leg notional, period ${i+1}`} value={row.notional} original={row.orig_notional} placeholder='10,000,000' onChange={v=>updateFixed(i,'notional',v)}/></td>
                          <td style={S.td}><EditCell locked={locked} label={`Coupon %, period ${i+1}`} value={row.rate} original={row.orig_rate} placeholder='3.500' onChange={v=>updateFixed(i,'rate',v)}/></td>
                          <td style={{...S.td,textAlign:'center'}}><button className="ldt-del" style={S.del} disabled={locked} onClick={()=>setFixedRows(p=>p.filter((_,j)=>j!==i))}>x</button></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
                {hasFixedOverrides && <div style={S.hintBox}>Amber = overridden from par. Hit PRICE to reprice, or RESET TO PAR to revert.</div>}
              </>
            )}
          </div>
          <div style={S.divider}/>
          <div style={S.coming}>CUSTOM CASHFLOW UPLOAD · ON THE ROADMAP</div>
        </div>

        {/* FLOAT LEG */}
        <div style={S.panel}>
          <div style={S.panelHdr}>
            {struct === 'BASIS' ? 'FLOAT LEG 2' : 'FLOAT LEG'}
            <span style={S.badge(floatDir==='PAY')}>{struct === 'BASIS' ? (dir==='PAY'?'RECEIVE LEG 2':'PAY LEG 2') : (floatDir==='PAY'?'PAY FLOAT':'RECEIVE FLOAT')}</span>
            {hasFloatOverrides && (
              <button className="rj-press" disabled={locked} onClick={resetFloat} style={{marginLeft:'auto', fontSize:'12px', color:C.amber, background:'rgba(233,151,90,0.06)', border:'1px solid rgba(233,151,90,0.3)', borderRadius:'2px', padding:'2px 8px', cursor:'pointer', fontFamily:'var(--sans)', letterSpacing:'0.04em'}}>
                RESET TO PAR
              </button>
            )}
          </div>
          <div style={S.divider}/>
          <div style={S.secTitle}>PERIOD SCHEDULE</div>
          <div style={S.secHint}>Edit SPREAD BP per period or NOTIONAL for amortizing. Amber = overridden. Hit PRICE to reprice.</div>
          {isEmbedded && (
            <div style={{display:'flex', alignItems:'center', gap:'8px', margin:'4px 0 6px 0', fontSize:'12px', letterSpacing:'0.07em', color:C.muted}}>
              <span>OPTION DIRECTION:</span>
              <button className="rj-press"
                disabled={locked} onClick={()=>setCapFloorDirection('BUY')}
                style={{
                  ...S.toolBtn(capFloorDirection==='BUY' ? C.accent : null),
                  opacity: capFloorDirection==='BUY' ? 1 : 0.5,
                  fontWeight: capFloorDirection==='BUY' ? 700 : 400,
                }}
              >BUY</button>
              <button className="rj-press"
                disabled={locked} onClick={()=>setCapFloorDirection('SELL')}
                style={{
                  ...S.toolBtn(capFloorDirection==='SELL' ? C.red : null),
                  opacity: capFloorDirection==='SELL' ? 1 : 0.5,
                  fontWeight: capFloorDirection==='SELL' ? 700 : 400,
                }}
              >SELL</button>
              <span style={{color:C.dim, marginLeft:'4px'}}>
                {isCapped
                  ? (capFloorDirection==='SELL' ? '· book is short cap (capped floater, lender/receiver side)' : '· book is long cap')
                  : (capFloorDirection==='BUY'  ? '· book is long floor (floored floater, lender/receiver side)' : '· book is short floor')}
              </span>
            </div>
          )}
          <div style={S.toolbar}>
            <button className="rj-btn" style={S.toolBtn()} disabled={locked} onClick={forceReload}>REFRESH</button>
            <button className="rj-btn" style={S.toolBtn()} disabled={locked} onClick={handlePasteFloat}>PASTE</button>
            <button className="rj-press" style={S.toolBtn(C.blue)} onClick={handleExport}>EXPORT XLS</button>
            <button className="rj-press" style={S.toolBtn(C.blue)} disabled={locked} onClick={()=>{fileTarget.current='float';fileInputRef.current?.click()}}>IMPORT XLS</button>
          </div>
          <div onDragOver={e=>{e.preventDefault();if(!locked)setDropFloat(true)}} onDragLeave={()=>setDropFloat(false)} onDrop={e=>handleDrop(e,true)}>
            {dropFloat ? <div style={S.dropZone(true)}>DROP EXCEL FILE TO IMPORT FLOAT LEG SCHEDULE</div> : (
              <>
                {loading && <div style={S.loading}>Loading schedule...</div>}
                {!loading && (
                  <table style={S.tbl}>
                    <thead><tr>
                      <th style={{...S.th,width:isEmbedded?'15%':'17%'}}>ACCR START</th>
                      <th style={{...S.th,width:isEmbedded?'15%':'17%'}}>ACCR END</th>
                      <th style={{...S.th,width:isEmbedded?'15%':'17%'}}>PAY DATE</th>
                      <th style={{...S.th,width:isEmbedded?'15%':'17%'}}>NOTIONAL</th>
                      <th style={{...S.th,width:isEmbedded?'11%':'13%'}}>INDEX</th>
                      <th style={{...S.th,width:isEmbedded?'12%':'14%'}}>SPRD BP</th>
                      {isEmbedded && <th style={{...S.th,width:'13%', color:C.amber}}>{isCapped ? 'CAP K %' : 'FLR K %'}</th>}
                      <th style={{...S.th,width:isEmbedded?'4%':'5%'}}></th>
                    </tr></thead>
                    <tbody>
                      {floatRows.length===0&&<tr><td colSpan={isEmbedded?8:7} style={S.td}><div style={S.emptyRow}>Price the trade first or drag/paste a schedule.</div></td></tr>}
                      {floatRows.map((row,i)=>(
                        <tr key={i}>
                          <td style={S.td}><div className="ldt-ro" style={S.cellRo}>{row.period_start}</div></td>
                          <td style={S.td}><div className="ldt-ro" style={S.cellRo}>{row.period_end}</div></td>
                          <td style={S.td}><div className="ldt-ro" style={S.cellRo}>{row.payment_date}</div></td>
                          <td style={S.td}><EditCell locked={locked} kind='amount' label={`Float leg notional, period ${i+1}`} value={row.notional} original={row.orig_notional} placeholder='10,000,000' onChange={v=>updateFloat(i,'notional',v)}/></td>
                          <td style={S.td}><div className="ldt-ro" style={S.cellRo}>{index}</div></td>
                          <td style={S.td}><EditCell locked={locked} label={`Spread bp, period ${i+1}`} value={row.spread_bps} original={row.orig_spread_bps} placeholder='0' onChange={v=>updateFloat(i,'spread_bps',v)}/></td>
                          {isEmbedded && (
                            <td style={S.td}>
                              <input
                                type='number'
                                placeholder={isCapped ? 'cap K %' : 'flr K %'}
                                style={{...S.cell, color:C.amber, borderColor:'rgba(233,151,90,0.4)'}}
                                value={strikeForRow(row.period_start)}
                                disabled={locked} onChange={e=>updateStrikeForRow(row.period_start, e.target.value)}
                              />
                            </td>
                          )}
                          <td style={{...S.td,textAlign:'center'}}><button className="ldt-del" style={S.del} disabled={locked} onClick={()=>setFloatRows(p=>p.filter((_,j)=>j!==i))}>x</button></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
                {hasFloatOverrides && <div style={S.hintBox}>Amber = overridden from par. Hit PRICE to reprice, or RESET TO PAR to revert.</div>}
              </>
            )}
          </div>
          <div style={S.divider}/>
          {/* ── OPTION FEE SCHEDULE ── shown for IR_SWAPTION ─────────── */}
          {inst === 'IR_SWAPTION' && (
            <div style={{padding:'10px 14px'}}>
              <div style={{fontSize:'0.75rem',fontWeight:700,letterSpacing:'0.12em',
                color:'var(--text-dim)',marginBottom:'8px',display:'flex',alignItems:'center',justifyContent:'space-between'}}>
                OPTION FEE SCHEDULE
                <span style={{fontSize:'0.8rem',fontWeight:400,color:'var(--text-dim)',opacity:0.6}}>
                  {exerciseType} · {feeAmount?(feeAmountType==='BP'?`${feeAmount}bp`:`$${parseFloat(feeAmount||0).toLocaleString()}`):'no upfront premium'}
                  {feeSettleDate?` · settle ${feeSettleDate}`:''}
                </span>
              </div>
              <div style={{border:'1px solid var(--border)',borderRadius:'2px',overflow:'hidden'}}>
                <div style={{display:'grid',gridTemplateColumns:'1fr 1fr 80px 32px',gap:'1px',background:'var(--border)'}}>
                  {['PAY DATE','AMOUNT','UNIT',''].map(h=>(
                    <div key={h} style={{background:'var(--panel)',padding:'5px 8px',fontSize:'0.8rem',
                      fontWeight:700,letterSpacing:'0.08em',color:'var(--text-dim)'}}>{h}</div>
                  ))}
                  {feeAmount && feeSettleDate && (
                    <>
                      <div style={{background:'rgba(233,151,90,0.04)',padding:'5px 8px',fontSize:'0.875rem',fontFamily:'var(--mono)',color:'var(--amber)'}}>{feeSettleDate}</div>
                      <div style={{background:'rgba(233,151,90,0.04)',padding:'5px 8px',fontSize:'0.875rem',fontFamily:'var(--mono)',color:'var(--amber)'}}>{feeAmount}</div>
                      <div style={{background:'rgba(233,151,90,0.04)',padding:'5px 8px',fontSize:'0.875rem',color:'var(--text-dim)'}}>{feeAmountType}</div>
                      <div style={{background:'rgba(233,151,90,0.04)',padding:'5px 8px',fontSize:'0.8rem',color:'var(--text-dim)',display:'flex',alignItems:'center',justifyContent:'center'}}>UPFRT</div>
                    </>
                  )}
                  {(feeSchedule||[]).map((row,i)=>(
                    <>
                      <div style={{background:'var(--bg)',padding:'3px 6px'}}>
                        <input type='date' value={row.date}
                          disabled={locked} onChange={e=>setFeeSchedule(s=>s.map((r,j)=>j===i?{...r,date:e.target.value}:r))}
                          style={{width:'100%',background:'transparent',border:'1px solid var(--border)',
                            color:'var(--text)',fontFamily:'var(--mono)',fontSize:'0.8125rem',
                            padding:'2px 4px',borderRadius:'2px',outline:'none'}}/>
                      </div>
                      <div style={{background:'var(--bg)',padding:'3px 6px'}}>
                        <input type='text' value={row.amount} placeholder='amount'
                          disabled={locked} onChange={e=>setFeeSchedule(s=>s.map((r,j)=>j===i?{...r,amount:e.target.value}:r))}
                          style={{width:'100%',background:'transparent',border:'1px solid var(--border)',
                            color:'var(--text)',fontFamily:'var(--mono)',fontSize:'0.8125rem',
                            padding:'2px 4px',borderRadius:'2px',outline:'none'}}/>
                      </div>
                      <div style={{background:'var(--bg)',padding:'5px 8px',fontSize:'0.875rem',color:'var(--text-dim)'}}>{feeAmountType}</div>
                      <div style={{background:'var(--bg)',display:'flex',alignItems:'center',justifyContent:'center'}}>
                        <button disabled={locked} onClick={()=>setFeeSchedule(s=>s.filter((_,j)=>j!==i))}
                          style={{background:'transparent',border:'none',color:'var(--text-dim)',cursor:'pointer',fontSize:'1rem',lineHeight:1}}>×</button>
                      </div>
                    </>
                  ))}
                  <div style={{gridColumn:'1/-1',background:'var(--panel)',padding:'4px 8px',borderTop:'1px solid var(--border)'}}>
                    <button disabled={locked} onClick={()=>setFeeSchedule(s=>[...(s||[]),{date:'',amount:''}])}
                      style={{background:'transparent',border:'none',color:'var(--accent)',cursor:'pointer',
                        fontSize:'0.75rem',fontWeight:700,letterSpacing:'0.08em',fontFamily:'var(--mono)',padding:'0'}}>
                      + ADD PAYMENT DATE
                    </button>
                  </div>
                </div>
              </div>
              <div style={{fontSize:'0.8rem',color:'var(--text-dim)',marginTop:'4px',opacity:0.6}}>
                Upfront from TRADE tab · Additional rows for deferred / instalment / Bermudan contingent fees
              </div>
            </div>
          )}
          <div style={S.divider}/>
          <div style={S.coming}>CUSTOM CASHFLOW UPLOAD · ON THE ROADMAP</div>
        </div>

      </div>
    </div>
  )
}
