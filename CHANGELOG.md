# Changelog

By date, newest first. The API reports its version and commit on `GET /api/ops/health`; the
methodology document carries its own version (v1.56). Commits on `main` are the detail.

## Not yet released

**What checks each figure, on a page anyone can open: `/evidence`.**

- **The page.** Nine products by eight measures, and every one of the 72 figures has been checked by something: 35
  against an independent calculation, 35 in a workbook anyone can open, 2 by hand. Press a figure and it says in two
  plain sentences what was checked and what was not; the tests behind it are one press further. Eight cards each state
  one claim, the level of its evidence (two are machine-checked proofs in Lean), the run of its check with every
  measurement, where each tolerance comes from, and what the card does not show.
- **Open to everyone.** No account, and no API for its content: the page reads one file built from the code and
  committed with it. It is linked from the methodology. On a phone nothing is pushed sideways.
- **What the work found** is at the top of the page, seven faults in the engine with their figures as they were and as
  they are: the Bermudan, the cap's option time, the one-touch's margin, the American, the interest inside a month and the two
  readings a comparison with ORE showed up (all below).
- Journeys: `e2e/evidence.spec.js`, signed in and as a visitor with no account at a phone's width.

**Six approximations taken out, 17 December: every XVA of a rates trade, an American option or an expired swaption changes.**

No ticket's price moves but a swaption's, European or Bermudan, where its volatility lies between two points of the surface. Methodology v1.56.

- **The interest inside a month.** The exposure paths move the rate once a month, and a month earned the rate it began
  with. What it earns is now drawn together with the rate's move (`ccr/simulate.py`). A cap on the paths is worth its continuous
  Hull-White price to the last digit, where it stood 0.7 to 3.9% under. On two-year trades uncollateralised CVA rises 2.3% for a
  swap, 2.0% for a cap, 1.5% for a floor, 0.2% for a swaption; on the pinned five-year swap 0.4%.
- **A swap's margin is taken back by the rate**, as the options' is: within 2% of a simulation in continuous time from
  the half year to the last quarter, where it was a tenth high. The options' no longer reads low near its end.
- **An American option is exercised on the paths.** It ran as its European, and this file said that read low. Its value
  did; its exposure read high, because an exercised option owes nothing more. CVA falls by a third to a half on the
  cases measured.
- **An expired swaption is the swap delivered, or nothing.** The desk records whether it was exercised, from the trade's CONFIRM
  tab; with nothing recorded it is presumed from that day's market, and says so. A sold one had the holder's sign, and one
  nobody would exercise was still a swap (`settlement/exercise.py`, `POST /api/trade-events/exercise/{id}`).
- **The desk's word is kept.** Every statement about an exercise or a touched barrier, its correction and its removal stay in a log on the trade,
  and a booking or an edit of the terms can no longer write such a record or wipe one (`settlement/desk_record.py`).
- **A swaption's volatility is read between the surface's points**, where the nearest point was taken whole. A booked option's
  value no longer jumps on the day it comes nearer to the next one.
- **A settlement is not a loss in a netting set under margin.** In the month a margined currency forward settled, its exposure read
  82,000 where 32,000 is right; a sold call's 100,000 where 24,000 is. The engine now also reads the desk's record that a
  barrier was touched.
- **A trade's stand-alone capital no longer depends on what else the counterparty holds.** It took the way the whole set goes back over a margin
  period, so a swap's margin changed when a currency trade was booked beside it.
- **The calibration's year is 365 days**, as everything else's.
- **The workbooks rebuild it.** The five rates XVA books draw each month's interest, and the swap's has the options' Lag sheet. Every
  check passes outside Excel; they have not been opened in Excel since.
- **ORE, on every commit.** Exposure, CVA and DVA of eleven trades against what ORE 1.8.17 printed for them
  (`tests/reference/test_ref_ore.py`), where the comparison had been run by hand. On the evidence page 42 of 72 figures now have an
  outside comparison, where 35 had.
- **Not done.** The credit page watches a barrier on its monthly dates alone, where the ticket watches between them. A set that holds both
  rates and currency trades still takes the value a margin period back with one spread for every path.

**Two readings corrected after a comparison with ORE 1.8.17: every CVA, DVA and FBA changes.** No ticket's price
or sensitivity does, nor the P&L of a trade before XVA.

- **Default probabilities are fitted to the CDS contract** (`pricing/credit.py`). The engine read a spread as a yearly
  chance of default by dividing it by the loss given default. That leaves out that the premium accrues on a 360-day
  year and, on a curve, that each tenor's quote is an average over its life. CVA and DVA are 0.5 to 1.4 % larger on one
  spread for every tenor (50 to 600 bp, rates 0 to 4 %); on the spreads a new ticket opens with, CVA is 1.9 % larger at five years and 3.3 % at ten.
  The fit is QuantLib's to 0.02 % of the default probability on flat spreads and 0.2 % on curves.
- **The funding benefit is charged on what funding costs above what DVA credits**, so the two together are still the
  funding spread credited once, now on any curve. With 42 bp of own CDS and 55 bp of funding the basis is 12.6 bp where
  it was 13, and FBA is 3 % smaller.
- **On the day this ships** the XVA in the P&L moves once by the change of the level (about 1 % of it): the day's run is
  set against one stored before. It is the model and not the market.
- **The exposure paths' year is 365 days**, the ticket's, where it was 365.25. An option on the paths had 0.07 % less
  time than on its ticket, and a swaption was worth 0.1 % less there. Its value on the paths is now QuantLib's, on the
  same curve and model, to the last digit printed. Exposure, capital and the margin estimate move by a few hundredths
  of a per cent.
- **The workbooks carry both**: each party's default rate is a cell on the Waterfall sheet with its formula.
- The worked CVA in the methodology reader and the explanations on the XVA tab say the same. Methodology v1.55.

**A Bermudan swaption is a Bermudan: every Bermudan's price, risk and XVA change.**

- **What was wrong.** The ticket's exercise dates ran up to the expiry, and each delivered the same forward swap. A
  right to one fixed swap is never worth using early, so the price was the European's. Once booked it was valued as
  a European, and its XVA ran the European and said so.
- **What it is now.** The exercise dates are the expiry and each anniversary of the swap's start that leaves a year
  or more of it, each into what is then left. The ticket lists them, sends them and books them, and the paper
  confirmation prints them. One module values the option on the ticket, in the P&L, on the ladder, in VaR and on the
  exposure paths (`pricing/bermudan.py`).
- **The model's vol is fitted to the surface** at those dates, so the surface moves the price and the vega is the
  surface's. A stored calibration is no longer needed to price one. IR01 and theta are on the ticket for the first time. A
  Bermudan takes the same typed dates a European does.
- **On the paths** the holder decides at each date, on each path. An uncollateralised run carries the exposure of the
  swap after an early exercise.
- **What moves.** Everything on a Bermudan: one year into five years at the money, on the workbook's market, 238,808
  on 10,000,000 where the European under the same model is 154,992. A trade booked as a Bermudan before this holds its
  old list of dates, all before the swap starts: it is worth its European and is valued so.
- **Its margin is its own.** The engine took the value ten days back with one spread for every path, which suits a swap
  and not an option. It now values the option in the state rates were in then: the initial margin is within 2% of the
  lattice's at every year, where it stood 9 to 15% under. The other rates options follow, below.
- **Evidence.** Sixty comparisons with QuantLib's finite differences (price, its European, vega, IR01, theta); a
  lattice written apart from the engine for the exposure, the exercises, every charge, capital and margin; a workbook
  that gets the price by another method (238,812). A stated limit: one volatility for all dates.

**The initial margin of a European swaption, a cap, a floor and a collar no longer reads low.**

- They had the Bermudan's fault: the value ten days back was drawn with one spread for every path, where an option moves
  far more on some paths than on others. The option is now valued in the state rates were in then. Every margined
  figure of theirs moves, on the ticket, the credit page and the capital report; a run without collateral does not.
- **Measured.** A European swaption is within 3% of the lattice, posted and called (it stood 12 to 14% under). A cap, a floor and a collar are
  within 3.5% of a simulation written apart from the engine, from the first month to the fourth year of five; from the half
  year on they stood 3 to 25% under, the most for a cap out of the money. A plain swap followed, above.
- **Their workbooks rebuild it.** `xva_swaption`, `xva_cap`, `xva_floor` and `xva_collar` have a new sheet, Lag: the rate a
  margin period before each date, the option valued there, and what had been paid by then, in cells. Every check passes
  under each margin preset, with typed terms, on five valuation dates or six. They have not been opened in Excel itself.
- **Limits.** A set that also holds a currency or a digital-asset trade is still taken the old way.

**A one-touch that pays at the hit: the payout is a payment, not a loss.**

- The initial margin the engine estimates for its buyer read the payout leaving as a fall in value: 878,000 on a
  payout of 1,000,000, now 347,000, against 349,000 by a separate daily simulation on QuantLib's prices. A margined
  run's exposure in the same step, and so its CVA, DVA and funding, move with it. Found by checking the margin of the
  option styles for the evidence page.

**The other option styles' risk, funding, margin and collateral charges are checked.**

- The change for a 1% move of spot, gamma, vega, both rate sensitivities and theta of nine American, digital, barrier, double barrier and touch options against
  QuantLib bumped the same way; funding and the carry of collateral against an integral of QuantLib's prices; the
  initial margin against a daily simulation written apart from the engine. Nothing but the one-touch above moved.

**A cap, a floor and a collar are worth less: a caplet's option time is the period's start plus a third of the
period, where it was the middle.**

- **What changed.** A caplet on a rate that compounds through its period was valued with option time to the middle
  of the period, and the code and the methodology called that the market's convention. The treatment published for
  such a rate lets its volatility fall in a straight line through the period (Lyashenko and Mercurio 2019, section
  6.3, which QuantLib follows), which is the start plus a third of the period. The engine now uses it, in the one
  function every caplet is timed by (`pricing/cap_floor.py`, `option_time`); a period under way takes what is left
  of the same integral.
- **What moves.** The value and the vega of every cap, floor and collar, on a ticket and booked, and the one
  volatility the XVA tab shows beside the model's. On the reference cases at one volatility: a two-year cap 53,459
  to 51,831 (-3.05%), a five-year cap 125,983 to 123,555 (-1.93%), a five-year floor 139,519 to 137,677 (-1.32%), a
  ten-year cap 257,967 to 256,091 (-0.73%); vega lower by 3.2%, 1.5%, 1.2% and 0.8%. A short option moves most. A
  booked cap's stored value is the old one until it is priced again. The pinned sample book holds no cap, floor or
  collar and does not move.
- **How it was found.** The reference suite compared a cap with QuantLib's pricer by capping each overnight
  fixing, which is another instrument; it showed the caps higher and the floor lower and bounded the difference at
  3% of premium without a cause. Against a cap on the period's rate the engine was higher on every case, and all of
  it was the option time.
- **Evidence.** The engine against QuantLib's formula at the new time written out in the test, and against
  QuantLib's own pricer of the compounded rate to 0.001% of premium once the day between a period's end and its
  last fixing is allowed for (0.02% to 0.07% of premium; `tests/reference/test_ref_options.py`). The option time
  against the integral it stands for (`tests/test_evidence_cards.py`). The cap, floor and collar workbooks carry
  the new formula in their cells. Methodology v1.53.
- **Also mended: a booked cap whose period is under way.** The strip read each period's forward off the curve
  from the period's start. The curve's discount factor is one for every date up to the valuation date, so a
  period that had started was given a rate as if nothing had accrued in it: two months into a quarter, about a
  third of the rate. The caplet is now on the rate the floating leg itself projects for the period, what has
  fixed compounded with the forward over what is left. On a three-year 3.60% cap on ten million, two months into
  its first period on a flat 4% curve, the first caplet was worth nothing and is worth 8,958; the cap 155,488
  and now 164,446. A ticket that starts at spot was not affected; a booked cap, floor or collar was from the
  day its first period began, and so was a ticket with a start date typed in the past.
- **And a period that has ended and is not yet paid.** For the days between a period's end and its payment the
  rate read off the curve was nought, so a 3.60% floorlet on ten million was worth its whole strike, 91,990,
  whatever had been realised. It is now its payoff on the realised rate: nothing at 4.1%.
- **A basis point on the curve moves only what has not fixed.** The strip's sensitivity to rates moved a period
  under way by a whole basis point; a caplet a third from its end was overstated about three times.
- These three are worked by hand in `tests/test_leverage.py`, near the money, with and without a fixing. No
  workbook and no QuantLib row covers a period under way: the workbook starts at spot. With no fixing to hand
  the elapsed part is taken at the rate of what is left, and the exposure engine does not read fixings.
- **The first pricing after this ships** moves every booked cap, floor and collar by both changes at once, and
  a day's P&L will show the step: it is this change, not the market.
- **The methodology's account of cap volatility is corrected.** It said caplet volatilities were stripped and
  a smile model fitted; the engine prices every caplet of a cap at the cap's one flat volatility, and the text
  now says so. It also named two modules that do not exist.
- **Not done.** The straight line is a model of how the volatility falls, not a measurement. The hosted demo's
  volatilities are made up; a desk's own quote comes with the convention it was quoted in.

## 0.68.1 · 15 December 2026

**New York's business days are Fedwire's: the Friday before a holiday on a Saturday is a business day. A dollar
leg's fixing dates are counted on the days SOFR is published.**

- **What changed.** New York's calendar was the US federal holiday list as observed, which closes the Friday before
  a holiday that falls on a Saturday. The Federal Reserve's holiday schedule (the Board's K.8 release) keeps the
  Reserve Banks open on that Friday, so dollars move on it and a payment due then is paid then. The calendar now
  holds the federal holidays on their own weekdays and the Monday after one on a Sunday, and not that Friday.
- **Which days.** 28 Fridays from 2026 to 2061. The next are 18 June 2027, 24 and 31 December 2027 and
  10 November 2028, the dates the schedule itself names.
- **What moves.** A date that fell on one of them, on any product that counts New York's days: a swap's payment
  or accrual date, a spot or value date of a dollar pair, a digital asset's dollar settlement, the spot date
  the dollar curve's quotes start from, and the same dates in the currencies that have no calendar of their own
  here and count New York's (Singapore dollar, Swedish krona, Norwegian krone, New Zealand dollar, Hong Kong
  dollar, Mexican peso). It was put on the Monday after (or, at a month's end, the Thursday before) and now stays
  on the Friday.
- **By how much.** A payment that moves is paid, and discounted, one to three days sooner or later, so a swap moves
  by its net coupon's interest over those days: 0.003bp of notional or less on four swaps struck near the market,
  and 0.09bp on one struck 3.4% above it whose coupon moves three days. A swap with no such date does not move,
  the 594 reference comparisons and the pinned book do not move, and the first such Friday ahead is 18 June 2027.
- **What is and is not rewritten.** A trade's stated dates are not rewritten. Its projected cashflows are made
  afresh at the next pricing, as always, now with the payment on the Friday; an amount typed over a period whose
  adjusted end moved is reported as orphaned, as after any change of schedule (only a leg with adjusted accrual
  dates, new in 0.68.0, has such a period). A signed record holds the terms and not the schedule, and is the same
  byte for byte.
- **Checked by** QuantLib's Federal Reserve calendar, every weekday holiday from 2026 to the end of 2061 with none
  missing and none extra (`tests/reference/test_ref_calendars.py`; it was QuantLib's settlement calendar, which
  closes those Fridays); the ten thousand generated schedules against QuantLib on that calendar, none differing
  (`tests/reference/test_ref_schedules.py`); the Fridays and Mondays the schedule names, the 28 counted from the
  holidays' own dates, the signed record's bytes under both calendars, and the size of the move
  (`tests/test_new_york_calendar.py`). Methodology v1.52.
- **Fixing dates on the days SOFR is published.** A floating period's fixing date was counted on the leg's
  calendar. SOFR is published on US government securities business days, which are not New York's: that market
  takes Good Friday, and the Friday before Juneteenth, Independence Day or Christmas on a Saturday (17 of the 28
  Fridays above), and Fedwire takes none of them. The old list agreed with it on those 17 by accident, so the
  change above alone would have put a fixing date on a day with no SOFR, as Good Friday already did. A leg
  projected on SOFR, and a dollar leg that names no index, now counts its fixing dates, two business days before
  each period, on SOFR's own days, whatever calendar its payments roll on; the reset ladder lists a SOFR reset on
  those days only (over Easter the Thursday's fixing counts for four days, and Good Friday is not listed).
- **What that moves.** The fixing date shown on a cashflow and in the schedule preview, and the day a reset is
  listed on. No value: a realised rate is looked up from the period's start. The ladder counts the same days in all; a
  period's fixing 01 moves by a few thousandths of a percent (0.004 % over Easter 2027), since a rate that counts
  for four days compounds once where it compounded twice.
  On a ten-year quarterly swap from 22 December 2026, two fixing dates move, each from Friday 18 June to Thursday
  17 June; its price is the same to the cent.
- **Checked by** QuantLib's SOFR calendar, every weekday holiday from 2026 to the end of 2061, none missing and none
  extra, and the fixing date counted back from every calendar day of those years, none differing
  (`tests/reference/test_ref_calendars.py`); the days, the leg's rule, the swap and the ladder
  (`tests/test_fixing_calendar.py`).
- **Not done.** The other currencies' fixing dates are counted on the leg's calendar, as before. For the seven
  centres held that is the rate's own centre, unless the leg names another or joins two. The currencies with no
  calendar of their own here (Singapore dollar, Swedish and Norwegian krona and krone, New Zealand dollar, Hong
  Kong dollar, Mexican peso) count on New York's days, which are not the days their rates are published. The
  securities market's days are a rule read from its past recommendations, which are made a year or two ahead; an
  early close is not held. The schedule preview and the reset ladder choose the calendar by the pricer's rule.

## 0.68.0 · 8 December 2026

**The rates ticket follows the dates a desk types, a leg can be on more than one financial centre, and a swap
states its roll day and the convention of its accrual dates.** The four points of a practitioner's reading of the
ticket, credited to Noel Grima.

- **The tenor is the one the two dates make.** A maturity typed off a tenor reads CUSTOM with its length
  (`CUSTOM · 4Y 7M 12D`); one typed onto a tenor reads that tenor, the list's or another whole one (four years
  typed reads 4Y). Until now the field kept the tenor it had, so
  a swap typed to four years and seven months still read 5Y, on the ticket and on the booked trade opened again.
- **Typed dates stand.** They are kept until a tenor is chosen again, which makes the dates from the trade date as
  before. A forward start typed as dates that happened to be a tenor's was moved back to the spot date. Typed
  dates are no longer made again when the currency or the trade date is changed after them.
- **A swaption's volatility is read at the length of its dates.** The swap delivered was already priced on the
  typed dates, but with no volatility typed the surface was read at the tenor the field still showed. It is now
  read at the dates' own length, and the delivered swap keeps the days over whole months. Only a swaption whose
  maturity was typed off its tenor changes value: on a new ticket, and on such a trade opened again where it was
  booked with no volatility of its own. A swap, a cap, a floor and a collar were priced on their dates already
  and do not change. A new Bermudan, whose tree takes a whole tenor, is refused on other dates and says why; so
  is a swaption whose maturity is not after its effective date, which was priced as five years.
- **Calendars of two or three centres.** A leg's CALENDAR field offers, under the centres, the calendar it holds
  with one more centre added: a pay date is then a business day in each. The field reads in the centres' short
  names, for one as for three (`NY`, `NY + LON + TGT`), with the full names in its title: three full names did
  not fit it. The engine could already join calendars; the ticket could not ask for it. Found while testing it:
  a join sent with spaces around the plus named no centre, so the days were weekends only and a leg rolled on
  its currency's calendar alone. It is read correctly now, wherever a calendar is read.
- **A roll day away from the effective date.** A swap's ROLL DAY is a day of the month (1 to 30), the month's
  end or IMM (the third Wednesday). The periods then end on that day, counted in whole periods from the maturity's
  month, or from the effective date's when the stub is at the back. A swap from 11 January rolling on the 15th
  has a first period to the 15th; an effective date or a maturity that is not on a roll date leaves an odd period
  at that end, and the ticket does not move the date. Left at `—`, the periods are counted back from the maturity
  as before.
- **The stub is a field.** Short or long, at the front or the back: the ticket sent a short front stub and showed
  nothing. A long stub joins the odd period to the one beside it.
- **The business day convention of the accrual dates.** ACCRUAL BDC is UNADJUSTED as before, or a convention
  (modified following, following, preceding): every period date, the effective date and the maturity included,
  is then moved to a business day on the leg's own calendar, interest accrues between the moved dates and a
  floating rate fixes two business days before the moved start. Payment dates are made from the unmoved period
  ends, as before, so they do not change. DETAILS and CASHFLOWS list the dates; the three terms are in the
  ticket's words above the schedule, on the booked legs, in the signed record and on the paper confirmation.
- **No value moves unless a swap states one of them.** A leg that states neither is scheduled as before, and
  its signed record is the same byte for byte: the two terms are written into a record only where they are
  stated, as an option's style is. The default stays unadjusted period dates, which is not how a USD SOFR swap
  is usually dealt (adjusted, modified following); changing the default would move every swap and has not been
  done.
- **Found on the way and mended:** DETAILS listed a leg's dates on its currency's calendar even where the leg
  named another, and `POST /api/schedules/preview` listed every leg's on New York's. Each now uses the leg's own
  calendar and, where it names none, its currency's, as the pricer does; a caller of that route who sent legs in
  another currency sees those dates move. An edit of a leg and an amendment wrote a leg's `terms` as sent; they
  now write the two conventions in one spelling or refuse them.
- **Found by the comparison with QuantLib and mended: a long stub at a month's end.** A leg with a long stub, no
  roll day and dates on the 29th, 30th or 31st that leave no odd period (31 January 2028 to 31 January 2030,
  quarterly) had its first two periods joined into one of six months, or with the stub at the back its last two:
  the engine judged the first period by stepping back from 30 April, the 31st in a short month, and took it for
  odd. A period is now odd by the anchor, as QuantLib judges it. Eight of the ten thousand schedules below
  differed from QuantLib's before the mend. The stub reached the engine only through the API until this version, in which the ticket offers it; a swap
  booked that way with a long stub on such dates changes value.
- **Refused, with words:** a roll convention together with typed stub dates, and an accrual convention on dates so
  close that it closes every period (a Saturday to the Sunday after), which would otherwise be valued at nothing.
  A zero-coupon leg has one period: a roll day is not read on it and not kept in its booking or its record.
- **Ten thousand schedules against QuantLib, date by date** (`tests/reference/test_ref_schedules.py`, on every
  commit). The terms are drawn at random from a fixed seed: any effective date of 2026 to 2030, maturities to
  thirty years and as short as a day, four periods, no roll day or a day or the month's end or IMM, the four stubs, the five accrual
  conventions, three payment conventions, a lag of nought or two days, ten calendars. Every accrual start, accrual
  end, payment date and fixing date must be QuantLib's: 1.7 million dates, no schedule differs. QuantLib is told
  no date of a leg with a roll day; it makes the roll dates by its own rules and the test keeps those between the
  leg's two dates. The seven calendars are compared with QuantLib's to the end of 2061, not three years, with no
  day missing or extra.
- **Stated, not changed: New York's Fridays.** Rijeka's New York calendar is the US federal list as observed,
  which is QuantLib's settlement calendar: a holiday on a Saturday closes the Friday before. Fedwire and New York
  banks are open on those Fridays (28 from 2026 to 2061, the next 18 June 2027), so a date that falls on one is
  moved a business day.
- **Checked by** five joins against QuantLib's joint calendar to the end of 2061 with no day missing or extra
  (`tests/reference/test_ref_calendars.py`); fourteen schedules under a roll or an accrual convention, every
  period's dates against QuantLib's `Schedule` with none differing and the leg's value on them to 1e-6 bp
  (`tests/reference/test_ref_swaps.py`: QuantLib is told where an odd period ends, so that boundary and the long
  stubs are checked against dates written out by hand); `tests/test_schedule_conventions.py`,
  `tests/integration/test_schedule_terms.py`, `tests/test_joined_calendar.py`,
  `product-defaults.test.js`, `booking.test.js`, `paper-confirmation.test.js` and the journeys in
  `e2e/ticket-conventions.spec.js`. Methodology v1.51. No migration: the two terms are kept in a booked leg's
  terms.
- **Not done:** a calendar name that is no centre's is still not refused by the API (the leg rolls on its
  currency's calendar); the ticket lists seven centres; typed dates that make the tenor the field already shows
  are made again only by choosing another tenor first; the roll day, stub and accrual convention are on the swap
  ticket only (not on a swaption's, cap's, floor's or collar's), apply to both legs, and are not offered on the
  amend screen; IMM is the third Wednesday of the leg's own roll months, not of March, June, September and
  December only; the making of the dates has its QuantLib comparisons and no workbook of its own.

## 0.67.2 · 25 November 2026

**Guests are counted on the operator's usage panel.** Two columns beside VISITORS and VIEWS: GUESTS, the visitors
who came in with no account that day, and GUESTS PRICED, those of them who pressed PRICE. Until now a guest was one
of the day's visitors and nothing said how many there were.

- **Counted by the API, as people.** The API records that a guest came in when it gives a pass, and that one
  priced when the app says, with that pass, that PRICE was pressed (a ticket also prices as it is typed, so a
  pricing request is not a count, as it is not for an account). Each is the row a page view makes: the event, the
  day, the release and the daily-rotating visitor hash, no address and nothing the guest entered. A pass is taken
  again every half hour and a guest prices many times, so the day counts the visitor once for each column. The
  public beacon cannot record either, and nothing of a guest's goes on the guest desk's own activity record.
- **One reading of the address.** The visitor of a page view is made from the address the guest's limits use
  (the edge's own header where the host passes it on), so a guest and a visitor are the same person to the panel.
  A visitor who was counted earlier today may be counted once more today for that reason.
- **No migration:** the rows go in the table the views are kept in. The privacy notice (1.4) says so.
- **Checked by** `tests/test_usage.py`, `tests/test_guest.py`, `tests/integration/test_guest_wall.py` and
  `e2e/guest.spec.js`.

## 0.67.1 · 25 November 2026

**A link to the app is shown with today's picture.** Telegram showed a link to `app.rijeka.app` with the picture
the site had in October (other colours, other words), because apps that show a link's picture keep their own copy
by its address and the address had never changed. The picture's address now carries a version, which changes when
the picture does, and is the app's own. Nothing in the app changes.

## 0.67.0 · 25 November 2026

**A guest: price a trade and read with no account.** Until now the app asked for an account before it showed
anything. A visitor may now price a trade, run its XVA and read the methodology and the roadmap as a guest;
booking, confirming on chain and the Excel workbooks ask for an account, which is free. Off until an instance is
given a guest desk (one setting and one account); no figure changes, and nothing changes for an account.

- **The way in.** Where the instance takes guests, the door carries PRICE A TRADE · NO ACCOUNT above the sign-in.
  A guest lands on a page of their own with the ticket open and the demo counterparty chosen. Signing in becomes
  the door's second, outlined, button.
- **What a guest can do.** Every product on the ticket prices, the XVA runs with what confirming on chain would
  save beside it, and the methodology and the roadmap open. BOOK, and every Excel export, open one question that
  leads to the ordinary sign-up. A guest's ticket is not carried across the sign-up: the question says so.
- **On a phone.** The door's button, a ticket that is the whole screen, and a bar at the foot with a guest's three
  things. The methodology, laid out for a monitor, is not offered there; a phone under 600px tall keeps the door
  as it was.
- **How it is held.** A guest holds no sign-in at all: the API gives the browser a half-hour pass of its own, and
  every guest acts as one read-only guest desk, so nothing is stored per guest and the database's own interface
  never sees a guest as signed in. The API answers a guest only on a short list of routes (deny by default; a route
  added later refuses a guest unless it is put on the list), none of which stores anything for its caller. Volume
  is held by ceilings for all guests together, which do not depend on who is asking, and by counts by address,
  which are as good as the address the host's proxy passes on; a guest's simulation is no larger than the ticket's
  default (2,000 paths). The operator's health page says whether the guest desk is named and found. The pass is signed with a secret the API process makes for itself, so a release ends
  every pass; the app takes a new one and the guest does not notice. `docs/architecture.md` has the design;
  `docs/ops/environment.md` the setting (`RIJEKA_GUEST_EMAIL`).
- **Not done.** The ticket is not kept across the sign-up; guests are not counted apart from visitors on the
  operator's usage panel (they are from 0.67.2).
- **Checked by** `tests/test_guest.py` (the pass: what makes one and what does not; the limits),
  `tests/integration/test_guest_wall.py` (every route of the API called with a pass), `src/lib/guest.test.js`, and
  `e2e/guest.spec.js` on a monitor and at phone sizes; looked at in Safari on the iPhone simulator.

## 0.66.5 · 24 November 2026

**A new account set up twice at the same moment no longer gets an error.** No figure changes; nothing on screen
changes.

- **What happened.** A new account is often signed in twice at once: in the tab that signed up, and in the tab the
  email link opens. Both asked the API to make the account's workspace (its entity, the demo counterparty, its firm,
  desk and book, its market data); both found nothing there and both created it, and the second request was answered
  with a server error on the entity's unique key. The workspace itself was made once and correctly; the tab that
  lost had no result until it was reloaded. Seen once on the operator's Problems panel, then reproduced on a local
  database: four tries, four errors.
- **The mend.** `POST /api/demo/provision` takes a lock on the account for the length of its transaction before it
  reads anything. A second request for the same account waits for the first to commit, finds the workspace there
  and creates nothing. Other accounts are not held up: the key is the account.
- **The wait has an end.** Behind a request that does not finish, a second one gives up after ten seconds and
  fails by itself, so requests waiting on one account cannot use up the API's database connections (the security
  review's point, added before release).
- **Checked by** `tests/integration/test_provision_twice.py`: two requests for one new account released at the same
  instant, three rounds, both answered, one workspace; and a request behind one that does not finish gives up,
  makes nothing, and the next one goes through.

## 0.66.4 · 23 November 2026

**Four small faults on the ticket,** seen in the pictures of 0.66.3 and mended. No figure changes; nothing sent
to the API changes.

- **Both sides on one line.** PAY FIXED and RECEIVE FIXED (PAY LEG 1 and RECEIVE LEG 1 on a basis swap) stood one
  over the other: their column was a sixth of the row and their words wider than it. The currency, three letters,
  gives the direction its spare width. The two columns together are as wide as before, so the tenor and the dates
  stay under the fields of the row above. A cap, a floor and a collar have a side and no direction: their row
  keeps its even columns.
- **An option's premium line closes its section.** On a currency or digital-asset option the premium line ran
  straight into FEES, with no room and no rule under it. The last line under the terms (the premium, a warning,
  why there is no price) now has the room and the rule every section ends with, and begins where the fields
  above it begin.
- **A leverage is written one way.** A booked swap opened again from the blotter wrote its leverage "1" where a
  new ticket writes "1.0". Both write "1.0" (a whole multiplier keeps its decimal, any other is written as it
  is). What is booked was and is the number.
- **The floating leg's day rule is read whole.** "MOD_FOLLOWING" was cut in its field. The leverage beside it,
  a few digits, gives it width; the row still ends where the others end.

A journey holds each of the four (`ticket-polish.spec.js`), and a unit test the leverage's text. Not checked on
a phone by eye: a phone sets these rows two across by its own rule, which this change does not touch; the
phone journeys run with the rest.

## 0.66.3 · 23 November 2026

**The ticket's colours.** The owner, looking at the new-trade window: the chosen side too faint, the rest dull.
Nothing on an unpriced ticket was lit, and a selected chip was a shade off its neighbours. No figure changes.

- **The brass follows the next step.** PRICE is the brass button while the ticket has no price; once it has one
  the brass is BOOK TRADE's and PRICE is an ordinary button again. Never both. A BOOK TRADE that is priced and
  cannot yet be pressed (no counterparty chosen) is outlined in brass, as where the ticket is going.
- **A chosen side is a solid face.** BUY and SELL, pay and receive, a fee's side: the side's colour as the chip's
  face with the page's dark for its word, where it was a 15 % tint.
- **What is selected is ruled in brass.** A selected chip (an asset class, a product, a call or a put, a style)
  has a brass edge and a brass rule under it, the mark the selected tab carries; the selected tab's word is
  brass and its rule a pixel heavier, drawn inside so no tab changes height.
- **A section's heading has a short bar** in the dim brass at its left. Its words stay limestone: brass is never
  a label.
- **The footer stands apart**: a clearer top edge and a shadow onto the form above it, and the first figure (the
  value) a weight heavier than the sensitivities beside it.
- `docs/design.md` says each of these. The design check's counts did not rise (one literal colour fewer). The
  journey `controls.spec.js` holds the new states. Not checked on a phone.

## 0.66.2 · 23 November 2026

One migration, approved by the owner, applied by the runner on this deploy: `2026-11-11_sync_role_search_path.sql`
names the search path of `public.sync_role_to_user_metadata()`, the function that copies a profile's new role into
the sign-in record. One `ALTER FUNCTION ... SET search_path`; the body, the owner, the grants and the trigger are
unchanged, and nothing a user sees changes. It is the hardening `is_admin()` had on 9 November. Read by the database
keeper and the security reviewer before it was put to the owner. `2026-11-03_jobs.sql` was read with it and is not
approved: as written it would queue four runs for a worker with no fallback and re-open a table to the browser.

## 0.66.1 · 23 November 2026

Wording only. The methodology (v1.50), the model inventory and two test comments named the model validator as
"his" in what was written today; a role is called by its name. No figure, formula or screen changes.

## 0.66.0 · 23 November 2026

**A swaption through its expiry.** Every swaption's XVA changes: the value its run starts from and its exposure, on
the ticket and in a counterparty's netting set. Swaps, caps, floors and collars are not touched.

- **What was wrong.** Three things in a swaption's exposure run were not the swap it delivers.
  - The price the run starts from was of a par swap that begins at the expiry and ends on the last payment date. A
    ticket's swap begins two business days later, and each floating period has its own end and payment date.
  - Before the expiry the option was valued on that same par swap's forward rate.
  - The holder decided on the first monthly grid date at or after the expiry. A ticket's expiry is a tenor on, moved
    off a weekend: two days in seven it lies inside a step, and the decision came 28 to 30 days late.
- **What it is now.** The option is priced on the cash flows of the swap delivered
  (`price_european_swaption_hw1f_terms`), valued before the expiry on that swap's forward, and exercised at the
  expiry on the rate's state there (`ccr/simulate.rate_between`, `ccr/options.exercised`). The coupons of the
  exercised swap follow the same decision.
- **How large.** On the checks' market, a one-year into two-year payer on ten million:
  - the value the run starts from: 77,625 where it was 79,533 on 3 August 2026 (−2.4 %); −1.6 % on 18 November 2026,
    +0.1 % on 29 March 2027. The old figure moved 2.5 % with the calendar; the new one is 77,625 to 77,646.
  - uncollateralised CVA and FCA: −0.6 to +0.3 %; margined charges: under a tenth of a unit.
  - priced on a Friday whose expiry rolls to a Monday (20 November 2026): value today −3.1 %, uncollateralised CVA
    and FCA −1.3 %, DVA and FBA +13 %.
- **How it is held.** The option's discounted value on the paths is a martingale through its expiry, at one year and
  three months, with the expiry on a grid date and inside a step (100,000 paths; over six seeds the mean is within
  0.26 % of nothing in every case): the test that would have caught all three. Two derivations of the price agree
  to twelve decimals, and the model validator's own integration of the delivered swap's payoff gives 77,625.0163
  against the engine's 77,625.0163 (of the 1,908 between old and new: the start date 1,227, each period's own end
  599, payment after the period's end 82). The swaption's XVA workbook rebuilds the price,
  the forward and the exercise in cells: 167 to 175 checks under each preset on six dates, one with the expiry
  inside a step, and the ticket's route ties to it to the cent.
- **What is not exact.** Before the expiry the option is Bachelier at one implied vol, not the model's own value
  date by date: on the same paths the value at the expiry stands about a quarter of a per cent above the value a
  month before. The first floating period of an exercised swap accrues to the next grid date at the forward seen
  a grid date earlier: 0.01 to 0.11 % of the option's value at that one date. Historical sampling spreads the
  rate inside a step at its calibrated vol. A written swaption and a receiver are in the engine's tests and not in the workbook. A Bermudan's
  exposure is still run as its European's. The workbook has not been opened in Excel itself.
- Tests: `tests/test_ccr_swaption_expiry.py` (24), one more workbook test. Methodology v1.49, `docs/ccr.md`,
  `docs/xva.md`, the model inventory.

## 0.65.0 · 23 November 2026

**An option's expiry in the counterparty engine.** The figures of a netting set that holds an option on a currency
pair or a digital asset change at one date: the monthly grid date that falls on the option's expiry or between it
and the settlement (about three booked EURUSD tenors in four, one BTC tenor in four). It reaches the counterparty
report, the incremental charge on a ticket, the reserves and the capital stock for such a set. A ticket's own XVA
run is another engine and is not in this change (0.64.0 mended the same thing there).

- **What was wrong.** The engine steps monthly from the valuation date. An option booked today expires one to three
  days before the grid date its tenor lands on about one time in five (a weekend or a holiday between), and settles
  after it; one in two expires on the grid date itself. On that date the payoff was fixed on the date's own spot.
  Two errors, of opposite sign for a call where the quote currency's rate is the higher: where the expiry is before
  the grid date the level had moved for the days since (the value there averaged 1.4 % above the price with one day
  between and 5.1 % with three, on a one-month EURUSD call), and in both cases the payoff was on the spot where the
  price is on the rate for delivery at settlement (the carry over the days from expiry to settlement: 0.65 % of the
  same call with two days and 1.35 % with four, at a 2 % rate differential).
- **What it is now.** The level at the expiry is the one the path passed through inside the step
  (`ccr/simulate.spot_between`): a straight line in logs between the two grid levels and a Brownian bridge at the
  step's vol, drawn per step for every spot factor at once and correlated as the paths are, so two options with one
  expiry read one level and two pairs move together inside a step. A barrier is watched to the expiry and no
  further. The payoff is on the rate for delivery at settlement. The value on that date averages to the option's
  price within the error of 200,000 paths: the tests hold a call and a put at one, three and twelve months on
  EURUSD and at one and three months on BTC, on flat curves and one vol; the validator's own daily paths gave
  94,396 ± 221 for the one-month call with three days between, against a price of 94,521 and the engine's
  94,348 ± 312 on that date (200,000 paths, as the code now draws).
- **What is not checked.** The sizes are measured on flat curves and one vol, on 23 November 2026; a whole set's
  charge on the hosted market was not measured before and after. Under historical sampling the spread inside a
  step is the factor's calibrated vol, an approximation. A surface with a smile on that date, and a rate that moves
  between the expiry and the settlement, are not tested. There is no workbook and no QuantLib row for this engine.
- Tests: `tests/test_ccr_option_expiry.py` (17). Methodology v1.48 (§13, with the equation), `docs/ccr.md`, the
  model inventory.

## 0.64.0 · 23 November 2026

**The last step of an option's XVA run.** The exposure of every option on a currency pair or a digital asset
changes, most where the option is short.

- **What was wrong.** An option expires some days before it settles, and its run ends on the settlement date. The
  payoff was fixed on the level at that date, which had moved for those days as well as for the option's life. The
  expected value at the last date stood above the option's price by about √(T_s/T_e) − 1: 2 % at three months with
  four days between expiry and settlement, 13 to 25 % on a one-week option. The value a margin period earlier in
  that step was read with the same extra days.
- **What it is now.** The level at the expiry is drawn inside the last step, between the two grid levels either
  side. The payoff is fixed on it, a barrier is watched to the expiry and no further, and the value a margin period
  earlier in that step runs to the expiry. The discounted value is a martingale to the last date, within the error
  of 200,000 paths at one week and at three months.
- **A package reads one path.** The levels at the expiries of a package's options are drawn once for the run, and
  the value a margin period earlier is read on the same path by every leg: an option against a forward that hedges
  it still nets there.
- **What moves** (tickets of four tenors valued on two dates, 20,000 paths, before against after). It follows the
  days between expiry and settlement. Uncollateralised, a EURUSD call's CVA and FCA fall 3.4 % at one week with two
  days between and 6.4 % with four, 0.3 to 0.6 % at one month, under 0.1 % at three months and nothing at eighteen.
  Margined, its total falls 3 to 11 % at one week, 1 to 5 % at one month and 0.6 to 2.3 % beyond. A BTC option's
  uncollateralised CVA falls 2.1 % at one week with one day between and 8.2 % with three; margined, 1 to 4 % at one
  week and one month.
- **The option workbooks** (`xva_fx_option`, `xva_crypto_option`) rebuild the level at the expiry and the last
  step's lag in cells: 99 checks under each margin preset. Methodology v1.47.
- **Stated, not changed.** On a digital asset, an at-the-money option's expected payoff on the regime paths is below
  its mark, by 5.5 % at one week (the methodology has carried this at one month and beyond; the last step's error
  had been hiding it at short expiries). The netting-set engine behind the incremental charge still fixes an
  option's payoff on its own grid date.

## 0.63.0 · 23 November 2026

**The XVA workbooks of currency and digital-asset tickets are the ticket's own run, and two defects the new option
workbook showed are fixed.** Two workbooks are rebuilt and two are new. Two figures change.

- **Changed: an option's XVA run starts from the ticket's price.** The exposure of an option on a currency pair or a
  digital asset read the forward and the discounting at the expiry, where the ticket prices the option on the forward
  to settlement, discounted from the settlement date. The run's value today stood below the ticket's price
  by 0.04 to 0.09 % on an eighteen-month EURUSD call and by 0.09 to 0.18 % on a three-month one (two or four days
  from expiry to settlement), and every exposure carried that. The paths now read both at the settlement, on every
  path and a margin period earlier, for every style; the value the exposure starts from is the ticket's price to
  rounding (an American option's is its tree price, and it is run as its European on the paths, as before).
  Measured before against after: an uncollateralised EURUSD call's CVA and FCA rise by those amounts; margined,
  every charge moves under 0.1 %; a BTC option's, under 0.01 %.
- **Not changed, and now measured: the last step of an option's run.** The paths fix the payoff on the grid date at
  or after the expiry, which for a single option is the settlement date, so the level has diffused for the days
  between the two. The expected value at that one date stands above the ticket's price by about √(T_s/T_e) − 1:
  0.1 to 0.4 % at eighteen months, 2 % at three months with four days between, and 8 % or more on a one-week
  option. It is the next fix.
- **Changed: one default for the vol of a pair with no surface.** The option's price and the XVA runs each had a
  table. An option on a digital asset with no surface saved was priced at the currencies' 10 %, where a forward's
  XVA run on the same asset used 55 %; GBPUSD, USDCHF and USDCAD stood half a point apart in the two. One table now
  (`pricing/fx_vol.DEFAULT_VOL_PCT`): the price's levels for the currency pairs, 55, 70 and 90 % for BTC, ETH and
  SOL; 10 % for a pair of two major currencies that is not in it (a forward's run used 9 %), 60 % for any other
  base (an option was priced at 10 %). What it reaches: an option's price, its valuation in P&L and in the credit
  engine, a forward's XVA run, each for a pair with no surface saved; and the credit engine's factor for a pair
  with fewer than thirty days of history, surface or not (GBPUSD 8.0 to 8.5, USDCHF 8.0 to 7.5, USDCAD 7.0 to
  6.5). On a ticket nothing changes for a pair with a surface saved, which on the hosted demo is every pair it
  lists.

- **A forward's XVA run** (`xva_fx`, `xva_crypto`). The book takes the forward the ticket's route reads from the
  account's market (the pair's stored spot, curves and points, the spot date) and runs eighteen months, where the
  ticket's own grid is the monthly one the book is written on. Where the pair has a surface each month steps at the
  surface's own vol, as the ticket does, and the Calibration sheet rebuilds every step's vol from the quotes. The
  engine's figures are held to `POST /api/xva/currency` to the cent. Until now the books priced a six-month forward
  from illustrative inputs at one vol, on monthly steps where a six-month ticket runs weekly ones.
- **A European option's XVA run** (`xva_fx_option`, `xva_crypto_option`). A bought call struck at the forward,
  eighteen months, in the ticket's flat-vol mode: one vol, the surface's at the expiry and strike, on every path. The
  option is valued by its closed form on every path and again on the level a margin period earlier; the capital
  add-on is at the option's supervisory delta. The engine's figures are held to `POST /api/xva/currency-option` to
  the cent, for the option as the ticket prices and books it.
- **Not rebuilt, and said so in the books and in the methodology** (v1.46): the ticket's default mode for an option,
  in which each path reads the smile; the other option styles; a sold option's checks; a ticket's fees; wrong-way
  risk as a default intensity tied to the asset; the capital of a Group 2b digital asset.
- `python -m scripts.check_workbook` runs the four currency books under each margin preset, with a surface and
  without one, on five valuation dates.

## 0.62.0 · 23 November 2026

**More of what a ticket shows can be rebuilt in a spreadsheet.** Five workbooks are new and one is corrected. Each is
generated in the Methodology tab from the account's own market, has its formulas evaluated against the engine outside
Excel, and, where it is an XVA book, has the engine's figures held to the ticket's own run to the cent. No figure of
a ticket changes.

- **A swaption's XVA run** (`xva_swaption`). A bought payer swaption, one year into a two-year swap, as the ticket
  books it. Until the expiry the trade is the option on each path: its annuity and forward swap rate in Bachelier's
  formula, at the normal vol the paths' own model implies. From the expiry it is the swap delivered, on the paths
  where the swap was worth having, and nothing on the others. An Option sheet rebuilds that vol from the model's exact
  price. 163 to 166 checks under each margin preset.
- **A floor's and a collar's XVA run** (`xva_floor`, `xva_collar`). The cap's book with each period the put, and a
  collar whose floor is written: a sold option is on the paths, the set's value takes both signs, and DVA and FBA
  are charged. 114 and 115 checks under each preset.
- **A floor's and a collar's price** (`floor`, `collar`). Each the ticket as it opens, on the leg it books; every
  period against the engine to a tenth of a cent; a Side cell for the party that wrote the option.
- **The forward of a currency pair** (`fx_forward`) is carried from the pair's spot date and settles three months
  from it, as the ticket's does. The book carried from the valuation date and stood about 1.6 pips from the ticket
  on a three-month EURUSD.
- **The methodology** (v1.45) has a table of which instrument has which workbook and which has none, a replication
  paragraph for each new book, and says which books have been opened in Excel itself (the swap's and the cap's XVA
  books) and which are checked by an evaluator outside it.

- **Found by the swaption book, and stated, not yet changed.** The price a swaption's XVA run starts from takes the
  swap as starting on the expiry date; the paths exercise into the swap from its own start, two business days later.
  In the same model that is about 1.5 % of the option's value on the test market, so a swaption's exposure before
  its expiry is high by about that. The methodology and the inventory say so; the engine is to be changed after
  the launch, with its figures.
- **The swaption price workbook** could not be built on a 29 February; it can.

Still without a book, and stated in that table: the XVA run of an option on a currency or a digital asset; a
non-deliverable currency forward; a basis swap; a written or a receiver swaption. The XVA books of a currency and a
digital-asset forward rebuild the engine's arithmetic on illustrative inputs and are not yet held to a ticket's run.

## 0.61.2 · 23 November 2026

**The model inventory points at the findings as they stand.** The six public validation issues were read against the
code and brought up to date. The list of four conventions (#35) is closed: the cap's schedule was fixed in 0.59.0,
and the curve's gap fill and a swap's unadjusted accrual dates are stated conventions with their measured
differences. The one with a price effect, a caplet's option time to the middle of its period, has its own record
(#241). The inventory, and the evidence beside the methodology in the app, name them so. No figure changes.

## 0.61.1 · 20 November 2026

**A forward that fixes on a weekend no longer pushes the ticket's TRADE tab into a scroll.** On a day whose
three-month settlement date follows a weekend (a Friday, 20 November 2026 among them), a digital-asset forward
fixes on the Sunday before, and the note beside FIXING DATE said so in words long enough to take a third line: the
fees block slid under the footer and the tab scrolled inside its window. The note now reads "(a Sunday; published
daily)". Found by the journey that measures the tab, which failed on that date with no code changed. No figure
changes. The README's test counts are also brought up to date.

## 0.61.0 · 19 November 2026

**The confirmation of an option on a rate says it is an option.** From a walk of CONFIRM: seventeen tickets priced,
booked and confirmed on a local chain, and for each the signed record and the paper read beside the ticket. The
currency and digital-asset records were sound. No price, risk or XVA figure of a ticket changes.

- **A swaption's signed record was the swap it delivers and nothing else.** It held no buyer or seller, no expiry and
  no premium; its trade dates were the ticket's (the swap's as if it started at spot: a 1Y into 5Y option said it ran
  from spot for five years); and each leg's payer was read from the ticket's PAY or RECEIVE, so a bought and a sold
  swaption signed the same bytes and the sold one named the wrong payer. The option's side could be changed after
  signing and VERIFY would still have said the terms matched.
- **Record schema v3**, for a swaption, a cap, a floor and a collar only. A swaption's record names the buyer and the
  seller, the right (payer or receiver), the exercise style, the expiry, a Bermudan's exercise times as booked, the
  strike, physical settlement and the premium; its legs are the swap delivered on exercise, each with the payer it
  will have if the buyer exercises. A cap's, a floor's and a collar's record gains the premium and who pays it.
  **Every other product is signed under v2 as before, byte for byte**, and a confirmation signed under v2 is still
  re-derived and verified under v2.
- **The counterparty's own booking** of an option on a rate, made from a countersigned trade card, copied the booker's
  side: both books held the same side of the option, and the counterparty's valued it with the booker's sign. It now
  holds the opposite side, and the two bookings derive the same record.
- **The paper confirmation** prints an option as an option. A swaption: who bought it from whom, its right, exercise,
  expiry, strike, settlement and premium, then the swap delivered on exercise with its own dates. A cap, a floor, a
  collar: each option with its buyer, seller and strike (it printed the record's JSON under "floating leg, leverage
  0"), the rate and its periods, the premium. A record signed before v3 is printed as it was signed, and the sheet
  says what it does not hold. On a currency option an amount is grouped in thousands, a yes is a yes, and a payout
  names its currency.
- **The trade card** in a room says "You sell a payer swaption · expiry · strike · premium, you receive" and "You buy
  the cap · strike 4.5%"; it read "You pay fixed" and "You receive USD SOFR".
- **A premium is entered, never filled in.** A cap, a floor and a collar with no premium entered were booked with
  the model's value as their premium; a swaption with none. Now none of the four books a premium unless the desk
  enters one (typed, or with MODEL PREMIUM in the fees block), and the record, the paper and the card say "none in
  the record" where none was. The model's value is a mid: a premium is that with the charges on top. A cap booked
  from now on and opened again therefore shows no premium among its fees unless one was entered.
- **A booking that cannot be stated without a guess is refused a record**, with the reason: a swaption with no
  expiry date, an empty strike or one that is not the delivered swap's rate, no payer-or-receiver, legs booked
  against the option's right, a swap that starts before the expiry; a cap, floor or collar with no option on its
  leg, or whose side disagrees with it; a premium that is not a number of a size money has, without a three-letter
  currency or a date. A swaption booked before the ticket stored its expiry date is booked again to be confirmed.
- **A trade card of a trade already confirmed** shows the record it was signed under, not a newer version's hash.
- **The command-line countersigner** (`chain/tools/countersign.py`) prints the option's terms before it signs, and
  a swaption's legs as what would be delivered.
- **The cap's XVA workbook** (`xva_cap`) was opened in Excel by the project's owner on 19 November 2026: every row
  of its Checks sheet read PASS. The documents now say so.

Not changed, and stated: a Bermudan's exercise times are held as booked, in years from the trade date, not as dates.
After its expiry a swaption is still valued as the swap it delivers from the booked legs, whoever sold it and
whether or not it would have been exercised: exercise is not yet an event a trade records.
Seen on a local chain: a sold swaption, a Bermudan, a cap, a sold floor, a collar and a swap confirmed, anchored and
verified, the records and papers read. Methodology v1.44 (§ the canonical record).

## 0.60.1 · 19 November 2026

**The XVA tab says what its run did.** From the walk of the XVA tab of every instrument (sixteen runs, each component
read against the trade's value and side: no wrong figure). Words only; no figure changes.

- **A Bermudan swaption** is run on the paths as its European, exercised at the expiry only: its charges were the
  European's to the cent, under the tree's value, and the tab did not say so. The line under the chart says it, and
  the answer carries it (`basis.run_as`).
- **An American option** on a currency pair or a digital asset is run on the paths as its European, a lower bound:
  the tab said only AMERICAN.
- **A basis swap** shows no CVA, DVA, FCA, FBA or MVA and only KVA, because both floating legs are forecast off the
  one curve of the currency and the swap is worth nothing on every path. The tab says so (`basis.one_curve`), and
  only where the two legs do cancel: paid opposite ways on the same notional and dates, at a leverage of one, with
  no spread. Any other swap of two floating legs has exposure, and is not told it has none.
- **The swap's XVA workbook** was opened in Excel by the project's owner on 18 November 2026: every row of its
  Checks sheet read PASS. The documents said it had not been opened in Excel; they now say by whom it has and has not.

## 0.60.0 · 19 November 2026

**A cap, a floor and a collar have XVA.** Until now the XVA tab of these three tickets refused them in words, and a
counterparty's netting set left a booked one out of its exposure.

- **How it is valued.** A period of a cap pays what one unit grows to over the period, less one and the strike's
  share, when that is positive. On the exposure paths that growth is a product of the paths' own bonds, so its
  logarithm is normal with a variance known in closed form; each period is Black's formula on the growth at that
  variance. On the risk-neutral paths (a ticket's run) it is exact but for the two days of payment lag: the value
  before a period, during it and at its end are one formula, the value discounted along the path is a martingale,
  and expected exposure does not step when a period fixes. What a period pays is in the cash a margined run sets
  against the margin period's move.
- **A cap or a floor on a swap's leg is valued the same way now.** It was a caplet on a rate fixed at the period's
  start, at the market's at-the-money cap vol, with its payment in no cash flow. **Every capped or floored leg's
  exposure changes**, in the counterparty reports and the incremental charge: a sold five-year 4.5 % cap on a leg
  shows 7.3 to 7.4 % less mean exposure against us than before, and 15 % less at its peak (a flat 3.75 % curve,
  20,000 paths, three seeds).
- **What the figure is of.** The variance is the model's, calibrated to swaptions, not the vol the ticket prices the
  cap at. The tab prints both: for a five-year 4.5 % cap on the local stack's market, 71.0 bp through the ticket's
  formula against the ticket's 81.5 bp, so the paths start about a fifth below the ticket's price. A swaption has
  the same limit; it is stated in the methodology with the numbers.
- **Figures.** That cap, bought, ten million, uncollateralised, valued 19 November 2026, 5,000 paths over three
  seeds (42, 7, 11): CVA −2,157 to −2,129, FCA about −1,396, no DVA or FBA (a bought cap is never owed by us), KVA −10,917.
  Sold, it is the mirror: no CVA, DVA about +1,066.
- **Evidence.** Nineteen reference rows (the formula against the payoff simulated on the paths; the martingale; the
  continuous Hull-White price, which the engine's value stands 0.7 to 3.9 % below for periods one to three years
  on, by the variance a monthly grid leaves out; for a period that starts today the grid leaves out 44 % of it). The ticket's
  run against a netting set of the cap alone, within 0.2 %. A workbook, `xva_cap`, rebuilds the run in cells: its
  checks pass under each margin preset and with typed terms on five valuation dates (largest relative difference
  5e-11), and its engine side equals the ticket's route to the cent. Methodology v1.43, whose table of QuantLib
  comparisons is printed again from the suite (84 lines where it had 70).
- **Capital.** In a counterparty's netting set a cap and a floor each enter the SA-CCR rows as one option on the
  rate, with the standard's supervisory delta and their own side (a sold cap and a bought floor are short the
  rate). On a ticket the add-on is still on the whole notional.
- **Not done.** The ticket's capital add-on takes no option delta, as a swaption's. A finer grid, which would
  restore the near periods' variance. The payment lag's convexity is not in the value. The workbook is one bought cap and has not been
  opened in Excel itself. The charges have no outside figure, as for a swap.

## 0.59.1 · 19 November 2026

**The other tabs of a rates option ticket.** The second half of the walk of the tickets: the option styles on
currency and digital-asset tickets, spot, the NDF, the amortizing swap, and each rates option's DETAILS and
CASHFLOWS tabs. No price changes.

- **A swaption's CASHFLOWS** showed a swap made up in the browser from the option pricer's annuity: every accrual
  exactly one year, no payment lag, and two legs 24,929 apart on ten million at the at-the-money strike, under a
  line that said they add to about nothing. The tab now shows the legs the ticket books, valued by the leg pricer
  on their own dates (as a stored swaption's are): they add to 4. The browser's own table is removed.
- **A collar's CASHFLOWS** had a table with no rows. It lists the cap's periods and the floor's, each signed as it
  is held, with each option's vol; they add to the net.
- **DETAILS on a cap, a floor, a collar and a swaption** offered a swap's schedules of coupons, spreads and
  notionals, and a swaption's fee schedule, that nothing read. The tab says what is the case and that the periods
  are on CASHFLOWS; a swap keeps its schedules.
- **A currency NDF** says the day it fixes and the day it settles beside "non-deliverable" on the TRADE tab; the
  fixing date the price uses was shown on DETAILS only.
- **An amortizing swap** says on the TRADE tab that its notional by period is set on DETAILS, and that with none
  set it is a level notional.
- **Walked and found sound:** American, digital, barrier, double-barrier and touch options on a currency pair and
  on a digital asset (each prices on its first press, names its method, its vol's source and its levels), spot,
  the NDF's value against its forward's.

## 0.59.0 · 19 November 2026

**A cap, a floor and a collar are priced as they are booked.** Found by walking every ticket as a trader would:
the price on these three tickets and the value of the trade they book were two calculations.

- **What was wrong.** The ticket's price came from a schedule of the route's own: quarterly from two calendar days
  after the valuation date (a Saturday on the day of the walk), ACT/360 whatever day count the ticket showed, and
  the effective and maturity dates on the ticket were not read. The booked trade was valued on its leg's periods.
  And a booked cap read the 85bp desk default whenever its remaining life was not a quoted maturity of the cap
  surface, which is all but a few days of its life (5.0103 years on the trade date, just outside the hundredth
  of a year the surface was read within). On the local stack's market, valued 19 November 2026, a five-year
  4.5 % cap on ten million read 97,183 on its ticket and 105,015 once booked.
- **Now.** The three routes price the leg the ticket books, through the swap pricer, which is how a booked one is
  valued: the stored trade's value is the ticket's price to the cent (a test on the local stack, each product,
  either side). The cap surface is read between its quoted maturities, on the straight line in maturity, and held
  flat beyond the ends. That cap is 97,322 on its ticket and in the book. **The value of every cap, floor and collar
  ticket changes, and the value of every booked one whose remaining life is not a quoted maturity.** A booked
  cap, floor or collar, and a cap or floor on a swap's leg, steps in value on the day of the deploy; a cap's vol
  has no step in the P&L explain, so that day's step is in the residual.
- **The ticket.** A cap's or a floor's strike left blank is at the money (the forward of its own periods), the
  price says the rate and the booking carries it; an untouched cap was struck at 4.5 % and a floor at 3.0 % whatever
  the currency. A collar's strikes are typed. The vol field shows the surface's vol and where it was read once
  priced (it showed the text of an escape sequence). Text that is not a rate or a vol is refused in words; it was
  priced as 0 % or as nothing typed. The side signs every figure: a sold cap showed a bought one's value and risk.
  The ticket has no DIRECTION (pay or receive fixed means nothing on a cap). A line under the terms says the
  periods the price ran over, and goes when a term changes. A collar's "ZC SPREAD" was the distance between its
  strikes and is called WIDTH.
- **Swaption.** A sold swaption carries its sign on the ticket and in its scenario (the booked value and the
  exposure run already did). The swap it delivers is shown as it is priced and booked (fixed leg annual on ACT/360
  against the index flat) and is not open: its fields were editable, booked, and never read by the price. No cap or
  floor is offered on that swap's leg. A strike left at the money is booked only from a price of the terms on
  screen.
- **Swap.** Each leg's calendar is sent with the price and the par solve; it was booked and not priced. A basis
  swap's first leg is no longer labelled PAY FIXED. An index that is not the currency's overnight rate (a term
  rate, EFFR) says it is forecast off the overnight curve: a ticket prices on one curve a currency, so a basis
  between two indices of one currency is not valued.
- **Evidence.** The cap workbook is the ticket's own trade on the leg's periods; its cells are evaluated outside
  Excel against the engine and its engine figure is held to the route. Methodology v1.42. Three and six periods a
  year are refused by the three routes (a leg is not scheduled at them). The pinned sample book did not move.
- **Not done.** A vol typed on a cap prices the ticket; the booked trade is marked off the surface, and the ticket
  does not say by how much the two differ. The ticket's IR01 holds the vol; the stored trade's reprices the curve.
  The swaption pricer's own conventions (annual, ACT/360) are stated, not opened. No interpolation of the swaption
  grid. The new workbook has not been opened in Excel itself.

## 0.58.0 · 18 November 2026

**The rates XVA workbook replicates what a ticket's XVA tab runs.** No figure of the engine changes.

- **What was wrong.** Since 0.52.0 a rates ticket values the trade itself on the paths, and since 0.53.0 its
  charges are on the exposure discounted on its own path. The workbook still rebuilt the earlier run: a generic swap
  whose two legs settle every month, on today's discounting. Its cells agreed with that older calculation and not
  with the XVA tab, and the model inventory said so.
- **The book now.** The trade is a two-year swap from spot, both legs yearly, taken through the ticket's own booking
  path and the production schedule generator. Cell by cell: the rate factor on monthly dates from the valuation
  date; the bond over each step and to each of the trade's dates; cash rolled along each path; each floating
  period's growth; the trade's value by the engine's own cases (a fixed coupon at its bond; a floating period
  ended and unpaid, running with its accrued interest, or not begun); the cash paid; each path's discounting over
  the curve's; the value a margin period back, drawn on the value with its payments still in it; collateral,
  exposure and margin; then CVA, DVA, FCA and FBA on the path-discounted exposure, capital and margin funding.
- **Three ties.** The book's cells against the engine's figures on the same draws, evaluated outside Excel by
  `backend/scripts/check_workbook.py`: over a hundred comparisons under each CSA preset, on five valuation dates (a
  weekend's roll, a year-end, a month-end, a leap day among them) and at the book's own 200 paths, the largest
  relative difference 2e-10. The same with terms typed into the sheet (thresholds, a minimum transfer amount, a
  margin yield, margin carries, a wrong-way multiplier, each capital model) against the engine under the same
  terms: the presets have none of these, so nothing compared those cells before. And the engine's figures the book
  carries against the ticket's route: `POST /api/xva/simulate` for the same trade, parameters, paths and seed
  answers the same CVA, DVA, FCA, FBA, KVA, MVA and exposure at every date, to the cent.
- **The model validator recomputed it.** With code of its own and none of the engine's: the value on every path
  and date, the discounting weights, and CVA, DVA, FCA and FBA, to twelve digits, on four cases.
- **Found building it.** The first draft passed the settled cash to the waterfall with the wrong sign; its own
  cells agreed with it. The comparison with the ticket's route is what showed it, and is now a test.
- **What it does not cover.** One trade (pay fixed). A swaption on the paths, a seasoned trade, fees and wrong-way
  risk on a path are not in the book; a margin period longer than a grid step is not either, and the sheet says so.
  The tie to the route is on the book's own inputs: an account whose ticket runs on another day's curve or other
  parameters is not compared. The evaluation outside Excel needs a library the project does not require, so in CI
  those tests are skipped and the tie to the route runs; they run on a developer's machine and from the script.
  The book has not been opened in Excel itself by its builder.
- **Two reviews before it shipped changed it.** LIVE mode re-rolls the margin-period draws as the sheet said it
  did; an input on the Model sheet that no formula read is gone; the cells a reader types into have a check.
- **Size.** About 76,000 formula cells at 200 paths, 0.9 MB (the earlier book was about 60,000).

## 0.57.1 · 18 November 2026

**One request may send 256 kB.** No figure changes.

- **Why.** Every route read its body into memory before looking at it, and sign-up is open: one account could have
  posted hundreds of megabytes to any route and taken the single small server down for everyone. The security
  reviewer raised it on 17 November; two routes were bounded then, the rest were not.
- **The limit.** A layer in front of every route answers 413 for a body over the cap. One that declares a length
  over it is refused before a byte is read; every other body is counted as it arrives and refused the moment it
  passes the cap, whatever it says about itself, and under the cap is handed on untouched. A body that stops
  arriving is given up after thirty seconds. The cap is 256 kB (`RIJEKA_MAX_BODY_KB`, for a self-hosted desk
  loading its own book); the history import takes 4,096 kB from the scheduler alone. A ticket's request is a few
  kB, so nothing a desk does on a screen comes near it.
- **What the refusal says.** How large the request was and what one request may carry. On the hosted demo it adds
  that this is the demo desk, one small server shared by everyone trying it and not sized for heavy use, and where
  to write to run Rijeka for a desk of one's own. A desk a firm runs for itself is told only the sizes.
- **The same words on the limit that was already there.** An account that runs a heavy calculation more often than
  its allowance for a minute was told "wait a minute". It is now also told how many seconds until the next one is
  taken (and the answer carries `Retry-After`), with the same line about the demo. Nothing is held in a queue: a
  refused run is asked again by the user.
- **The security review before it shipped changed it.** The first version judged a body that declared its length
  on that length alone; a request that declares a small length and also says it is chunked may be framed by its
  chunks. The layer now counts every body. The larger cap of the history import was open to anyone before the
  route's own check ran; it now needs the scheduler's secret.
- **Tests.** Under the cap, at it and over it; a chunked body; a small length beside chunked; a length that is
  not a number; the history import with and without the secret; the setting and nonsense in it; a body that
  stalls; a sender who leaves; the browser reading the refusal; the wording on the demo and off it; the wait in
  the refusal for frequency.

## 0.57.0 · 18 November 2026

**A swaption's vol on the ticket is read from the swaption surface.** The methodology is v1.40. The value of every
swaption ticket on which no vol is typed changes.

- **What was wrong.** NORMAL VOL on a swaption ticket was 86.5 bp, a number typed into the page: the same for a
  one-month option and a ten-year one, into any swap, on any day, whatever the desk's surface held. The booked trade
  was then revalued at the surface's vol, so a ticket and its booking disagreed from the first day.
- **The vol now.** An untouched field shows the vol the desk's market gives the option: the point of the currency's
  at-the-money swaption grid nearest its expiry and tenor, the rule the booked option was already revalued on.
  Under the field: which point and which day ("surface 1Y×5Y · 2026-11-18", or "nearest point" when the option is
  off the grid). Type a vol and it is the vol, marked as an override, with a control that puts the surface's back.
- **The engine reads the market, not the ticket.** `POST /api/price/swaption` takes no vol to mean the surface's,
  and its answer names the tier (QUOTED, NEAREST, DEFAULT; MANUAL for a vol sent), the point and the surface's
  date. The ticket sends no vol unless one is typed, so the option priced is always the one on the ticket;
  `GET /api/price/swaption/vol` gives it the number to show before PRICE. A request that sends a vol is priced at
  it as before, now within bounds: above zero, at most 5,000 bp. A field that holds something else is refused in
  words, on the ticket and by the API.
- **QUOTED means on a grid point to within two per cent**: a year by the calendar is 365 to 368 days and reads as
  the one-year point on every trade date.
- **What moves, at the money** (the price is proportional to the vol): on the tests' reference market, 94.9 bp at
  one year into five against 86.5, +9.7 %. On the hosted demo the figure is whatever its surface holds that day.
- **What it does not do.** There is no interpolation between grid points, and beyond the grid's edges the edge
  stands (a three-month expiry reads the one-year row; the grid runs one to seven years into one to nine). Only the
  dollar has a surface, and it is synthetic: a swaption in another currency is priced at the desk default of 85 bp
  (it was 86.5, −1.7 %) unless a vol is typed, and the field says "desk default". A Bermudan is priced at the
  model's own volatility, as before; its field takes no vol and says so. Away from the money, where a smile is
  stored, the ticket is struck at the smile's vol (also over a typed one) while the booked option is revalued at
  the at-the-money point: there before, now stated in the methodology. The lookup has no reference comparison and
  no workbook.
- **A booked swaption with no vol stored** is re-priced on its ticket at the surface's point for its remaining
  time, as its P&L is; it was 86.5.
- **Booking.** The booked vol is the one typed, else the one the price being booked was struck at; a Bermudan's is
  the model volatility its tree priced at.
- **Two reviews before it shipped changed it.** The first version sent the number the field showed: for a moment
  after an expiry or a tenor changed that was the previous option's vol, and it would have been priced as if typed
  (both reviewers). A typed zero showed as an override and was quietly replaced. The tier read "nearest" for a
  one-year option on trade dates where the year had 366 or 367 days (the model validator's sweep).
- **Tests.** The lookup's tiers; the route with and without a vol and the new read route, on the local stack; the
  field's default and its words; the booking; a journey of the ticket (the default, its source, another expiry,
  below the grid, a typed vol).

## 0.56.0 · 18 November 2026

**A swaption expires on a tenor out to ten years or on a date typed in.** The methodology is v1.39. A European
swaption's ticket value changes where its tenor is not a whole number of 365-day years.

- **What was wrong.** OPTION EXPIRY was a list of seven tenors to five years. It took no date and showed none, so a
  desk could not strike an option expiring on a given day, or beyond five years, and could not see which day a
  tenor meant.
- **The field now.** OPTION EXPIRY lists 1M, 3M, 6M, 9M, 1Y, 2Y, 3Y, 4Y, 5Y, 7Y and 10Y, and EXPIRY DATE beside it
  shows the date. Type a date and it is the expiry (the list then reads DATE); one that is not after the valuation
  date is refused in words, and nothing is priced or booked on it. Under them the ticket says
  which swap the option delivers: its start and its end.
- **A tenor is calendar months**, from the valuation date, moved off a weekend. It was a count of days (a year as
  365.25 of them, rounded), so a three-month expiry struck on 18 November fell on 17 February. The ticket holds no
  holiday calendar: an expiry that would fall on a holiday is typed as the date wanted.
- **The option's time is the days to the expiry over 365**, as the booked option was already revalued for P&L, VaR
  and the ladder; a ticket priced a tenor at its nominal fraction of a year. At the money the price moves by
  the square root of the ratio: nothing for one year of 365 days (+0.14 % for the 366 of a year with a 29 February
  in it), +0.41 % for three months of 92 days, +0.21 % for two years of 733 days, +0.04 % for ten years of 3,653
  days (closed form, the time alone: the forward and the annuity also move with the dates by a day or two). The exposure paths measure the same
  option in years of 365.25 days, 0.07 % less time: stated in the methodology, not changed here.
- **The swap delivered ends on the right day.** Its two dates were both moved by one count of days, which ended a
  five-year swap a day short whenever a 29 February fell inside it (a 1Y5Y struck on 18 November 2026 ended on
  19 November 2032). It now starts that many days after spot and runs its tenor by the calendar. Neither date is
  adjusted for a weekend in the ticket's price, as before: a stated limit.
- **A booked swaption opened from the blotter** shows the expiry and the delivered swap it was booked with, read
  from its terms and its legs. A European's ticket values the option on the time it has left; it used to value it
  on its original tenor however long ago it was struck. Past its expiry it is the swap it delivered and no option
  is priced. A booked Bermudan keeps its whole years.
- **A Bermudan** takes a tenor only (its tree steps in twelfths of a year); the date field says so.
- **Tests.** The expiry helper (tenors, weekends, a typed date, a date refused, a Bermudan, a booked trade, the
  delivered swap across a leap day), the booking of a typed date and the refusal of a past one, and two journeys
  (the list, ten years priced, a date typed, the request's time and dates, a past date refused, a Bermudan; a
  swaption booked on a typed date and opened again from the blotter with its own dates).
- **Three reviews before it shipped changed it.** The model validator and the independent reviewer both found that
  a swaption booked under the new rule would have re-opened with the old rule's end date, a day short; the ticket
  now reads a booked trade's dates from its legs. A date typed in the past priced a one-day option. The first
  draft put the option's time on years of 365.25 days; the booked option is revalued on 365.

## 0.55.2 · 18 November 2026

**A ticket's footer shows the value with and without its fees.** No figure changes; where two of them stand does.

- **What was wrong.** A ticket's value net of its fees stood only at the right of the FEES block. The footer, where
  the value is read after PRICE, showed the value before fees and nothing else: an option with its premium entered
  showed OPTION NPV and no sign that a premium had been taken off anywhere.
- **The footer's order, on every instrument:** the value, then **PV OF FEES**, then **NET OF FEES**, then the
  sensitivities. A swap, a swaption, a cap, a floor, a collar, a currency forward and option, a digital-asset
  forward and option and a package of legs all read the same three places. A ticket with no fee shows neither
  figure. The FEES block keeps its own line.
- **Three figures that add up.** An option on a currency pair or a digital asset names its premium in the footer,
  unsigned, paid or received. With a fee on the ticket its first figure is instead the option's value with its
  sign (OPTION NPV), so the value, the fees and the net read across whichever side was taken; a package of options
  likewise (PACKAGE NPV).
- **One line, as before, on a monitor.** With the two figures a currency ticket names its sensitivities without
  their units (the TRADE tab's tiles carry them, as a package of six already does), and a swap's leg split gives
  way to them (CASHFLOWS has it). When the strip then holds seven or eight figures the word STRUCTURE gives way
  too. A ticket without fees is as it was. The phone's footer is not changed: it folds a long name as before.
- **A package's net was its first leg's.** The FEES block of a package of legs took the first leg's value for its
  net of fees; it takes the package's, as the footer shows it, and shows none until every leg is priced.
- **Tests.** A journey of thirteen tickets (nine instruments, a swap with a cap, a sold option, and the two longest
  strips again in a 1280 by 720 window): the order, the sums against the API's answers, one line, clear of the
  buttons, the figures still there on another tab. A unit test of the value a package's fees are taken off.
- **Two reviews before it shipped changed it.** The first version kept the strip on one line with a rule on the
  ticket window that would have moved pop-ups inside the ticket and stopped the phone's footer folding its names
  (the independent reviewer); and an unsigned premium received stood beside a negative net (the design keeper).

## 0.55.1 · 18 November 2026

**The rates history backfill finishes the job, and says what it did.** No figure of the engine changes.

- **What was wrong.** 0.55.0 made the backfill leave alone any rates curve a desk holds rows of its own for, so a
  self-hosted desk's imported curves are safe. The hosted demo's template account also holds rows typed in by hand
  last spring, so on the hosted demo the backfill kept one curve's old history (30 observations where the others had
  two years) and could not say so: the page read the answer "started" as the result and showed nothing. Rows the old
  feed wrote before the two-year window, and on weekends, were not remade either.
- **The backfill now remakes every stored day** of a rates curve it writes, not only the window's business days:
  a day before the window or after it, and a weekend's (which carries Friday's curve). A curve it does not write,
  because the desk holds rows of its own in it, is still left whole, the old feed's rows in it included: on the
  hosted demo that curve becomes the generator's only by the second action below.
- **The page says which curves hold the desk's own rows** (Configurations → VaR settings, the risk-factor history:
  a count beside each rates curve) and **shows the result when the run has finished**, beside the button: rows
  written by curve, and the curves kept as they are. A run that has not reported an end after twelve minutes is
  said to be unfinished, not left as "started".
- **Replacing the desk's own rows is an explicit, second action**, in two presses on the page:
  `POST /api/risk/history/backfill?replace_own=true`. It writes the generator's curve over every stored day of the
  five rates curves, whoever wrote the row; the desk's rows are not kept anywhere. Its door is narrower than the
  backfill's: the account that holds the rows (the template account) or an administrator. Not a firm's admin, not
  the risk role and not the scheduler's secret: two reviews found that every demo account is the admin of its own
  firm and can give itself the risk role, while the history is the template's, read by all of them. Without it
  nothing a desk entered is touched, as in 0.55.0. A venue's marks are never replaced, with or without it.
- **Tests.** Two on the function (kept by default; replaced, with every stored day, when asked), two on a real
  local database (a desk's rows and the old feed's, before the window, after it and on a Saturday, through both
  runs; who is refused and who is not), and a journey of the page (the count, a backfill's result, the refusal,
  the two presses, the request each sends).

## 0.55.0 · 18 November 2026

**The hosted demo's interest-rate market is synthetic.** The methodology is v1.38. Every rates figure of the demo
changes once, with the market it is valued on; no formula changes.

- **Why.** The demo built each overnight curve from a published fixing and government yields. The firm holds no
  licence for any benchmark, and the administrators of some require one to build a curve from or to value with. So
  the demo reads none: no fixing, no yield, no quote of any publisher, for any currency.
- **What it prices on now.** One stated generator (`backend/market_data/synthetic_rates.py`): a parametric curve per
  currency with hand-set levels. On 17 November 2026 a curve is its parameters; on every other business day three
  factors (level, slope, curvature) have walked from that day, reverting at 5 % a year, on shocks drawn from a
  seeded hash, scaled per currency. A curve is a pure function of the currency and the date, so today's quotes,
  each day's overnight fixing and the history that VaR and the exposure calibration read all come from the one
  function and agree. The recipe is in the methodology and on the public endpoint
  `GET /api/market-data/demo/sources`, to the hash step and the seed: a reader can rebuild any curve to the digit.
- **What it does, measured.** A ten-year rate moves 3.6 bp a day in USD, 3.1 in EUR, 3.7 in GBP, 2.1 in CHF and 1.8
  in JPY, with a correlation of 0.50 between USD and EUR. Over twenty years around the set day USD quotes ran from
  1.5 to 5.9 % and CHF from −1.6 to 1.2 %, and all 2,610 curves sampled bootstrapped.
- **Two reviews before it shipped changed it.** The model validator found the first version's factors reverted in
  weeks, so a rate could never leave its hand-set level by more than a fifth of a per cent, and that the text did
  not give the hash step; both mended. The independent reviewer found that a press of BACKFILL on a self-hosted desk
  would have replaced curves the desk had imported or typed in: the backfill now remakes only rows the demo wrote
  and leaves a curve the desk holds rows of its own for entirely alone.
- **What it says about itself.** The screens, the public sources list, the README and the methodology call the
  rates market synthetic. The curve ids keep the names of the conventions each is bootstrapped with. Tickers beside
  the quotes are labels for a desk that connects its own feed.
- **The default quotes on the curves page** (about 470, shown before the API answers) were typed in during March
  and their origin was not written down. They are now made by a script from the same recipe
  (`backend/scripts/synthetic_rates_defaults.py`, which also checks the file).
- **What changes for a demo account.** Curves, prices, sensitivities and adjustments on rates move to the new
  market. The stored rates history is replaced by the generator's when the history is next rebuilt (Risk →
  settings), so past days' values and VaR change once; a day's P&L, a VaR or a backtest pair stored before that
  was struck on the earlier market and is not comparable with those after. Rates volatilities were already synthetic. Currency and
  digital-asset spots, digital-asset option marks and the Federal Reserve's published projections are unchanged.
- **The pinned sample book** is valued on the new market: 65 of its 87 figures move (the swap paying 3.75 % is worth
  18,387 where it was −123,655, because the synthetic five-year rate stands 31 bp higher); the 22 that do not read
  no rates curve.

Not done, and said: the generator's moves are Gaussian with no jumps and no meeting dates, around hand-set levels of
one day, so VaR, the backtest and exposure on rates describe the generator and not any market's tail; the Swiss
franc curve sits near zero and its short end is below zero about as often as above; there is no holiday calendar in
the generator; nothing outside this code stands behind it (no library has a counterpart): the validator's own
rebuild of the formula is the second derivation; the implied policy path on the home page is
read from the synthetic curve; measurements quoted in the methodology before v1.38 were taken on the earlier test
market and are dated; a self-hosted desk connects its own market data and none of this applies to it.

## 0.54.2 · 17 November 2026

**The two migrations of 0.54.1 are approved.** No code changes.

- A counterparty's margin basis defaults to MODEL in the database, and the records that held the column's old
  default are set to MODEL (`2026-11-17_im_model_default.sql`). Every screen already showed them so.
- The version column on legal entities that nothing read is dropped (`2026-11-17_legal_entity_margin_version.sql`,
  approved as destructive, after 0.54.1 was read back from production: an older API named the column).
- Both are applied by the runner when this release's API starts; `GET /api/ops/health` reports them under `schema`
  and counts them under `migrations`.

Still to do: the constants that read a record's old default, and the seed's legacy record, go in a later release
now that no record holds it.

## 0.54.1 · 17 November 2026

**Nothing is named for a methodology the firm holds no licence for.** No figure changes. The methodology is v1.37.

- **The licensed margin methodology is named once, in the methodology document,** in the sentence that says it is
  not computed. Everywhere else (the screens' notes and tooltips, the API's answers, the workbooks, the README, the
  roadmap, the licence file's list of what the engine holds, this changelog's past entries) the initial margin is
  what it is: the amount the desk sets, or the engine's own estimate, which is not an industry margin model. One
  tooltip still described a margin derived from that methodology's risk weights, which the engine stopped doing on
  10 November: corrected.
- **The old request field is gone.** The XVA routes read the desk's margin as `im_usd`; the older name in millions
  is no longer read, and a request that still carries it is refused (422) with what to send instead: ignored
  silently it would have been answered with the engine's estimate where the desk had typed an amount (the
  independent reviewer). The app has sent `im_usd` since 10 November.
- **Two record fields, by migration, on the owner's word.** A counterparty's margin basis still defaults in the
  database to the old name, and legal entities carry a version column nothing reads. The code no longer writes or
  reads either (a record holding the old default is shown as MODEL, as since 0.30.3). Two migrations are written
  and not applied: the default and the stored values become MODEL, and the column is dropped. `GET /api/ops/health`
  reports both under `schema`.

Not done, and said: the design paper in `docs/` discusses that methodology and is left as it is; the name stands
in the repository's history. "Once" is what a reader of the screens and documents sees: in the code the old value
is still recognised where a record made before the migration, or a request with the retired field, has to be read
(constants in four files and the health checks), in the two migrations, and in tests that assert its absence;
those constants go when the migrations have run.

## 0.54.0 · 17 November 2026

**Two corrections from putting one trade through every XVA run.** The methodology is v1.36.

- **The counterparty run's capital charge is on each trade's own asset class.** The run behind the counterparty
  report, the incremental charge on a ticket and the XVA P&L took the interest-rate add-on on the set's gross
  notional, whatever the set held. A six-month EURUSD forward of 10 million was charged a KVA of −78 in the set
  where its ticket says some −1,400; a forward on ten bitcoin, nothing where its ticket says some −1,100. The set now
  carries its SA-CCR rows, the ones the capital report charges on: −1,388 against the ticket's −1,409, and −1,030
  against −1,109 (one day's market, 4,000 paths on the ticket). By hand from the Basel text a six-month forward of
  11.6 million dollars is −1,465.16, and the engine gives that to nine digits (the model validator; now a test).
- **Every set's capital charge can change, not only a forward's.** A swap alone, and two swaps the same way: the
  same to the cent. A swaption alone: −8,014 where it was −13,214, because it enters at its supervisory delta. A
  swap and its mirror: nothing where they were charged −14,511 on their gross notional, because they offset in one
  hedging set. What the mapping had to assume (a cryptoasset run as Group 2a where its ticket's default is Group
  2b, a stand-in rate, a trade it could not map) is in the answer of the counterparty report and of the incremental
  charge; a set whose rows cannot be built is charged as before and says so (the independent reviewer).
- **Under a margin agreement a payment takes its collateral with it.** Where the charges are read on a step's
  average (a currency or digital-asset ticket, a package), a leg that settled was taken out of the value at the
  step's start and not out of the collateral: the whole payment stood as owed for half a step. On a margined
  calendar spread whose near leg pays 1.7 million: DVA 49.33 where it is 0.90, FBA 15.27 where it is 0.28; without
  initial margin, DVA 173.49 where it is 109.83. A single forward or option, and an unmargined package, are
  unchanged.
- **Why a forward's ticket and its set differ, measured.** The ticket steps weekly and reads the exposure averaged
  across each step; the set steps monthly and reads each step's end, so a trade stands in the set until the first
  monthly date after it has gone. In closed form, a forward that settles on a monthly date is charged that way
  10.6 % more CVA at six months, 2.9 % at two years and 1.2 % at five than on a fine grid; the ticket's reading is
  0.2 % and 0.03 % less. On the stack's market the set's CVA of a six-month EURUSD forward stood 8 % above the
  ticket's. This is said, not mended: the
  averaged reading on a monthly grid understates a five-year swap's CVA by 2 % against ORE (a coupon would leave
  up to a month before it is paid), where the step's end is 0.3 % off.

Not done, and said: a payment carried to its own date inside a step, which would mend the forward without hurting
the swap; a digital asset is drawn with volatility regimes on its ticket and one lognormal volatility in a set (DVA
18 % apart on a six-month bitcoin forward); the set's risk weight and hurdle are the firm's settings and the
engine's defaults, not a ticket's. The pinned book reaches neither change (it holds no counterparty-run charge,
whose set other tests edit, and no margined package): each has its own test. The first XVA P&L and counterparty
report after this release carry the KVA change as if the market had moved.

## 0.53.0 · 17 November 2026

**The exposure is discounted on its own path.** The methodology is v1.35. Found by running one swap through an
outside engine and this one like for like.

- **What was wrong.** CVA, DVA, FCA and FBA are each an expectation of a discounted amount, E[D(t) · V±(t)]. The
  waterfall took the expected exposure and multiplied it by today's discount factor, P(0,t) · E[V±(t)]. The two are
  the same only where discounting and exposure are independent, and on a rates trade they are not: a receive-fixed
  swap is owed most on the paths where rates have fallen, which are the paths discounted least. On a five-year
  receiver CVA was 2 % too small and DVA 2 % too large; a payer the other way; more on a longer trade.
- **What it does now.** Where rates are simulated (a rates ticket's trade, a counterparty's netting set, the
  incremental charge, the capital report's cost profiles) each path's exposure carries its own discounting. ColVA
  reads the margin balances the same way. The answer of a rates run says which it used (`basis.exposure_discounting`).
- **Two outside figures, the first for an adjustment.** Against a strip of QuantLib swaptions on a yearly grid, a
  six-year receiver's unilateral CVA stands within 0.4 % of the strip and its DVA within 0.7 % over four seeds of
  40,000 paths (one seed carries about half a per cent of sampling error); on the same paths the old calculation
  stood 2.2 % lower on CVA and 2.3 % higher on DVA at every seed. Two new rows of the reference suite, 436 in all,
  and a test of that difference. Against ORE (the Open Source Risk Engine, 1.8.17) on a five-year overnight swap with the same curve,
  dates, Hull-White parameters and survival curves, on a weekly grid: expected exposure within 1 % at every date
  read, unilateral CVA 0.24 % and DVA 0.17 % below ORE's. The ORE run was made by hand and is not part of the build.
- **What moved**, on the booked five-year swap paying 3.75 % with no margin (500 paths): CVA −2,600.54 to −2,546.49,
  FCA −1,682.70 to −1,647.73, DVA 2,507.85 to 2,541.38, FBA 776.24 to 786.62; KVA and MVA the same. Margined, a
  cent on FCA.
- **A constant exposure is charged as it was.** The weight is each path's discount factor over today's curve's with
  its sample mean set to one at every date, so the sampling error of the paths' own mean discount factor is not
  carried into a charge (the independent reviewer); what is left is the co-movement of discounting and exposure.
- **The pinned book now holds the ticket's own run.** Its XVA cases sent no trade and were answered with the
  generic swap, so this change moved none of its figures; fourteen figures of the trade's own run are added.

Not done, and said: a currency or digital-asset ticket simulates no rates and is unchanged; a request that carries
no trade is still answered with the generic swap, at today's discount factor, and the `xva_rates` workbook rebuilds
that; KVA and MVA are expected amounts on today's curve; the exposure chart is undiscounted, so CVA cannot be read
off it by a discount factor; a netting set in several currencies is discounted on the account of the curve its values
are reported on. Also found by the same comparison and not mended: interest inside a monthly step accrues at the rate
known when the step begins, so the spread of a swap's value just before a yearly coupon is about 1 % low (0.1 % on
CVA). Not yet run against ORE: margined exposure, FCA and FBA, a swaption, the currency products. The first XVA P&L
and counterparty report after this release carry the change as if the market had moved.

## 0.52.0 · 17 November 2026

**A rates ticket's XVA is of the trade itself.** The methodology is v1.34. The second finding of putting one trade
through every XVA run.

- **What was wrong.** The XVA tab of every rates ticket ran a generic swap: the ticket's notional, coupon and
  original tenor, with both legs settling every month. Three things were not in it. A swap that pays yearly still
  has a year's net coupon at stake near its end, and the generic swap showed almost none. A stored trade was run
  at its original tenor, not what is left of it. And a swaption's expiry, tenor and volatility were sent by the
  tab and not read by the run: its figures were a swap's of expiry plus tenor (on a one-year into five-year payer,
  a DVA more than three times the option's), while a box on the tab described a two-phase simulation that did not
  happen.
- **What it does now.** The tab sends the trade as it would be booked, or a stored trade's id, and the paths value
  its legs on their own dates: each fixed coupon, each floating period with the interest accrued so far, a
  swaption as the option to its expiry and the swap after. This is the valuation the counterparty run uses, on
  the ticket's own curve, Hull-White parameters, spreads and margin terms. The line under the chart says what
  the paths valued, from the run's own answer; the box is gone.
- **The ticket and the netting set agree.** For a trade alone in a netting set, on one valuation date, with the
  same paths and spreads, the two runs are one calculation: within 0.2 % on CVA, DVA, FCA and FBA, within 0.5 %
  on KVA, and date by date on expected exposure. They stood three to five times apart on a par swap two
  releases ago.
- **What moved**, on the booked five-year swap paying 3.75 % with no margin: CVA −2,111 to −2,551, DVA 1,984 to
  2,448, FCA −1,366 to −1,651, FBA 614 to 758, KVA −5,871 to −5,448. A bought swaption: no exposure against the
  desk before its expiry, where there was a swap's.
- **An outside figure for the exposure, the first.** On a coupon date a swap is what is left of it, so its
  discounted expected exposure there is the price of a swaption. The engine's figures stand within 1.3 % of
  QuantLib's Hull-White swaption prices at every yearly date of a six-year swap, both sides, inside two standard
  errors: ten new rows of the reference suite, 434 in all. The model validator ran the same at 100,000 paths on a
  flat curve: within 0.4 %. The adjustments read from the exposure have no outside figure yet.
- **A cap, floor or collar has no XVA yet.** It is not valued on the paths, and the run says so in words where it
  used to answer with a swap's figures.
- **A margined swaption.** After exercise its swap's coupons are payments on the paths where it was exercised,
  and are taken out of the margin period's bridge as a swap's are since 0.51.0 (the model validator).
- **A trade body is bounded before it is read**, on this route and on the incremental charge: 24 legs, 200 kB,
  dates within 61 years (the security reviewer: schedules were generated for whatever was sent). A refusal is in
  the engine's own words and does not repeat the sender's.
- **Two engines, two figures, both shown.** The paths start at their own value of the trade, which is reported
  beside the pricer's (68 apart on −122,568 for the booked swap); the paths are not moved to meet the pricer, and
  the all-in figure is the pricer's value and the adjustments.
- The counterparty report takes one step length for its monthly grid, the mean one, and the set's longest
  remaining life for its capital add-on (it took the first month's length and the grid's end): its figures move
  by a fraction of a per cent. The capital report is unchanged: it reads its stock over the first month and
  keeps that month's own length.

Not done, and said: a cap, floor or collar on the paths; a swaption's capital add-on is on its whole notional,
with no adjustment for the option's delta; a Bermudan swaption runs as its European; an option on the paths is
valued at the volatility the paths' own model implies, not the ticket's, and the line under the chart gives both;
a trade already running starts on the paths with its past floating interest at today's rate, not its fixings; a
grid date a day or two before a coupon's payment (a weekend) shows that coupon still to come, a quarter above
its neighbours on a five-year swap; the grid's step is the mean month, and the capital report still takes the
first month's (each step's own length is the mend, not in this release); "bp on rate" for a swaption is over the
life from today, not the underlying's annuity; the replication workbook `xva_rates` rebuilds the generic swap,
and says so, and the trade's own paths have no workbook. A request that carries no trade
(a tab opened before this release) is still answered with the generic swap, and the answer and the tab say so.
One run is bounded by the trade's length times the paths. The first XVA P&L and counterparty report after this
release carry these changes as if the market had moved.

## 0.51.1 · 17 November 2026

**The documents name their evidence: the QuantLib reference suite.** No figure changes. The methodology is v1.33.

- Every product is repriced in QuantLib on every commit (`backend/tests/reference`), and that suite is the
  evidence the validation notes, the model inventory, the methodology and the README point to. The older
  comparison report kept under `model_validation/` and the sentences that cited it are removed; the folder is
  where an independent validator's report is filed.
- Comments in the pricing code that named a convention by a vendor's screen name it as the market's convention.

## 0.51.0 · 17 November 2026

**A correction in counterparty credit: a swap between coupon dates.** The methodology is v1.32. Found by putting one
trade of each product through every XVA run and laying the answers side by side.

- **What was wrong.** The credit engine values a swap's floating leg from the path's bonds. Between coupon dates it
  valued the running period as if it reset on the valuation date, leaving out the interest accrued since the
  period began. The fixed leg carried its whole coming coupon. A swap whose two legs pay on the same dates (the
  dollar OIS swap the ticket books) therefore showed the fixed coupon building up with nothing against it: a
  receive-fixed par swap, worth nothing on average, stood at +34,628 a month into the year and +375,222 eleven
  months in on ten million at the par rate of a flat 4 % curve, and fell back at each payment. The leg also ran
  to its last payment date where it should run to its last period end, which overvalued a leg that pays two days
  after each period by 2,319 on ten million at the start of a five-year swap (the model validator and the
  independent reviewer).
- **Where it reached.** Every swap in the counterparty report (expected exposure, PFE, EPE, CVA, and the limits
  read against them), the incremental charge shown beneath a ticket's XVA, the capital stock of a swap, and the
  XVA P&L, which reads the report. A ticket's stand-alone XVA figures and every price were not affected.
- **What it does now.** Each floating period is valued on its own dates: before it begins, while it runs (with
  the interest accrued so far: one unit from the period's start, grown along the path at each grid step's own
  bond), and between its end and its payment. The floating coupon is a cash flow of its step, as a fixed one is,
  the path's own amount.
- **A coupon is not a market move over the margin period.** Under a margin agreement the value a margin period
  back is drawn by a bridge between grid dates, with noise from the spread of the step's change. In a step that
  holds a coupon that spread was the coupon's: the margined exposure at a yearly swap's payment dates stood 8 %
  to several times above what the market leaves over ten days, and tens of thousands on ten million at the last
  payment, when nothing is left to move (the model validator; it held for fixed coupons too, from before this
  release). The bridge is now drawn on the value with its payments taken out and the payments put back, in the
  exposure step, in the credit engine's CVA of a margined set and in the capital report's margined regimes.
- **What moved.** A five-year par swap alone in a netting set, no margin: receive fixed, CVA −7,398 to −3,424
  and DVA 568 to 1,877; pay fixed, CVA −1,149 to −3,799 and DVA 3,655 to 1,692. The
  ticket's run says −2,576 and 1,599, and −3,236 and 1,273: the two engines were three to five times apart and
  are now 20 to 30 % apart. What is left is the ticket's run, which values a swap whose two legs settle every
  month and not the trade's schedule: near its end a swap that pays yearly still has a year's net coupon at
  stake, and the ticket shows almost none (next in this work). The pinned swap's capital stock under margin is
  higher (`GOLDEN_CHANGES.md`). A swap already running: its value at the start of the paths now carries the
  floating interest accrued to date, about −200,000 on ten million for a yearly leg half a year in, where it
  carried the fixed leg's accrual alone.
- **Checked** by a martingale identity that does not use the engine's formula: the value at each grid date,
  discounted along the path, averages to today's value of the coupons not yet paid, read off today's curve coupon
  by coupon. Discounted two ways (the engine's cash account; the trapezoid of the short rate), for yearly,
  half-yearly and quarterly floating legs, both directions, a two-day payment lag, a period ended and not yet
  paid, a start ten days back and ten days ahead, leverage and a spread, at every grid date, and to the dollar on
  the valuation date; and the accrual compared path by path with the
  integrated short rate, since a mean cannot see the spread across paths. The model validator derived it again
  with an account of the validator's own: the old value stood 53 to 1,800 standard errors from today's curve
  between coupon dates, the new within 1.6. The reference suite's martingale rows were of bonds alone, which is
  how this passed them.

Not done, and said: a period that began before the valuation date accrues its past part at today's rate, not from
its fixings; no library reference stands beside the martingale check for a swap between coupon dates. The first
counterparty report after this release differs from the stored ones by this correction: the XVA P&L of that day
carries it as if the market had moved, a limit's utilisation steps, and the value of a swap already running shown
on the report changes by its accrued floating interest. The other findings of the comparison are open: a
swaption's XVA on the ticket is a swap's; the netting-set run's KVA takes no asset class; the ticket simulates a
swap of its own, not the trade's schedule.

## 0.50.0 · 17 November 2026

**XVA, second of the corrections before launch: first to default.** The methodology is v1.31.

- **CVA and DVA count a default only while the other party has not defaulted first.** The counterparty's default
  costs the desk only if the desk has not defaulted before it; the desk's own default is a gain to it only if the
  counterparty has not defaulted before. Until now each party was charged as if the other could not default first
  (unilateral CVA and DVA). Each step's default probability is now weighted by the other party's survival at the
  middle of the step, with the two defaults independent of each other (Brigo and Capponi 2008; the bilateral CVA
  of Gregory's book; in Burgard and Kjaer the same weight comes from discounting at the rate plus both
  intensities). The methodology has the derivation.
- **Why now.** 0.49.0 left one thing said and not mended: the own-credit part of the funding benefit is in DVA,
  weighted by the desk's survival alone, and the basis part is in FBA, weighted by both parties'. The two together
  stood 4.8 % above the funding spread credited once on a five-year case with flat spreads (5.75 % on the tab's
  default curves, 13.6 % at ten years). With the weight in DVA the two are weighted alike and together are that
  spread, to a few parts in ten million flat and in a million on the curves.
- **What moved.** On the pinned five-year swap with no margin: CVA −2,090.55 to −2,039.04 (2.5 % smaller), DVA
  2,087.70 to 2,011.90 (3.6 % smaller), the total −6,535.51 to −6,559.81. The arithmetic is in
  `GOLDEN_CHANGES.md`: the desk's survival at the middle of the exposure is 0.975, the counterparty's 0.9635.
  Under a CSA CVA and DVA are a few dollars and move by cents. FCA, FBA, KVA, MVA and ColVA do not move. The
  effect grows with the length of the trade and with the other party's spread.
- **Under a wrong-way link the weight is read on the path.** Where a party's default is tied to the asset, its
  survival is read on each path, in its own default probability and in the weight on the other party's. A link on
  one party therefore moves both figures: the tied party's by the link, the other's a little through the weight
  (0.6 % of DVA and 0.3 % of CVA in the two cases the tests pin). A tied party's "if independent" figure is its
  charge with its own default on the curve and the other party as it is, so the difference shown beside it is
  that party's link alone, also when both are tied.
- **The unilateral figures are kept.** The answers of the four XVA routes of a ticket (`/api/xva/simulate`,
  `/currency`, `/currency-option`, `/currency-package`) carry CVA and DVA without the weight (`unilateral.cva`,
  `unilateral.dva`): what was reported until this version, for a reader who compares with a system that quotes
  them. The counterparty report and the capital report carry the weighted figures only. The screens show the
  weighted figures, and the definitions of CVA and DVA on the XVA tab say so.
- **Checked** against the exact probability of defaulting first with constant intensities and unequal loss
  rates (one part in ten million at 250 and 120 bp, one in ten thousand with a party at 4,000 bp); by the model
  validator, who derived CVA and DVA again from the definition on paths of the validator's own, by the exact
  probability and by simulating the two default times, and DVA plus FBA against the funding spread by quadrature
  on flat and sloped curves; and in the CVA and DVA cells of the three replication workbooks, whose formulas were
  evaluated on the engine's exposures and equal the engine to machine precision. Under a link the weight is
  stated by hand as the engine has it and checked for what must follow from the definition; it has no outside
  calculation (`tests/test_first_to_default.py`).

Not done, and said: the two defaults have no dependence on each other beyond the market path, and never come at
the same instant; a set is closed out at its risk-free value; the weight is read at the default date, so a
survivor that defaults inside the margin period of a collateralised set is not counted; the capital charge for
CVA risk is unilateral by rule and does not see the weight; under a wrong-way link on the desk's own default the
funding weight still reads the curves, so DVA plus FBA is the funding spread credited once only for the
independent DVA, and the link's effect on DVA stands on top; KVA and MVA are not weighted by survival; a spread
curve is still interpolated in a straight line between tenors (decided: left as it is). The first XVA P&L after
this release compares today's levels with levels stored under the old rule: the change in CVA and DVA appears in
that day's move as if the market had made it. The same holds for anything read against a stored counterparty
report: a CVA limit's utilisation steps down by the size of the weight (about 2.5 % on a five-year set at the
default spreads) on the first run after the release.

## 0.49.0 · 17 November 2026

**XVA, first of the corrections before launch: the funding adjustment.** The methodology is v1.30.

- **The funding benefit no longer repeats DVA.** A desk's funding spread is its own credit spread plus a basis. On
  what the desk owes, DVA already credits it with its own credit spread, and the funding benefit was charged on the
  same exposure at 55 % of the whole funding spread: the credit part was counted in both. FBA is now charged on the
  basis alone, the funding spread less the desk's own credit spread, step by step and never below zero (after
  Morini and Prampolini, and Burgard and Kjaer, on counting once what can be realised once; the rule is this
  engine's). The cost, FCA, stays on the whole funding spread: on what is owed to the desk the credit is the
  counterparty's, which is CVA. The two stay two figures. The 55 % ratio, a default that was not derived, is gone
  from the engine, the tabs and the workbooks.
- **One reading of a spread curve.** A spread quoted for a tenor is a term spread: the credit triangle already read
  a CDS curve so, which makes DVA charge the forward spread of each step. The funding curve is now read the same
  way in FCA, FBA and MVA, so the two spreads in the basis are spreads of the same step and DVA and FBA together
  credit the funding spread once. On a rising funding curve FCA and MVA are higher than before: on the tab's
  default curve (42 to 62 bp from one year to ten) the funding cost of a swap-like exposure is 12 to 14 % larger
  at five and ten years than under each tenor's own spread. A flat spread is unchanged. MVA on a term curve is
  checked by hand in the tests.
- **Funding runs only while the trade is alive.** FCA and FBA are weighted, step by step, by the chance that
  neither party has defaulted.
- **What moved.** On the pinned five-year swap with no margin (flat spreads): FCA −1,423 to −1,319, FBA 1,532 to
  623, the total −5,731 to −6,536. Under a CSA the funding legs are a few dollars and move by cents. CVA, DVA, KVA
  and ColVA do not move. The pinned figures that moved are in `GOLDEN_CHANGES.md` with their arithmetic. A run on
  the tab's default curves, which slope upward, moves further in FCA and MVA than the pinned one.
- **No sign is set at the end of a run.** Each adjustment is reported with the sign its steps gave it, where the
  engine used to take the absolute value and attach a sign, which would have hidden an accumulator gone wrong.
  Survival never rises along a credit curve: where an inverted curve would have it rise it is held, so the step is
  charged no default.
- **A swap in another currency is simulated on its own curve, and says which volatility it runs on.** The ticket's
  XVA tab was never handed the swap's curve and sent the dollar curve for every currency: a EUR swap's exposure was
  a dollar swap's with the EUR coupon and a euro sign (the model inventory had it as EUR discounting on dollar
  volatility; a journey that read the run's answer found otherwise). It now runs on the swap's own curve. The
  volatility is still the dollar swaption surface's, the one stored, and the tab says so above the figures, and
  why: there is no market data provider for other currencies' swaption volatility here. The margin field on such
  a ticket is labelled in its currency.
- **No curve, no figures.** A run whose curve is not stored went on, on a flat rate, and answered as any other.
  It is refused and names the curve. A swap in a currency the demo builds no curve for (AUD, CAD) therefore has
  no XVA, where it used to show a dollar swap's.
- **Default spreads are called defaults.** Beside the spread grid's heading the tab says whether its credit and
  funding spreads are the defaults or typed, and that the defaults are not the counterparty's. The funding basis to five
  years is shown beside the assumptions; the engine charges the basis of each step, so a trade of another length
  is not charged that figure.

Not done, and said: non-USD swaps are still simulated on dollar volatility; a counterparty has no credit record, so
spreads are typed per run; CVA and DVA carry no first-to-default weight while the funding legs carry both parties'
survival, so DVA and FBA together are a few per cent above the funding spread credited once (4.8 to 4.9 % on a
five-year case with flat spreads); a spread curve is interpolated in a straight line between tenors, so its forward
steps at each tenor, and the funding cost is 0.6 to 0.8 % smaller at five years than with forwards held flat
between tenors; KVA and MVA are not weighted by survival; the replication workbooks carry flat spreads only. The
API still accepts `fba_ratio` and ignores it. The first XVA P&L after this release compares today's levels with
levels stored under the old rule: the change in FCA and FBA appears in that day's move as if the market had made it.

## 0.48.0 · 17 November 2026

**A booked trade is a record: locked on its ticket, and changed by an amendment.** Seen on the released 0.47.3 by
using it: a ticket stayed open to typing after its trade was booked and confirmed, there was no way to change a
booked trade from the app, and a new workspace's home never moved on from its first screen.

- **A booked ticket's terms are locked.** A ticket opened from the blotter took no typing; the window a trade had
  just been booked in still did, after the booking and after the confirmation, and what was typed went nowhere:
  the trade in the blotter stayed as booked while the ticket under its name showed something else. The window now
  locks when BOOK is pressed: every field, list and chip on TRADE, its fees, and the schedules on DETAILS, typed,
  pasted, imported, dropped or rebuilt by REFRESH (EXPORT XLS stays). The title says LOCKED, and NEW TRADE starts
  another ticket from the same terms. The XVA tab's margin terms and the scenario tab are settings of a run, not
  terms of the trade, and stay open. The schedules on DETAILS are locked on a ticket opened from the blotter as
  well, where they were not. PRICE waits while a booking is out.
- **AMEND, on the CONFIRM tab.** The API could amend a trade and no screen called it. A booked trade now has a form
  that lists the terms it can change, each with its value now: the notional (upward: an increase; a decrease is a
  partial termination, as before), a swap's fixed rate and spread, a forward's rate or price, an option's strike.
  The API works out what changes from the booking, never from the request (`backend/chain/amendment.py`,
  `POST /api/chain/amend-terms/{id}`): every leg moves with the notional, the cash a currency trade states moves
  with its rate, and a booking that is out of step with itself is refused. The ticket is opened again on the trade
  as it now stands, repriced, and says what was done. The trade keeps its reference and its UTI.
- **An amendment and a correction are two things**, as the public standards have them (ISDA's Common Domain Model,
  the CFTC's swap reporting specification). A confirmed trade is amended: where its record is on a chain both
  parties sign and the record is superseded, as for a partial termination. A pending trade is corrected: the other
  side has agreed nothing yet, so the booking is put right and no signature is claimed. The event says which
  (`amendment.kind`), and whether anything was signed (`amendment.anchored`).
- **A change that signs nothing does not hide the record that was signed.** The signed record shown for a trade is
  the latest event that carries one; an amendment made on the booking alone carries none and is passed over.
- **The start card is a first screen, not a home.** A workspace on the launch view kept the same four steps for
  good: two of them could never be ticked, and none of its trades were on the page. The steps now tick ("Price it"
  once the workspace has a trade, since the ticket books only from a price; the XVA step once the XVA tab has been
  opened in this browser) and the latest five trades stand under the counts. Once a trade is confirmed, or the
  card is skipped, the home is the trader's: where the desk stands, what needs it, its trades, and the tabs (on
  chain, rates, the week ahead, news). Where P&L and Market risk are both off, the band they stand in is left out
  and one line says where they are.

Not done, and said: an amendment of dates, of a schedule, of any term of a swaption, a cap, a floor or a collar
(their options and premium are sized on the notional), of the notional of a leg with an embedded option or
cashflows entered by hand, or of one leg of a package; the form lists a term it cannot change with the reason. An
option's premium is shown in the form and stays as booked when its strike or notional is amended. An assignment (novation) is still an
event's name and nothing more: as the standards define it, it closes the trade and opens a new one with a third
party's signature, which is not built. Nothing moves a trade to LIVE or MATURED. An amendment carries no fee of its
own. Where a record is signed and on no chain, an amendment changes the booking and the old signed record is the
one still shown; VERIFY says the booking has moved on from it.

## 0.47.3 · 16 November 2026

**What a third first-time visitor found.** A reader who had never seen the app walked the released 0.47.2 again.
Everything the second walk found was gone; fifteen new things were not right, most of them a figure that did not
say enough about itself.

- **A swap's figures are in the swap's currency.** A EUR swap's PV, IR01, flows and XVA stood under a dollar sign
  on every tab. The ticket now says which currency it is and every amount on it is written in that one.
- **The XVA tab starts on the counterparty's own terms.** It opened on NO CSA for a counterparty whose record
  holds margin terms. It reads the record (collateralised or not, threshold, minimum transfer, margin period,
  initial margin), runs on those and says so with the numbers; a term the user sets is the user's, and another
  counterparty is another record. On a currency or digital-asset ticket a bilateral run is on the record's
  threshold, minimum transfer and margin period, where it ran on standing numbers.
- **A strip's legs settle on business days.** The later legs of a digital-asset strip were the first leg's date
  plus months, a Saturday and a Sunday among them. Each leg's date is counted in months from the ticket's own date
  and rolled on the pair's calendar as that date is, by STRIP and by ADD LEG alike, and a new ticket keeps its
  tenor when the pair is changed (an option's expiry read "CUSTOM · 2.9…").
- **The ticket takes the keyboard.** Opening a ticket puts the focus in it, so Tab goes on through the ticket's
  own fields and not the rows behind it; Escape closes a booked trade's ticket (a new ticket is not thrown away by
  a key, and a sheet open over the ticket closes alone); the focus returns to where it was unless the user has
  since gone elsewhere. The ticket is a window, not a trap: Tab leaves it after its last field.
- **A signed day that has since moved says so.** The P&L page showed three figures for one day where trades were
  booked after the sign-off, and nothing to say which was signed. It names the signed figure, the day as it now
  reads and the difference. The IPV page no longer says OFFICIAL · SIGNED in green over an input marked pending.
- **Counterparty Credit says whose value a trade stands at, and on which day.** The value there is the credit
  model's own at the start of its paths, not the pricer's mark; the list is dated and says so. That the two are
  not reconciled figure by figure is written as an open finding in the model inventory.
- **The rate curves' Instruments tab says its zero and discount columns are an indication** (a flat-forward
  reading of the quotes), not the curve the engine prices on.
- **The home says what it counts**: "34 trades pending", an item the user confirms says CONFIRM, not WAIT, and an
  age reads "18m ago".
- **Smaller.** A search with no match no longer says the blotter is empty. A ticket that could not price says why
  in its footer, in view. The cashflows tab names the day its curve was saved and the day it values. A carry-rate
  cell shows the rate, with its source under it. The FX page has one name in the navigation, and a pair without
  quoted points says so where it said it was priced off them. The CHAT button goes under an open ticket: it stood
  on BOOK TRADE in a small window. Cut labels are whole: the strike's caption, how an implied forward was reached,
  a certificate's sentence (broken inside a word), an IPV row (what is to be decided stands beside its state).

Not done, and said: a strip from the last business day of a month does not follow the end-of-month rule (from
29 January its third leg is 29 March, not 31 March); a swap in another currency is simulated on Hull-White
parameters calibrated to the USD swaption surface (written in the model inventory); the CHAT button cannot be
reached under a ticket that covers the corner until the ticket is moved; at 1280 by 720 the blotter still scrolls sideways to reach STATUS and UTI; a digital-asset
forward is CRYPTO NDF on the blotter and CRYPTO FORWARD on the ticket; LIVE on the blotter is not explained where
it is counted.

## 0.47.2 · 16 November 2026

**The desk without a mouse, and for a reader who does not see the page.** A first read of five screens for this
found that a trade could not be opened from the blotter by keyboard, that the ticket was not announced as a window
and a dozen of its fields had no name, and that no page said in a heading which page it was.

- **The blotter by keyboard.** A row is a stop on the way through the page, shows where the focus is, and Enter or
  Space opens its trade. A column that sorts is pressed the same way and says which way it is sorted. Each row's
  box, the box that selects all and the search field have names.
- **What needs you, on the home**, is pressed by Enter or Space as by a click.
- **The ticket is a dialog with a name** ("New trade", or the trade's reference). A field on it is named by the
  caption over it, also one that appears later (a leg added, a block opened); where one caption stands over several
  fields each is told apart. Held by a journey on ten products' TRADE tabs, an FX forward's other tabs and the rates
  XVA tab with its model inputs (25 of those had none).
- **A page says which page it is, once, and marks its main content, once**: a first heading, read and not drawn
  where the top bar already shows the page. Held on each of the thirty-odd pages the suite opens. The messenger's
  pane and the methodology's column were second main regions inside a page that had one.
- **Focus is shown one way on a row**: the band the pointer gives it and a ring inside the row's edge, on the
  blotter and on the home. Everywhere else the app's ring is two pixels; it was one, easy to lose on a dark panel.

Not changed: Escape does not close a ticket (an unbooked ticket lost to a stray key is the worse fault; CANCEL
and CLOSE are reached by Tab). A blotter of many trades is as many stops; moving between rows by the arrow keys is
not built, and closing a ticket does not put the focus back on its row. Two new tickets open at once have the same
name. Contrast was measured roughly and nothing fell below 4.5 to 1; that wants a second measure.

Tests: a keyboard journey (`keyboard.spec.js`): the blotter, ten products' tickets and their tabs with no unnamed
field, the home's items; the pages journey holds each page it opens to one first heading and one main; unit tests
for the helpers.

## 0.47.1 · 16 November 2026

**The public register is read once a minute, whatever length is asked for.** `GET /api/public/confirmations` kept
its last read for one `limit` at a time. Each different `limit` was a fresh read of the database, and since 0.46.5
a read counts the anchored records twice over as well as listing them. The register is now read once in sixty
seconds at its full length (200 rows) and every answer is cut from that read; the counts above the list are the
whole register's. Found by the security reviewer's read of the three releases before it. The new scenario route's
notional has an upper bound, as its other inputs have.

Tests: one read serves eight different limits, the counts with it.

## 0.47.0 · 16 November 2026

**A currency forward's and a European option's scenario are priced by the engine.** The CURVE SCENARIO tab of a
barrier or a touch option said ENGINE PRICED, and the tab of a plain forward said APPROXIMATION in amber: the
simplest trades carried the warning. Their figures were the engine's closed form worked in the browser, and the
engine was not asked.

- **A single forward, NDF, spot or European option is now asked of the engine**, as every other style already
  was: a quarter of a second after the last change, every figure the tab shows in one request. A forward is
  valued by the pricer's own line (`POST /api/currency/forward/scenario`, new: signed-in, reads nothing stored,
  saves nothing), a European option by the function the ticket was priced with, on the forward and the discount
  factor themselves. With no shock the figure is the ticket's own: a forward's to the last digit, an option's to
  the last digits of its vol. The chip says ENGINE PRICED.
- **A figure still follows a drag.** For these two the browser has the same formula, and shows it for a figure
  until the engine's answer is back. The browser's normal distribution function was a polynomial good to seven
  places, which left a European option up to one unit of the quote currency from the engine on 10m; it is now the
  precise one. And the closed form priced an option at the vol the ticket displays, rounded, while the engine is
  sent the vol the pricer took: a quarter of a unit apart on 10m. It prices at the same vol now. The two agree to a
  thousandth of a cent on that size, and a package's figures move by those two small amounts.
- **A chip that does not claim more than was done.** When the engine does not answer, the chip says APPROXIMATION
  (the closed form's figures are shown) or NOT PRICED (a style with no closed form: dashes), not ENGINE PRICED. On
  quoted forward points the line beside the chip says what the tab's market is not: a spot shock scales the points
  with spot where the pricer would add the same points to the moved spot, and a curve shock moves the forward by
  its carry where the pricer would hold a quoted forward.
- **A package of legs is as it was**: the closed form over its legs, labelled APPROXIMATION. That label is now on
  a package alone.
- Methodology v1.29 (who prices a scenario); the model inventory has a row for it.

Tests: the scenario's value at the ticket's own market equals the ticket's NPV (a European call and put; a
forward, an NDF paid after its fixing in either currency and a forward carried by a rate, each bought and sold);
the new route; the browser's Φ and option formula against the engine's own values; the request's terms and
markets for a forward; journeys for the chip, the unshocked figure, a figure shown while the answer is awaited,
and an engine that does not answer.

- **A forward paid in the base currency after its fixing** is discounted under a shock as the pricer discounts
  it: the quote curve to the fixing date, the base curve over the days from there to the payment. The tab had
  shocked the whole discount factor by the quote curve (about 30 on 600,000 at 100 bp over two days).

Known, and said in the model inventory and beside the chip: the market a scenario leaves a trade on is still
worked out in the browser.

## 0.46.5 · 16 November 2026

**Three things the second cold read found that 0.46.4 left as they were, and one it mended in one place only.**

- **The blotter's STORE column** said WORKING on every trade, and its filter had two answers that were always
  empty: nothing on the desk moves a trade to another store yet. The column and the filter are shown from the
  first trade that is kept anywhere else.
- **One name for a digital asset's rate input on the IPV page.** The ticket and the pair's page call it the
  IMPLIED BTC RATE; the IPV page called the same input a "funding level". It reads "implied BTC rate" there now. A
  currency's flat rate keeps its name. (Its sensitivity was already CRYBASIS01 on every screen.)
- **The risk report's vega is two totals.** `ladder.vega_usd` added vega per vol point to vega per basis point of
  normal vol. The report now gives `vega_point_usd` and `vega_normal_bp_usd`, and not their sum. No screen read
  the old figure.

- **The public register's own count.** 0.46.4 mended the door's CONFIRMATIONS ANCHORED; the register page's header
  under the same words, and its count of confirmations signed with both parties' own keys, still took every
  confirmation with a hash, anchored or not, a package once per leg. Both are counted as the list under them is
  made.

Still as it was: a currency forward's and a European option's scenario are the browser's closed form and say
APPROXIMATION. Pricing them with the engine, as every other style is, is being built as a change of its own.

Tests: unit tests for the column's rule, the name and the two totals; the blotter journey holds the column to the
book it reads, and the IPV journey reads the name where the book has a digital asset.

## 0.46.4 · 16 November 2026

**What a second cold read of the released desk found, mended.** A first-time visitor's walk through 0.46.1 (every
page, three window sizes) came back with fourteen findings. These are the ones that were a screen saying something
other than what it does.

- **The messenger greets with two lines, not a window.** Once after a sign-in it opened by itself, and the window
  stood over the home's risk column and half the blotter's rows. It now greets as a small card above the corner
  button: Prometheus and the support room, each a way in at that conversation, and a cross. The window opens when
  asked, where it was last left. A phone is not greeted, as before.
- **The blotter's rail on a short window.** NEW TRADE and the summary stay in view (they were cut below about 900 px
  of height); the filters above them scroll, and the rail's foot fades while more is below. Asset classes the desk does not trade yet (credit, equity, commodity)
  are named with ROADMAP and cannot be pressed, where each used to answer that the blotter was empty. The summary
  adds up: a CLOSED row holds what is neither pending, confirmed nor live.
- **A link that names a trade opens that trade.** An item under NEEDS YOU on the home landed on the blotter with
  nothing open. `/blotter?trade=<id>` now opens the ticket once and takes the name off the address. The line under
  the three items says where the rest are only when they are all in one place.
- **The home's words.** "limits breached", the Risk page's word, for "limits passed"; "Furthest past" for a limit
  beyond 100 % where it said "Closest"; "pending" for "to confirm", which read as the reader's own to-do beside
  NEEDS YOU. The strip's snapshot line (whose data, how old) is no longer cut on a narrower window: the 30Y point
  and the last vol give way to it.
- **The door's CONFIRMATIONS ANCHORED counts anchored confirmations.** It counted every confirmation with a hash,
  including those signed by both parties and kept off the chain. It now counts the records the registry holds, as
  the public register lists them: a package of legs confirmed as one is counted once.
- **XVA in basis points on a rates ticket.** The row under the strip said "bp = VA / IR01" and divided by notional
  × years, with no discounting: about a tenth too large a divisor on a five-year swap, so every bp, and the all-in
  rate's distance from par, read about a tenth too small. It is now each adjustment over notional × the run's own
  annuity (Σ DF·Δt) × 1 bp, which the saving on chain's running figure already used, and the line says so. The
  adjustments in money are unchanged.
- **The all-in rate knows which side the desk is on.** It moved the rate down from par for a cost whichever way the
  swap ran, which is right when the desk pays fixed. A desk that receives fixed is paid for a cost by receiving
  more: its all-in rate is now above par. ColVA is in the rate, as it was already in the all-in in money beside
  it. The model inventory has a row for this conversion and says what it is not (a swap struck again at that rate).
- **The Risk page's vega card** added a swaption vega per basis point of normal vol to currency vegas per vol
  point and called the sum "FX VOL". It shows the two apart, each with its unit; on this card and the one beside
  it a name is no longer parted from its figure where the line breaks. (The API's `vega_usd` is still
  that sum; no screen reads it.) With too few days of history the
  VaR card and the VaR panel print a dash, as the home does, not zero.
- **Rate curves list.** Each stored curve's rate is read before it is printed; the list showed the built-in
  starting quote until a curve was pressed (3.65 % for a curve stored at 3.88 %).
- **Smaller things.** The System page shows a trader no usage block (it stood there saying "not available"); a
  ticket's unit reads "USD per EUR", not "USD/EUR"; the footer's button on a booked trade says CLOSE, CANCEL TRADE
  being another thing; a solved coupon prints 3.480009, not 3.48000900; a certificate with no chain behind it no
  longer prints a setting's name (a record already stored keeps its note; the certificate leaves the name out);
  the scenario tab says what its approximation is.

Not changed, and why: the three chips of the scenario tab (they say three true things; a currency forward and a
European option priced by the engine there is the mend, and is not in this release); the names of a digital
asset's implied rate across the ticket, the IPV page and the scenario tab; the blotter's STORE column.

Tests: 6 new browser journeys (`second-look.spec.js`), the greeting's journeys rewritten (6), the launch journey
holds the XVA row to the run's annuity; unit tests for the home's words, the vega split, the rate's basis point
and the all-in rate on both sides; one integration test of the door's count against PostgreSQL, a package in it.

## 0.46.3 · 16 November 2026

**One name for a digital asset's basis sensitivity, wherever it is read.** The ticket, the home, the Risk pages and
the methodology have called it CRYBASIS01 since 9 November: the change in value for +1 bp a year on the forward
basis, a long forward positive. The README, the glossary, three other documents, two lines of the in-app roadmap
and the Excel replications still called it FUND01, the earlier name, which is the same sensitivity with the other
sign (+1 bp on the asset's rate). A reader who came from the README to a ticket met two names and two signs for
one number.

- **The Excel replications of the digital-asset forward and option** carry CRYBASIS01: the row, the ANALYTICS
  card and the derivation. The sheet's formula is the negative of the asset-rate bump, as the engine's own figure
  is, so the sheet and the engine beside it agree as before; the number in that row changes its sign and its
  name, nothing else. A currency pair's workbook keeps IR01 BASE.
- **The README's taxonomy table** names CRYBASIS01, and no longer says a digital-asset forward's IR01 is the sum
  of the discounting and the funding sensitivities: on a digital asset IR01 is the discounting curve's alone, as
  the ticket has shown since 2 November. The market-risk note no longer says BTC01 for a spot delta.
- **The glossary** has a row for `crybasis01`, and says of `fund01` that the API still returns it for readers
  written before 9 November and that nothing prints it.
- No figure on any screen changes. Methodology v1.28 (two sentences and a line of its history). A test holds
  that no digital-asset workbook says FUND01, that the forward's row is the engine's CRYBASIS01 and positive for a
  long forward, and that a currency pair's workbook is untouched.

---

## 0.46.2 · 16 November 2026

**Housekeeping before launch. Nothing a user of the desk sees changes.**

- **The walkthrough film is a script in the repository** (`frontend/e2e/film/`, `npm run film`): a Playwright
  recording of the desk on the local stack, with its Prometheus, methodology and Excel scenes. It had sat in an
  open pull request since 13 November. The journeys ignore it. The stack can be given an assistant key for one run
  (`RIJEKA_STACK_ASSISTANT_KEY`), which CI never sets and a journey run takes only from a shell that exports it.
- **The lessons of 13 November are in the roles' definitions**: three health reads before the release move and
  the release branch checked after it; a red check read before it is re-run; a rule in a comment checked against
  every writer of the row; a screen tried against every shape of the answer it prints; a store fed by a stream
  tried with the stream silent; a migration on the approved list runs on every desk that runs this code.
- **A test that stood only in company stands alone.** The relayer budget's cap test passed in the full suite and
  failed by itself, since it took whether a table exists from an earlier test; it now says which way of counting
  it means and covers both.
- **The legal pages' script writes the site's look.** `frontend/scripts/build_legal.mjs` still wrote the public
  site's earlier look; its output is now the two pages in the site's folder byte for byte (the host rewrites their links when it serves
  them).
- The README's counts of tests are today's.

---

## 0.46.1 · 16 November 2026

**Two migrations approved for production: the activity record and the health record.** No code changes; the
deployed API applies each when it starts (`backend/db/migrate.py`) and `GET /api/ops/health` reports the outcome
under `migrations` and `schema`. Both create one new, empty table with row-level security on and no policy, written
only by the API, and each refers to the account it belongs to.

- **`2026-11-16_activity.sql`**: `activity_daily`. With it the API starts counting, per account and day, what each
  account does on purpose (0.45.0), and the Adoption panel has more to show than bookings and confirmations. Rows
  are deleted with their account.
- **`2026-11-16_health.sql`**: `health_events`. With it the problems people hit are kept for 30 days and the
  operator is told of them (0.46.0). When an account is deleted its problems stay, without the account.

---

## 0.46.0 · 16 November 2026

**The operator is told when a user hits a problem.** An error in someone's browser was a line in the API's memory,
with no account, gone at the next deploy, on a page that had to be opened; a request the API failed was a line in
the host's log; a chat message that never left was nowhere.

- **What is a problem.** An error the app reports from a browser (a page that fails, a page whose file does not
  arrive, a chat message or a question to the assistant that gets no answer); a request the API answers with a
  server error; a request it takes 30 seconds or more to answer. Each is kept for 30 days with the account that
  met it, when there was one: a signed-in page now sends its report with the session. Of a failed request only
  the route as declared is kept, never the address, so no identifier is.
- **Who is told.** A new fault is told once: a message from "Rijeka health" in the support room of every admin
  account, where the messenger's badge and chime announce it, and a mail when the two mail settings are set
  (`docs/ops/environment.md`). What rings: a request the API fails with a 5xx other than 501, a slow answer, and
  what a signed-in account's browser reports. What is kept and shown but does not ring: a 501 ("not supported" is
  an answer, not a fault); a browser that could not reach the API, which is one person's connection until three
  accounts say it at once, which is the API being away; and any report from a browser that is not signed in,
  which anyone can send under any label, and which therefore can neither ring, nor silence a real fault, nor
  change how one is judged. A fault the operator was told of is not told again for six hours. The API's own
  faults and browsers' reports each have an hourly budget of messages (six and two), so that no account, by
  reporting, can use up the room a fault of the API's needs; what is over a budget waits and rings when its hour
  has room. Once a day there is a summary of the last 24 hours, also when nothing went wrong, so that silence
  means nothing went wrong. No message names an account; a browser's own words are reduced to plain text, with
  no address and nothing a mail reader would turn into a link.
- **An alarm that cannot do its work says so.** A fault is marked told only when the message reached a support
  room or a mailbox, in the transaction that posts it. When it reached nobody (no admin has opened the messenger
  and no mail is set), or when the pass failed for any other reason, the fault stays untold, the scheduler's step
  is a failed step on `GET /api/ops/health`, the watch fails on it, and the SYSTEM page says NOBODY IS TOLD.
- **Who it hit.** Configurations → SYSTEM has a panel for the admin role: each problem as one line, how often, how
  many accounts, and who they are.
- **Nothing is kept or told until its table is applied** (`docs/migrations/2026-11-16_health.sql`). Until then the
  older log in the API's memory is all there is.
- Only the hosted API keeps problems (`RIJEKA_RECORD`, as the activity record): a developer's own server reads the
  same database, and its errors are not the desk's. A browser's report no longer carries the page's full address,
  only its route.
- **What it cannot see.** A problem reaches the API only while the API is up. An outage is the outside check's to
  see (`docs/ops/monitoring.md`), which is the owner's to set up.
- The Privacy Notice (version 1.2) says what an error report carries, that it is kept with the account for 30
  days, and that the alert names nobody. `GET /api/ops/health` lists the table under `schema` as `health` and
  carries a count under `problems`.

---

## 0.45.0 · 16 November 2026

**What each account does, by day: the operator's Adoption view.** The usage counts say how many visitors came,
under a hash that changes every day and belongs to no account, so they could not say which accounts came back,
how long an account took from sign-up to its first trade, or what it used. The API now counts that per account,
and Configurations → SYSTEM shows it to the admin role.

- **Only what a person did on purpose.** The app reads the same data by itself (the blotter refreshes every
  minute, the chat asks every few seconds, the home page reads the risk report), and a ticket prices as it is
  typed; none of that is recorded. The app says two things to the API when signed in: a page was opened (kept as
  the kind of page, never its address) and PRICE was pressed in a trade window (kept as the ticket's asset class).
  The API records the rest when it carries out a request whose route alone is a deliberate act: an XVA run, a booking, a confirmation, an amendment or termination, a verification, an IPV or P&L run or sign-off,
  a save of limits, collateral, market data or a counterparty, a counterparty credit run, a question to the
  assistant, a message or a trade card. No body, no query and no id is read, and the request never waits
  (counters in memory, written at most every 30 seconds).
- **What is kept**: for each account and day (UTC), the kind, one word of detail from a fixed list, how many
  times, and the first and last time. The row belongs to its account and is deleted with it.
- **Only the hosted API records** (`RIJEKA_RECORD`, on by default on the host and off elsewhere): a developer's
  own server reads the same database, and its requests are not use of the desk.
- **Nothing is recorded until its table is applied** (`docs/migrations/2026-11-16_activity.sql`, one new table,
  row-level security on, read and written by the API alone). Until then the view shows what the trading tables
  already hold: bookings and confirmations.
- **The Adoption panel** (admin role). Of all accounts: how many used the desk at all, came back (active 24 hours
  or more after first being active, so an evening that crosses midnight UTC is one visit), pressed PRICE, booked,
  ran XVA and confirmed, and the median time from sign-up to the first booked trade. The last eight weeks of
  accounts created, active, and active that were first active in an earlier week. Each week's new accounts one,
  two and three weeks on. What was used in the last 28 days, by accounts and by days (not by times: one press can
  be several requests). Each account's own row. What says "ever" is read from the whole record, not from a window
  of days. Test accounts and the platform's admins are not counted as accounts. A read that fails is named on the
  panel, so a short figure is not taken for none.
- **Said where a visitor reads it.** The Privacy Notice (version 1.2) has a paragraph on activity by account that
  names every kind, and the sign-up page says that Rijeka counts which features an account uses, never what is
  entered.
- `GET /api/ops/health` lists the table under `schema` as `activity`. Unit tests hold the lists (each line names a
  route the API has; an address that is no page of the app is dropped), the buffer and the figures; integration
  tests hold that a deliberate act is counted for its account and nothing else is, that a row goes with its
  account, and that the read-out is the admin's; journeys hold what the app says and does not say, the panel, and
  that a trader is shown none.

---

## 0.44.9 · 16 November 2026

**A new workspace's desk and book name no asset class.** A new workspace was given one desk called RATES with one
book called G10 RATES, and the ticket started on them, so its currency and digital-asset trades rolled up under a
rates desk in P&L and in the risk report. A new workspace now starts with a desk called TRADING
and a book called MAIN. Only new workspaces: an existing one keeps its desk and book, and its owner renames either
under Configurations. No figure changes. An integration test holds the names and the ticket's defaults.

---

## 0.44.8 · 16 November 2026

**Two migrations approved for production: a firm's collateral, and anchors in flight.** No code changes; the
deployed API applies each when it starts (`backend/db/migrate.py`) and `GET /api/ops/health` reports the outcome
under `migrations` and `schema`. Both create new, empty tables with row-level security on and no policy, written
only by the API.

- **`2026-11-05_collateral.sql`**: `collateral_instruments` and `collateral_schedules`. Until it is applied the
  collateral page serves the seed and a firm cannot keep an instrument or a schedule of its own; with it a firm's
  instruments and the schedule per counterparty are kept (the input checks of 0.44.3 are what guard them).
- **`2026-11-11_pending_anchors.sql`**: `pending_anchors`. Until it is applied a single-trade on-chain confirm
  waits in the request for the block, up to the backend's three minutes. With it the request waits 25 seconds;
  past that the signed record and the transaction hash are kept, the route answers 202 with the trade still
  PENDING, and the scheduler's reconcile step and the trade window's own polling apply the one CONFIRMED event
  when the registry holds the record. A package confirm, a countersign, an amend and a terminate stay as they
  were. The jobs migration is not part of this: it waits for a worker.

---

## 0.44.7 · 16 November 2026

**The messenger opens by itself after a sign-in.** Prometheus, the support room and the rooms with other desks
were behind one bare star at the corner of the screen, which someone new did not find.

- **Open once, where it was left.** After a sign-in the messenger is open, on a monitor. It moves by its title
  bar and is resized from its corner, as before, and is where it was last left. Closed, it stays closed: another
  page or a reload does not open it again, and the next sign-in does. Not on a phone, where an open messenger is
  the whole screen, and not while it stands in a window of its own.
- **The button at the corner says CHAT** under its star, a little larger and a little brighter.
- **The window last opened or pressed is in front.** The messenger and a trade window stood at one level and the
  messenger always won, so a ticket opened under an open messenger had its right side covered and could not be
  brought forward. A ticket that opens is now in front; pressing either brings it forward; the button at the
  corner brings an open messenger out from under a ticket instead of closing it unseen.
- **A shorter window to start with** (520px tall where there is room, was 640px), so a page's headings and first
  rows stay in view under a messenger that opened by itself. A size the user has set is kept.
- A messenger standing in a window of its own has met that sign-in: closing that window later does not open the
  messenger in the main window unasked. The greeting waits half a second after the page is up, so such a window
  has had time to say it is there.
- Journeys: one takes the session's greeted mark away, finds the messenger open, drags it, closes it, reloads and
  finds it closed and, opened again, where it was left; one opens a ticket under the open messenger and holds
  which is in front after each press; one holds that a phone is not greeted. The other journeys run as a session
  already greeted.

---

## 0.44.6 · 16 November 2026

**What a first-time visitor reads: the door, the blotter's filter, the IPV tables; and a release under an open
app.** More of the first-time visitor's list, and a fault every release caused. Words and layout; no figure
changes.

- **A release no longer breaks the next page of an app that was open.** Each page is a file named by its build,
  fetched when the page is first opened; a release replaces them. A tab opened before a release then failed on
  the first page it had not yet opened, with the browser's raw words ("Failed to fetch dynamically imported
  module") in place of the whole screen, top bar included, until it was reloaded by hand. The browser says the
  same words when a connection drops, so the app first asks the host which build it serves. Another build than
  the tab's is a release: with no trade window open and no message being typed in the messenger the tab reloads
  by itself, once, and the page opens on the new build; otherwise it does not reload, because that would throw
  them away: it says the desk was updated while the window was open, says what a reload loses, and offers it.
  The same build, or no answer, is not a release: the page says its file did not arrive, nothing reloads by
  itself, and the operator's error log hears of it (a file missing from a deploy must not go unseen). A tab of a
  trade window whose code is fetched when it is first opened (the rates ticket's XVA tab) now fails by itself:
  the window and what is typed in it stay. A page of the three main layouts that fails for any reason is now
  caught under the top bar, which stays, so another page is one press away (the launch home, the messenger's
  own window and a ticket in its own window have no top bar and are caught as before).

- **The door says what is live and what is next, once.** Its sentence listed six asset classes as though all
  were there, and called the product "open-source". The sentence now ends before the list ("an open derivatives
  desk for both worlds ..."), and the line over the headline is where the door says which classes are live and
  which are next. The page's description for search and link previews says it in a sentence: rates, FX and
  digital assets are live; credit, equities and commodities are next.
- **What a search engine reads about the app.** The structured data in the page's head described the product
  with a licensed margin methodology it does not compute, with caps and floors and nothing of FX,
  digital assets or confirmation, and under an older company name. It now describes the product as the README
  does and names no licensed methodology; a journey reads it.
- **"Open", not "open-source", of the product.** The installed app's description, the footers of two Excel
  exports, the assistant's own description of the product and the security policy said "open-source" of the
  whole product. Open source is the licence of the engine and the standard; the platform's source is open under
  the Business Source License. The assistant's description also no longer says who uses the product.
- **The blotter's filter offers the words its rows show.** Rows said CONFIRMED, and the filter offered PENDING,
  LIVE, MATURED and CANCELLED: there was no way to filter for most of the blotter. The filter now lists every
  status a trade's record can carry, in the order of a trade's life (PENDING, CONFIRMED, LIVE, MATURED,
  TERMINATED, CANCELLED), and a status none of those names gets a button while a trade carries it. The counts
  under it are TOTAL, PENDING, CONFIRMED and LIVE.
- **The IPV page's tables keep inside their panels.** The pillar table's nine columns were fixed at a width wider
  than the panel it stands in on a 1440px page, so the tolerance and the status were cut off; the columns now
  share the panel's width and the table scrolls inside it when the panel is narrower still. On a page of 1100px
  or less three of its cells were hidden while their headings stayed, so each figure after them stood under the
  wrong heading; every cell now stays in its column. In the inputs table the name of who approved an input was
  printed over the impact beside it; it is cut with an ellipsis and kept whole in the cell's title, as an
  input's own name now is. A quote is printed with its thousands separated (a spot of 108,250.0000).
- Journeys hold each: a release under an open app with and without a trade window, with a message being typed,
  and in a tab of a trade window; a file that did not arrive without a release; the door's line and its one
  screen on a laptop, the description and the structured data, a
  filter button for every status on a row, the pillar table's last column inside its panel at 1440px and every
  cell under its own heading at 1000px, and no cell printing over its neighbour.

---

## 0.44.5 · 16 November 2026

**The book brief reads the risk report.** Prometheus's brief of the book priced each trade itself, today, and
added the results up. The Risk page and the home read the stored risk report. The same book could therefore show
one NPV and IR01 in the brief and another on the Risk page, on different dates. The brief's valuation figures are
now the stored report's: each trade's value as the report has it, and the book's NPV, IR01, spot deltas,
CRYBASIS01 and carry as the Risk page and the home show them, with the report's date said in the facts and under
the prose.

- **No report, no figure.** Where a report is due and none is stored yet, the brief shows no valuation and says
  that the Risk page makes one. It does not make a second report of its own, and it does not fall back to a
  different sum. A trade the report did not value (booked since, or one it could not value) is listed without a
  figure and says why.
- **Market risk switched off.** A firm without the market-risk module has no report to disagree with: its brief
  prices the trades with the pricers the blotter uses, as before.
- **The book since the report.** The report is of the book as it stood when it was made. Where the book has
  changed since (a trade booked, a trade amended, a trade the report valued that is no longer live), the facts
  say so once, with the references, and that the totals are of the book as it stood then; a trade amended since
  keeps the report's figure and says it is as it stood. The foot of the brief says the book has changed.
- **A newer report, or a changed book, is a newer brief.** A brief is kept for an hour; one kept from before a
  newer risk report, or from before a trade was booked, cancelled or amended, is not served after it.
- **The audit and dates.** Every number in the prose is still checked against the facts it cites. A date in a
  fact is no longer read as figures: its year let a number near it pass, and a date said in words was dropped for
  its day. The day and the year of a cited date are now accepted exactly, and nothing is rounded to them. A
  stored report from before reports carried their by-trade rows is not read.
- The journeys' stand-in for the database's REST address no longer fails the next journey when a request was still
  in flight as a page closed (about one run in thirty of the ticket's journeys had failed that way).

---

## 0.44.4 · 16 November 2026

**The IPV page names a digital asset's funding sensitivity as the rest of the app does.** The page called it IR01
and showed the engine's sign (the value of +1 bp on the funding level). The ticket, the Risk page, the limits and
P&L call the same risk CRYBASIS01, the value of +1 bp a year on the forward basis, which is the opposite move. The
IPV page now says CRYBASIS01 and shows that sign, in the inputs table and on each pillar. The shift and the impact
on a row are the funding level's own move and what it is worth, and are not turned; a line over the pillars says
that on these rows IMPACT = −CRYBASIS01 × SHIFT. A currency's flat rate stays IR01. No stored run changes: the
name and the sign are set where the page draws them.

---

## 0.44.3 · 16 November 2026

**What a firm types into its collateral is checked before the tables that keep it exist.** Two migrations are
being put to the owner (a firm's own collateral instruments and schedules; a confirmation finished in the
background when a block is slow). The database keeper and the security reviewer read both files and the code they
switch on; this is what they asked for in the code first. Nothing changes on the hosted demo until a migration is
approved: without its table each feature answers as it does today.

- **Collateral inputs.** An instrument is shared by a whole firm and feeds every yield, carry and regime made from
  it. Its numbers are now finite and in range (a yield or spread within 100 % either way, a haircut and a limit
  between 0 and 100, a chain id that fits its column, a schedule's weights finite) and its texts have an end (a
  name or issuer of 200 characters, a note of 2,000, a token address of 100 printable characters). A value that is
  not a number, which JSON admits and a numeric column stores, is refused; a stored row that fails the rule is
  skipped by its reader.
- **Reconcile needs a write role.** `POST /api/chain/reconcile/{trade_id}` can write a trade's CONFIRMED
  transition once the registry has it, and now asks for the role every other route that writes a trade's state
  asks for.
- **The presence check for the collateral tables** looks in the application's own schema, not for a table of that
  name anywhere.

---

## 0.44.2 · 16 November 2026

**A collar is priced on the ticket's own periods.** The collar ticket sends its payment frequency; the pricing
route did not read it, and priced both legs quarterly whatever the ticket said. A cap and a floor have always been
priced at the ticket's frequency, so a semi-annual, annual or monthly collar was not the cap less the floor that
those two tickets price. It now is, with a scenario's shifts as without.

- **What moves.** A quarterly collar is unchanged, to the cent. A collar at another frequency changes: valued 2
  November 2026 on a flat curve (a continuously compounded zero rate of 3.5 %) at a normal vol of 85 bp, a
  five-year 4.5 % / 2.5 % collar on ten million was shown as -5,943 at every frequency and is now -3,161
  semi-annual, +2,365 annual and -7,799 monthly. The figure on a ticket moves, a new one and a booked collar's
  when it is opened again from the blotter.
- **What does not.** A booked collar's valuation, P&L and risk are priced by another function, on the booked leg's
  own schedule at its own frequency; this change does not touch it, and the pinned sample book is unchanged. (That
  schedule is the leg's, the ticket's is spot plus whole months: the two are not held equal to the cent by any
  test.) A booked term is not rewritten: a collar booked at another frequency with no premium typed took the
  ticket's figure of the day as its premium, the quarterly one, and keeps it.
- **A frequency that is not a schedule is refused.** The cap, floor and collar routes took any whole number of
  periods a year. Nought was a server error, five priced fifty months as five years, and thirteen or more priced
  the trade at nothing. They now take 1, 2, 3, 4, 6 or 12 and answer anything else as terms that cannot be
  priced. The tickets send 1, 2, 4 or 12.
- A test on the stack holds a collar to its cap less its floor, leg by leg, at annual, semi-annual, quarterly and
  monthly periods, with and without a shifted curve and vol; the model validator's own caplet sum gives the four
  figures above to the cent. It is a test of consistency with the cap and the floor, whose prices are the ones
  compared outside; a collar has no comparison or workbook of its own. Methodology v1.27.

---

## 0.44.1 · 16 November 2026

**A product lead among the roles, and the roles under new names.** No figure and no screen of the desk changes.

- **Patrick, the product lead.** Every role so far guards something that exists: the numbers, the look, the
  database, the release. None asked what the platform should do next to serve its mission. Patrick does: holds the
  mission as the README states it, ranks what would most strengthen it (for whom, at what cost, on what evidence),
  says what to stop, and looks at a large piece of work before it starts. Patrick proposes and the owner decides;
  the role builds nothing, ships nothing and writes nothing public. It is in `.claude/agents/patrick.md` and the
  gates table, and the system page draws it at the first step of a change, before the project manager's record,
  on a GitHub slab made a little wider.
- **The roles renamed.** The browser tester is Tarik (was Quinn), the numbers guardian Lauren (Ada), the model
  validator Mike (Emmy), the design keeper Dragan (Iris), the independent reviewer Christine (Vera), the security
  reviewer Machado (Magnus), the architect Archie (Nikola), the database keeper Raja DB (Edgar), the release
  manager Jenn (Jarvis), the project manager Hermie (Petra), the first-time visitor Eric (Marco) and the
  operations keeper Greg (Grace). Renamed: the role definitions and their files, the gates table and the lessons
  in `CLAUDE.md`, the system page, the documents that describe how a change ships, and the journeys that name a
  reviewer. Not renamed, because they are records of their day: this changelog's earlier entries, `docs/archive`,
  review notes in code comments and tests, and the approved migration files. `CLAUDE.md` carries the list of old
  and new names. A role is now referred to by its name, not by he or she. The model inventory, whose notes are
  dated and are shown on the methodology's pages, now names the role and not the person ("the model validator, 11
  Nov 2026"), so its record does not change when a name does. The system page's journey checks the first step of
  a change, where the product lead and the project manager stand, and takes its picture.

---

## 0.44.0 · 16 November 2026

**An option of any style has the scenario tab every other trade has.** What 0.43.0 left outside the one shape:
an American, digital, barrier, double-barrier or touch option on a currency pair or a digital asset showed its
curves but could move none of them, and had a spot-by-vol grid of its own in place of the result table and the
ladder; a package's vol was shocked flat only; a Bermudan swaption had no vol to shock. No price of a ticket
changes. Methodology v1.26.

- **Styled options: the same curves, the same shocks, priced by the engine.** Spot, the forward points or basis,
  each rate curve and the vol (flat, tenor by tenor, or dragged on its term structure) are shocked exactly as on a
  European option, and the result table, the tiles and the one ladder are filled by the pricing engine: the tab
  works out what the scenario does to the four inputs the pricer takes (spot, the forward to settlement, the
  discount factor, the vol), as it does for a European, and a new route values the style there with the function
  the ticket was priced with (`POST /api/currency/option/scenario`, signed-in, at most 40 markets a request,
  nothing read from the database or saved). With nothing shocked the figure is the ticket's own, to the last digit;
  a 1 % spot shock is the ticket's own spot delta and a vol point its own vega. The chip says ENGINE PRICED, and
  REPRICING… for the quarter of a second after a change. The old grid is gone from the tab; its route
  (`/api/currency/option/ladder`) stays and is no longer called by the app.
- **A spot shocked through a barrier is valued as touched, and the tab says so.** The pricer takes a spot inside the
  barriers. A scenario that carries spot to a level or beyond it is valued at what the option is worth at that
  moment, which is the limit of the pricer's value there, so the figure does not jump as a shock crosses: a
  knock-out its rebate, a knock-in the plain option, a one-touch its payout (in full when paid at the hit,
  discounted when paid at expiry), a no-touch nothing. A line in amber names which it is for this option, and the
  ladder marks the columns it holds in. Before, those cells of the grid were dashes.
- **What a styled option settles.** The cell beside the scenario's fixing worked out a plain option's payoff
  whatever the style: a barrier option was shown the payoff of the option without its barrier, a digital the
  payoff of a call or put, and a touch nothing. It now follows the settlement rule: a digital pays its payout on
  the right side of the strike; a barrier or a touch shows the amount if its level never trades and the amount if
  it does, and one amount when the fixing itself stands at or beyond the level.
- **A package's vol, tenor by tenor.** A package with an option leg takes a shock on a tenor of the surface as a
  single option does: each option leg reads it at its own expiry.
- **A Bermudan swaption's vol.** Its tree is priced at the Hull-White model's own σ, one number. The tab now lists
  that σ as the trade's vol, by name, shocked flat in basis points; the engine builds the tree again at the moved
  σ, and a basis point of it is the vega the ticket reports. It is not a shift of the swaption surface (the model
  is not calibrated again), and the tab says so; the surface is not drawn beside it.
- Not in this: a package that holds a styled option is still not repriced whole (the tab shows its first leg and
  says so); the scenario's forward and discount factor are the tab's own arithmetic on every currency ticket, as
  before, so on quoted forward points a rate shock moves the forward where the engine would hold it; a currency
  forward's and a European option's figures are still the browser's closed form (APPROXIMATION); a booked
  currency barrier option's settlement does not yet apply the rule the cell shows.
- Tests: 28 for the engine's scenario value (each of fourteen options at its own market is the ticket's price
  exactly; the value just inside each barrier meets the touched value), the Bermudan's σ on the stack, unit tests
  for the scenario's market, the request and each style's settlement, and a journey that takes every style of a
  crypto and an FX option through each shock. The engine's answers are kept by the option's terms and by market,
  so a figure on the tab is the engine's for exactly that trade and that market, or a dash. The lessons are in
  the builder's list.

---

## 0.43.1 · 15 November 2026

**The confirm tab says one thing about the chain, and the truth about the demo bank.** The next of the first-time
visitor's findings. Words only, and where an answer is drawn; nothing about signing or anchoring changes.

- **One name for the chain.** The confirm tab said "the Sepolia registry" on its empty page and "the
  TradeConfirmationRegistry on Ethereum" beside the button, and the home drew the registry's node as "Ethereum"
  under a badge that said Sepolia. The confirm tab, the home's step, its diagram and its start-up line now ask
  the server which chain it anchors on, once a page load, and say that: "on Sepolia, Ethereum's test network"
  on the hosted demo, "on Ethereum" where a self-host runs it there, and, on a server with no chain configured,
  that the signatures are kept and nothing is anchored (the certificate already said so after the fact; the tab
  now says it before). Until the server has answered, no chain is named. Not changed: the sign-in page, the DEMO
  badge and its footer, the roadmap and the terms name Sepolia in typed words, which is true of the hosted demo.
  The README's first paragraph said the confirmations live today are anchored "on Ethereum"; it now says Sepolia,
  Ethereum's test network, where the hosted demo runs, with Ethereum mainnet on the roadmap.
- **The demo bank.** Beside a pending trade against the demo counterparty the tab said "This counterparty isn't
  on Rijeka yet" and to send it a confirmation request to sign with the command-line tool. It now says that
  this is a demo counterparty, that where the server holds a key for it, as the hosted demo does, CONFIRM signs
  for it too, and that the certificate is then marked a demo and not bilateral. A demo entity that has
  registered a wallet of its own, and a real counterparty, are told what they were told before.
- **VERIFY's answer comes into view.** It was drawn under the certificate, below the fold of the tab, so pressing
  VERIFY seemed to do nothing. When it arrives the ticket is scrolled to it, clear of the ticket's footer; an
  answer already there when the tab is opened again moves nothing.
- **The home's diagram of a confirmation.** Its first label was cut at the left edge ("canonical record" lost
  its first letters) and its last stood against the right. The end nodes stand further in; on a phone, where
  the lines under the four names do not fit side by side, the diagram keeps the names.
- The naming rule is one function with its cases tested (`frontend/src/lib/network.js`), and a journey gives the
  tab each server (Sepolia, Ethereum, no chain) and each counterparty (the demo bank, a demo entity with its own
  wallet, a real one), measures the answer against the footer and the diagram's labels against its edges. The
  lessons are in the reviewer's and the browser tester's definitions.

## 0.43.0 · 15 November 2026

**One scenario tab for every product, and volatility moved as a curve is.** The CURVE SCENARIO tab of a rates
ticket looked and worked unlike a currency ticket's, and no ticket let a point of a volatility surface be moved.
No booked price, risk figure or report changes: with no shock every route answers as it did.

- **A rates ticket's scenario tab is rebuilt in the shape the currency ticket's has** (a swap, a cap, a floor, a
  collar, a swaption): the curves that price the trade at the left, the selected one's flat shock and its
  points; its chart, one result table (each curve alone, the cross term, the total), the scenario's value and
  one ladder at the right. The old tab (a preset list, a confirm button, a table of par rates, a
  three-dimensional surface) is removed.
- **It is the pricing engine, on the product itself.** The old tab repriced a cap, a floor or a collar as a
  swap, its volatility buttons did nothing, and a swaption's surface was a fixed one written in the code. The
  tab now sends the ticket's own pricing request with the scenario's shifts. With nothing shocked the value is
  the ticket's; a curve shock rebuilds the curve from its moved quotes (the old tab rebuilt it from fourteen
  tenors, so even no shock was not the ticket's curve) and reprices in full.
- **Volatility is one of the curves.** On a cap, a floor, a collar and a swaption the saved surface's
  at-the-money term structure is drawn with its points; a point is typed or dragged, the surface is shocked
  flat, and the trade is repriced at the vol it priced at, moved by the shock at its own maturity or expiry. A
  second chart shows the smile at the cap's maturity, or the surface across swap tenors at the swaption's
  expiry.
- **The same on a currency or digital-asset option.** Its vol could be moved flat only. Each tenor of the
  pair's stored surface is now a point, typed or dragged on the term structure, which is drawn by the chart a
  rate curve is drawn by; the option sees the shock at its expiry, between the two tenors around it. The smile
  beside it is drawn in the same colour.
- **One chart.** A rate curve and a vol term structure are one drawing on every product: in a box, the market
  dashed, the scenario in the factor's colour, round steps on the axis, a legend under it, the trade's date as a
  quiet line. The date was marked in brass, which is not a label's colour.
- **Curve and vol are told apart.** While a scenario's curve moves, the trade stays where the saved curve put it
  on the smile: a cap is read at the same distance from the at-the-money rate, a swaption struck at the money
  keeps its strike, one away from the money keeps the vol the surface gave it. So the curve column is the price
  on the rebuilt curve at a fixed vol, and the vol column the price at the moved vol. Left alone, a 1bp curve
  move repriced a cap at another vol (1,390 against an IR01 of 1,817 on the test book) and an at-the-money
  swaption jumped by 15,000. Beside them the tab shows the ticket's IR01 and vega times the shock; its note says
  why the two lines differ (curvature, the discounting the ticket's IR01 holds still, a quote against a zero rate).
- **What the tab says when it cannot.** A Bermudan swaption is priced on the tree at the model's own vol: the
  tab offers no vol to shock and says why, and the engine refuses one. A ticket whose terms were changed after
  it was priced keeps the scenario of the terms as priced and says so. A booked trade's scenario is of its terms
  priced afresh, and says that its footer is the booked revaluation. The saved quotes are read each time the tab
  is opened.
- **The API.** `/price/preview` takes `shift_flat_bp` and `shift_bp` on a curve; `/api/price/swaption`, `/cap`,
  `/floor` and `/collar` take `curve_flat_bp`, `curve_shift_bp` and `vol_shift_bp`. Each is bounded (a thousand
  basis points, eighty tenors) and refused beyond; a flat curve takes the flat shift and refuses a tenor's. A
  scenario's swaption answer reports the vol it priced at. No new route.
- **Not done, and said on the tab or here:** a currency option that is not European (American, digital,
  barrier, touch) still has only the engine's ladder and no curve to shock; a package's vol is shocked flat; a
  currency ticket's scenario is still the browser's closed form (it says APPROXIMATION) where a rates ticket's
  is the engine. Found and not changed: the collar route prices its legs quarterly whatever the ticket's
  payment frequency.
- Methodology v1.25 (Caps, Scenario; FX options) and the model inventory describe the shifts. Tests: the pricers
  and the curve builder with and without a shift, each route on the local stack, and journeys that shock, type
  and drag on a swap, a cap, a collar, a swaption, an FX option and a crypto option and compare the result with
  the engine's own sensitivities. Removing the old tab lowered the hand-set counts: sizes in rem 412 to 346, hex
  colours 189 to 177, fonts named directly 6 to 4, distinct sizes 50 to 49.

## 0.42.7 · 15 November 2026

**Unknown is not zero.** The next of the first-time visitor's findings: two Risk tabs said different things about
the same collateral, and a page said WITHIN LIMITS with no limit set. No figure is computed differently.

- **The Collateral tab.** Its positions come from the latest stored credit run. With none stored, its totals read
  $0 (variation margin held and posted, initial margin, carry) while the Counterparty Credit tab, which had
  computed a run for the look and not kept it, showed the collateral held. The page now tells three cases apart.
  No run stored: the totals are a dash, the bar says so once, and a button beside it goes to the tab that stores a
  run. A run stored that could not simulate a counterparty (no spot, an error): the totals are shown and the bar
  says how many counterparties they leave out; with none simulated they are a dash. A run stored and a
  counterparty not in it: it had no live trade when the run was made, nothing is margined, and its zero is a
  zero. A row's cells follow the same rule, the dash carrying its reason on hover; a counterparty without a CSA
  reads zero, not a dash. The cell with the counterparty's name is its name over its terms, read to the end (the
  name was squeezed into four lines and the terms cut off).
- **The Counterparty Credit tab** says when the run on the screen was computed for the look and not stored, and
  that RUN NOW stores it; on a server without the credit tables it says that a run cannot be stored there.
- **Nothing tested is not WITHIN LIMITS.** The chip beside the title of Counterparty Credit said WITHIN LIMITS
  beside "LIMITS 0". With no limit set it says NO LIMITS SET; with limits set and none that could be given a
  value (a limit on a counterparty with no run), NO LIMIT TESTED; both in no colour. Market Risk follows the
  same rule: a book with a ladder has a standard limit on every curve, so there the chip reports on them.
- **The cards of four pages.** The summary cards of Collateral, Capital, XVA reserves and IPV named three
  classes that no stylesheet had, and were set in the page's plain type, the figure the size of its label. They
  are set as the Market Risk cards are. A card no longer grows past its column: the XVA reserves cards wrap to a
  second row in a narrow window, and a figure too long for its card breaks inside it. The two cards whose name
  and figure were in brass (the day's netted change, the official P&L) keep the brass border and lose the brass
  type: brass is an action or a seal, not a figure.
- **One more old name.** The IPV page wrote "spot01" for a spot input's sensitivity, in its table and its pillar
  panel; it writes FX01 or CRY01. The test that forbids the old names now reads the P&L screens as well, in
  capitals or not, quoted or in running text.
- The rules are functions with their cases tested (`frontend/src/components/risk/states.js`), a journey gives
  each page each state by changing the API's own answer, the rules are in `docs/design.md` (Figures), and the
  lessons are in the design keeper's and the browser tester's definitions.
- Not changed, and said here so it is not lost: the IPV page names the sensitivity of a digital asset's funding
  level IR01, which no other screen does, and its waterfall still sets the official line in brass; the ON CHAIN
  share and the tables by instrument and by class are over the counterparties the run simulated, which the bar's
  note covers and the tables do not repeat.

## 0.42.6 · 15 November 2026

**One sensitivity, one name and one sign.** The next of the first-time visitor's findings. No figure is computed
differently; three screens say the same figures under the names the home and the ticket already use.

- **The Risk page's rows by trade.** A spot delta was written SPOT01 there and FX01 or CRY01 on the home and the
  ticket; the forward basis of a digital asset was written FUND01 there, with the opposite sign to the
  CRYBASIS01 of the home and the ticket (FUND01 is the value for +1bp on the carry rate, CRYBASIS01 for +1bp of
  basis: one is the negative of the other). The rows now say FX01, CRY01 and CRYBASIS01, with the home's sign;
  a report stored before the rename is read by the negative of its old figure. The card over the ladder says
  the book's basis the same way.
- **A figure is no longer printed over the column beside it.** The basis was written after the IR01 on one line
  and ran over the asset's name in the next column. Each figure of a row is on a line of its own, in its sign's
  colour, and a column is as wide as the widest figure in it, whatever the size of the book; on a phone a row is
  one stack, the name and the value on a line and each figure under them.
- **A limit is named, not keyed.** The limits list on the Risk and Counterparty Credit pages, and the Limits
  page's list and picker, printed the key a limit is stored under (`SPOT01:BTC`, `CRYBASIS01:BTC_FUNDING`).
  They now name it as the home does (BTC CRY01, BTC CRYBASIS01; a bucket's limit by its curve and bucket); a
  key the home has no name for, a standard size or a credit measure, is written in words without its colons.
  The key is the hover text. The Limits page's table wrote "SPOT 01" and "spot 01"; it writes FX01 or CRY01.
- The ticket's hover text for CRYBASIS01 no longer mentions the old name.
- The names are read from one module (`frontend/src/components/risk/names.js`), a unit test fails if a Risk
  screen writes an old one, and a journey compares the rows with the report the API sent, at a monitor, a
  narrow window and two phone widths, and with figures far larger than the stack's. The rule is in `docs/design.md` (Risk factors) and the lesson in the design
  keeper's definition.

## 0.42.5 · 15 November 2026

**What a first-time visitor could not work out, first part.** Marco walked every screen as someone who had never
seen the app and reported what confused him. Two things that made one book or one ticket say two different things
are put right. No price changes.

- **One book, one set of numbers.** The home a phone keeps showed the book's NPV, IR01, spot deltas and theta as
  each pricer's own figures added up, as of today. The Risk
  page and the trader's home read the risk report: its ladder, on its market date. Whoever opened both saw two
  IR01s and two NPVs for one book. Where the firm has market risk on, the phone's four figures are now the
  report's, read as the trader's home reads it (the stored report at once, the live one once after a booking),
  with its date and its currency said; while it is on its way or cannot be had, the cells are empty and not the
  other sum. Where the firm has not market risk on, they are as they were. The brief under them still tells the
  pricers' own figures: that is not changed here.
- **A scenario starts from the curve the ticket priced on.** The curve scenario tab showed the quotes the app
  ships with unless that curve's own page had been opened first: a five-year par of 3.643% beside a ticket priced
  at 3.480%. It now reads the firm's saved snapshot.
- Each is held by a journey that compares the screen with what the API sent, and each lesson is written into
  the definition of the reviewer who should have caught it.

## 0.42.4 · 15 November 2026

**Two more reviewers, and a project that writes down what it learns.** No figure, route or screen of the desk
changes; the system page gains two figures and a step.

- **Marco, the first-time visitor.** Walks the app cold on a local copy of the whole system, as a desk head who
  has never seen it and has ten minutes, takes a picture at every stop and reports what could not be worked out.
  He runs before a launch and before a release that changes what a newcomer meets first. The people who build an
  app and the people who read its code know too much to see it.
- **Grace, the operations keeper.** Holds what the hosted system runs on against what is asked of it: machine
  sizes, the database's memory and connections, what each action costs the API's one CPU, what the scheduler
  recorded. She looks before a launch, after a change of host or size and when a release adds work, and writes
  the account of an outage the day it happens. Nobody held this until the outage of 15 November, whose account
  is the first entry of `docs/ops/incidents.md`.
- **On the system page.** Both are drawn where they stand: Marco last in the row of reviewers a change passes,
  Grace after the release, with a seventh step, "kept running". The row has a name of its own, because a first
  name says nothing to someone who has not met its owner (Marco's own finding, on his first walk).
- **A date a day early, west of UTC.** The home's ticker read the snapshot's date, and the list under it a trade's
  maturity, as a moment in time: midnight in London, which is the evening before in New York. Both were a day
  early for anyone west of UTC (Marco's finding, on a machine in New York; CI runs in UTC and never saw it).
  They are read as calendar days, and a journey now runs in Los Angeles time.
- **A lesson is written down when it is learned.** What a reviewer missed and a later check caught goes into
  that reviewer's instructions in the same change that mends it; twenty-seven lessons of the past week that had
  waited are in, and the author of a change has a place for its own. A lesson that belongs to no reviewer is
  told to the owner as a reviewer that is missing: that is how these two came to be.

## 0.42.3 · 15 November 2026

**A risk report in a fifth of the time, on the same numbers.** The API is one process on one CPU, and a live
market risk report was by far the dearest thing a visitor could ask of it: 5.7 seconds of that CPU for the twelve
trades of the integration book, where a price is a hundredth of a second and an XVA run two hundredths. It is 1.1
seconds now. No figure moves, to the last bit.

- **The normal distribution is read directly.** A caplet's Bachelier value read the normal distribution through
  `scipy.stats.norm`, whose wrapper checks its arguments at every call and took about 160 times as long as the two
  functions inside it (`ndtr`, and `exp(-x²/2)/√(2π)`). A report asked for 155,000 of them: more than half its
  time. The two functions are called themselves. A test prices 20,000 caplets both ways and requires the same
  number, not a close one.
- **A strip asks the surface once a strike.** A capped or floored leg looked its volatility up at every period,
  for one strike, one forward and one surface: a fifth of the report's time. It is looked up once for each strike
  of the strip.
- The P&L report is twice as fast for the same reason (0.20s to 0.09s). What is left in a risk report is mostly
  schedules built again at every valuation; that is not changed here.

## 0.42.2 · 15 November 2026

**A floor is read where a cap at its strike is.** The volatility of a cap or a floor is read from the cap surface
at the strike's distance from the at-the-money forward. A floor was read at the size of that distance: a floor
struck 100bp below the money took the volatility quoted 100bp above it, and never read the quotes below the money,
while a cap at that same strike read them. On a surface that is not the same on both sides, one strike had two
volatilities and a cap less a floor at one strike was not the swap at that strike.

- **One strike, one volatility.** The distance is signed for a floor as it is for a cap. A surface quoted on one
  side of the money only is mirrored for a strike on the other side.
- **What moves.** A floor, and the floor of a collar or of a floored leg, struck on the other side of the money
  from where it was read, on a surface that differs between the two sides: a 5Y floor at 2.5% with the money at
  2.97% and 95bp quoted 100bp below, 80bp 100bp above, is read at 89.7bp where it was read at 82.6bp, and its
  premium on 10m is 155,680 where it was 137,711. And a cap struck on a side of the money where the surface has no
  quote at all: it was read on the straight line carried through the money and is now read on the mirrored smile
  (87.5bp and 82.5bp, 50bp below the money, on a surface quoted at the money and above it only). The hosted
  demo's surface is quoted on both sides and is the same on both, so nothing moves there; the pinned sample book
  is unchanged. A surface a desk has saved itself may be neither.
- **Held by parity.** A cap less a floor at one strike is worth the same priced off the surface and priced at any
  one volatility handed in. The test fails on the old reading. The model validator priced the floor above and
  the cap at its strike in a script of her own, to the cent, and found the cap less the floor equal to the swap
  at two strikes, one each side of the money.
- The ticket's footer for caps and floors said the volatility was read at the size of the distance; it says how
  it is read now. Methodology v1.24 and the model inventory say how
  the surface is read; the reading still has no outside reference.

## 0.42.1 · 15 November 2026

**After the outage of 15 November.** The database stopped answering from 19:32 to 21:50 UTC: it was still on the
smallest machine after the plan had changed, and had been in swap all day. It is on a larger one now. Three things
the outage showed are changed here. No figure moves.

- **A report reads once what none of its valuations changes.** The ladder values each trade once for every bump
  (since 0.40.0, every quoted tenor too), and each valuation asked the database again for the cap surface of the
  date and for a swaption's legs. A live risk report on the integration book sent 233 statements, 129 of them the
  cap surface and 57 a trade's legs; it sends 54. The market risk, P&L and counterparty credit reports each make
  one reading (`backend/db/reading.py`); a price asked for from the ticket still reads the surface as it stands. A
  test counts the statements.
- **A batch is not started against a database that does not answer.** During the outage two scheduled steps were
  recorded as having run, with "apply the migration" for their result: their presence checks had read a timeout as
  a missing table. The scheduler now asks the database one cheap question before a group; when there is no
  answer every step of the group is recorded as failed, saying so. The group is not marked as run, so it runs at
  the next pass, a minute later, when the database is back, and not at its next turn (two hours, for the daily
  one: the market data missed at 21:16 was rebuilt at 23:12).
- **Production is looked at before a release is pushed** (`docs/ops/release.md`): the release of that afternoon
  went out onto a service that had already failed, which hid the cause for an hour.
- `docs/ops/environment.md` says what each hosted piece runs on, and that a plan and a machine size are two
  settings.

## 0.42.0 · 15 November 2026

**How the system is built, drawn around the app.** The methodology's first page was a scene with the API in the
middle. It is now built around what a trader uses, shows where each piece runs, and follows three things through
the system. No figure and no route changes.

- **The app in the middle.** The Rijeka app stands in front, larger than the rest, on the trader's browser, where
  it runs; the API stands behind it as the engine, on Render. Netlify holds the app's files and the public site and
  hands them out; Supabase holds sign-in and the database; the registry, the market data, the Anthropic API and
  Telegram stand around them. Each host is a slab, and what runs on it stands on it.
- **A trade, a change, the clock.** The seven steps of a trade are as they were, with the routes each names. A
  change to the code is followed from a branch past the reviewers (the browser tester, the numbers guardian, the
  model validator, the design keeper, the independent reviewer, security, the architect, the database keeper), the
  six checks GitHub runs on the commit, the API's deploy and the app's build, to the release manager's reading of
  the commit from production. The clock tells what the scheduler does every minute, every ten minutes, every thirty
  and every two hours.
- **How it is drawn.** The eye goes to the pieces a step uses. A line in use takes the colour of the piece that
  asks and carries a stream of light along it. Each reviewer has a colour of its own, none of them brass, which
  stays what is on chain; the six checks are the change's green and light one after the other. Two buttons bring the scene closer or take it back; the mouse
  wheel still scrolls the page.
- **Held to the sources.** A test reads the six checks from the CI workflow's jobs, each reviewer from its
  definition, the three cadences from the scheduler's defaults and each route from the API's routers, and fails
  when the page names one that is not there. Another holds each hosted piece to its host's slab.
- **Three sentences the page had wrong are put right.** It said the API is the only piece that writes to the
  database: trades, legs and events are the API's alone, but the app writes a firm's own reference data (its
  hierarchy, legal entities and counterparties) straight to the database under row-level security, and the
  picture now has that line. It said the app is always built from the commit the live API reports: that is so when
  a change touches the API; a change that does not is followed at once. It said the venue's marks are read at 25
  and 50 delta: they are read at a quarter, a half and three quarters of the forward call delta.
- The health strip, the fallback for a browser that cannot draw the scene and the behaviour under reduced motion
  are as they were. On a narrow screen the names a step does not use are left to the cards.

## 0.41.0 · 15 November 2026

**The funding adjustments under their names, and XVA filed as valuation.** No figure changes.

- **FVA = FCA + FBA.** The cost of funding what is owed to us was called FVA, with the funding benefit FBA beside
  it. The cost is now FCA everywhere (the engine, the API, the XVA tab, the incremental charge, the reserves, the
  capital views, the workbooks, the methodology), FBA is as it was, and FVA is the two together: a line under the
  XVA tab's figures and a sum row in the incremental table, never one more part of the total.
- **The API.** Every `xva` object carries `fca` and `fba`. The key `fva` is still there and is still the funding
  cost, the same number as `fca`: a browser tab opened before this release keeps running the old app, which
  reads `fva` as the cost, and a change of meaning under it would have had it count FBA twice. Read `fca`;
  `fva` will be dropped or made the sum in a later release. The app works FVA out from `fca` and `fba`. A run
  stored before this release, and a netting policy that says FVA, are read as the cost (FCA): no migration, and
  the day's XVA P&L across the release is the change, not the level.
- **XVA is valuation, not counterparty risk.** The methodology reader's syllabus and its list of workbooks had the
  XVA sections and workbooks under "Counterparty risk"; they are in a group of their own, "Valuation adjustments
  (XVA)". Counterparty risk keeps netting, EPE, PFE and credit limits. The README says the same.
- **Signs, written as they are returned.** Methodology v1.23 writes every adjustment signed as its effect on our
  value, a cost negative and a benefit positive, which is what the engine returns; the formulas had been written
  as magnitudes.
- The pinned book's keys follow (`xva.*.fva` is `xva.*.fca`, the same five values).
- **The sign-in door, the same day (the app only).** The volatility surface beside the form went back to its
  first frame at every key typed in the email or the password: the page handed it a newly built grid each time it
  was drawn again, and the surface starts over when its grid changes. One grid is now kept for one set of quotes.
  A journey types in the form and counts the surface's starts.
- **The home's picture after a release that adds to the report, the same day (the app only).** The daily run keeps
  a day's risk report once it is stored, and the home shows the stored one. A report stored before 0.40.0 has no
  risk at quoted tenors, so the home went on drawing whole buckets until the market date moved. The home now
  treats such a report as older, as it does one without the moves or the fixings, and asks for it again once;
  the report it gets is stored, so the Market risk page has the tenors too.

## 0.40.0 · 15 November 2026

**Risk at each quoted tenor of a curve.** The ladder measured a curve's risk in four buckets (to 1Y, 1Y to 5Y, 5Y to
10Y, past 10Y), each bucket's quotes moved together. A two-year position against a five-year one netted inside a
bucket, and a figure did not say which instrument to hedge with.

- **The measure.** Beside each bucket, every quoted tenor of the curve is moved +1bp on its own and the trade
  repriced: KR01 by curve and quoted tenor; vega by surface and tenor (a swaption grid by expiry). In the risk
  report each row of `ladder.ladder` and `ladder.vega` carries `points` (tenor, years, bucket, value in USD), and
  each trade's row carries its own.
- **What moves and what does not.** A bucket is still measured by moving the bucket whole by a basis point, so the
  totals, the limits, the VaR and the P&L explain of swaps, forwards and FX options are as they were. A point
  is the slope at its quote (the quote moved a hundredth of a basis point, the change scaled to one), so a
  trade's points add up to its bucket to within the bucket's own convexity: 0.03% for a five-year swap, about
  1% for a cap.
- **A cap's volatility is read without steps** (`pricing/cap_floor.py`). It was read at the strike's distance
  from the at-the-money forward rounded to a whole basis point, with the at-the-money volatility for any strike
  within five basis points of the money. A move of the curve moves that forward, so the price jumped at each
  step and a cap's rate risk depended on the size of the move it was measured with (618 at 1bp, 845 a basis
  point at a hundredth of it, on the test book's cap). It is now a continuous function: straight lines through
  the quotes. Prices of caps, floors and collars move by a little (at most what half a basis point of distance
  is worth in volatility, more for a strike within five basis points of the money); their rate risk is 624
  and 619 at the two moves. A strike is now labelled QUOTED only within half a basis point of a quote (it was
  five at the money). The reading of the surface has no independent reference yet, which the model inventory
  now says, with its conventions. Found by the model review of this release.
- **Checked.** A single quote's figure against a QuantLib rebootstrap of the same move: 74 comparisons, the worst
  0.034% of a trade's DV01. The reference suite is 521 comparisons. Methodology v1.22 (§14).
- **Market risk page.** Under the ladder by bucket, the ladder at each quoted tenor: every quote that carries
  risk, for each curve and each surface.
- **The home.** The risk picture has a column for each quoted tenor that some factor carries materially (3% of its
  factor's largest), grouped by the four buckets, and a box in it for each factor; a spot delta, which has no
  tenor, is one box across the bucket its trade matures in. A bucket's limit line ends in the share used.
- **The home, simpler.** The picture has one scale, the sensitivity itself, so a box's figure is in the unit of
  the figure beside its factor's name; the switch between three scales (share of a limit, USD on a usual day, per 01) is gone,
  and what a usual day moves a box by is in the tip. The rail of limit marks under "where you stand" is gone:
  the words above it and the gauges beside the factors already said it.
- **What it costs.** Each point is a pricing. A bucket that carries under 1% of a trade's risk on a curve is
  not broken into its points (unless an uneven move of it shows points that cancel); even so the risk report
  takes about twice as long to compute: 2.9 s to 6.1 s on the 12-trade test book. Not measured on a large book
  or on the hosted API.
- A report stored before this has no points: the home draws its buckets whole and the page shows the buckets
  only, until the report is next run.

## 0.39.3 · 15 November 2026

**Trades, legs and events are written by the API only.** The browser reads a user's own trades, trade legs and
trade events, as the blotter and its live updates do; it may no longer insert, change or delete them. Booking,
amending, terminating and confirming already went through the API, which checks each one; the database now
refuses a write that does not (`docs/migrations/2026-11-13_trades_written_by_the_api.sql`, applied by the
migration runner).

- No page wrote these tables directly, so nothing changes on screen. `GET /api/ops/health` reports the state
  under `schema`.
- **A ticket in a window of its own** (after the release, the same day). OWN WINDOW on a trade window's tab bar,
  and the green light of its title bar, open the ticket in a browser window it fills, to put on another screen; a
  stored trade moves there (asking again brings that window forward), a new ticket opens blank. What that window
  books or confirms, the other windows read again; the page keys do nothing in it. The page is `/ticket`; nothing
  is computed differently. Known: each window renews its sign-in on its own, as the messenger's and a module's
  window already do; keeping them in step is not in this change.
- The trader home ends above the chat button.
- **The home's risk picture has a box for each bucket**: as tall as what the bucket carries, with its figure
  written at it (on A USUAL DAY, what a usual day moves it by; otherwise the sensitivity), and the share of the
  bucket's own limit after it. The stream's line stays, between the boxes. Nothing is computed differently.

## 0.39.2 · 15 November 2026

**Five database views read with the caller's rights.** `pnl_daily_by_desk`, `pnl_mtd_by_trade`,
`trade_latest_event`, `cashflow_net_by_date` and `cashflows_upcoming` were made before October 2026 as plain
views, which read their tables with the rights of the views' owner: row-level security on the tables did not
apply to a reader of a view. The database's security advisor reports each as an error. They now read as the
caller (`security_invoker`), so the tables' own policies decide what a view returns
(`docs/migrations/2026-11-15_views_security_invoker.sql`, applied by the migration runner).

- No code reads these views, so no screen and no figure changes. Nothing is dropped; no grant or policy changes.
- Sign-up mail is sent from miko@rijeka.app (`docs/ops/email.md`).
- **An open project, in its own words** (after the release, the same day). The asks for pilots and the offers of
  paid help are removed from the site, the guides and the app's roadmap; the licence and the terms are unchanged.

## 0.39.1 · 15 November 2026

**The trade window has no CAPITAL tab.**

- A ticket's tabs are TRADE, DETAILS, CASHFLOWS, XVA, CURVE SCENARIO and CONFIRM. The cost of capital on a trade
  is the KVA of its XVA tab, as before; the book's regulatory capital is under Risk → CAPITAL, as before.
- Nothing is computed differently. `POST /api/capital/trade` still answers; the tab's component is kept, not
  mounted, for the page under Risk to draw on.
- Roadmap, the Modules page's description of the capital switch and `docs/capital.md` say so.

**No payment for findings.** No payment is offered for a finding, a contribution or a report. Wording that
offered one is removed from `docs/VALIDATION.md`, the README, `CONTRIBUTING.md` and two pages of the app; nobody
had filed a finding. What is on offer is credit: validators, finders and fixers are named on the report, in the
changelog and in `CONTRIBUTORS.md`.

## 0.39.0 · 14 November 2026

**A currency NDF fixes.** Until this
version a currency NDF was booked with its fixing on its settlement date and USD as its settlement currency on
every pair, and it never became a fixed amount: its value floated on spot until the day it settled.

- **The fixing date is real.** A ticket's NDF fixes on the business day whose spot date is the settlement date
  (two business days before it on most pairs, one on USDCAD), and the record carries that date. The rate fixed
  that day is the spot rate for delivery on the settlement date, so until it fixes the NDF is worth exactly what
  the deliverable forward is: no value changes for an NDF priced today. A record that fixes earlier is read at
  the forward for delivery on that fixing's spot date (`currencies.fixing_read_date`).
- **The settlement currency is real.** The amount is paid in one of the pair's two currencies: the dollar when it
  is one of them, the quote currency of a cross. In the quote currency it is N × (fixing − K); in the base
  currency the same converted at the fixing, N × (fixing − K) / fixing. The record decides: an older USDJPY
  (every ticket wrote USD) settles in dollars, an older cross in its quote currency.
- **From the fixing date it is one amount.** The settlement rule of the digital-asset forwards
  (`settlement/rule.py`) now settles a currency NDF: on the fixing of the source its record names, and until one
  is stored on the stored spot of the fixing date, marked provisional. The ticket of a booked NDF shows FIXED and
  then SETTLED, with the amount and its currency; an NDF booked before today reports its amount from its settlement date,
  where it reported none.
- **A desk enters its fixings.** Market data, a currency pair, has a Fixings tab. No feed stores a currency
  fixing: the dealers' benchmark is licensed, and the European Central Bank asks that its reference rates not be
  used to settle transactions.
- **One booking check.** A fixing date before the settlement date is after the trade date. Nothing booked or
  confirmed before today is refused: the rule reads an older record leniently instead.
- **Found in review, before it shipped.** The first build read a currency NDF's forward at the fixing date itself,
  two days of carry short (0.4 % of the value on a five-month EURUSD): Emmy's validation. The booking check
  refused sources and dates that older confirmed records carry: Vera's review.
- **Credit for contributors is written down.** `CONTRIBUTING.md` says how a contributor is named (the changelog
  entry of the release, `CONTRIBUTORS.md`, the commit), that the finder of a confirmed bug is named beside whoever
  fixed it, and how to stay unnamed. `SECURITY.md` and the
  two issue forms say the same; pull requests have a form.
- Methodology v1.21 (§12, non-deliverable forwards); the model inventory has the row and what it lacks.
- **Roadmap** (after the release, the same day). Fixed income joins Phase 3 as planned, in the app and on the
  site: the owner's mission names it,
  and until now no phase did.

Not built: a public daily currency fixing; a fixing date chosen on the ticket; the amount booked as a cash line;
exposure paths that stop at the fixing date.

## 0.38.0 · 14 November 2026

**Fixings: what resets, day by day.**

- **Market risk has a FIXINGS panel.** For each index and each coming business day: the notional whose floating
  rate is set by that day's fixing (what the desk receives, what it pays, the net), and FIXING 01, what one basis
  point on that one fixing is worth. A picture an index of the net over the next 92 days; the next ten business
  days as a table, every day on request. Under it, SETTLEMENT FIXINGS: each non-deliverable forward (a currency
  NDF, a digital-asset forward) on the date it fixes, by pair and source, with the notional that fixes and the
  value of 1 % on the price.
- **The home's first tab is FIXINGS**: what resets next, net by index, with the fixing 01.
- **How it is measured** (`backend/risk/fixings.py`, in the risk report as `fixings`). Every floating period the
  pricer values is compounded in arrears from an overnight index, so it resets on every business day it runs
  over, each fixing counting for the calendar days to the next (a Friday's for three), on the business days of the
  leg's currency. Fixing 01 = notional × leverage × the period's accrual a day × the days the fixing counts for ×
  the discount factor to the payment × 1bp × the compounding of the period's other days, signed + where the desk
  receives the floating rate. It is read from the periods the pricer values: one more pricing of each rates trade
  a report.
- **Checked three ways.** By hand in the unit tests: a quarter of daily forwards at 5 %, one day moved by 1bp,
  against the code to two parts in a hundred thousand. On the local stack: the fixing 01s of a booked swap's
  floating leg lie between the sum worked from the pricer's own cashflows without compounding and that sum with
  each period's whole compounding. And by Emmy, who moved one day's forward under the real leg pricer: the first
  version, which left the compounding out, was 1.27 % low on a quarter at 5 %, on every day alike; and 12,000
  random periods on four calendars put every calendar day on exactly one fixing. The stack check found the first
  version dropping the opening days of a period that starts on a weekend (it is opened by the fixing of the
  business day before it); Emmy's found that a leg's leverage was ignored.

What it is not, and what the check of "does it all feed" found:

- **Caps, floors, swaptions and options are not in it**, and the panel counts them: an option on a fixing is a
  delta, not a notional. Option expiries are not listed.
- **A floating leg that carries a cap or a floor is listed as the plain reset** it would be without it, and the
  panel counts such legs. A leg booked at leverage nought (how a cap is booked) has no linear reset and is not
  listed.
- **Fixing 01 holds the discounting**: it is the forecast's share of the ladder's IR01. The compounding is written
  with the period's own rate for each day's, which differs from the exact figure by parts in a hundred thousand.
- **The 1 % on a settlement fixing is the trade's spot 01**, which is on its forward: equal to 1 % on the fixing
  only nearly.
- **An index is the curve a leg is projected on** (USD SOFR, EUR ESTR): a floating leg carries no index name of its
  own, and there are no term rates. A CMS leg is valued by the pricer as the same compounded forward and is listed
  the same way.
- **A currency NDF's fixing date does not reach the valuation**: it is valued to its settlement date, and where the
  trade names no fixing date the panel lists it on its settlement date and says so. A currency fixing that falls on
  a weekend is flagged. There is no store of currency fixings (only BTC, ETH and SOL have one), so a currency NDF
  is not fixed on its fixing date.
- **A cashflow has no "fixed" state**: realised overnight rates are read from the stored overnight quote of each
  day, not from a table of fixings.
- A stored report from before this release has no fixings; the home asks for the report again once, and the Risk
  page shows them from its next run.

## 0.37.0 · 14 November 2026

**Every curve has a limit, and the trader's home reads a limit on both sides: flat in the middle, short one way,
long the other.**

- **A limit for every curve, as standard.** Every curve, asset, volatility surface and forward basis the book
  carries risk on has a limit from its first trade: its own where one has been set, otherwise the standard size for
  its kind. Nothing is stored for a standard limit; it is worked out with the report (`risk/limits.py`
  `with_standards`), so there is no migration and nothing to back-fill. The sizes as shipped are round figures to
  start from (50,000 per bp for a curve, 150,000 per 1% for a currency, 75,000 per 1% for a digital asset, 25,000
  for a surface's vega, 10,000 per bp for a forward basis), said to be so on the page, and a firm sets its own
  (`STANDARD:<kind>`). **This raises warnings and breaches where a book is larger than those sizes**, on the Risk
  page, in the desk feed and on the home, until the sizes are set.
- **Configurations, Market risk, Limits** opens with A LIMIT FOR EVERY CURVE: one row a curve, its position, its
  limit (STANDARD or ITS OWN), the share used, and a field to give it its own; STANDARD takes its own off again.
  Under it, the standard size of each kind. The firm's other limits (VaR, a stress loss, a tenor bucket, a desk or
  a book) are below, as before.
- **A limit can be set on a surface's vega and on a forward basis** (`VEGA:<surface>`, `VEGA:<surface>:<bucket>`,
  `CRYBASIS01:<curve>`), which could not be limited before.
- **A limit set now shows now**, on the Risk page, the home and the desk feed. A stored report carried the limits
  of the moment it was made; it is now read against the limits as they stand (`risk/report.py
  with_limits_as_they_stand`), which costs no valuation. The stored count of breaches (the trend) is still the
  count of the day it was stored, and from this release it counts a curve past its standard limit.
- **One limit on one number.** Setting a limit where one stands (the same metric on the same book, desk or whole)
  takes its place in the same write; until now a second stood beside the first. A standard size is set for the
  whole book and for a kind there is.

A limit stays one number on the size. How the home draws it:

- **The rail is two-sided.** Flat is the middle; a short position stands to the left by how much of its limit it
  uses, a long one to the right; both ends are hatched past the limit. A size with no side (a VaR, a stress loss,
  an exposure, a limit on a desk or a book) is read to the right, as a square where a 01 is a dot.
- **A limit on a 01 is drawn on its stream.** A limit on a tenor bucket (`KR01:<curve>:<bucket>`) is a ruled line
  across that bucket, above the stream's line and below it, with the share used written there, amber from the
  limit's own warning level and red past it. A limit on a curve's total (`IR01:<curve>`) or on an asset's spot 01
  (`SPOT01:<asset>`) is a gauge at the start of the lane, the limit a tick at either end: a limit on a total is not
  a limit on each bucket, so it is never drawn as a line across them. LONG and SHORT are marked at the picture's
  edge.
- **A third height, OF ITS LIMIT**, where a drawn factor has a limit: a bucket is drawn as the share of its own
  limit it uses, so a stream that reaches a bucket's line is at that limit; a bucket with no limit of its own is
  drawn as its share of the total's. A factor with no limit is drawn dashed and says so.
- **Beside each factor with a limit**: a gauge with flat in the middle, the share used, the side, and the room left
  in the factor's own unit. A limit shown there is not listed again under it; the rest (VaR, a stress loss, the
  book's IR01) are OTHER LIMITS. LIMITS → opens the page they are set on, for those who may set them.

What it is not: no limit has a different size for long and short; a curve in the market data that no trade is on
has no row until its first trade; the limits are the firm's on the user's book, not a trader's own; a limit on a desk or a book is on the rail and not
on a stream, because a stream is the whole book. The size of a share is the one the API reports for the limit
(`utilisation_pct`); the side is read from the factor's own figure. No change to the database.

## 0.36.0 · 14 November 2026

**The home on a monitor is the trader's home.** It is the first of the views by role, and for now every role on a monitor sees it. Three bands, always in the same place:

- **Where you stand, and what needs you.** One line of words from the firm's limits as the risk report evaluates
  them on your book (how many are passed, close and clear), the closest one named, and every limit as a mark on one
  rail, placed by how much of it is used. Beside it, the desk feed's actions (a trade to sign, one waiting on the
  other side, a limit, a batch) and unread chat, each opening where it is dealt with.
- **The P&L as a statement, the risk as a picture, the factors as a list.** P&L for the day, the month and the
  year: clean, what XVA took, what is left. In the middle, one stream for each risk factor the book carries (a
  curve's IR01, an asset's FX01 or CRY01, a forward basis, a surface's vega), in that factor's own colour, along
  the ladder's four tenor buckets: above its line the book is long, below it short. Beside it each factor's
  sensitivity, its largest bucket, the VaR and the limits.
- **Your trades, and the old home's cards behind tabs**: what moved the day's P&L, the latest confirmations with
  their proofs (ON CHAIN), the policy path, the week ahead, the news with its summaries, Prometheus's brief. The
  chain is one line at the foot. The book's mark, one day's carry and gross notional stand under the statement.

A stream's height is, by default, **what a usual day moves that bucket by, in dollars**, so that a basis point of
SOFR and a percent of bitcoin are drawn on one scale: the sensitivity times the factor's usual daily move. That
move is new in the risk report (`moves`, `backend/risk/var.py typical_moves`): the sample standard deviation of
the factor's daily changes over the window the VaR already reads, per ladder bucket. It is a size for comparing
buckets, not a loss at a confidence, and the page says "a usual day". PER 01 draws the sensitivity itself, each
stream to its own scale; the choice is kept by the browser. A factor with no history (a forward basis; any factor
on a desk with fewer than two days of data) is drawn to its own scale, dashed, and says so.

What it is not, said on the page or here:

- The ladder has four tenor buckets (to 1Y, 1Y to 5Y, 5Y to 10Y, past 10Y), so the picture has four columns, not
  the twelve tenors of the mock-up. A finer picture needs a finer ladder, which is a change to the risk engine.
- A spot delta has no tenor: it is drawn at the maturity of the trade that carries it. The page says so. A bucket
  ends a week after the anniversary of the report's date, so a ten-year ticket (which starts at spot and rolls to a
  business day) sits with the ten-year quote.
- The risk on the page is the stored report, shown at once. Where that is not the book as it stands (a trade booked
  or closed since, later market data, a report stored before it carried the moves) the home asks for it to be run
  again, once a visit, and shows the new one when it comes; where it cannot be run (the report is four runs a
  minute an account) the page says what the stored one lacks. Opening the home with trades and no stored report
  runs the report, as opening the Risk page does.
- Limits and VaR are the firm's, on the signed-in user's book. A limit or a VaR for each trader does not exist.
- A phone keeps the home it had. A launch workspace keeps its "start here" home. With Market risk or P&L switched
  off, their parts of the page say so and the rest stands.
- Gone from the monitor's home: the clocks, the globe, the maturity ladder and the book's IR01 as one figure (it is
  a stream for each curve now). The headline figure is 20px, the largest step of the scale.
- The methodology document has no paragraph on the usual daily move yet; the model inventory says so, and the
  Methodology page lists it under market risk with what stands behind it.

## 0.35.0 · 14 November 2026

**Rijeka opens as an app on a desktop: a window of its own, with no address bar.** A page cannot open a window with its
address hidden (browsers stopped allowing it, against phishing), so Rijeka is installed instead, as it already
could be on a phone.

- On a monitor the sign-in page has one more button under the card, OPEN AS AN APP. Chrome and Edge are asked to
  install it, in one press, where they have offered to; where they have not, the button shows the browser's own
  menu steps (Chrome: Cast, save, and share, then Install page as app; Edge: Apps, then Install this site as an
  app). Safari on a Mac cannot be asked, so it is shown its own (File, Add to Dock; Safari 17 or later).
- Installed, Rijeka opens from its own icon in a window with no address bar and no tabs; the mark draws itself
  once as it opens, as it does from a phone's home screen; and the sign-in page no longer shows the button.
- Firefox cannot install a site, and is shown no button. Nothing else changes there.
- An iPad, which is wider than a phone and was offered nothing, is shown the phone's button (ADD TO HOME SCREEN)
  and its taps.
- A phone is as it was: its button, its sheet and its styles are untouched, and the app's manifest is unchanged
  (it already said "standalone").

Not checked: that Chrome and Edge offer the install on the hosted site by themselves (the app has no service
worker; current Chrome does not ask for one, and where it does not offer, the steps are shown); the installed
window on a real Mac or Windows machine; an iPad itself. The menus' words are the makers' published ones, read on
14 November 2026, and they do change them. Still so: sign-in is kept per window, so the app asks for it each time
it is opened; a link in an email opens in the browser, not in the app.

## 0.34.2 · 14 November 2026

**Two people signed in to one browser no longer silence each other's chat alerts.** Found from the owner's first
try of 0.34.0, both of his accounts side by side in one browser.

- A window in which a conversation is being looked at says so, so that the same person's other windows do not
  ring for it. The mark did not say whose window it was, and two accounts in one browser share its storage: the
  sender's window, which is looking at the room as it sends, silenced the alert in the receiver's. The mark now
  names the person.
- Two people on two machines, or in two browsers, were never affected.

**The number on the messenger button is chat, and the message box fits.**

- The number on the messenger button (and on CHAT in a phone's bar) counts unread messages and invitations. The
  news room's headlines no longer count, unless market news is switched on in the alert settings. The news room
  keeps a count of its own in the list, set quietly. A count past 99 reads 99+.
- The message box's hint ("To ...") stays on the box's one line; it wrapped, and its second line was cut off by
  the box. The box is one line high and grows with what is typed, to its limit, then scrolls.

## 0.34.1 · 14 November 2026

**Prometheus is given time to answer.** Found while recording the walkthrough film on the local stack.

- The private Prometheus conversation gave up after twenty seconds, the limit every chat request has, and said
  "Rijeka didn't answer in time. Try again." A question about the book is several look-ups, each a call to the
  model: the one asked for the film took about
  thirty-five seconds, and the server went on to finish an answer nobody was waiting for. Asking again started it
  again.
- The private conversation now waits three minutes. Every other chat request keeps twenty seconds.
- Not changed: an answer in a chat room (`@prometheus`) was never held to this limit; it is posted when it is
  ready and reaches the room by the stream or the fetch behind it (0.33.1, 0.34.0).
- Still so: past three minutes the panel gives up as before, and the server finishes regardless (its own limit is
  three minutes a model call, twelve rounds of look-ups); a second window can ask while the first waits, within the
  ten asks a minute and the day's allowance.
- Not checked: how long answers take on production, where the model and the book differ from the local stack's;
  whether anything between the browser and the API closes a request that is open for minutes.
## 0.34.0 · 14 November 2026

**Chat says a message arrived, and is no slower than a messenger.**

Alerts:

- A message from another person plays a sound, blinks the messenger button (CHAT in the bar on a phone) until the
  messenger is looked at, and flashes the browser tab's title while Rijeka is not the window in front. A desktop
  notification is offered and is off until it is switched on (the browser asks); it names the sender and the
  room and never carries the text.
- The sound is a chime of two rising notes, the owner's choice by ear of the four offered; a ship's bell struck twice, a ping and a knock can be chosen instead, at three
  volumes. They are made in the browser; no file is loaded.
- The settings are behind ♪ in the messenger's title bar: alerts on or off altogether, each way of alerting, the
  sound and its volume, and what alerts (messages from people and invitations, Prometheus's answers in a room,
  signatures and confirmations of a shared trade, market news). Market news is off until asked for. They are kept
  in the browser (a sound is a matter of the machine a person sits at), and a second Rijeka window follows them.
- Nothing alerts for one's own message, or for the conversation being looked at, in this window or another. With
  several windows open the sound is made by one of them, and a burst of messages is one sound.

The lag:

- Since 0.33.1 a message that the live stream did not deliver was fetched every 12 seconds with the chat open and
  every 48 with it closed. That fetch standing in for a stream that is not delivering is the likeliest cause of
  the lag; why the stream does not deliver on some machines is still not found.
- The chat's channel was never built again once it errored, timed out or closed: a window whose channel had died
  heard nothing more by the stream until it was reloaded. It is now replaced, 2 to 30 seconds later, under a name
  of its own each time (the client hands back the channel it already has under a name, and a removed one keeps
  its name until its leaving is acknowledged: found in review, before it shipped).
- A stream can be joined and silent. The chat now tests it: a message it sent, or one that appeared between two
  fetches, is expected on the stream within eight seconds (a machine that slept through the wait proves
  nothing). If it does not come, the stream is not trusted until it delivers again; meanwhile the open room's
  new messages are fetched every 4 seconds (one small request: `GET /api/chat/rooms/{id}/messages?after=`), the
  rooms every 12, and every 24 while the page is not in view. The operator is told once a day from a browser
  where this happens (Configurations › System, browser errors), and the alert settings show the stream's state.
- The fetch on the tick asks for the last five minutes of the open room, not its latest 200 messages; the whole
  room is read when the stream joins, when the page is looked at again, and when a room is opened again.
- A message is on the sender's screen as it is sent, marked as on its way, and no longer waits for the server's
  answer. If it cannot be sent it is taken back and its text returned to the box. Two messages sent quickly
  arrive in the order typed, and one that arrives from the other person meanwhile does not push it out of place.

Not checked: the sounds in the app itself (the owner heard them on a page that makes them from the same
numbers); a desktop notification on a real desktop; the stream's behaviour on the hosted desk, which the local stack cannot show (its realtime delivers
nothing, so the journeys run the fetch). Still so: a page that a browser has put to sleep fetches when the browser
lets it.

## 0.33.2 · 13 November 2026

**The owner's account on the hosted desk is an administrator again.**

- No account of the owner's held the admin role on the hosted desk, so nobody could open the Users page to give
  it back. One migration (`2026-11-13_restore_owner_admin.sql`), applied by the runner, sets it on the one
  account at the owner's confirmed address.
- After its reviews (Edgar, Magnus): the approved list is applied by every desk that runs the software, and on
  a self-hosted desk where someone had signed up at that address the statement would have made that account
  an administrator. It now acts only where the runner's ledger began before 11 November 2026 (the runner
  first shipped on 9 November, to the hosted desk); a desk set up later, or one with no ledger, is not
  touched. Not closed: a self-hosted desk that deployed the runner in those two days.
- How it was lost is not known: nothing records a role change. The one path in the code that took admin away
  with no way back was the role chip, which an administrator could press from 29 October until 0.22.1 (11
  November). No migration applied by the runner changes the role of an existing account, and no record of a
  role written by hand was found.
- Still so: an administrator can change their own row on the Users page, and a role change leaves no record.
  Both are proposed, not built.
- Not checked: the role as the hosted database holds it, before or after (an agent does not read it). The owner
  signs out and in, and looks.

## 0.33.1 · 13 November 2026

**Chat fetches what its live stream did not deliver.**

- A message reached another window only through the realtime socket, and so did Prometheus's answer. A socket
  that is down (a phone that slept, a network that changed, a socket that never joined) is told nothing, and
  nothing is replayed when it comes back: the message was on the server and not on the screen until a reload.
  The blotter has had a fetch behind its stream since 0.12; chat had none.
- Chat now catches up: when the socket joins or joins again, when the page comes back into view or online, when
  a room is opened again, and on a tick while the page is in view (every 4 seconds while an answer from
  Prometheus is awaited, 12 while the chat is open, 48 otherwise). It fetches the rooms (their unread counts as
  the server holds them) and the open room's messages, adds the ones it does not have, and counts none twice.
- After its review: a message that was missed is put where it belongs by time, not after one that arrived later;
  a room that waits for Prometheus is fetched although another room is open; the rooms' counts are not replaced
  by an answer that was already on its way when a message arrived or a room was read.
- Not found: why the socket did not deliver in the first place. The site's security policy allows it (read from
  the live headers); the cause is on a device or in the realtime service, which was not seen from here.
- Not checked: that Prometheus answered on the server. If the answer is still missing after this, it failed
  there (the server's log would say), not on the screen.

## 0.33.0 · 13 November 2026

**A paper confirmation from the signed record, and the Rijeka mark on the certificate.**

- **PAPER CONFIRMATION** on the certificate, beside the proof pack. It opens the signed record as a sheet over the
  app, with one button, PRINT OR SAVE AS PDF; printed, the sheet is the only thing on the page. On it: what the
  trade is, its reference and UTI, the two parties by LEI (and by name where the book knows one), the terms, each
  leg with who pays whom, the record's hash and where it is anchored, both signatures, and a statement that it is
  evidence of the terms and not a master agreement.
- Everything on it comes from the proof pack: the record the parties signed, not the booking as it stands. A
  number is printed as the record holds it, grouped in thousands and never rounded; a date is written out; a
  field the record leaves empty is left off (`trade-window/paper-confirmation.js`, with tests).
- It says what the record is. One whose two signatures Rijeka produced (the demonstration) is stamped "signed
  with demonstration keys" and carries a line saying it is not a confirmation between two parties; one that is
  not anchored says so; one since closed says so.
- It is Rijeka's own sheet, not an ISDA form: ISDA's confirmation templates and definitions are licensed text.
- After its reviews. A leg of a package has no paper: what was signed there is the package's record, which lists
  its legs by hash, and the first build would have printed those hashes a character to a row. A rate is moved two
  places in its text and never through a float (the first build could round one, or print "1e-10 %"). A signed
  term is printed unless it is at its plain default (leverage of one, a bullet notional, a flat rate): the first
  build hid a step-up's rate type, a calculation agent, the rate of a zero-coupon leg and a fixed leg's spread.
  A choice held in capitals is printed as words in the interface face, a code as it is in mono. Each signature
  is headed by its party's letter and name, as under Parties. One way of writing a date. The foot says where
  the registry is a test network. PRINT is the sheet's one primary button, and closing returns focus to the
  button that opened it. The mark is drawn with a shorter river and a larger R and ring. A counterparty's name
  is the booked trade's, not the form's.
- Left from the reviews: Tab can reach the app behind the open sheet and the function keys still act; the mark
  is a canvas and prints at the screen's pixel density; a multi-page print carries no page numbers of its own.
- Not built: a paper for a trade confirmed off chain. There is no signed record to print from; the mock showed
  one marked unsigned, and that waits for the owner's answer. No QR code: the app bundles no library for one.
- **The certificate's mark is the logo**: this trade's river (drawn from the record's hash, so each trade's is
  its own) running into the ringed R, in the paper's inks. The ring is the seal, as everywhere the mark is drawn:
  closed where the record stands on a chain, a faint outline and the whole in grey where it is not anchored or
  is closed (`brand/CertMark.jsx`). The interlaced-rings seal and its code are removed.
- Checked on the local stack, which has no chain: the swap's journey opens the paper, reads it, and prints it.
  Not seen: an anchored record's paper and mark in the app (the journeys with a local chain run in CI), a digital
  asset's or a currency trade's paper on screen (their mapping is unit-tested), the paper on a phone.

## 0.32.4 · 13 November 2026

**A trade's status is changed by an event and by nothing else.**

- What was checked. In the trade window a cancelled trade offers nothing to confirm, and the three routes that
  confirm (`/api/chain/confirm`, `/api/chain/countersign` and the chat card, `/api/trade-events/confirm`) refuse a
  trade that is not PENDING. The way round them was `PUT /api/trades/{id}`: it refused a change of status only on
  a trade already anchored on chain, so on any other it stored whatever it was sent. A cancelled trade set back
  to PENDING there was then confirmed by the confirm route (its events read BOOKED, CANCELLED, CONFIRMED); a
  pending trade was set to CONFIRMED with no event and no signature; "NONSENSE" was stored as a status.
- `PUT /api/trades/{id}` now refuses any change of status, 409, on every trade. An edit that carries the status
  the trade already has is an edit of the rest, as before.
- **A second way to the same sequence, found in review:** the confirm route loads the trade and then waits on
  the chain for up to 25 seconds; a cancel from another window in that time went through, and the confirmation
  that followed set the trade CONFIRMED over it. A status is now flipped only from the status its caller loaded,
  read again under a row lock: the later of the two is refused, 409, and nothing is written. (If the transaction
  has already landed, the registry holds a confirmation of a trade the book calls cancelled; the book says so.)
- A trade is not cancelled, or confirmed off chain, while a confirmation of it is recorded as in flight; what has
  landed or failed is settled first, and the refusal names the route that says where it stands.
- The terms of a trade are edited while it is PENDING and nothing is in flight; a leg is added or edited while its
  trade is PENDING and is the caller's. After that they change by an amendment. (A confirmed, cancelled or
  terminated trade's terms and legs were edited by `PUT` with no event; an anchored one then failed `verify`,
  one confirmed off chain had nothing to fail.) The desk, book and store are not terms and are still edited.
- The generic `POST /api/trade-events/` takes no `attestation` in a payload (one sent there was read back as the
  trade's confirmation: an invented record shown as anchored) and none of the events another route writes
  together with the trade (CANCELLED, TERMINATED, AMENDED, PARTIAL_TERMINATION).
- The trades store's three writers that went straight to the table from the browser (add, set a status,
  delete) were used by nothing and are removed.
- Seven integration tests (`test_status_is_a_fact.py`). The existing confirmation tests caught the lock dropping
  the UTI a confirmation issues before it was written; it is written first.
- **Not closed by this change, and the owner's to decide:** the database lets a signed-in user write their own
  rows of `trades` and `trade_legs` directly (one policy for every command, `docs/schema.sql`), which is the
  same way round, outside the API. Seen on the local stack, which carries the same policy and the grants a
  hosted project has by default; production's grants were not read. Closing it is a migration (the browser
  reads, only the API writes), and a migration reaches production only on his words.

## 0.32.3 · 13 November 2026

**On a phone the app says it is built for a monitor.**

- On the door, under ADD TO HOME SCREEN, one line: "Built for a monitor. A phone shows the essentials." The door
  is still one screen on the narrowest phone.
- On the home, under the market line, a note: "This is the phone view. Risk, P&L and market data are on a
  monitor, at app.rijeka.app." It closes, and stays closed on that phone. (The first wording said "the full
  ticket" was a monitor's; the phone has the whole ticket but CAPITAL, so it does not say that.)
- A monitor is told neither (`components/layout/DeskNote.jsx`; journeys for the door, the home and a monitor).
- Seen in Safari on iOS 27 in the simulator, on the local stack. Not seen on a physical iPhone.

## 0.32.2 · 13 November 2026

**"Add to Home Screen" says the taps the visitor's own browser has.** The sheet said "Tap Share in Safari's bar", which is where
Share sat until iOS 18. Safari has since moved it twice: behind the three dots beside the address bar (26), then
behind a press and hold on the address bar (27).

- The sheet reads Safari's version and gives that version's first step, with Safari's Share and Add glyphs drawn
  beside the words, the steps numbered, and one line for a Safari laid out with Share in its bar. Another browser
  on an iPhone is sent to its Share menu; a page opened inside another app is told to open in Safari
  (`installWay` in `lib/phone.js`, with tests; a journey reads the sheet under five browsers).
- After the review: an iPad that says it is a Mac is told to look in the bar; more in-app browsers are known,
  and a web view that names Safari but no version; the steps name the address bar, not Safari, since a browser
  that sends Safari's user agent reads the same sheet; the line under the list names the icon it shows; focus
  goes into the sheet and back to the button; the journey measures the sheet's text against the sheet.
- After the design review: each step on one line (a button's name and its glyph are not split, "Tap Add"
  and "Open Rijeka" are two steps), bold in the line under the list set as in the list, that line's glyph
  at its line's size, numbers quieter than the words, the in-app sheet a sentence and two steps.
- Left: an in-app browser on Android is still sent to a menu it may not have.
- Also, after the owner reported fields and text overlapping in the new trade window on his phone: a scan of the trade window (`e2e/perf/overlap.spec.js`: five kinds of ticket, every
  tab, before and after pricing, 320 to 440 wide) for boxes that cross, text that is cut, and panels hidden behind
  an edge. It found one, live since 0.32.0: **a swap's CURVE SCENARIO kept its two panels side by side, so its
  figures and its curve were a sliver 30px wide at the edge of the screen.** They are one column now: controls,
  what the shock did, the curve, the rates. The phone journey fails on any box that hides what it holds behind
  its edge (checked: it fails on the old layout).
- **The overlap the owner saw, reproduced and fixed in Safari on iOS 27** (the iPhone simulator, once Xcode was
  installed): an iPhone sizes a date field by its own rule, and TRADE DATE ran over DESK; it draws a dropdown
  shorter than the field beside it (32 against 39), so no row of two was level. On a phone a date field is held
  to its cell with its value at the left, the ticket's dropdowns are drawn by the page with an arrow of their
  own at the height of every other field, and a label with a unit after it is no taller than one without.
  Seen in the simulator before and after on the TRADE tab of a digital asset forward; the other tabs and
  tickets were not walked there.
- A way to run the app on the local stack in the simulator's Safari (`frontend/e2e/sim/serve.sh`): the journeys'
  auth host lives inside Playwright, so a small local server stands in for it (`e2e/sim/auth_host.py`: 127.0.0.1
  only, signs in as a seeded user of the stack, passes reads to the stack's PostgREST). Chromium at a phone's
  width does not draw an iPhone's date field or dropdown, which is why the journeys and my pictures were clean.
- After the reviews of these additions (code, design, security): chips (BUY, SELL, the instruments) are a thumb
  high like the field beside them; the figures at the foot stand level when one label takes two lines; an empty
  date field keeps its height; the swap scenario's third figure takes its row. The local sign-in server for the
  simulator answers only requests addressed to this machine, lets only the app's own page read it, and a
  refresh returns the user it was given to (it could have returned another). `docs/design.md` has the rules
  for an iPhone's date field, dropdown and arrow.
- Left, and older: the swap scenario's figures are in blue, brass and amber and in rem sizes, against the
  colour and type rules; its chart does not redraw when a phone is turned; a minus at the foot is a hyphen.
- Not possible, and so not built: a button that does the steps. An iPhone gives a page no way to add itself to
  the home screen; Android does, and there the button already asks the browser in one tap.
- Not checked: any of it on a real iPhone. Where Share sits in Safari 26 and 27 is taken from published
  descriptions, not from a device.

## 0.32.1 · 12 November 2026

**On a phone nothing is pushed sideways, and signing in no longer leaves the page enlarged.** Nothing on a phone is reached by scrolling sideways, and the page no longer opens zoomed to its edges.

- **The ticket's tabs are two rows of three**, all in view. They were one strip to scroll.
- **The figures at the foot are three across**, on as many lines as they need. They were one row to scroll.
- **The XVA results are a line to an adjustment** (its value and its basis points), and the on-chain comparison a
  second block under them with the same names down the side. On a monitor they are still one strip across.
- **The scenario's results and its ladder are turned the same way**: a curve or a shock to a line.
- **A wide table is read downwards**: each row a block, each figure under its column's heading (the legs, the
  cashflows of a forward and of a swap, the swap's period schedule, caplets). The schedule's two legs stand one
  under the other. A table of four columns or fewer still fits and stays a table.
- **The home's market line** is the curve's four points and, under them, the day they are of. It was a line of
  some 1,300px to scroll.
- **Signing in on an iPhone.** Safari enlarges the page when a field with type under 16px takes the focus and
  leaves it enlarged, so the desk opened zoomed past the screen's edges. The door's fields are 16px on a phone,
  and on an iPhone the page says it is not to be enlarged on focus (two fingers still zoom). Android does not
  enlarge on focus and is left alone.
- On the home a size too small to be said in millions is written out: ten bitcoin read "BTC 0.0m".
- The journeys now fail if any box on a phone's screen scrolls across, on every tab of a digital-asset forward
  and of a swap. Pictures of five kinds of ticket, tab by tab, were read before this went out.
- After the reviews (Vera, Iris): a figure at the foot is never cut with an ellipsis (a column is as wide as its
  longest figure; a long label folds instead); a cell's heading follows its column when the heading changes in
  place (NOTIONAL EUR to NOTIONAL GBP), and a cell that runs across several columns (a total's name, a leg's own
  terms, a message) takes no heading; the flipped tables' rules run unbroken; the schedule's dates are figures,
  not boxes beside taller fields; the tabs are a thumb high; a long counterparty name ends in an ellipsis.
- Left, and older than this change: in the swap's cashflows DCF and RATE are blue and the pay date amber, where
  the colour rules want limestone; the ladder's negative steps use a hyphen for the minus.
- Not checked: a real iPhone (there is no simulator on the machine this was built on); the enlargement is known
  Safari behaviour and the fix is the standard one, but it has not been watched happening and then not happening.
- Tests only, found on the way out: three integration tests depended on the hour or the day they ran. Two
  measured a date from New York's today while their routes read UTC's (wrong from 19:00 to midnight New York);
  one asserted an option's default delivery is its tenor's forward date, which the documented fallback of a
  holiday week does not give (13 November 2026, the EURUSD 3M). No product code changed for them.

## 0.32.0 · 12 November 2026

**The phone view.** On the owner's word, in the scope he set on
11 November: the home, booking a trade through the trade window, chat and news. At 390px the app was about 1,070px
wide and could not be used; nothing is wider than the screen now.

- **A bar at the foot**: HOME, TRADES, NEW, CHAT, NEWS. P&L, risk, configurations and the methodology are not in
  it: they are laid out for a monitor.
- **The home is a few things.** The market line, the book's counts and four figures, the latest trades, the state
  of the chain. The first build stacked the monitor's home (about 3,700px tall) and the owner called it messy,
  the policy path most of all; it is about 1,400px now, and the policy path, the calendar, the clocks and the
  globe stay on a larger screen.
- **Trades are cards**, and a tap opens the trade.
- **The trade window is the whole screen**: fields two across, tabs that scroll (no CAPITAL), the XVA tab's inputs
  above its results, PRICE and BOOK at the foot, a close button a thumb can hit. A journey prices a digital-asset
  forward, runs its XVA, books it and confirms it at phone size.
- **Chat** fills the screen above the bar; **news** is a page of its own (`/news`).
- **From the home screen.** The door has ADD TO HOME SCREEN: on Android it installs; on an iPhone it shows the two
  taps, since a page cannot install itself there. The app then opens full screen from its icon (the manifest says
  "standalone"), and the icon's mark comes alive once as it opens.
- Journeys at 390 by 844 on Chromium, Firefox and WebKit. Not tried on a real phone.

**After the reviews** (Vera, Iris, Magnus) and a second look at every screen in pictures:

- `/news` typed on a monitor showed an unstyled list: its rules lived only in the phone's block. They hold on any
  screen now, and the page is in the journey that opens every page.
- The DETAILS tab's term sheet stood one letter to a line: the phone's two-across rule caught a grid that already
  folds by itself. Such grids are left alone. The CASHFLOWS tab's legs ran their columns into each other; the legs
  and their net now scroll sideways together. On the XVA tab the spread curves sit over the assumptions, each the
  width of the screen, where six tenors shared half of it and showed one digit each.
- The certificate keeps its hashes and its buttons inside the paper. The mark above it and its caption are centred.
- Fields in the ticket are one height (40px). The tab strip and the row of figures at the foot fade at the edge
  where there is more to scroll to. The NOTES switch and the booked ticket's two shortcuts are a monitor's.
- The home loses its sub-headings and the chain's health tiles; a recent trade is two lines, read whole. A positive
  figure in the book is green, not brass, on every screen (`docs/design.md`: brass is not a figure's colour).
- The bar's five icons sit in one box each; the unread count is limestone, not brass. A trade card's third line is
  quieter. The search field says "Search trades".
- The sheet that explains Add to Home Screen closes on Escape. The status bar on an installed iPhone is solid, so
  the app's bar is not under the clock. A headline's link must begin `http://` or `https://`.
- Left as it is: the XVA results strip scrolls sideways on a phone; a booked ticket's foot still offers PRICE (it
  reprices); the opening animation also plays on an installed desktop app.

## 0.31.1 · 12 November 2026

**The door's way to the site points at /about.** On the owner's word. The public site now
serves its landing page at rijeka.app/about, and rijeka.app itself is to open the door; EXPLORE RIJEKA goes to
/about so the two do not send a visitor round in a circle. The line beside it names what is there: how it works,
verify, tools, work with us. The app's page names its own address (app.rijeka.app) as its canonical one, where it
named rijeka.app, which is about to be a redirect to it.

## 0.31.0 · 12 November 2026

**The front door.** On the owner's word after two mocks. The app
side is here; the public site's side is staged and waits for its own word.

- **The sign-in page is the door.** It carries the logo (the river into the ringed R) where the name was set in
  type, the line "Price it. See what it costs. Confirm it on chain.", a button on to the public site (EXPLORE
  RIJEKA), and a switch at the top of the card between SIGN IN and CREATE A DESK. Signing in, signing up, the reset
  and the confirmation are untouched. A visitor who is signed in never sees it: the app's address opens the desk.
- **On a phone it is one screen.** The logo, the line, the way to the site and the form, with nothing to scroll at
  390 by 844 and at 375 by 667 (it was 1,325px tall). The drawing of the desk and the counts stay on a larger screen.
  On a laptop the door is one screen too.
- **The icon for a phone's home screen**: the small form of the logo, the river as one line into the R in its open
  ring, on the app's ground (`frontend/scripts/build-icons.mjs` draws it from the favicon). A home screen's icon is
  a still picture on every phone; the mark moves when the app opens. A manifest names the app and its icons. It
  says "browser", not "standalone": the app opens full screen from its icon only once the desk fits a phone, and
  the button that offers the icon comes with that work.
- Links that sat inside a part of the page hidden from screen readers are reachable now; only the drawing is hidden.
- Journeys: a visitor with no session lands on the door and can move between the two forms; the door does not
  scroll on a laptop or on two phones; a signed-in visitor goes to the desk.
- After the reviews (Magnus: nothing to fix; Iris; Vera): the way to the site sits in the top row beside the logo, so
  the drawing under the headline keeps its height (a shorter box had let it run over the scene's tabs); on a phone
  the card sits under the headline, the EXPLORE button and the two small links under the form are a thumb's height,
  and the narrowest phone (320 by 568) is covered: the logo and the button do not touch and the page still does not
  scroll.
- **Not here:** rijeka.app still opens the landing page. Sending it to the door is a change to the public site
  (the landing moves to /about, the root redirects), staged in two steps and deployed only on the owner's word.
  A look without an account is undecided and not built.

## 0.30.4 · 12 November 2026

**The look on the Configurations pages and the messenger.** Item 2 of the Phase 1 exit list, on the owner's word. No figure changes; nothing moves.

- **Type on the scale.** 210 sizes that were set in rem on the market-data, configuration, onboarding and messenger
  pages are steps of the px scale now (`docs/design.md`): none moves by more than half a pixel. The count of sizes
  in rem fell from 622 to 412, of distinct sizes from 53 to 50.
- **Colour means what the rules say** on the curve, swaption, cap and floor and pair pages, the HW1F calibration,
  counterparties and legal entities: a rate, a vol or a spot is limestone whatever its curve's class; a tenor or a
  strike at the head of a row is a label; saved, loaded, connected, quoted and a close fit are green; a selected
  chip is the lighter panel; brass is left to the page's actions and the selected rule. A typed value is no longer
  brass.
- The messenger's colour literals are tokens (twelve fewer hex colours in the source); a firm's name is limestone.
- After the reviews (Iris, Vera): a selected chip is filled the same way on every page; a figure in the lists at the
  left is mono 12.5 like the tables beside it; a convention's value (a day count, a discounting curve, a ticker) is
  limestone, where its kind coloured it amber or blue; a good state's frame is a quiet edge, where it was a brass
  tint (and one border that no browser could read is a border now).
- **Left as it was, for a decision:** the colour of a curve's class in its badge, and the messenger's two warm
  colours (its own brass against Prometheus's lighter gold). A mock comes before either changes.
- Pictures before and after of nine Configurations pages and the messenger are taken by the picture pass
  (`e2e/perf/look.spec.js`, `LOOK_TAG`).

## 0.30.3 · 12 November 2026

**The closing pass before the announcement.** Item 12 of the Phase 1 exit list, with items 10 and 3, on the owner's
word ("do them all in order and deploy"). Every screen a new user meets was pictured on the local stack and read
(89 pictures); what was found is fixed here or listed below.

- **A strip's legs were all struck at the first leg's forward.** Since 0.26.0 a forward that fixes before it settles
  is priced to its fixing date; a further leg of a package was priced to the TICKET's fixing date, not its own. A
  monthly strip therefore put one strike on every leg, called each worth nothing, and booked legs that were worth
  something: on the local stack's market +540 and +1,053 on the second and third legs of about 1.085m each (5 and
  10 bp: one and two months of carry; the validator's own figure at a flat three-month carry is 6.5 and 13). It
  shows where the settlement source fixes before the settlement date (a benchmark such as CME CF BRR); where the
  venue's own price is the source, the fixing is on the settlement date and the legs were priced right. Each leg is
  now priced to the fixing date it is booked with. Separately, the package's XVA run carried every leg to its
  settlement date (a day or two of carry more, about 20 a leg here) and so started from a value the ticket did
  not show; it now starts from the ticket's. Journeys and an integration test hold both.
- **No screen names a licensed methodology as the margin's basis.** The counterparty record's old default read as that methodology's name in the table
  and the form; it is now MODEL (the engine's estimate or the desk's amount), records made before read the same
  way, and the legal entity's margin-model version field and column are off the screen. The database's own column defaults
  are unchanged (a migration, on the owner's word).
- **The home page's policy path fits its box.** The drawing was 150px tall in a box of 126: its dates sat on the
  caption below, the rate labels were cut by 2px at the left, and the Fed's dots, the path's first figure and the
  longer-run label ran into each other. Each label now has its own place and a journey measures it.
- Smaller: the period schedule on a swap's DETAILS writes 10,000,000 and 3.480003 where it wrote 10000000 and
  3.48000300 (the plain number while typing; a comma typed as a decimal is refused and marked, as on the ticket,
  and a figure pasted with its thousands grouped is kept as the number it is, where it was read as 10); a coin's option delta reads 5.55 BTC, not 6; the forward-curve chart
  groups thousands; a roadmap badge in the Configurations rail no longer touches its label; the strip chart's first
  strike label clears the axis.
- **Safari: the logo was never drawn, and two switches had no box.** Item 10: the journeys now run on Firefox and on
  WebKit, Safari's engine (`npm run e2e:engines`, `frontend/playwright.engines.config.js`; the required check stays
  on Chromium). WebKit failed all hundred at first, on two defects of the app. (1) The logo read its colours from
  the page's tokens before Safari had applied the stylesheet, a gradient refused the empty colour, and the
  exception stopped the drawing loop at its first frame: no logo in the top bar, and an error in the console on
  every page. The mark now falls back to the theme's own colours and its loop survives a frame that throws. (2) The
  two switches put on one row in 0.30.1 (initial margin, compare on-chain) showed their labels and no checkbox:
  Safari shrinks a checkbox with no width of its own to nothing in a flex row. They have a size now, and a journey
  measures it. Firefox failed ten journeys, none on a defect of the app: the journeys knew a cancelled request and a
  clipboard permission only as Chromium words them, and a rate label on the home chart was a pixel wider. All
  hundred pass on each engine. Not tried: real Safari or Firefox on a person's machine, Windows, Linux, a phone.
- **Smoothness, measured again** (`e2e/perf`, local): every screen holds 60 frames a second at normal speed and at a
  quarter of it, no frame over 34 ms (three between 20 and 34: two on a wheel over the blotter, one on the home at
  quarter speed), nothing rewritten under a moving pointer on the blotter or the ticket, a drag writes only the
  window's own position.
- A journey now holds the smoothness (`e2e/smooth.spec.js`): what the page rewrites while the pointer moves, which
  is the same on any machine where a frame time is not. Nothing on the blotter or a ticket; a drag, the window's
  own position.
- After the reviews (Vera, Iris, Emmy): the schedule's cells read typing with the ticket's own parser; the chart's
  longer-run label is back over its line; the account of the strip above names the legs, the figures and the
  settlement sources it shows on; the journeys' word for a cancelled request is exact for each engine.
- Left, recorded in the backlog: P&L and Risk pages (a wrapped counterparty name, FUND01 where CRYBASIS01 is meant, a
  minus zero), the blotter's STRUCTURE column truncating long styles, the ticker cut at the right edge when the
  market data is stale.

## 0.30.2 · 12 November 2026

**The evidence behind the XVA on digital assets.** Item 11(e) of the Phase 1 exit list, on the owner's word. No figure the engine computes changes; methodology v1.20.

- **The exposure backtest.** `backend/scripts/backtest_exposure.py`, after the Basel Committee's sound practices for
  backtesting counterparty credit risk models (2010), on five years of public daily closes of BTC, ETH and SOL: on
  every day the model is asked for the 1st, 5th, 95th and 99th percentile of the move over the next 5 to 91 days and
  the move that followed is counted. Against the band the model's own simulated histories give, the vol regimes are
  outside in 1 cell of 60 and one vol in 17 (in sample: the regimes were fitted to the same five years). Refitted on
  the first three years and tested on the last two, the regimes are outside in none (nor is one vol: two quiet years
  cannot tell them apart).
- **What it does not show, on the page with it** (`docs/xva.md` §8e, methodology §9.3, the model inventory): the vol
  in the test is the realised vol of the 90 days before, not a ticket's implied vol; BTC's 14-day move went above the
  99th percentile on 2.96 % of days, at the very edge of its band, and SOL's on 2.44 %: the margin the desk calls on a
  position worth more to it when the coin rises was the one exceeded most often; five years cannot certify a 1st
  percentile, and the test cannot reject tails that are too wide; an option's exposure is not backtested.
- After the reviews (Emmy, Vera): the band's own construction and the forecast's blindness to the move it is compared
  with are each held by a test (a 90 % band had passed the first tests); the figures the documents quote from the
  procedure's own check are asserted, not commented; the inventory no longer says the fit has no holdout.
- **One MVA figure derived apart from the engine** by the model validator, from the written method alone: a
  margined three-month BTC forward, −326.78 against the engine's −326.17 on one vol and −356.95 against −356.66 on
  the regimes. Kept in the reference suite (`tests/reference/test_ref_mva_forward.py`). §7 now says what she found
  unsaid: before the first margin period has passed the margin is the percentile of the move since today, and ten
  business days are 14.6 days on a digital asset's clock.
- The backtest's own procedure is tested on histories of known law (`tests/test_backtest_exposure.py`): a model
  given its own histories is outside the band about one cell in twenty; one vol given histories the regimes made is
  caught in most.

## 0.30.1 · 12 November 2026

**The ticket's XVA tab on a laptop.** The rest of item 4 of the Phase 1 exit list, on the owner's word. No figure changes.

- **The incremental charge is in view.** The counterparty's netting set with and without the trade (CHARGE THIS
  TRADE) sat below the whole tab, under the fold on a laptop. It is now directly under the results, above the
  spread curves and the assumptions, on the swap's tab and on the currency and digital-asset tab alike; its heading
  and its button share one line.
- **A swap under a CSA no longer scrolls.** At 1440 by 900, after a run with the on-chain comparison, the swap's tab
  fits the window: the two switches (initial margin, compare on-chain) share one row, and the exposure chart is a
  little shorter on a laptop (it grows with a taller window as before).
- **Not changed, and said:** on the digital-asset tab the last two rows of the assumptions (below the incremental
  charge) are still under the fold at that size, a short scroll: that tab carries the capital and initial-margin
  notes the swap's does not.
- Journeys hold it: the left column ends above the footer, the tab does not scroll, the charge's button is wholly in
  view on both tabs, the two switches sit on one row.
- After the reviews (Vera, Iris): the incremental heading keeps the tab's section-heading style (the new row had
  dropped it); opened, the two halves of its table stack in a narrow window instead of being cut by the column. A
  journey now presses CHARGE THIS TRADE for the first time and holds the heading, the answer and the table's width.

## 0.30.0 · 12 November 2026

**Barriers: watched between the grid's dates, and a touch the desk can record.** Items 11(c) and 5 of the Phase 1
exit list, on the owner's word.

- **Watched between dates.** On a ticket's exposure paths a barrier was watched on the grid's dates alone, so a
  level that went out and came back between two dates was never seen. Against the continuous closed forms on a
  six-month knock-out at 55 % vol (40,000 paths): weekly steps missed 16 % of the touches and the knock-out paid
  63 % more on the paths than its price; monthly steps 29 % and 126 %. Now, where the level stood inside at both
  ends of a step, it is taken to have crossed with the Brownian bridge's probability
  exp(−2 ln(a/B) ln(b/B) / v), v the variance that step accumulated on that path (`pricing/fx_xva.knocked_by`).
  The share of paths that touch is within 0.2 % of the closed form on weekly and on monthly steps, and the
  knock-out's payoff within about 1 % of its price. XVA of barrier and touch options moves: a six-month knock-out
  call's CVA falls about 10 % (−38.6 to −34.5 at 20,000 paths; held in a test between 6 and 15 %). The tests hold
  the touches to 2 % and the payoff to 4 %, which is what one seed's sampling error allows. Emmy's own simulation on
  a fine grid (twenty steps a day) agrees: 0.4112 against the engine's 0.4191 and the closed form's 0.4197 for the
  level above, and for a corridor 0.9463 against 0.9493, so the capped sum of its two sides is not measurably off.
  Plain options, forwards and swaps do not move.
- **A touch recorded.** A booked digital-asset barrier or touch option's CONFIRM tab has BARRIER: the day the
  level traded and, if kept, the level seen; once the option has expired, NEVER TOUCHED; and the record can be
  taken off (`POST /api/currency/knock/{id}`, `settlement/knock.py`). The settlement rule always read
  `terms.knocked` and nothing wrote it, so such an option settled on a provisional amount. With a touch recorded
  it is valued for what it has become before expiry: a knock-in as the plain option, a knock-out or a no-touch as
  nothing outstanding (a fixed view on the ticket), a one-touch as its payout. An XVA run on an option that is
  over says there is nothing left to simulate. The signed record of the confirmation does not cover the knock
  state and still verifies.
- **Not done.** The record is on the trade's terms with who and when, not an event (the events table's allowed
  types would need a migration); a rebate or payout paid at the hit is not booked as cash; currency-pair options
  take no record; a corridor's chance of touching both sides inside one step is left out; the credit page's engine
  still watches on its dates alone; a recorded touch is not checked against any price history; "today" is the UTC
  day, in the browser and on the server; a package with a leg recorded as over is refused by the XVA run as a whole
  (take the leg out); a client that does not read trade states is answered the option as booked, with a sentence
  saying the trade is over. Two older inconsistencies on the paths, found by Emmy and not changed here: a
  knock-out's rebate is paid at the hit by the pricer and at expiry by the paths' payoff, and a double one-touch
  paid at the hit is priced by the closed form and zeroed on the paths (backlog 133).

## 0.29.0 · 12 November 2026

**Partial termination.** Asked by the owner.
The event type and a route that stored it existed; nothing reduced a trade and the ticket offered nothing.

- **On the ticket.** A booked trade's CONFIRM tab has PARTIALLY TERMINATE: the notional that remains and, if one
  was agreed, the fee for the unwind (pay or receive, amount, date). The trade stays; the blotter, the price and the
  XVA then read the notional that remains, and the fee is among the trade's fees as UNWIND. The ticket is opened
  again on the trade as it now stands, on the same tab, saying what was done: its own fields and figures were the
  trade's as it was.
- **What changes is worked out by the API from the booking** (`chain/partial_termination.py`), never taken from
  the request: the trade's notional, every leg's in the same proportion, and for a currency or digital-asset trade
  the notional its signed record carries (`base_notional` and `quote_notional`, or `notional_amount`).
- **A trade confirmed on a chain** has its record superseded there by the reduced one, with a signature from each
  party, as an amendment is (`POST /api/chain/partial-terminate/{id}`; `/partial-termination-request/{id}` gives a
  counterparty that signs for itself the digest). The relayer's budget is charged when a transaction is about to be
  sent, not for a request refused before. VERIFY then passes on the reduced booking. A journey on a local
  chain asks the node: the registry raised `Amended(prev, new)`, no longer holds the first record as confirmed and
  holds the new one.
- **A trade with no anchored record** (pending, or signed on an instance with no chain) is reduced on the booking
  alone; the event is PARTIAL_TERMINATION and claims no signature. On an instance with no chain a confirmed trade's
  old signed record then no longer matches the booking, and VERIFY says so.
- **Refused, in words:** the whole notional or more (terminate it), a cancelled, terminated or matured trade, one
  leg of a package (confirmed or still pending), an option sized by a payout (a digital, a touch), a leg with a
  notional schedule, a fee dated before today or more than five years out, a number no trade has (what remains is
  rounded to the six decimals the booking keeps), a confirmation still being anchored, another firm's trade (404).
- **After the reviews (Vera, Magnus, Iris).** The trade's row is locked while it is reduced, so two reductions
  cannot both start from the same notional. The request routes that hand out the firm's signature
  (`amend-request`, `terminate-request` and the new one) now need a writing role: a viewer could ask for one
  before. The button that reduces is set as the terminate button is, not in the brass of BOOK. A replay of the
  same `Idempotency-Key` answers the trade without the `partial_termination` block.
- **Not done.** The realised P&L of the part terminated (fees are not yet in P&L or settlement: backlog 124); the
  unwind fee is not part of the signed record (no fee is); an option's premium is left as booked; a partial
  termination of a package, of a payout option or of an amortising leg; an effective date other than today.

## 0.28.0 · 12 November 2026

**XVA on a currency or digital-asset ticket: weekly steps, and the charge on the exposure averaged across each
step.** Item 11(c) of the Phase 1 exit list, on the owner's word.

- **What was wrong.** Every run stepped monthly and charged CVA, DVA, FVA and FBA on the exposure at each step's
  end. A forward's exposure grows like the square root of time, so on two or three steps the charge was overstated.
  BTC forward dealt at fair value, 55 % vol, vol regimes on, 20,000 paths, CVA against the same run on daily steps
  with the averaged charge: +31 % at one month, +23 % at three, +8 % at six, +9 % at a year uncollateralised;
  +23 %, +6 %, +3 %, +2 % under a ten-day margin period. Against continuous time, by a closed form on one vol
  (no random numbers, none of the engine's code): +28 % at one month and +20 % at three.
- **Now.** A ticket of a year or less steps weekly (monthly beyond), and the four exposure charges read the mean
  of each step's two ends, the first step starting from today's exposure (`pricing/fx_xva.exposure_grid`,
  `run_waterfall(average_exposure=True)`). Against daily steps with the same averaged charge: within 4 % at every
  one of those tenors, both ways. Against continuous time: 2.7 % low at one month and 1.7 % at three. The averaged
  rule is a trapezoid, and on a profile that grows like the square root of time a trapezoid reads low: 2.6 % at one
  month, 0.7 % at three, 0.1 % at a year by the rule alone, where the step's end read 28 % high. A step starts from
  the set less what was paid on that date, so a package's settled leg is not charged for one more step.
- **On the ticket.** The XVA tab names its steps from the run ("26 weekly steps"), a long strip of step vols shows
  every fourth, and the chart's axis is each point's own time (it read the point's index as months: a one-year
  forward on weekly steps would have ended at "4.4Y").
- **Size.** The limit on a run counts the steps it takes. Measured: 24 option and barrier legs at 10,000 paths
  took 5.6 s on monthly steps and 23.6 s on a year of weekly ones, so a package that large is told how many paths
  fit (3,200); seven legs still run at 10,000, and one ticket at 10,000 paths takes half a second.
- **What moves.** CVA, DVA, FVA and FBA on every currency and digital-asset ticket and package, down by about the
  figures above. KVA and MVA of a margined ticket move with the finer steps (six-month BTC forward with initial
  margin, 20,000 paths: KVA −124 to −130 against −135 on daily steps, MVA −815 to −802 against −795). No price,
  no sensitivity, nothing on a swap, nothing on the credit page.
- **Checked.** Emmy re-derived CVA against continuous time by closed form (31.25 and 160.75 at one and three
  months; the engine 30.4 to 30.6 and 158.0 to 159.7 at 40,000 paths): now `tests/reference/test_ref_exposure_grid.py`
  at 4 %. The averaged charge by hand on the waterfall; the wrong-way quadrature (no random numbers, none of
  the engine's code) redone for the averaged definition and agreeing at 2 %; the margin the engine calls when the
  margin period spans two weekly steps against a simulation that draws both dates; the two workbooks, with the
  averaged charge in their cells, 51 of 51 under every preset.
- **Not done.** A swap's waterfall and the credit page's engine keep monthly steps and the step's end: not
  measured there, and the incremental charge on a ticket is therefore on another grid than its stand-alone figure.
  The workbooks run monthly steps. A barrier is still watched only at the grid dates (weekly now to a year). A
  margined KVA is still about 4 % below daily steps at six months. Ten test modules whose hand figures were worked
  at monthly dates run on monthly steps (`tests/conftest.py::monthly_steps`); run on the app's grid
  (`RIJEKA_TESTS_ON_THE_APP_GRID=1`) what fails there is those dates, with one exception that is the engine's: on
  weekly steps a knock-out call is marked up to 0.2 % above its vanilla at one date two weeks before expiry (three
  cents on a deep out-of-the-money option; the cause is not established).

## 0.27.1 · 12 November 2026

**The forward on the TRADE tab no longer reads as switched off.** Asked by the owner on 10 November; item 4 of the Phase 1 exit list, first part. The forward is a computed figure, and it sat in
a dashed box: the only other dashed edge on the ticket is a chip that cannot be pressed. It now has a field's own
solid edge and no well, as every value that cannot be changed has (`docs/design.md`); the figure was and is at
full strength. Styles only; `docs/design.md` now says what marks a default (a brass rule once typed over, a dash
in place of a number that is not there yet), where it said "dashed". Also: Ada's lesson of the day is in her definition.

## 0.27.0 · 12 November 2026

**KVA and MVA charge the whole life of a trade.** Found while measuring a finer grid for digital assets (item 11(c)
of the Phase 1 exit list).

- **What was wrong.** The waterfall read a trade's remaining life at the end of each grid step. On the last step
  that is zero, so the last step carried no capital and no initial-margin funding. The grid is monthly: a one-month
  currency or digital-asset trade has two steps and was charged for one. Measured on a one-month BTC forward,
  uncollateralised: KVA −37.6 on the monthly grid against −82.9 on daily steps. Three months: −259 against −386.
  A rate swap barely showed it (sixty steps, and its add-on shrinks to nothing at maturity). The workbook stated the
  convention ("the last step lands on settlement itself, where the engine books no capital or IM funding"); nothing
  stated its size.
- **Now.** Capital and margin are held through a step, so the remaining life is read at the middle of it
  (`pricing/xva_engine.run_waterfall`; the add-on profiles in `pricing/fx_xva.py`). The step that ends on the
  settlement is charged like every other. The same trade on monthly, weekly and daily steps now gives the same KVA
  within the noise of the paths (one-month BTC forward: −83.5, −84.2, −82.9). The quoted runs: 10 BTC bought at
  the fair forward of 105,000, 55 % vol, flat 4 %, counterparty weight 100 %, hurdle 12 %, 4,000 to 5,000 paths.
- **Checked.** Emmy, by a closed form of her own on a Group 2b forward dealt at the fair forward (KVA is then the
  add-on's integral): −109.02 against the engine's −108.93, and −54.51, half, under the old convention. That closed
  form is now a test at 1 %. The unmargined maturity factor floors the remaining life at ten business days
  (CRE52.48), which the mid-step reading reaches on a fine grid; no monthly figure moves with it.
- **What moves.** KVA and MVA, and the totals that carry them. Short currency and digital-asset trades most: KVA
  about ×2.2 at one month, +45 % at three months, +9 % at a year, uncollateralised; a margined six-month forward
  KVA +12 %, MVA +16 to 18 %. A five-year swap: KVA +2 to 3 %, MVA +0.4 %. The capital stock shown for a trade
  (EAD, RWA, capital at the first step) rises 1 to 2 % on the swap: the first step is read half a month in, not a
  month in. It is the first step's figure, not the valuation date's, and on a short trade it depends on the grid
  (the workbooks now label it "over the first step"). CVA,
  DVA, FVA, FBA and ColVA do not move; no price or sensitivity moves. The pinned book's lines are in
  `GOLDEN_CHANGES.md`.
- **Workbooks.** The three XVA workbooks read the remaining life the same way and reproduce the engine cell by
  cell under every CSA preset (51, 51 and 87 checks, evaluated outside CI).
- **Still open (backlog 127).** Measured the same day: CVA and FVA are taken at each step's end. On the monthly
  grid an uncollateralised one-month digital-asset forward's CVA reads 9 to 12 % above weekly steps and 28 % above
  daily ones (three months: 12 to 15 % and 19 %); the charge is overstated, not understated. A margined KVA and
  MVA still differ by grid (the margin profile is coarse). A finer grid for digital assets, or the exposure taken
  at the middle of each step, is the fix; it is not in this release.

## 0.26.0 · 12 November 2026

**A forward is priced to its fixing date.** Item 5 of the Phase 1 exit list.

- **What was wrong.** A digital-asset forward fixes on its valuation date and is paid on its settlement date. Until
  now it was priced as if it fixed on the settlement date: the carry between the two dates was counted, about 1.4bp
  of notional per day at a 5 % basis, and the gap was limited to seven days to bound the error.
- **Now.** The forward is read at the fixing date and the amount is discounted from the settlement date:
  V = ±N (F(T_fix) − K) D(T_pay). One rule in `pricing/currency_forward.py` (`payment_date`), used by the ticket
  (`fixing_date` on `POST /api/currency/forward/price`), by a booked trade's price and by the P&L valuation. The
  limit of seven days is gone: any date after the trade date, up to the settlement date. The ticket's line says
  "priced to the fixing date", and a change of fixing date asks for the price again. One day before the fixing,
  theta is the day's carry, not the whole value. Risk (the ladder, VaR, stress), the P&L explain and IPV value a
  booked trade through the same valuation and follow. The answer's `df_quote` is the factor the NPV is discounted
  with (to the settlement date); `df_fixing`, `t` and `t_pay` are beside it.
- **XVA.** A run on such a forward (`fixing_date` on `POST /api/xva/currency`) starts from the ticket's own value
  and is exposed until the payment.
- **What moves.** A booked forward whose fixing date is before its settlement date: by the carry over the gap (the
  benchmark's default is one day: about 1.4bp of notional at a 5 % basis). A forward that fixes on its settlement
  date (the venue's morning price, and every currency pair) does not move, and neither does any option.
- **Checked.** Emmy re-derived the value, the three sensitivities and theta in closed form on a case of her own
  (agreement to 1e-9), including the day before the fixing.
- **Not done.** The XVA run simulates the level on to the settlement date, where the amount is in fact known from
  the fixing date (small over days; not a model of a forward that fixes months before it is paid). A forward leg of
  a package's XVA, the counterparty exposure report and the capital built on it (`ccr/valuation.py`), and the older
  route `POST /api/crypto/forward/price` still carry a forward to its settlement date. The Excel replication of a
  forward has no fixing date. On the fixing date itself the settlement rule takes over, as before.

## 0.25.0 · 12 November 2026

**Fees are entered with the trade.** Asked for by the owner, for trade entry, pricing and XVA.

- **What was missing.** A currency or digital-asset option booked the model's own price as its premium, dated
  today, with nowhere to type the premium agreed; a rates option took one amount and one date; nothing else could
  carry a fee at all; and no premium reached the value or the exposure.
- **The FEES block** on the TRADE tab of every ticket (rates, FX, digital assets): any number of rows, each a type
  (PREMIUM, UPFRONT, BROKERAGE, UNWIND, OTHER), PAY or RECEIVE, an amount in the trade's currency and a date. A
  premium in instalments is several rows. On an option one press adds a PREMIUM row at the model's price, to change
  as agreed. A row that is not complete says why, and nothing is booked while one stands.
- **Valued.** Each fee's value today on its currency's curve and the total (`POST /api/price/fees`); the block shows
  the fees today and the trade's value net of them. A fee dated before the valuation date is paid.
- **In the XVA.** The fees still to come are part of the trade's value on every path and of the value a margin period
  earlier, on all four runs (rates, currency forward, option, package): a fee we are owed is exposure until it is
  paid, a premium we still owe lowers ours. A known payment is not a risk, so initial margin does not move. Checked
  exactly: a fee received at settlement gives the same paths, margin and every XVA as the same forward struck lower
  by that amount. A fee dated on the valuation date is paid that day: it is in the ticket's value and not in a run,
  since neither side can still fail to pay it.
- **Booked.** `terms.fees` on the trade, checked and stored in one shape by both booking routes; the confirmation's
  premium (one amount, one currency, one date) is the PREMIUM rows that go the option's way (paid when bought,
  received when sold) less any against it, on the first of their dates, so the on-chain record's shape is unchanged.
  A trade booked before this shows its premium as one row. A rates option's premium is now a fee row: the OPTION FEE
  block it replaces is gone. A fee keeps the currency it was typed in: if the pair changes under it, the row says so
  and nothing is priced, simulated or booked until it is entered again or removed.
- **Not yet.** A fee in a currency other than the trade's; a package's fees sit on its first leg, and each option leg
  keeps the model's price as its own premium; fees in P&L, in the CASHFLOWS tab and in settlement; the
  other fees in the on-chain record (it carries the premium only). The rates run reads a fee paid inside a margin
  period as paid evenly over the step.

## 0.24.0 · 12 November 2026

Released together with 0.23.1 and 0.23.2 below, which were built and reviewed on 11 November and reached production
with this version, not before; and with two changes that carry no version of their own: a browser journey that
confirms a trade on a local test chain and reads the transaction back from the node (`npm run e2e:chain`), and a
watch on production from the outside (`.github/scripts/watch.py`, `docs/ops/monitoring.md`).

**A digital asset's vol is not one level.** Second step of finishing the XVA on digital assets ("has to be full
XVA"). It was planned as jumps; fitted to the data, jumps were the wrong model, and this is what the data support.

- **What the data say.** Five years of public daily closes of BTC, ETH and SOL, fitted by maximum likelihood.
  Merton's jumps put about 230 small jumps a year on BTC: the day-to-day clustering read as jumps. Being independent
  from day to day they average out, and the ten-day tail comes out within a point of a Gaussian's, so the margin
  would not have moved. Two vol regimes twice over fit the days far better and carry the tail to a margin period: a
  fast state (calm or stressed, a stress of two or three days) and a slow one (low or high, about two months). The
  slow chain alone adds 36 to 41 to the log-likelihood for three parameters (a regular chi-squared bar would be about
  4; the true bar is higher, and this clears it by a wide margin; the comparison is in-sample).
- **What it is.** On a digital-asset ticket a day's vol is the ticket's × the fast state × the slow state, each
  chain scaled so the variance expected over any period is the ticket's (`pricing/vol_regimes.py`). Over a grid step
  the level is lognormal given the variance the step accumulated on the path, on the same standard normals as before,
  and the margin-period bridge of 0.23.0 runs on that clock. Today's value of a forward or an option does not
  change. A currency pair keeps one vol and is the same draw for draw.
- **What it does to a ticket** (forwards of about a million of notional, 40,000 paths): uncollateralised, CVA and
  FVA fall by up to 3 % on tickets of a year or less (an at-the-money exposure is lower when the variance is
  uncertain than when it is fixed at the same average) and the total moves by about 1 % or less. Under a bilateral or an on-chain CSA the margin at the first date rises 7 to 13 % (what we call 9 to 13 %, what we
  post 7 to 11 %), MVA 2 to 10 % on BTC and ETH, the small CVA beyond margin 15 to 45 %, and KVA falls 4 to 13 % on BTC
  and ETH, where the larger margin lowers the SA-CCR multiplier (SOL's, a Group 2b asset with no multiplier, does not
  move). The total moves 1.5 to 6 % on BTC and ETH and within about 1 % on SOL. Against the
  history: the 1st percentile of a ten-day BTC move is −22.6 % in the model, −24.1 % in the five years (a figure
  whose own sampling band is −30 to −18) and −19.8 % for a Gaussian.
- **Numbers that moved, in `GOLDEN_CHANGES.md`.** The pinned 6-month BTCUSD forward under a bilateral CSA, 500
  paths: KVA −136.69 → −110.01, MVA −657.45 → −676.86, CVA −3.38 → −4.02, DVA 1.33 → 1.86, total −797.42 →
  −790.30, each with its reason. Nothing else pinned moved: no swap, no EURUSD. No uncollateralised digital-asset figure is pinned; a unit test
  holds the size of that move.
- **How it is checked.** The margin estimate with the regimes on agrees to sampling, at every date, with a
  simulation written apart from the engine that redraws both chains and steps the level every day (BTC, ETH, SOL),
  and with the model validator's own implementation, written from the methodology alone (kept in `tests/reference`).
  The 5-, 10- and 14-day tails the calibration printed are pinned. The calibration's likelihood equals the sum over
  every path of hidden states. The `xva_crypto` workbook carries the engine's step variances and rebuilds every
  path and the bridge in cells: 51 of 51 checks under each CSA preset.
- **Where it shows.** The XVA tab's SURFACE PROOF has a REGIMES line with the run's own figures; the answer carries
  `params.vol_regimes`; `vol_regimes: false` in a request runs one vol, for comparison. The fit is
  `backend/scripts/calibrate_vol_regimes.py`: dated constants, and a refit is a reviewed change.
- **Limits, stated.** Two states a chain is coarse: the worst weeks of the five years are worse than the model
  makes them. Today's state is not inferred. The parameters are held for the life of the trade, and on long tickets
  the regimes understate. An option on the paths is still marked at the surface's vol: at the money that mark is
  about 3.6 % above what the regime paths pay one month from expiry, 1.2 % at six months. Default and the regimes are
  independent. The credit page's
  netting-set simulation and the market-risk history are unchanged. The methodology is v1.15 (§9.3); the model
  inventory has the row.
- **A run has a size limit.** A single ticket's XVA run had none; with a clock that holds a byte for every path and
  day, a settlement decades out could have taken the instance's memory. One run takes paths × monthly steps up to
  four million (ten years at 10,000 paths is 1.2 million) and settlements up to 50 years out; beyond that the answer
  is a 422 that says how many paths fit.
- **Also.** A test that compared two figures rounded to a cent with a tolerance of a millionth failed on the day the
  cents fell the other way; it compares to a cent now.

## 0.23.2 · 11 November 2026

**The hosted demo is the launch set.** Call A of the Phase 1 exit list, asked for by the owner (the default is in code, so nothing has to be set on the host).

- **What a demo holds back by default** is now everything outside the launch set: P&L, market risk, counterparty
  credit, capital, collateral, the XVA reserves and IPV. Until this release it was capital alone, and a demo
  user could switch the other six on under Configurations → Modules. They are answered as off and on request to
  everyone but an administrator, whatever the firm's row says; a save or a preset that asks for one changes
  nothing; the fullest preset gives a demo user the launch set. Booking, valuation, the XVA tab with every
  charge, the scenario tab, confirmation, the messenger and the news room are as they were.
- **The app does not promise a switch that is not there.** The launch home says "P&L, risk and more are on
  request" where it said "Switch on P&L, risk and more", and the Modules page's note says the modules marked on
  request are not part of the demo.
- **The nightly batches follow the firm's own switch, as before** (`modules.runs_batch`). Holding a module hides
  its pages; it does not stop a batch. The health page's checks for P&L, market risk and counterparty credit read
  the latest stored day across every account, and stopping them for everyone but an administrator would have
  turned them red on the first night no administrator's book ran.
- **What changes for a self-hosted desk.** Nothing where `RIJEKA_DEMO_PROVISION=0`, which is what
  `docker-compose.yml` sets: nothing is held. An instance that keeps sandboxes (provisioning on, such as a
  classroom) now holds the seven: set `RIJEKA_HELD_MODULES=NONE` to hold nothing, or `CAPITAL` for what it had.
- **Stated, unchanged:** the hold is a presentation rule, not an entitlement: a held module's API routes still
  answer a signed-in user for their own firm; and a held page can show in the browser if the modules answer does
  not arrive.
- **Checked:** 1,340 unit and reference tests; 147 integration tests on the local stack (a new workspace on a
  demo with the default; the mechanism with capital alone, set explicitly); 95 browser journeys, one new.

## 0.23.1 · 11 November 2026

**Two migrations are written out, and a table that arrives is seen at once.** Call D of the Phase 1 exit list.
Nothing is applied by this release: neither file is on the approved list, and each goes there only on the owner's
words for it.

- **`2026-11-11_pending_anchors.sql`**: the pending-anchors table on its own. It was a section of the 3 November
  jobs file, bundled with the worker's tables, which are safe to apply only when the worker is alive; so the
  confirm path waited on the worker. Applied, a slow block answers at once and the trade reads ANCHORING until
  the receipt is applied. An empty table, row-level security on, no policy and no grant: only the API reads it.
- **`2026-11-11_sync_role_search_path.sql`**: the function that copies a profile's role into the sign-in record
  runs with its owner's rights and named no search path. It names one, as `is_admin()` has since 0.14.2. Its body
  and what it does are unchanged.
- **Read by the database keeper** on scratch databases: both files run twice without error, with and without
  the jobs file applied and in either order; nothing is readable by a signed-in or anonymous role; the role is
  still copied; the runner's guard accepts both without a flag.
- **A presence check keeps only a yes.** The checks for pending anchors and for the jobs table remembered a "no"
  for five minutes, so a confirm would still have waited in the request for up to five minutes after the table
  was applied. A "no" is now asked again every time.
- **Health** names the new file for pending anchors (`schema` on `GET /api/ops/health`).
- **Checked:** 1,340 unit and reference tests; both files applied twice on a fresh local database.

## 0.23.0 · 11 November 2026

**The margin on a digital-asset ticket is no longer read low.** First step of finishing the XVA on digital assets,
asked for by the owner.

- **What was wrong.** Collateral and initial margin read the value a margin period before each date. The engine
  took it from a bridge between the grid VALUES, which is Gaussian. A forward's value is a multiple of a lognormal
  level, and at a digital asset's vol the difference is not small: against a simulation that draws the level at both
  dates (200,000 paths, no grid, no bridge) the margin we would call read 1 % low at 8 % vol, 9 to 11 % low at 55 %,
  13 to 15 % at 80 % and 16 to 18 % at 110 %. The documents said 7 to 15 %.
- **What it is now.** On currency and digital-asset tickets (a forward, an option of any style, a package) the
  pair's forward is bridged between grid dates in logs, where it is a Brownian motion and the bridge is exact, and
  every leg is valued on that level with the time it then has left (`pricing/fx_xva.exact_lag`). A leg that has
  settled stands at what it paid; a margin period of a whole step reads the grid. The estimate now agrees with the
  simulation to its sampling error at every vol from 8 to 110 % (`tests/test_fx_xva_lag.py`, 17 tests; the old
  bridge fails the same test at 55 % and above).
- **Numbers that moved, each in `GOLDEN_CHANGES.md`.** A 6-month BTCUSD forward, 10 BTC, 55 % vol, bilateral CSA:
  KVA −150.7 → −134.8, MVA −615.5 → −622.1, CVA −2.8 → −3.6, total −769.1 → −760.4. Why each: the initial margin
  we call is 9 % larger at the first date and 10 % on average (259,784 → 284,311), so the set is further
  over-collateralised and SA-CCR's multiplier falls from 0.305 to 0.275: the add-on (104,127) and the replacement
  cost (nothing) are unchanged and the exposure at default goes 44,462 → 40,098, which is the fall in KVA. The
  variation margin does not rise. The margin we post is lower at the first date and 3 to 8 % higher later, 2 % on
  average, which is MVA. What is left beyond the margin is the lognormal's tail, fatter than the bridge's: the peak
  expected exposure beyond margin goes 952 → 1,382, which is CVA.
  On chain: KVA −113.6 → −98.7, MVA −448.2 → −463.3, total −563.1 → −564.1. At 80 % vol the total moves −1,003 →
  −1,031 bilateral and −743 → −786 on chain. (These are runs of the engine on stated inputs, 2,000 paths, seed 42;
  the pinned book's BTCUSD forward is on the local stack's own market and reads differently.) The pinned EURUSD
  forward (8 % vol) moves 1.4 %: MVA −845.74 → −832.08. Nothing without margin moves, and no rates figure.
- **A margined digital-asset forward is in the pinned book** from today (`xva.BTCUSD.bilateral`), so the next
  changes to its engine show there.
- **The Excel replications rebuild the new lag in cells:** the forward a margin period earlier, then the trade valued
  on it. 51 checks in each of the currency and digital-asset books pass under every CSA preset, evaluated cell by
  cell (the `formulas` library; the unit tests do not evaluate cells).
- **The methodology is v1.14** (§9.2, §9.3) and `docs/xva.md` and the model inventory say what changed.
- **Limits, unchanged and stated:** the rates ticket and the netting-set engine (the credit page, the reserves, the
  incremental charge) still bridge between values, so a margined digital-asset position is charged a little
  differently there and on its ticket; a margined CVA is still the 1 % tail of the model's own move (no jumps, no
  gap risk: the next step). Found by the validator and stated in `docs/xva.md`: a barrier or a touch that is beyond
  its barrier a margin period earlier but has not knocked on the grid is valued as knocked there, which overstates
  the move near the barrier (about 13 % of the margin called at one date of her case) until the paths monitor
  between grid dates; in the expiry's own step the time left runs to the grid date; the option's lag has no
  workbook and no reference row.
- **Reviewed.** The numbers guardian reproduced every figure above to the decimal from the two engines and found
  the first wording of the KVA reason loose (it is the multiplier, through the initial margin, not the variation
  margin): rewritten as above. The validator's own simulation, sharing no code with the engine: a forward's margin within 1.1 %
  date by date and a European call's within 1.6 % at 80 % vol, through margin periods shorter and longer than a
  step; the old bridge 16 to 21 % low on the call. A cold read found the XVA tab's margin-period note still
  describing the old method and naming a licensed methodology: corrected.

## 0.22.1 · 11 November 2026

**Nothing but an LEI is signed, and the public register gives out nothing but what its fields must be.** From the
security review of sign-up, roles, modules and the register (item 6 of the Phase 1 exit list).

- **What was wrong.** The public register page wrote what the API gave it into the page as markup, and the API
  gave it the two parties' LEIs as typed. A legal entity's LEI was free text, and on a demo instance a signing key is
  held for any LEI that begins DEMO, so an account could name its entity DEMO followed by markup, confirm a trade
  with the demo counterparty and have it anchored and listed: a script on rijeka.app/confirmations for every
  visitor. Found by reading the code; the 21 rows listed on 11 November carried none. The page was corrected and
  deployed the same day (it writes every field as text). This release closes it on the server.
- **A confirmation signs nothing but an LEI.** Twenty capital letters and digits (ISO 17442), checked where every
  confirmation, amendment and termination resolves its parties, before a key is looked up. The Legal Entities page
  writes its rows straight to the database, so the rule is held there and not only in the route. The route
  (`POST` and `PUT /api/legal-entities`) refuses anything else too, stores an LEI in capitals, and stores an entity
  with none as it always was (leaving the field out used to be an internal error).
- **The register answers in shapes.** `GET /api/public/confirmations` gives a hash only when it is a hash, an
  address only when it is an address, an LEI only when it is an LEI, a link only when it is an https address
  without markup, and a product only in letters, digits and a few marks. Anything else is left out of the row,
  and a row whose hash is not a hash is not listed.
- **A counterparty is linked only to its owner's legal entity.** The route refuses another account's entity named
  by its id, and a confirmation or a trade card's countersigning reads such a link (the page can write one) as no
  link.
- **An administrator cannot take another role with the role switch.** `PUT /api/me/role` never grants admin, so
  there was no way back but the database, and a lone administrator could lock the Users page for good. It is
  refused, and an administrator is not offered the switch.
- **Checked:** 1,319 unit and reference tests, 122 integration tests on the local stack; hostile rows through the
  register answer leave no markup in it.
- **Reviewed twice by the security reviewer.** The second read found that `$` in the shape rules let a final
  newline through and that a trade card still read a linked entity without its owner: every rule now matches the
  whole string, and that read is scoped.
- **What changes for a desk, stated:** a trade already confirmed whose party's LEI is not twenty capitals and digits
  can still be read, verified and proved, and can no longer be amended or terminated until the LEI is corrected
  (which changes what a new record hashes to); a party with no LEI at all is as before. The register leaves out an
  explorer link that carries a query string or an underscore in its host. An administrator on the hosted demo no
  longer has the role switch.
- **Not in this release, stated:** the rule is not yet a constraint in the database (a migration, on the owner's
  word), so a row written directly can still hold other text, which is then never signed or listed; the modules
  answer still fails open in the browser (the held pages show if it does not arrive; their routes answer either
  way); a role changed on the Users page is honoured up to 30 seconds late, and the Users page itself can still
  demote the last administrator; a legal entity's name is free text (it is signed and shown to the counterparty,
  not on the public register); `docs/schema.sql` is an older export than the policies production runs.
## The tenancy tests run on the local stack · 11 November 2026 (tests only)

**No test signs in to a hosted service any more.** Item 9 of the Phase 1 exit list.

- **What was wrong.** `tests/test_rls_isolation.py` (25 tests: one account must never read, change or delete what
  belongs to another) ran against a server on localhost:8000 with tokens fetched by signing in to the hosted auth
  service, so on a developer's machine it wrote to whatever database that server was on. It was skipped in CI and
  had to be deselected by hand locally.
- **What it is now.** The same checks are `tests/integration/test_tenancy_isolation.py` (24 tests; the one that only
  tested the hosted sign-in is gone): the stack's own tokens, the stack's database, in CI with every other
  integration test. Market data, vol skew and SABR parameters, the XVA calibration, counterparties, legal
  entities, trades, legs and confirmations are each tried from the other account.
- **They clean up.** A calibration they save is dated 2099; left behind it is the "latest" one and the pinned
  book's swap XVA then runs on it the next time the same database is used (seen on the first local run: CVA −2,090
  → −2,733). The file removes what the harness does not truncate, before and after; the suite passes twice in a
  row on one database. Its trades, legs and events stay until the harness truncates them at the start of the next
  session (an event cannot be deleted by a row).
- **What these tests hold, said plainly:** the routes' own filter on the caller's id. The API connects to the
  stack as the tables' owner, so row-level security is not exercised by them, here or before.
- **Removed:** the fixtures in `tests/conftest.py` that read `.env.test` and signed in; the mentions of them in
  `pytest.ini`, `CONTRIBUTING.md` and the CI file's comment.
- **Checked:** the integration suite on the local stack, twice: 144 passed each time, with `test_migrate.py`'s 22
  deselected (it runs only on the default database name; CI runs it). 1,299 unit and reference tests; ruff. A cold
  read compared every call of the old file with the new one: nothing weaker.

## What Phase 1 is, said one way · 11 November 2026 (frontend only)

**The home page and the roadmap say what the sign-in page says.** Asked for by the owner as the first line of the
Phase 1 exit list.

- **The home page's footer** said RATES ONLY IN PHASE 1 while the sign-in page said rates, FX and crypto forwards
  and options are live. It now reads PHASE 1 · RATES, FX & CRYPTO FORWARDS AND OPTIONS.
- **The roadmap was behind the app.** FX and digital assets are listed as Phase 1 beside rates, with FX options
  (which sat under Phase 2). Wrong-way risk shipped in 0.17.0 on currency and
  digital-asset tickets and the page still listed it only as next: it is now DONE with its limits (the multiple is
  the desk's input, the netting-set charge does not see it). Of the two lines that named it, the Phase 2 one no
  longer does, and the counterparty-credit one stays NEXT for what is not built (the netting set); a new NEXT line
  names calibration. Added
  as DONE: a trade as a package of legs (0.19.0), fixings for digital assets (0.14.0), forward curves to ten years
  (0.22.0), the methodology read in the app (0.20.0). Phase 2 is credit and cross-currency, and is PLANNED.
- **Checked:** lint, 587 unit tests, the design check (no count moved), both screens looked at in pictures at
  1440 wide. **Not changed:** the names FUND01 and CRYBASIS01 on the roadmap's older lines; the sign-in page.

## The logo · 11 November 2026 (frontend only)

**A logo that simulates, and a confirmation you can watch.** Asked for by the owner, then, choosing step by step from a mock: simulated paths like a Monte
Carlo run, moving, into an R in a ring that is the name's first letter; on a confirmation the same mark draws itself and is complete when the trade is confirmed on chain.

- **The logo is a river of simulated paths running into the ringed R that begins the name.** Rijeka means river.
  One desk's paths are limestone, the other's blue; they turn brass where they meet and run as one line into the
  letter. Each path is a Brownian bridge whose coefficients turn slowly, so it keeps re-simulating. The ring is
  open where the river enters (a letter in a closed circle reads as the registered-trademark sign).
- **In the top bar it runs once and then holds still**, and runs once more each time a trade is confirmed. With
  "reduce motion" set it is drawn complete and does not move. The sign-in pages keep the plain name.
- **On the ticket's CONFIRM tab the logo is the picture of the confirmation.** The river runs while the trade is
  being signed and anchored. The R is drawn when the trade is confirmed. The ring is the seal: it is drawn only
  when the record is anchored on a chain, and the words under it say which (CONFIRMED ON CHAIN, or CONFIRMED · NOT
  ANCHORED). A confirmation that fails never draws the letter. A trade confirmed earlier shows its certificate
  and seal as before.
- **The browser tab has the small form** (one line into the ringed R) in place of the build tool's default icon.
- Not done: the letter is built from strokes by code and is to be redrawn by a type designer; the motion's cost
  on a laptop has not been measured; no check against other firms' marks.

## 0.22.0 · 11 November 2026

**Forward curves to ten years, with what is implied marked as implied.** Asked for by the owner.

- **Beyond the last quoted tenor a forward is parity plus that tenor's basis, held flat as a rate.** Until now the
  last points were held flat, so a five-year forward was the two-year one: wrong past the last quote. On a currency
  pair the basis is the cross-currency basis; on a digital asset it is the futures basis, so the asset's implied
  rate is what is held. Forwards inside the quoted tenors are unchanged, and so is every figure of the pinned book.
  The same rule prices the ticket, a booked trade and the P&L revaluation (`pricing/forward_points.py`).
- **Every forward says what it is.** The price carries `forward_kind` (QUOTED, INTERPOLATED or IMPLIED),
  `forward_method` in words and the basis rate. The ticket marks a forward beyond the quotes "implied, not quoted"
  with the method, in amber. The forwards page has a row for every tenor to 10Y: a quoted row names its source, a
  row that is not a quote is in italics with an IMPLIED or INTERPOLATED mark, and the chart draws the implied part
  dashed.
- **A tenor can be switched off** on the forwards page: its points stay on the row and its date is priced like any
  unquoted one. Two tenors must stay on. No migration: the stored quote already had the flag.
- **The ticket's tenors go to 10Y** (3Y, 4Y, 5Y, 7Y, 10Y added). A digital asset's forward prices to ten years (it
  stopped at two); its option still stops at two, where the vol surface ends.
- A tenor the venue feed fills beyond the venue's last listed expiry is named as implied (it prices as before).
- Checked: 12 rows against QuantLib's parity with the basis done by hand (EURUSD, USDJPY, a digital asset, at 3Y, 5Y
  and 10Y), unit tests of the rule, an API test on a real database, a browser journey. Methodology v1.13, §12.
- A ticket at a quoted tenor is that tenor: a two-year ticket settles two calendar years from spot, a few days past
  the tenor's 730, and is priced a few days of carry from the quote and called quoted, not implied (seven days'
  slack). A row changed on the forwards page and not yet saved says NOT SAVED. Saving over a feed's curve keeps
  what the feed filled named as implied unless the desk types over it. The scenario tab draws a ticket's own carry
  when its date is beyond the quotes.
- Reviewed by the model validator (one figure re-derived by hand to nine decimals), the independent reviewer and
  the design keeper; their findings are in this release.
- Limits: one number read off the last quote stands in for the basis beyond it, with no band of uncertainty, and an
  error in a curve is inside that number; while the points are held a parallel move of a curve leaves a forward
  beyond the quotes where it was; nothing trades that far out on a digital asset, and the screen says so; a
  scenario's shock of the points is still flat beyond the last tenor; the reference rows check the parity against
  QuantLib and restate the rule.

## 0.21.2 · 11 November 2026

**A swap shows each leg again, and an embedded cap or floor shows its value and its vega.** Reported by the owner.

- **Each leg's value is in the footer**, on every tab, beside the net: FIXED PV and FLOAT PV (a basis swap's two legs
  by their own names). They were on the TRADE tab until the valuation moved to CASHFLOWS on 10 November, which left
  the footer with the net alone.
- **An embedded cap or floor: OPTION PV and VEGA/1bp.** The engine has always computed both for the strip; the leg
  added the value in and dropped the rest, so the option was inside FLOAT PV and its vega nowhere. The leg's coupons
  and its options are now shown apart and add up to the net; the vol tier used is in the valuation (amber when it is
  the fallback). The price says `option_pv`, `vega`, `option_vol_tier` on each leg and in total, and null on a swap
  with no option (not zero).
- **An embedded option that could not be priced says so.** It used to add nothing and say nothing; the ticket now
  names it and the reason under the terms, the footer says NOT PRICED on every tab, and its value is null, never
  zero. An entry with a side or a type the engine does not know, or one put on a fixed leg, is named too.
- A cap, floor or collar opened from the blotter (booked as a leg that is only its options) shows OPTION PV and
  VEGA/1bp and no coupon figure.
- No figure changed: the QuantLib reference suite, the engines and replications and the pinned book are as they
  were. The option's value and vega on the leg each have a row against QuantLib's Bachelier formula (three booked
  caps and floors), the vega is also checked against the leg repriced on a surface 1bp higher, and one leg's vega
  was re-derived by hand (2,750.60 against 2,750.6026). The vega is $ per +1bp of normal vol, one-sided, with the
  smile held; the swap's IR01 includes the option's delta.

## Figures are set one way; a design keeper · 11 November 2026 (frontend only)

Reported by the owner: the forwards page of Configurations and the ticket did not look alike, the points and the outright were set in different sizes, and nobody was responsible for consistency.

- **One size of type at every width.** The root size grew with the window (`clamp(14px, 0.75vw, 16px)`), so whatever
  was sized in rem grew on a wide screen and whatever was sized in px did not: a figure and the field beside it
  were two sizes. It is 14px now, the size the app is drawn and tested at.
- **A figure is mono, 12.5px, in the colour of text or of its sign.** The forwards page set its tenors, days, points,
  outrights and parity in the interface face; they are set as the ticket's are. Tenors are no longer brass, what
  parity implies is no longer blue (quieter than a quote), the basis takes the colour of its sign, and a quote typed
  into a table is the colour of text. A date or a number in any field takes the number face.
- **Iris, the design keeper** (`.claude/agents/iris.md`, a gate in `CLAUDE.md`), and a check that counts what is
  still set by hand and fails the unit run when a count rises (`npm run design`, `frontend/design-baseline.json`):
  53 distinct sizes, 623 sizes in rem, 209 hex colours outside the tokens. 173 fonts named by hand now use the
  tokens (the same faces: nothing moves on screen). The sizes in rem are next, page by page with pictures.
- A journey measures it: the points field and the outright are one face and one size; the root size is the same at
  1440 and 2400 wide; a date on the ticket is set like the notional.
## Dependencies · 11 November 2026 (frontend only)

Eight of GitHub's nine open alerts closed; none was reachable in the app as deployed.

- **The test runner** (vitest 3.2.4 to 4.1.12): three alerts marked critical and three medium, all in tools that run
  only on a developer's machine and in CI, and only with the runner's UI or API server listening, which the project
  never starts. 568 unit tests pass on the new version.
- **KaTeX** (0.16.11 to 0.18.11): a medium and a low. KaTeX runs when the methodology's pages are built, on the
  project's own `.tex`, without the `trust` option the flaws need; the app ships its stylesheet. The pages were
  rebuilt and read.
- **Left open: `uuid` under `exceljs`** (medium). The flaw is in `v3`/`v5`/`v6` with a caller's buffer; exceljs calls
  `v4()` only, and its latest release still asks for the old version.
- A journey that read the footer's first roll as the one under test now waits for the first to end.

## 0.21.1 · 11 November 2026

**The app follows `main` when the API has nothing to deploy.**

- The API's host builds from `backend/` and deploys only for a change there. The release move (the API's own at
  startup, and the `release-sync` workflow) listed the folders it knew to be outside the API and took everything
  else for the API. The verifier's page lives under `chain/`: the push that changed it was waited for, never
  deployed, and the app stayed a commit behind `main`. One rule now, in both: a push with nothing under `backend/`
  but Markdown lets the app follow `main`. A file moved out of `backend/` counts as a change there, and a list of
  changes GitHub may have cut short (300 files) is not read as "nothing in the API changed".

**The ticket's sides have their colours.** Reported by the owner: on a new trade BUY and SELL were the same colour, and the same as CALL and PUT.

- **A side has a colour, the same wherever it is chosen.** Selling or paying is coral, buying or receiving is green:
  the forward's and the option's BUY and SELL, the swap's PAY and RECEIVE, a swaption's or a cap's side, a leg's
  side on DETAILS, an embedded option's. Before, only the swap's PAY and a leg's SELL were coloured; the forward's
  and the option's sides had none, and an embedded option's BUY was brass (brass is an action).
- **The chip that is selected stands out.** A lighter face, a bright edge and a rule under it. Since 0.21.0 an
  unselected chip had a clear edge of its own, which left the selected one a shade apart and no more. CALL and PUT,
  a product, a style: selected in no colour of a sign.
- A journey reads the colours from the page (`e2e/controls.spec.js`); pictures before and after by
  `e2e/perf/sides.spec.js`.

## Verifier · 11 November 2026 (rijeka.app/verify, deployed the same day and read back byte for byte)

Found by the security review of the merged verifier, before it was pushed to `main`; the flaw was on the public
page until this deploy.

- **A registry the page does not know never earns a green verdict.** A proof names the registry it was anchored in,
  and a `#hash=` link could name one too; the page read whichever it was given, so a forger with a contract and two
  keys of their own could be shown VERIFIED or ANCHORED under any party names. The page now lists the registries it
  knows by chain; any other is read and reported in amber, with both addresses. A self-hosted copy lists its own.
- **A verdict says only what was checked.** VERIFIED needs the hash, both signatures and the chain; a proof with no
  signatures, or with no node to read, is NOT FULLY VERIFIED (it used to be VERIFIED).
- **A link cannot hang the tab.** A proof link is refused above 512 KB, and stops unpacking at 2 MB (a 64 KB link
  could unpack to 64 MB and more). A hash link that is not a hash is refused; a superseded or terminated record
  reads NOT CURRENT, from a link or from a proof; every outcome ends in a verdict, including an empty box, text that
  is not a proof, and an error inside the check. One check runs at a time.
- The embedded example no longer carries the ids of the chat it was confirmed in (they were never part of the
  signed record). Every verdict is written as text.
- Checked in a browser against a stubbed chain, 27 cases, and the first 19 against the page as it was (the forged
  proof and the unsigned proof both read VERIFIED there). Not a test in CI: the page loads its library from a CDN.
  The same 27 ran against the live page after the deploy. Read twice by the security reviewer and twice by the
  independent reviewer.

## Public site · 11 November 2026

Redeployed (rijeka.app is deployed on its own, not with the app).

- **The verifier checks a leg inside its package.** rijeka.app/verify re-derives a leg's own record, finds its hash
  among the package's legs and re-derives the package's hash. The live page had share links the repository's
  source lacked (`#p=`, `#hash=`); the two were merged, not overwritten, and `chain/verify/index.html` is now the
  same file as the live page.
- **No licensed margin methodology on the public site.** The margin estimator page and its sample workbook are taken down (404), and every
  mention is gone or reworded: the XVA simulator's margin input is "initial margin" from your own margin model.
  One sentence says why: the methodology is ISDA's, it is licensed, and it is not included.
- **Also carried by the deploy**, because a deploy replaces the whole site: the methodology PDF (v1.0 was still
  live; now v1.12), the privacy notice v1.1 of 2 November (the app already showed it), and the home page's headline
  naming options.

## 0.21.0 · 11 November 2026

**What can be pressed, typed into or pointed at looks like it, across the app.**

- **A button is raised**: a lighter face, a bright edge, a darker foot, and it goes down when pressed. Until now an
  ordinary button was see-through with a faint edge and dim text, and read as a label (+ ADD LEG on DETAILS was the
  example). Brass stays for the one action of a view (BOOK, + NEW TRADE).
- **A field is a lighter well**: every box that is typed into or chosen from, on every page. It brightens under
  the pointer and takes a brass ring while it is typed in. What is computed or cannot be changed has no well, so a
  typed value and a computed one no longer look alike. A field that is amber because it cannot be read stays amber.
- **A row answers the pointer**: the trade under it is a band with a rule at its edge and its text at full
  strength, on the blotter and in every table; the cell under the pointer is a shade lighter; the selected trade
  is brass. (The blotter did highlight a row before, by one barely visible step.)
- How: three sets of tokens and one block of rules in `index.css` (`--btn-*`, `--fld-*`, `--row-*`). The families
  of button class the app has take the rules directly; the 92 buttons styled inline carry one of two classes
  (`rj-btn`: the whole look; `rj-press`: the foot and the lift only, for a button whose colour says something: a
  side, a selected state, a warning). Icons and links without an edge are left as they are.
- Not changed: the sign-in pages (their own scene) and the certificate (paper). Tabs and the rail's filters keep
  their look; a chip that is not selected has a clearer edge.
- A button that cannot be pressed is flat: no face and no foot. A colour set on one button (a red TERMINATE)
  stands over the family's look. The rule at a row's edge is drawn on its first cell, where every browser paints it.

## 0.20.0 · 10 November 2026

**The methodology is read in the app.** The Methodology page was a list of download buttons under a link to a PDF.

- **A syllabus at the side.** How the system is built, then the document's nineteen sections under the headings a
  desk looks for them by, then the workbooks, the findings log and the document's own page (versions, references,
  PDF). Each section has its own address (`/methodology/12`); a reference in the text ("§13") goes to the section it
  names; the selected section lists its parts.
- **The text is the document's.** `frontend/scripts/build-methodology.mjs` makes the pages from the one LaTeX source
  (`docs/methodology/rijeka_methodology.tex`): the same words, the formulas set by KaTeX at build time, the displays
  numbered as the PDF numbers them. A test fails when the pages are not what the source now gives, so the page and
  the PDF cannot drift apart unseen. The builder stops at a LaTeX command it does not know; it does not guess.
- **What stands behind a section, beside it.** The model inventory's own rows for that section (reference
  comparisons, Excel replication, independent validation, what is open), read by the same builder, and the
  workbooks that belong to it, built on request as before. A section says in one line whether every model in it
  was compared with an outside source or an outside validator is still wanted; the syllabus carries the same in
  three marks. The inventory named five sections by numbers the document had moved on from; they are corrected, and
  the builder now stops when the two disagree.
- **Two tables are worked on the page**: the digital-asset forward of §12 as the workbook's key cells, and the first
  line of the waterfall of §10 with a flat exposure. Type over an input and the cells below reprice. Each says it
  is sample inputs and one formula, not the engine's run.
- **How the system is built.** The pieces as solids in space (three.js, which the app already loads for its other
  scenes), coloured by kind with brass kept for what is on chain; light travels along each join the way the request
  goes; FOLLOW A TRADE walks the seven steps from sign-in to the batches (every two hours, one row a day); a piece says what it does when
  pressed; the scene turns when dragged. Under it, the API's own answer on `GET /api/ops/health`, read when the page
  opens: version, commit, migrations and each batch, amber when one is late. Where a browser cannot draw the scene
  the page says so and the names and steps remain.
- New dependency: `katex` (MIT), for its stylesheet and fonts; the formulas are set when the pages are built, not in
  the browser.
- The METHODOLOGY tab of the top bar stays lit on a section's page; the crypto option styles workbook is listed
  under §13, where the document treats them.
- Not in this change: notes in plain words beside each formula (the mock had two; they have no place in the source
  yet); a workbook's real cells shown in the page (the worked tables are the document's formulas, not the file);
  the formulas are not read out by a screen reader as mathematics (KaTeX's visual output only, to keep the page
  small).

## 0.19.2 · 10 November 2026

**The methodology document, set properly (v1.12).** No formula changed.

- **Names of quantities are upright.** NPV, CVA, LGD, EAD and the like were set as italic letters side by side, which
  reads as a product of letters; 152 of them, of 53 kinds, are now set as names.
- **Nothing runs past the margin.** Seven displays did (the two option prices with their d, the VaR statistics, the
  bond on the paths, the two readings of collateral, SA-CCR, CVA capital, ColVA beside the waterfall), by up to four
  centimetres, and the reference table's last column by seven millimetres. Each is now set on several lines.
- **Paragraphs are divided.** Thirteen ran to a page or more (digital assets: two pages in one paragraph); they are broken
  at about fifty places where the subject changes, in the order they were written. Three formulas that sat inside a
  sentence are displayed, and no heading is left alone at the foot of a page.
- **Code names are printed as written.** Twenty-one showed a backslash before each underscore or brace.
- **The front.** The title said version 1.9 under a header that said 1.11; the history of versions, which filled the
  first page, follows the contents, and gains the entry for 1.10 and 1.11 it lacked.
- **One correction of substance.** The known limitations of §16 still described initial margin as a delta margin per
  risk class with a cryptoasset weight, the method 0.18.0 removed; they now say what §9 says (the desk's amount or
  the engine's estimate; a digital asset's group the engine's default unless the desk sets it). The same leftover is
  gone from `docs/xva.md` (an amortising margin, a comparison with a risk-weighted figure) and `docs/capital.md`
  (a margin weight for digital assets); found by the validator.
- Checked: the build reports no line past the margin; every word of the old and new PDFs compared (the differences are
  the ones above and how a PDF reader orders a table).

## 0.19.1 · 10 November 2026

**The footer, CASHFLOWS and CURVE SCENARIO are the package's.** Until now a ticket with further legs showed the
first leg alone on these three.

- **Footer.** PACKAGE NPV (for a package of options alone, NET PREMIUM, paid or received) and each sensitivity
  summed over the legs; the structure reads as DETAILS names it (STRIP, COLLAR, CUSTOM, ...). While a leg is being
  priced, or one could not be, the figures are a dash and the first label says which: a sum with a leg missing is
  not shown. A package's footer with six figures (one with an option in it) names them without their units, so
  the line holds beside a long structure name; paid or received stays. No other ticket's footer changes.
- **CASHFLOWS.** The package first: every leg in a row (its premium, what it would settle at today's forward,
  its discount factor, the engine's NPV) and the dates on which money moves, earliest first, the legs that share a
  date netted; a deliverable currency leg shows both principals. Each leg's own flows are behind its button, as a
  single trade's. EXPORT XLSX writes the package: the legs, the dates, the market each leg was priced on.
- **CURVE SCENARIO.** One scenario over every leg: the spot shock in full, the forward curve's move read at each
  leg's own days from spot, each rate curve's pillar shocks read at each leg's own time (the engine's
  interpolation), the vol shock on every option leg. The change by factor, the tiles and the ladder are the
  package's; a table shows each leg at the market and under the scenario; the chart marks each further leg's
  settlement. A package's vol is one of its curves even when its first leg is a forward.
- **Limits, stated on the screen:** the scenario is the browser's closed form (forwards and European options).
  A package holding a leg of any other style (American, barrier, digital, touch) is not summed without it: the
  tab says the scenario is of leg 1 only, and which leg stands in the way. The same holds for a leg priced on
  another pair or one that has fixed or settled. CAPITAL still shows the first leg, and DETAILS says so. The settlement amounts on CASHFLOWS
  are today's estimate at the fair forward; a touch has no figure there. A booked leg opened from the blotter
  still shows that leg alone.
- **Fixed on the way:** a leg whose type had just been changed drew its strike as not-a-number on the DETAILS
  chart until its new price arrived (console errors, no wrong figure). The note on DETAILS that said the other
  tabs show the first leg now says what they show.
- **Chat: a rooms answer that could not be read no longer crashes the page.** A 200 whose body was cut off was
  taken as the list of rooms and every page showing the unread count fell to its error boundary ("rooms.reduce is
  not a function"). Found by CI: a journey's page recorded it once and the SYSTEM page's journey, which lists
  browser errors, failed on it. What cut the answer off in that run was not established.
- **Evidence and what is missing:** the package's scenario is held to the single-trade closed form leg by leg,
  and one figure was derived independently of the code (agreement to 1e-10). There is no comparison with the
  engine or an outside reference for a package, no Excel replication of the sum and no methodology section
  (`docs/model_inventory.md`).

## 0.19.0 · 10 November 2026

**A package is one trade: one trade ID, a leg ID for each leg, one confirmation on chain.**

- **Booked whole.** A ticket with legs is booked by one call (`POST /api/book/package`) in one transaction: every
  leg or none. Before this each leg was a request of its own and a refusal part of the way left some booked.
- **One trade ID, a leg ID each.** The package has a trade ID of the usual shape (TRD-12345678) and each leg its
  own ID under it (TRD-12345678-1, -2, ...). DETAILS shows TRADE ID and a LEG ID column; the blotter finds the
  legs by the trade ID. A single trade is never given a name a package's legs stand under.
- **One confirmation.** On the CONFIRM tab a package whose legs are all pending offers CONFIRM PACKAGE ON-CHAIN ·
  n LEGS, ONE RECORD. Each leg keeps its own record and hash; both parties sign the package record that lists
  those hashes; one transaction anchors it (`POST /api/chain/confirm-package`). Every leg is confirmed together.
- **The certificate of a leg** shows the package and its place (leg 2 of 3), the package's hash (what is on
  chain) and the leg's own hash. VERIFY re-derives the leg's record, finds it in the package and re-derives the
  package's hash; the proof pack carries the package record as what was signed, with the leg's record beside it,
  so the public verifier as it is today checks it, and its source now checks the leg inside the package too.
- **A package is what was booked together, and it is confirmed together.** Only the server writes a package's
  tag (the ordinary booking and edit routes refuse one, and a leg's tag is not edited), so trades cannot be
  tagged into a package afterwards. While every leg is pending, one leg is not anchored on its own (the API
  refuses it, and the ticket reads the package from the legs it just booked, so a CONFIRM pressed at once still
  confirms the package). Once a leg has gone its own way the others are confirmed one by one.
- **The public register** lists a package once, by the hash the registry holds.
- **The verifier's source** gives a package record with no leg its own verdict (the record is signed and anchored;
  no trade's terms were checked). The page at rijeka.app/verify is the landing site's copy and changes when that
  site is deployed: until then it proves a package's record and does not check a leg's terms inside it.
- **Limits:** one leg of a package confirmed this way cannot be amended or terminated on its own yet (the API
  says so, and the certificate offers no button that would only fail); a counterparty with its own wallet
  confirms leg by leg; the route waits for the block in the request (no 202), and after a lost answer the same
  press finishes it without a second transaction or charge (`docs/ops/deploy.md`); that the legs listed are all
  the legs of the package is the booking's fact, not one the registry knows; packages booked before this
  release (a PKG- reference, one request per leg) stay a grouping in the blotter and are confirmed leg by leg.
  Not run against a live chain here: the local stack has none.
- **Not in this change:** CASHFLOWS, CURVE SCENARIO and the footer over the whole package.

## 0.18.0 · 10 November 2026

**No licensed margin methodology. Initial margin is your amount or the engine's estimate; KVA of a currency or digital-asset ticket
follows the Basel classes.**

- **Rijeka does not compute ISDA's licensed margin methodology, and no longer says it does.** Its
  risk-weight table is out of the code, and nothing on a screen, in an answer of the API or in the methodology
  is named for it, except the sentence that says it is not computed and that a firm with a licence enters its own
  figure.
- **Initial margin is an amount in dollars, or the engine's estimate.** On every XVA tab, "Initial margin USD"
  takes an amount (250000, 250k, 0.25m): it is exchanged each way and held for the life, and MVA is its funding
  cost. Left blank, the engine estimates it from its own simulated paths: at each date the 99th percentile rise
  (what we call) and fall (what we post) of the value over the margin period, the confidence the margin rules
  for non-cleared derivatives name. The tab says which of the two it used and how much.
- **KVA of a currency or digital-asset ticket uses SA-CCR's own class**, read from the Basel text: 4 % for a
  currency pair (CRE52.72); for a Group 2a cryptoasset SA-CCR's cryptoasset class at 32 % with a 120 % option
  volatility (SCO60.98); for a Group 2b cryptoasset 50 % of each trade's notional, with no netting in the add-on
  (SCO60.99). BTC and ETH default to Group 2a and everything else to 2b; the Basel group selector on the tab
  changes it. Before this the engine applied the interest-rate factor to everything, which made a digital asset's
  KVA a rounding. The legs of a package now net in the add-on inside one hedging set.
- **Numbers that moved, each explained in `GOLDEN_CHANGES.md`:** on the pinned 5-year swap the estimate is about
  half the risk-weighted margin (it is at current volatility, not a stressed one), so MVA is smaller and, with
  less margin held, margined CVA, FVA and KVA are larger; a margined EURUSD forward's KVA is about a hundred
  times larger (the FX class). Nothing uncollateralised moved, except KVA on currency and digital-asset tickets.
- **The Excel replications rebuild the new margin and add-on in cells:** 87 checks in the rates book and 51 in
  each of the currency and digital-asset books pass under every CSA preset, evaluated cell by cell.
- **The methodology is v1.10:** the initial margin section, the add-on by asset class, wrong-way risk and the
  package run are written down; the reference to the licensed methodology is gone.
- **The request field is `im_usd`** on the four XVA routes; an older name in millions for the same
  input, is still read so a page loaded before the release keeps working. `crypto_group` (2a, 2b) is new.
- **Limits, in `docs/xva.md` and the model inventory:** the estimate is not a regulatory margin model (current
  volatility, one confidence, a cross-section of the paths); against an exact simulation it is within about 1 % at
  currency vols and reads 7 to 15 % low at digital-asset vols; a margined CVA is small by construction (what is
  left beyond the margin is the 1 % tail of the model's own move: no gap risk, no jumps); the Basel group of an
  asset is the bank's to show its supervisor, and the answer says when the group is the engine's default; a
  payout style enters the add-on at its payout; the book-level capital report still runs every digital asset as
  Group 2a.
- **A leg of a package that settles is a payment, not a move:** the margin and the collateral no longer jump for
  a month when a leg pays.
- **The margin box is in the ticket's own currency** and says which; an entry that is not an amount is said to be
  that and no run starts on it; another pair starts with neither the amount nor the group of the last.
- **On the first batch after this release the XVA reserves of a margined counterparty step** (MVA down, margined
  CVA and KVA up, as above): it will show in the P&L explain as a reserve move with no market move behind it.
- **Not in this change:** the legal-entity and counterparty records still carry a field for the margin model a
  CSA names (a fact about the agreement, not a calculation); the public site's own pages.

## 0.17.0 · 10 November 2026

**Wrong-way risk is modelled on currency and digital-asset tickets.**

- **A party's default can be tied to the asset.** On the XVA tab, CREDIT AND BTC (or the pair's base) takes, for
  the counterparty and for ourselves, the multiple its default intensity takes when the asset halves against its
  forward. On every simulated path the intensity then moves with the asset, and it is solved date by date so the
  credit curve is repriced exactly (Hull and White, 2012). CVA is the exposure on each path times the default
  probability on that path.
- **The tab shows both figures:** CVA with the link and CVA if default were independent, named WRONG-WAY RISK or
  RIGHT-WAY RISK by which way it went; with our own credit linked, DVA with and without. Sold the coin to a counterparty that worsens as it falls: the charge
  rises. Bought it from the same counterparty: it falls.
- **Independent is the default and changes nothing:** every component is what it was, number for number (the
  reference suite, the Excel replications and the pinned book are unchanged).
- **The multiplier (WWR ×) is gone from currency and digital-asset tickets**, where the link replaces it; a rates
  ticket keeps it. The currency routes refuse a multiplier together with a link: one or the other.
- **Checked** against a quadrature of the same definition that shares no code with the simulation, against the
  definition itself, and by the validator's own simulation of four cases (within 1 %, inside sampling error). It
  is in the manner of Hull and White, not their model: the variable is the asset, not the portfolio's value, so
  the direction is the desk's input. **Limits, in `docs/xva.md` and the model inventory:** the multiple is the desk's
  judgement of the counterparty, not calibrated; one link for the life of the trade; the netting-set charge and
  the funding, capital and margin terms do not see it; no methodology section yet.

## 0.16.5 · 10 November 2026

**Legs, step 3, first part: the XVA of a package is one run.**

- **A ticket with legs is simulated as one netting set.** The XVA tab's button reads SIMULATE n LEGS and sends
  every leg (`POST /api/xva/currency-package`). Every leg is valued on the same simulated paths: each forward of
  the pair is its own forward times one lognormal driver, a forward leg is marked, an option leg is valued in its
  style's closed form, a leg is nothing after it settles, and the sum goes through the same waterfall. A strip,
  a collar or a forward with an option is charged on what is left after its legs offset each other.
- **What netting is worth is on the screen:** the set's peak expected exposure beside the legs' peaks added up.
- **The charge in the counterparty's netting set** (CHARGE THIS PACKAGE) takes every leg too.
- **A package of one leg is that leg's own run, draw for draw**, and the two single-trade routes now read their
  inputs through the functions the package uses, so a leg is read one way. Nothing a single trade shows moved
  (the reference suite, the Excel replications and the pinned book are unchanged).
- **A run on screen is of the legs on screen:** change, add or remove a leg and it is cleared; SIMULATE waits
  while a leg is being priced.
- **Margin follows the legs.** Initial margin is on the net spot sensitivity of the legs still alive, so a
  calendar spread posts little while both legs stand and the far leg's margin once the near one has settled.
- **Limits, in `docs/xva.md` and the model inventory:** one pair per package; one factor, so the shape of the
  forward curve or of the vol term structure moving is not simulated; the capital add-on is the sum of the legs'
  add-ons with no offset between them; a leg that settles between two monthly dates stands to the later one; a
  run takes up to 24 legs, ten years and four million leg-path-steps; no methodology section yet.
- **Still to come in step 3:** CASHFLOWS, CURVE SCENARIO and the footer over the whole package, and one
  confirmation for it.

## Legs, step 2: every option style as a leg; collar, risk reversal, straddle, calendar · 10 November 2026 (frontend only)

- **A leg can be a forward, a call, a put or a touch**, on a forward ticket and on an option ticket alike (every
  currency and digital-asset product but spot). A call or a put carries its style: European, American, digital,
  barrier or double barrier; a touch is a type of its own, with no strike. Choosing a style opens its terms in a
  row under the leg (the barrier and whether it knocks in or out, the two levels, the payout), started around the
  forward, with a sentence saying what they mean. They are the fields of the standalone option ticket.
- **Each leg is priced and booked by the code that prices and books it as a ticket of its own.** The ticket's
  builder of the price request and of the trade's record now takes any leg's terms; the ticket's own trade goes
  through the same code, unchanged. A booked option leg is a CRYPTO_OPTION or FX_OPTION trade with its style as
  its structure, as a standalone one is.
- **The two-option structures are one press on an option ticket:** a collar or a risk reversal (the other of call
  and put on the other side, as far from the forward), a straddle (the other at the same strike and side), a
  calendar (the same option a month later, the other side). A strip works for options as for forwards. The
  package is named for what it is (and CUSTOM once it is changed), by the strike the ticket is priced at.
- **The picture:** legs on one date draw what the package pays at expiry, less the options' premium, with each
  strike and barrier marked (a barrier is read at the expiry alone, and the note says so); legs on several dates
  draw the strikes against the fair forwards, as before.
- **The blotter** shows an option leg's style beside its place (TOUCH · CUSTOM 2/2).
- **Not in this step:** the other tabs and the footer over the whole package (they show the first leg); one
  confirmation and one XVA run for the package; a rebate on a barrier, a payout in the base currency and a
  double touch on a leg (the standalone ticket has them); pasting or importing legs from Excel.
## 0.16.4 · 10 November 2026

**Two bookings in one second no longer ask for the same reference.**

- **What broke.** A trade booked without a reference was named `TRD-` and the last eight digits of the clock's
  second. Two bookings by one user inside a second (a package posting its legs, two tickets, two windows, a
  double press) asked for the same name; one user's references are unique (`uq_trades_user_ref`), so the second
  was refused: 500 "The trade could not be saved" from `POST /api/trades/`, 409 from `POST /api/book/trade`.
- **Now.** The reference keeps its shape, `TRD-` and eight digits, and the first booking of a second reads as it
  always did. The trade row is inserted inside a savepoint; when the database says the name is taken, the next
  number is tried (eight in a row, then numbers drawn at random, so a long burst costs a bounded number of
  attempts). The database decides, not a read before the write, so two requests in flight are told apart too.
  One helper, `backend/api/routes/_trade_ref.py`, used by both create routes and so by the booking made from a
  counterparty's card.
- **A reference the client supplies is never changed.** A duplicate is refused with 409 on both routes
  (`POST /api/trades/` answered 500). A generated reference never takes the `-2` form a package gives its own
  further legs.
- **The BOOKED event names the trade as the row does.** `POST /api/book/trade` assembled its event before the
  row had its name, so a generated reference was null in the event while the row carried it (found by the
  database keeper's and the reviewer's reads of this change). New bookings record it; events already written are
  not rewritten.
- No schema change and no migration: the index is the one production already has.

## A forward as a package of legs: strips · 10 November 2026 (frontend only)

- **DETAILS of a currency or digital-asset forward is now a table of legs.** The first leg is the ticket itself
  (set on TRADE). **+ ADD LEG** adds the same forward a month later; **STRIP × 3 / 6 / 12** fills a forward for
  each month. Every further leg has its own side, size, settlement date and strike; a strike left empty is the
  fair forward for its date, worked out by the engine. Each leg is priced by the same route as the ticket, and
  the value, the spot sensitivity and IR01 add in a PACKAGE row. Under the table, the strikes against the fair
  forwards, with the size of each leg.
- **BOOK books the package** (the button says how many legs): each leg is its own trade, of the kind the desk
  already prices, fixes, settles and confirms, tied by a tag in the trade's `strategy` field
  ("STRIP PKG-M3K9Q2 2/6"), which is the booking firm's own and is never shown to the counterparty. No database
  change. A leg that does not hold the price of the terms it shows stops the booking before anything is sent,
  and says which. If a later leg is refused after earlier ones were booked, the table says how many stand and
  why the next did not, and BOOK THE REMAINING LEGS books the rest under the same package without sending the
  booked ones again. NEW TRADE, another pair or another product starts with the ticket alone.
- **The blotter** shows a package leg's place (STRIP 2/6) in the STRUCTURE column, finds a package by its
  reference in the search box, and the row's right-click menu offers "The n legs of this package".
- **Not in this step:** option legs and the presets that need them (collar, risk reversal, straddle, calendar);
  the other tabs (CASHFLOWS, XVA, CURVE SCENARIO, CONFIRM) and the footer still show the first leg; one
  confirmation and one XVA run for the whole package; pasting or importing legs from Excel.
- **Found on the way, not fixed here:** the API names a trade by the clock's second, so two trades booked by one
  firm in the same second collide and the second is refused with a 500. A package names its further legs after
  the first (TRD-94333140-2), which avoids it; two separate tickets booked in the same second still can.

## A right-click menu on the blotter; ALL shows every trade again · 10 November 2026 (frontend only)

- **Right-click a trade in the blotter** for a menu at the pointer: open it (or the ticked trades together), copy
  its reference, its UTI or the counterparty's reference, show only the trades of its counterparty, its asset
  class or its status, show every trade again, tick or untick it. The arrows, Home, End, Enter and Escape work
  it. Nothing on the menu changes a trade: confirming and terminating stay on the ticket, where the terms are in
  front of the person who acts. Text fields and links keep the browser's own menu.
- **Fixed: ALL STATUS, ALL CLASSES and ALL STORES hid every trade.** After choosing a status, a class or a store
  in the rail, pressing its ALL button emptied the blotter ("no trades match filters") until the page was
  loaded again: the button wrote an empty value and the filter read it as a value to match. Found while wiring
  the menu's own filters. The rule is now one function with its own tests (`lib/blotter-filter.js`).

## The shell: the name, the top bar, the blotter's rail · 10 November 2026 (frontend only)

- **The name is the brightest thing on the page.** RIJEKA on the top bar (and on the home page's own bar) is
  brass, a size larger, and carries a soft light that breathes slowly; with "reduce motion" set it is still.
- **The pages on the top bar read as buttons.** The page you are on is a lighter panel over the brass rule, as
  a selected tab on the ticket is; the others light under the pointer.
- **The blotter's rail has a hierarchy.** A section's heading (STATUS, ASSET CLASS, STORE) was smaller and
  fainter than the choices under it. It is now their size, in the bright text colour and a heavier weight, with
  a rule above it, and the choices sit under it a step in. The selected choice is the lighter panel with the
  brass rule at its edge.

## 0.16.3 · 10 November 2026

**CURVE SCENARIO in the XVA tab's shape (forwards and options on a currency pair or a digital asset).**

- **Every curve the price was built on is listed** at the left, each in its risk factor's colour, with what has
  been done to it: the spot, the forward points (a digital asset's forward basis), the discounting curve, the
  second currency's curve on a currency pair, the vol surface on an option.
- **One way to move any of them.** The selected curve takes a flat shock (a slider or a typed number), a shock
  on one point (typed in the table beside it), or a drag on the chart. Before, only the forward curve could be
  dragged and the rate curves were one slider each. A rate curve now draws its own pillars and each can be
  moved; a currency pair's quoted points can be moved together, in pips.
- **The result is one table**, set as the XVA results are: the factors across; the shock at settlement, the
  change in value from each shock alone, what is left over when they act together, and the total; and under it
  sensitivity × shock from the ticket's own risk figures, which adds across factors.
- **One ladder**, laid across, for the selected curve, on top of the scenario (the two ladders side by side are
  gone; the spot ladder used to ignore a dragged spot). Notes are behind their marks, as on the other tabs.
- **What a pillar's shock does.** A forward or an option settles on one date, so of a rate curve its price sees
  the zero rate to that date. A shock on a pillar reaches the price as the engine's own curve would carry it:
  the curve is linear in the log of the discount factor between pillars, so Δ on the pillars a and b moves the
  zero rate at T by [(1 − w)·Δa·ta + w·Δb·tb] / T. A parallel shock is itself; +50 bp on a 2M pillar alone is
  about +16 bp at 3M, not +25. `backend/tests/test_scenario_pillar_shock.py` pins the rule against the engine's
  curve, bumped, and the browser's test carries the same numbers. The tab shows the pillars up to the
  settlement and the two after it: those beyond cannot reach the trade. The repricing is the browser's closed
  form, as the tab already was, and still says APPROXIMATION.
- **API:** `POST /api/currency/forward/price` and `/option/price` answer with `curves`: the discounting curve's
  id and pillars (date, years, zero rate, discount factor) and, where the second currency is carried on a curve,
  that one's (not on quoted points, where the second currency is the one rate the points imply). Display only: no figure in the answer changes. An older web app ignores the field; the new one
  against an older API lists the curve with a flat shock only.
- **Not in this change:** the swap's scenario tab (a separate, older screen); an exotic option keeps the
  engine's own ladder and takes spot and tenor moves only, as before.

## The ticket, easier to read · 10 November 2026 (frontend only; the API stays 0.16.2)

- **Tabs that read as something to press.** The ticket's tabs are one control of joined buttons, each with an
  edge; the selected one is a lighter panel over the brass rule. They were bare words with a rule under one.
- **Notes are behind a mark until they are asked for.** On a forward's or an option's DETAILS and CASHFLOWS, in
  the valuation's breakdown and on the XVA tab, the line that says where a number is from or what a row means
  is now a small mark beside it: hover it, tab to it or tap it and the note shows. **NOTES**, at the right of
  the tab bar, writes every note out where it stands (for learning the screen, for a picture, for a screen
  with no pointer) and is remembered in the browser. The TRADE tab, the swap's own tabs and the scenario tab
  keep their lines for now.
- **One type rule on every tab.** DETAILS set every value in the mono face at a size that moved with the screen;
  TRADE sets a field at 12.5px, numbers in mono and words in the interface face. DETAILS and CASHFLOWS now
  follow TRADE: a number, a date or a formula in mono, words in the interface face, the same sizes.
- **A forward's or an option's CASHFLOWS exports to Excel** (EXPORT XLSX, as the swap's schedule does): what the
  trade is, the legs and their net, and the market it was priced on. A present value is written as amount ×
  discount factor and the net as a sum, each with the figure the tab showed, so the sheet recomputes and can be
  checked against the screen. An option's sheet states the premium and breaks the value into the discounted
  payoff at today's forward and the time value, which add up to it. A figure the quote does not carry is an
  empty cell.
- **XVA: the results are one table.** The adjustments run across; each line of figures is a row named once at
  the left (the run, named for its settlement; its basis points; the same run on chain; the change). The run
  and the on-chain row are set alike: one face, one size, and a figure takes the colour of its sign and nothing
  else (a cost is the colour of a negative, a benefit of a positive, a rounded zero is unsigned and quiet).
  Each adjustment used to carry a colour of its own (a zero in amber, DVA in blue), in ten sizes, and "bp of
  notional" was printed nine times. ALL-IN is the one column that stands out, and the saving on chain the one
  brass figure. Press a column for its definition, as before. No figure is ever cut short: the money steps down
  a size, in every row together, when one figure is long, and on a narrow window the results scroll sideways.
  On a swap the two rates in the basis-point row say what they are (par, rate).
- **XVA: nothing scrolls inside the tab.** The inputs column was pinned to the chart's height and scrolled inside
  itself, so the settlement and the assumptions were out of view. It is now as tall as its inputs, and the
  credit curves and the assumptions sit under the results they drive, in view on a laptop screen for a forward
  or an option. A swap under a CSA has more settlement inputs than fit a 900px screen: there the window scrolls,
  once, and nothing inside it does. The chart is a quarter shorter to make the room.
- **Not changed:** no figure, formula or request. The change in an adjustment is coloured by its sign (what it
  does to the all-in), where it used to be coloured by whether the adjustment shrank.

## Digital assets first; one shape for every ticket; a colour per risk factor · 10 November 2026 (frontend only; the API stays 0.16.2)

- **A new ticket opens on a digital-asset forward.** CRYPTO is the first asset class on the ticket and in the
  blotter's rail, then FX, then RATES. A stored trade still opens on its own asset class.
- **TRADE is what you set; what comes back is elsewhere.** The valuation block (the figures, each with its
  formula, and what the price was built from) and the pointer to the XVA tab have left the TRADE tab on every
  product. The footer carries the headline figures on every tab, as before. A digital-asset or FX ticket's TRADE
  tab now fits the window without scrolling inside it. A swap's price that fails is still said under its terms.
- **CASHFLOWS is the flows, then the valuation, on every new ticket.** A forward is shown the way a swap is: four
  summary tiles (NET NPV, each leg's PV, when and how it settles), a table per leg (what is received, what is
  paid) and the net of the two. The amounts are the ones the tab already showed: N·F against N·K, whose
  difference is (F − K)·N; a cash-settled forward had only the net line, and its two legs say they are not
  exchanged. The valuation block follows the flows, on the swap as well. A stored currency trade opened from the
  blotter has the flows and, as before, no valuation block.
- **DETAILS is the record beside the market it was priced on**, as two panels of rows (what it is, its value,
  where the value is from) in place of a grid of tiles.
- **One colour per risk factor, the same on every product.** A small square before a sensitivity's name: interest
  rates, FX spot, digital-asset spot, forward basis, volatility, time. The IR01 on a swap, on an option and on a
  digital-asset forward is the same blue because it is the same risk, and its tooltip says it adds across the
  book. An asset class takes the colour of the factor it mainly carries (a dot on the ticket's chips, the
  blotter's badges and rail). The figure keeps the colour of its sign.
- **A figure rolls to its new value and flashes once.** In the footer, the valuation tiles, the XVA strip and the
  saving on chain: from zero for a first price, from the figure that was there after that, in a third of a
  second, then a flash in the colour of the way it moved. With "reduce motion" set the new figure is simply shown.
- **Fixed on the way:** the swap's cashflow summary printed a signed zero ("−$0") and coloured the fixed leg red
  and the float leg brass whichever way they ran; a rounded zero is now unsigned and uncoloured, and each card
  and row takes the colour of its figure's sign.

## Function keys · 10 November 2026 (frontend only; the API stays 0.16.2)

- **The desk's keys.** F1 Home, F2 Blotter, F3 New trade (from any page), F4 Price, F5 XVA and, pressed again on
  that tab, SIMULATE, F6 Confirm, F8 Methodology. Ctrl+Enter (⌘+Enter on a Mac) books: a chord, because booking
  writes a trade, and Enter alone books nothing. Each button shows its key; on a screen narrower than 1420px the
  top bar and the BOOK button leave the keycap out (there is no room for it) and name the key in their tooltip.
- **A key does what its button does.** A ticket key presses the ticket's own button, so nothing happens when the
  button is missing (a module switched off) or disabled (a price in flight). With a ticket open F4, F5 and F6 are
  always taken from the browser, so F5 never reloads the page from under a ticket; with none open they are the
  browser's (F5 reloads, as anywhere). A function key held with Ctrl, ⌘, Alt or Shift is left to the browser.
- **Which ticket.** With several open, a key means the ticket that holds the focus; else the one last clicked or
  focused, unless a ticket has been opened since, which is the one in front; else the newest. F3 takes the focus
  out of the ticket it is about to cover.
- **Booking is narrower than the rest.** The chord books only the ticket that holds the focus. Typed in a field
  outside a ticket (the messenger's box, a search field, a form under Configurations) it books nothing and still
  means what it meant to that field.
- **Where the keys are off.** The messenger's own window, the terms and privacy pages, the sign-in page and the
  boot screen.
- **Left as it is:** F7 is kept for the inspector on a figure, not built yet. On a Mac laptop the function keys
  need fn unless the keyboard is set to standard function keys. On Windows F4 on a focused list no longer opens
  it while a ticket is open (it prices). Tickets are still not raised when clicked: a key follows the click, the
  drawing order does not.

## The look: Harbour · 10 November 2026 (frontend only; the API stays 0.16.2)

One colour system, one pair of typefaces, and the first screens a new user meets rebuilt on them (`docs/design.md`).

- **Colour means something, on the screens rebuilt here** (the ticket's TRADE, XVA and CONFIRM tabs, the blotter,
  the top bar). Deep green surfaces, limestone type. Brass is the action of the view, the selected tab's rule and
  what is sealed on chain. A number takes the colour of its sign (green, rose); a selected chip is a lighter
  panel; a status has a colour only when it says something. The teal accent brass replaces was also the colour of
  labels, typed values, selected chips and positive numbers, and on the pages not yet read (the CURVE SCENARIO and
  DETAILS tabs, market data, configurations) brass still stands where teal did: about four hundred uses.
- **Type.** Instrument Sans for the interface and DM Mono for numbers replace Space Grotesk and JetBrains Mono;
  a number is never heavier than the 500 cut.
- **The ticket.** The open tab is the full text colour with a brass rule under it and the others are muted;
  softer corners; PRICE is a quiet button and BOOK TRADE the one brass button, its label now dark on brass (it
  was pale on the accent, under 2:1: a reset rule outranked every class colour in the ticket, and no longer
  does). The paying or selling side is tinted rose; the other is the neutral selected chip.
- **The blotter.** Denser rows and columns sized for what they hold: at 1440 wide every column is shown whole; narrower than that the table
  scrolls sideways instead of cutting every column short. Neutral class badges; CONFIRMED is brass, LIVE green, PENDING a hollow dot, in the rows and in the rail.
- **The XVA tab.** The exposure chart draws EE in limestone, ENE in blue and PFE 95 % in amber over the simulated
  paths; the saving on chain is the tab's brass figure; model inputs are limestone. No figure is added or
  changed.
- **The confirmation.** The signed record is a certificate on paper with a serif heading and a seal drawn from the
  trade's hash: the same hash always draws the same seal, in the stamp's blue and red with its centre point only
  for a record that stands on chain, grey without it for one that is not anchored or is closed. It is drawn when
  the tab is looked at, so a confirmation that lands while another tab is open is not left blank. The heading says
  "Both sides signed the same terms" only where the record says it is bilateral. The rows, the three actions and
  what VERIFY answers are as they were.
- **The home page** keeps its layout and its news; it takes the palette and the type.
- **Not in this change:** the lineage tree on a figure, the mark of where each number came from on the rates
  ticket, EPE on the XVA tab (it needs its reference check first), the three-dimensional vol surface, and the
  pages not listed here beyond the palette. Where two warm colours mark two categories side by side (the
  messenger, the limit bar, EE against PFE on Risk → Counterparty credit) they are closer than they were. On a
  laptop-height screen the policy path's axis labels still run into the line under them, as before.

## 0.16.2 · 9 November 2026

Capital is not part of the hosted demo.

- **No CAPITAL tab beside XVA and no Risk → CAPITAL, for anyone but the admin role.** Where every sign-in gets its
  own sandbox workspace (`RIJEKA_DEMO_PROVISION` on, which is also what an unset variable means),
  `GET /api/modules` answers every user without the admin role with capital off, whatever the firm's row says: a
  workspace made before the launch preset, a preset that includes capital (Dealer, Classroom) and a firm whose
  admin switched it on are all answered the same way. The admin role keeps every module and every switch.
- **Who is not affected.** An instance with `RIJEKA_DEMO_PROVISION=0` holds nothing back. An instance that keeps
  sandboxes (a classroom) sets the new `RIJEKA_HELD_MODULES=NONE`; the same setting can name other modules to hold,
  and a mistyped name in it holds capital as well.
- **Someone it is held from can never switch it on.** A save of the switches keeps what the row said about capital.
  A preset that has it off (Launch, Corporate, Fund) switches the row off; a preset that has it on leaves the row.
  Nothing asked for is refused: a page opened before the deploy still saves its other switches, and ticking
  Capital there changes nothing in the row's switches (it is recorded as a save, with no change). One save is turned away: when the firm's row cannot be read, a save by such a user
  answers 503 and writes nothing, because a failed read would otherwise pass for on (a save whose write fails
  answers 503 too, where it was an unhandled error). The list of changes such a
  user is shown leaves capital out; the audit rows are whole.
- **Configurations → Modules says how to see it.** Capital is listed as off and on request, with the address to
  write to, and has no switch. A workspace that has chosen nothing reads DEFAULT · NOTHING CHOSEN instead of
  EVERYTHING ON; every preset says "(capital on request)"; and since Dealer, Fund and Classroom are then the same
  switches, the preset the firm chose is the one lit. The launch home's link reads "Switch on P&L, risk and more";
  the two roadmap lines that describe the CAPITAL tab and Risk → CAPITAL say they are available on request and
  give the address; the
  note under a counterparty's terms names only the pages the reader has (it named the credit report and the
  CAPITAL tab to a launch workspace that has neither).
- **KVA stays.** It is an XVA charge: the XVA tab, its capital-model input and the saving on chain are unchanged.
- **The switches are asked for again when the API could not answer.** After a 5xx, no answer at all or a body that
  is not JSON, three more times (3, 10 and 30 seconds later). Until the first answer every module is on, as
  before; a read that fails later keeps the last answer. A ticket open on a tab whose module then goes off returns
  to TRADE.
- **The public pulse reads the demo setting like everything else.** `GET /api/public/pulse` said `demo: true` for
  any non-empty `RIJEKA_DEMO_PROVISION`, `0` included, and `false` when it was unset; it now answers what
  `demo.enabled()` answers. On the hosted demo the value is unchanged.
- **What it is not.** Like every module switch it hides pages and tabs and is not an entitlement: `/api/capital`
  stays callable; Risk → Collateral, when a demo user switches it on, still shows the book under collateral
  regimes with its RWA and capital lines; the counterparty form still has its capital attributes. Until
  `GET /api/modules` first answers the app treats every module as on: a ticket opened in that moment has the tab,
  a reload on Risk → CAPITAL draws the page before it is sent home, and if that first read fails the Risk section
  is there until a read succeeds. An account that was given the admin role earlier keeps capital. There is no way yet to show capital to one firm on the hosted demo:
  the admin role is not that (it opens the Users page and platform usage too).

## 0.16.1 · 9 November 2026

Every tab of the currency and digital-asset ticket read as a first-time user reads it, and the ticket under a moving
pointer.

- **The scenario tab moves the forward over the right time.** A rate shock moved the forward over the whole time to
  settlement; the engine carries it from the spot date, so a +1 bp shock on a 3M EURUSD disagreed with the ticket's
  own IR01 by the days of spot lag. The price answers (forward and option) now carry `t_spot`, and the scenario
  reprices with F' = F·(1+s)·exp((Δq − Δb)·(T − t_spot)); a digital asset's lag is zero. The scenario vectors the
  browser and the engine both read (`backend/tests/vectors/fx_scenario.json`) cover it; methodology v1.9 writes it down.
- **AS BOOKED means the quote that was booked.** The term sheet was headed AS BOOKED whenever a trade had been booked
  in the window, also after a term changed, after NEW TRADE, or when a newer price landed while the booking was on
  its way. It now says so only while the quote on screen is the one that was sent.
- **Captions that are the engine's expression.** Each sensitivity's caption carries its sign (± for BUY and SELL) and
  the engine's own formula (CRYBASIS01 and a digital asset's IR01 were captioned with a different one); discount
  factors that run from today say so beside a forward that is carried from the spot date.
- **One number format on a tab.** The term sheet, cashflows and scenario tabs followed the browser's language while
  the fields and the footer were en-US: a German browser showed 10.000.000 beside 10,000,000. A figure that rounds to
  zero is +$0 and takes no colour, never −$0 in red. The footer strip is plain; the tiles carry the sign and colour.
- **A ticket that follows the pointer.** Dragging the ticket re-rendered it for every pixel of travel (1,700 attribute
  writes in a three-second drag). It now moves as one transform a frame and is rendered once, on release; a press
  that does not travel changes nothing. The blotter's row highlight no longer fades behind a moving pointer. The
  footer sits on the bottom edge when a tab is shorter than the window, and the schedule headers stay on one line.
- **The desk's clock is New York from the first line.** `main.py` set `TZ` and nothing else. The C library on Linux
  reads `TZ` once, when Python imports `time`, so the API stayed on the host's zone (UTC on Render) until the first
  timestamp was parsed, and today's date changed under it: between 19:00 and midnight New York the same process
  could store a mark under one date and look for it under another. `main.py` and the worker now call
  `time.tzset()`, and the worker sets the zone outright as the API does. Found by CI, which ran this branch at
  00:24 UTC; `backend/tests/test_desk_clock.py` holds both processes. That it happened on Render is read from how
  CPython and glibc work, not observed there.
- **Tests that change a role drop the API's copy of it.** The auth layer keeps a user's role for 30 seconds. Two
  integration tests set a role in the table directly and left the cache to the clock, so whether a later
  trader-only call was refused depended on how fast the machine ran the suite: it passed on the Mac and on two
  slower CI runs and failed on one in between. `tests/integration/conftest.py::set_role` does both, and a test in
  `test_roles.py` fails if it stops. Known and not changed here: the admin's Users screen writes a role straight to
  the table, so the API honours that change up to 30 seconds late.
- Journeys: a drag of the rates and the crypto ticket rewrites nothing inside it; a price landing while a booking is
  out; the term sheet and captions in a browser that writes decimals with a comma. The smoothness profile
  (`frontend/e2e/perf`, its own config) is a local measurement, not a gate.

## 0.16.0 · 9 November 2026

What a desk head sees on the ticket: the findings of a first-time-user pass, and three names the owner decided.

- **Dates by market convention.** A tenor's value date was today plus N months with no calendar: a 3M EURUSD
  forward got a value date three months from the trade date instead of the spot date, and a 6M BTC forward
  settled USD on a Sunday. The API now gives each pair its calendar (the joint holidays of both currencies for
  three years), its spot date and the dates of every tenor: FX from the spot date, modified following; a digital
  asset from the trade date, on a New York business day; an option's expiry the latest date whose spot date is
  its delivery. A typed date rolls the same way and says so. Found on the way and fixed: five of the seven holiday
  calendars lacked their regional days (a USDCHF spot date could fall on Good Friday); USDCAD spot is one day; a
  digital asset's spot date is now T+0 everywhere. All seven calendars match QuantLib over three years.
- **CRYBASIS01, forward points, the implied BTC rate.** The digital-asset forward's sensitivities are CRY01 (1 %
  spot), IR01 (USD discounting) and CRYBASIS01 (+1 bp a year on the forward basis, a long forward positive; the API
  reports it beside FUND01, its negative). The field once called BTC funding is the implied BTC rate behind the
  forward points, and the forward shows its points FX-style. "Funding" now means only the desk's spread on the XVA
  tab. Every sensitivity on the ticket says its unit; an FX forward shows the two currencies' IR01 apart.
- **A strike booked as displayed.** A default strike is rounded to the pair's decimals by the API (`strike_dp`),
  so the premium shown, the strike booked and a settlement amount agree to the cent. At the fair forward the NPV
  is then the rounding, said so under the strike: cents on BTC (two decimals), up to about 50 USD on a 10m EURUSD
  forward (five decimals), where it was exactly zero before. A typed strike is never rounded.
- **What a touch or a digital pays**, in a sentence (`we receive 100,000 USD if BTC touches 144,000 before
  2027-02-09`), with the call/put and notional controls hidden where they mean nothing; the premium of an option
  shown as a premium (amount, % of notional, per unit); a barrier says how it is observed; BOOK is disabled until a
  counterparty is chosen; one date format on the tabs; colour only for the sign of a number; wording throughout
  (fixing source, settlement date, value date, spot date).
- Methodology v1.8.

## 0.15.0 · 9 November 2026

- **The currency and digital-asset ticket prices itself.** A new ticket opens priced, and reprices 400 ms after
  the last change to a term, the latest answer only. While it reprices the last figures stay on screen, dimmed.
  The automatic price never sends terms the API would refuse; a failure is said beside the value, not in the
  window's title or on BOOK. PRICE remains a forced reprice.
- **BOOK books what was shown.** A quote travels with the terms it was priced for. Pressed between a change and
  its price, BOOK reprices, shows the new figures and asks to be pressed again; it never books figures that were
  not on screen, and never forces a price for terms the ticket has already refused. While a price is awaited the
  footer and the other tabs mark their figures as belonging to the terms before the change, and XVA cannot be
  simulated on them.
- **The forward rate is on the ticket**: the fair forward of the latest quote, its distance from spot and what
  that is a year.
- **A field on its default shows the number.** Spot, strike, vol and funding showed a grey hint that vanished on a
  click and read as an empty field. Each now shows the number the price used, with a few words under it saying
  where it comes from; typing over it is an override, marked, with a control that puts the default back. An
  override is disclosed: the booked trade is revalued on the stored market, so its value in the blotter will differ.
- **Numbers are read one way, whatever the browser's language.** Fields are written with a point for decimals; a
  comma is read only as a thousands separator in the en-US position (`108,250.5`). Text that cannot be read that
  way (`1,08345`, `1.2.3`) is kept, marked, and never priced or booked: before this a browser set to German or
  Croatian wrote `1,08345` into a field and an edit of it was read as 108345.
- **The tenor tells the truth about the date.** A typed settlement or expiry date left the tenor on its old value.
  The tenor now shows the standard tenor the date falls on, or CUSTOM with its length. A digital-asset date stops
  at two years, where the forward points and the vol surface end (a five-year forward was priced at spot plus the
  two-year points); a currency pair is not limited. The option has a tenor too.
- **A vol surface on the CURVE SCENARIO tab of an option**: the term structure (ATM and the two 25-delta lines)
  with the expiry marked, and the smile at the expiry with the strike marked, both moved by the VOL slider. What the
  browser reads off the surface is pinned to the engine's reading by 148 shared test cases, and the tab says so
  if the two ever disagree.
- Option levels are seeded from the option's own vol and expiry, so every style opens as a live trade; a touch no
  longer sends a strike left over from another style. The option ticket's rows are aligned, its labels are one
  line each, and the spot snap is an action of the spot field.
- The scenario tab's heavier requests (the repricing ladder of a non-European option) run only while the tab is
  showing and the quote is current.
- **The exotic pricer at its limits.** An American option whose strike is some 170 standard deviations from the
  forward, and a barrier or touch at a very low vol, raised an arithmetic error and the API answered 500. The tree
  now returns its limit there (the best of exercising along the drift: now, at expiry, or at the interior time
  where the discounted exercise value peaks; within 0.2bp of QuantLib either side of that point). Any arithmetic
  error that still escapes a pricer is answered as terms it cannot value.
- **A payment at the hit was undervalued at a low vol** (found by Emmy while validating the above; older than this
  change). The value of one unit paid at the first hit of a barrier, used by a one-touch paid at the hit and by a
  knock-out's rebate, lost a term where |b|√T/σ is above about 3.7: up to 4.7 % of the payout at a vol of one or
  two percent, exact at the vols of the pairs quoted here (EURUSD at 7 %, BTC at 55 %). It is now evaluated in
  logarithms, and checked against a quadrature of the hitting density, also under negative rates. The pinned
  sample book and the reference table are unchanged.
- Market data → Volatility shows every tenor a stored surface has (a venue's surface has ten; two were hidden).
- 0.14.2 read back from production: approved 4, applied 4, problems 0.

## 0.14.2 · 9 November 2026

- `public.is_admin()` resolves its table in the public schema whatever the caller's session has set
  (`docs/migrations/2026-11-09_is_admin_search_path.sql`, on the approved list; found and reviewed by Edgar on a
  scratch database: the function's body, owner and grants are unchanged, the Users page works as before).
- 0.14.1 read back from production: approved 3, applied 3, problems 0.

## 0.14.1 · 9 November 2026

- The profiles policies of 31 October (`docs/migrations/2026-10-31_profiles_policies.sql`: a user updates their
  own profile row but not their role; an admin updates any row) are on the approved list, so the runner applies
  them wherever they were not. Reviewed by Edgar on a scratch database: role changes through the Supabase client
  are refused for a non-admin, the Users page still works for an admin, the file is safe to run again.
- 0.14.0 read back from production: both approved migrations applied by the runner on its first start
  (approved 2, applied 2, problems 0), the fixings table present.
- This change's lessons are in the role definitions (Vera, Magnus, Quinn, Nikola).

## 0.14.0 · 9 November 2026

- **Fixings for digital assets.** A cash-settled trade's record has always named a settlement price source; nothing
  stored a fixing, so an expired trade was valued on the stored spot of the day and then read zero.
  - **The store** (`backend/settlement/`, table `fixings`, `docs/migrations/2026-11-10_fixings.sql`): the venue's
    daily delivery price for BTC, ETH and SOL (Deribit, 08:00 UTC), read once a day, shared by every account and
    never overwritten by the feed; a desk's own entry for a benchmark, its own only, a later entry superseding the
    earlier one. `GET /api/currency/fixings/{pair}`, `POST /api/currency/fixings`, a cron-gated tick, a scheduler
    step and a health check `crypto_fixings`. Until the migration is applied nothing is stored and everything
    behaves as before.
  - **What the feed's price has to pass.** A date the venue can have published; a value within 15 % of the template
    account's stored spot for that date (the day beside it where there is none), else it is not stored. A re-read
    that differs from a stored fixing stores nothing and marks the date disputed. The tick fills holes among the
    last ten dates; health is red on a hole in the last week or a disputed date. An administrator fills or
    corrects a date with a reason (`POST /api/currency/fixings/correct`; `override_band` with a longer reason
    stores a genuine fixing outside the band); the old row is kept. A desk cannot store a fixing under the
    venue's name or one that reads like it. The venue's source is offered on a ticket only where the feed is
    delivering that pair.
  - **Settlement** (`settlement/rule.py`, one rule for the booked valuation and the ticket): from its fixing date a
    trade is valued on the fixing of exactly the source it names, a forward at sign × N × (fixing − K) discounted to
    the settlement date, an option at its payoff on the fixing; another source's price is never used. With no
    fixing stored the value is today's (the stored spot), marked provisional. A barrier or touch option whose
    knock state is not recorded, and which the fixing does not decide, is provisional too: the amount shown is the
    one that holds if the barrier was never touched. The answer for a booked trade names its `state` (`LIVE`,
    `FIXED`, `SETTLED`); a booked digital-asset trade opened on or after its fixing date shows the fixing used,
    the amount and both dates instead of an error or a scenario. Not in this change: the trade's status does not
    change and no settlement event is written.
  - **On the ticket:** SETTLES ON, a choice between the venue's price (fixed automatically) and the benchmark (the
    desk enters it). The default is the automatic source wherever the feed is delivering that pair's fixing, which
    is the hosted demo once the table is there, and the benchmark elsewhere (`settlement_default` in the pairs
    answer; `fixing_default` is unchanged for older web clients). The fixing time on the record always follows the
    source, and booking checks it. Trades already booked keep the source they name.
  - **FIXING DATE** on the forward: the settlement date for the venue's morning price, one day earlier for a
    benchmark, editable from tomorrow, and no earlier than seven days before settlement, to the settlement date;
    the record's valuation date, checked at booking. Before its fixing date a forward is priced to the settlement
    date (1.4bp of notional per day of gap at a 5 % basis), which is why the gap is limited. An option fixes at
    its expiry, and the ticket says so.
  - **Market data → FX · Crypto → Fixings:** the last thirty days per source, and the entry form.
- **The CURVE SCENARIO tab of currency and digital-asset tickets, redrawn.** A chart of the pair: recent fixings to
  the left of today, the forward curve to the right, the strike and the settlement date marked. The curve is
  dragged by tenor (with a ripple to its neighbours) or as a whole, and the forward, the value and the ladders
  follow, repriced in the browser with the pricer's closed form and the backend's interpolation of forward points.
  FIXING AT EXPIRY takes a scenario fixing and shows the settlement amount. The sliders and ladders remain below.
- Fixed on the way: the tabs of a priced currency ticket could be handed the terms of the moment before the quote
  arrived (none), which the new tab showed as "no settlement price source".
- **Migrations reach production through the API.** The deployed API applies, when it starts, the migrations on
  an approved list (`backend/db/migrations_approved.txt`, copies in `backend/db/approved/`): each line carries the
  file's sha256 and the owner's approval in his own words. One transaction per file with its ledger row, a guard
  against destructive statements, off everywhere but the deployed API (`RIJEKA_MIGRATE`; a hosted database is
  refused outside it); `GET /api/ops/health` → `migrations` counts what was applied and what is pending, and
  `GET /api/ops/migrations` names them for the admin role. A ninth role, Edgar the database keeper, reviews every
  entry (`.claude/agents/edgar.md`).
- `backend/stack/apply.py` and the seed no longer follow the shell's `DATABASE_URL` to a hosted database: one is
  accepted only when named with `--database-url`, never for `--reset` or the seed, and its password is not
  printed.
- PRICE on a booked currency or digital-asset trade revalues it as booked; the button did nothing there before.
- **Security, found by Edgar and Magnus on this change and older than it.** An account with no profile row (the
  sign-up function swallows its own errors, so a failed insert leaves none) was given the role its token claimed,
  and the client writes that claim. The role of a request is now read from the profile only: no row, or a row that
  cannot be read just then, is a viewer. With `docs/migrations/2026-11-09_signup_role.sql`, applied in production
  by the runner in this release, a new account cannot ask to be an admin by either route.
- Methodology v1.7; the map (`docs/architecture.md`) gains "Fixings and settlement", "Migrations in production"
  and the new writers.

## 0.13.0 · 9 November 2026

- *Same day, frontend only:* on Market data → FX · Crypto the source of a pair's forward points is one word in
  the table (FEED, MANUAL, BLOOMBERG; the whole label on hover) and a few words in the list. Printed whole, a
  feed's label wrapped to four lines and stretched every row of the table; the list rows had grown the same way
  earlier in the day. The table no longer spreads across a wide screen.

- **The launch view.** Two people shown the app found it overwhelming. A workspace provisioned for a new sign-in
  now starts on the `LAUNCH` set of modules: book, value, the XVA charge and its saving on chain, confirm.
  - **What a launch workspace shows.** A home page of four next steps and one button; a top bar of five items; a
    ticket without the CAPITAL tab; no P&L or RISK pages; Configurations without the items of switched-off modules
    or the roadmap placeholders. Nothing is removed from the product: the owner switches modules on under
    Configurations → Modules. Switching single modules on keeps the launch view; choosing a full preset such as
    Dealer brings back the dashboard home and the full XVA tab (`GET /api/modules` → `view`).
  - **Existing firms are not touched.** The preset is written only where a firm is created. A firm with nothing
    chosen keeps every module on and the dashboard home; its XVA tab is as it was, plus the one toggle. (A sign-in
    that never had a firm gets one, on the launch set, as any new sign-in does.)
  - **Simple XVA view.** On a launch workspace the XVA tab opens with the counterparty, settlement and collateral,
    SIMULATE, one line saying what the run assumes, and the results. The model inputs are behind SHOW MODEL INPUTS;
    the choice is remembered in the browser. The request sent is the same in both views (a browser journey compares
    them on a rates ticket at default inputs). The line says so when there is no stored calibration or no vol
    surface, instead of naming one.
  - **Who switches modules.** A profile admin anywhere; and, where every sign-in gets its own sandbox firm, the
    owner of a firm of one. Before this only a profile admin could, which on the hosted demo meant nobody a
    visitor could ask. A switch hides and skips; it is not an entitlement, and a module's API routes still answer
    when it is off. A launch workspace's P&L, risk and credit batches are off from its first day.
  - `RIJEKA_SIGNUP_PRESET` (default `LAUNCH`; `NONE` for every module on, as before).
  - Also: the RISK item in the top bar counts Collateral and opens the first risk page that is on; the home page,
    the top bar and the Risk and P&L sub-navigation read one list of which page needs which module.
- **Security, found by Magnus on this change and older than it.**
  - The sign-up trigger took a new account's role from the metadata the client sends, and the role check admits
    `admin`: a sign-up made straight against the auth API could ask to be an admin. Fixed by
    `docs/migrations/2026-11-09_signup_role.sql` (a new account is a viewer; provisioning raises it to trader),
    **which takes effect only once it is applied to the hosted database**.
  - Provisioning looked a new account's firm up by a name built from its email and joined it as the firm's admin
    if one existed. It now always creates a new firm of one.
  - Module switching by a firm's own admin is limited to a firm of one, the note on a switch is bounded, and the
    two new write routes are rate limited.
- **Back to the venue's forwards.** In production the template account held its own saved BTC, ETH and SOL forward
  curves, so the feed, which never replaces an account's own entry, stored vols and no forwards. Market data →
  FX · Crypto → a digital-asset pair now offers USE THE FEED'S FORWARDS, in two steps, to an account pricing on its
  own saved points. Nothing is deleted: today's row is written with the same points under a feed label, the next
  marks run replaces it with the venue's, and the saved rows of earlier dates stay, so a past day re-runs as it
  did. For the template, the demo accounts still on a copy of its curve are handed back with it. It is refused
  where the feed does not write to the account or has no forwards for the pair yet.
- **Emmy's first two runs, on the venue surface** (the model validator, added today). No figure was wrong against
  the documented formula; the supports and several claims were.
  - The stale-mark filter went through three versions in a day: comparing a mark with the line between its
    neighbours also removed the neighbours; taking the worst first fixed one stale mark and failed on two side by
    side and on one at the end of a short chain. It now compares a mark with the median of the five around it.
    Three stale marks side by side are still not seen by it and are left to the bounds.
  - Stated with measured sizes in the methodology (v1.6) and the model inventory, which gains a row for the surface:
    a three-point smile is an extrapolation outside the 25-delta strikes (2 to 3 vol points low at 10 delta and 5 to
    9 at 5 delta on the skew side of test smiles); a listed expiry between tenors can be up to 1.3 points off, not
    "a few tenths"; ATM is the 50-delta-forward vol, 0.1 to 0.8 points from the vol at the forward strike at these
    levels; FUND01 under quoted points is exact to two years and a third low at three; the built vol history never
    scales its one-week row. None of the new calculations has a QuantLib row or a workbook yet; the inventory says so.
  - A digital-asset option on a quoted forward no longer says "the funding rate as the carry".
- Two more roles since 0.12.0: Nikola (architect, consulted before this build as well as after) and Emmy (model
  validator); what each role missed on the Deribit feed is written into its definition. Reviewed by Vera (no
  blocking finding, five to fix), Magnus (two high, both older than this change; one medium), Nikola (the map
  against the code) and Emmy; all fixed here or stated above.

## 0.12.0 · 9 November 2026

- **Live digital-asset market data.** BTC, ETH and SOL option vols and forwards come from Deribit's public option
  marks (`market_data/deribit.py`), refreshed every ten minutes together with the spot, in place of the parametric
  surface and the flat funding rate. On 9 November the old BTC surface stood some fourteen vol points above the
  market with the risk reversal on the wrong side.
  - **The reading.** Per listed expiry the marks are read at 25 and 50 forward delta, the convention of the pricer's
    smile; across expiries ATM is linear in total variance, onto ten tenors (the FX grid plus 2W and 3W, where the
    listed term structure is steepest). The pricer is linear in vol between tenors, so it returns the venue's mark at
    a tenor and close to it between tenors from two weeks out; inside one week it holds the one-week level, which a
    steep front end can miss by points. The forward of each expiry over the index is stored as forward points; on
    the market forward mode the ticket's forward is spot plus those points. Three unauthenticated requests per run.
  - **On the ticket.** The vol and the forward name the venue and the time of the marks. A funding rate typed on a
    digital-asset ticket still wins on that price: the forward is then the carry at that rate and the response says
    so. (As before, a typed rate is not stored with the trade: the booked trade and the XVA tab value on the market.)
  - **Safeguards.** The venue's response is treated as someone else's data: a size cap and a deadline on the read,
    finite numbers and well-formed expiry codes only, marks dated within thirty minutes, a forward within bounds of
    the index, the index within 5 % of the spot fetched in the same run. Within an expiry a mark that stands off its
    neighbours is left out; an expiry inside two days, with fewer than six usable marks, with no open interest, or
    that does not reach the 25-delta points is left out; a surface needs two expiries. When the venue does not
    answer nothing is written: the last good surface stands with its own time and the daily rebuild carries it. The
    health check `crypto_marks` reads the time the marks carried (not when a row was written), for the template
    account, and turns red two hours after the oldest of the three assets; it is absent where the feed is off.
  - **Accounts.** The marks are written for the template account and pushed to every demo account in one statement.
    An account's own entry for a digital-asset vol or forward curve, the template owner's included, stays in force
    until that account replaces it: the marks tick copies and replaces only rows a feed wrote, and the daily copy
    does not lay a venue's row over an own entry. (The older writers keep their rules for the curves they build;
    `docs/architecture.md` lists each writer and what it replaces.) Saving a desk spot on a pair whose points come
    from the feed saves the spot alone.
  - **Risk.** FUND01 on the ladder is unchanged in meaning: on quoted points +1bp of funding moves the points it
    implies. A built history row never replaces a venue row, and the vol history before the venue's first surface is
    rebuilt from it so the series has no step; that takes effect when the history backfill is next run, and until
    then a VaR window containing 9 November samples the change of source as one day's fall in vol
    (`docs/market_risk.md`). Not yet a risk factor: the forward points themselves, so the basis has no VaR; the
    counterparty-credit paths still drift a digital asset at the stored flat funding rate.
  - **What moves on the first day.** A booked digital-asset forward or option revalues on the venue's forward and
    vol. The vol part is attributed to the vol step of the P&L explain; the forward part has no previous day's points
    to difference against and lands in "Cross & unattributed" that once. The pinned sample book is unchanged (the
    local stack has no venue).
  - **Switch.** `RIJEKA_DERIBIT=0` stops the requests; the process that runs the batches then removes the venue's
    rows from the template and demo accounts at the next daily rebuild (a developer's shell on the shared database
    cannot). Run the history backfill afterwards to rebuild the vol series. `RIJEKA_SCHEDULER_MARKS_MINUTES` sets the period.
  - Methodology v1.5; `docs/architecture.md` gains a market-data table, source by source, and the venue in the diagram.
  - Reviewed by Vera (one blocking finding: the desk-spot save; ten others), Magnus (two medium, six low) and
    Nikola, the architect, a seventh role added with this change (the map claimed more than the code did in a dozen
    places, most of them older than this change); all fixed or answered here. Tests: the builder against chains generated from a known smile (no venue data
    in the repository), hostile and malformed responses, the routes, the scheduler group, the health check, the
    history guard and anchor, FUND01 on quoted points, an integration test on the local stack, and a browser journey
    for the ticket's captions (33 journeys).

## 0.11.1 · 8 November 2026

- **Guardrails.** Six named roles with one job each (`CLAUDE.md`, `.claude/agents/`, `docs/ops/release.md`): Quinn the
  browser tester, Ada the numbers guardian, Vera the independent reviewer, Magnus the security reviewer, Jarvis the
  release manager, Petra the project manager.
  - **Browser journeys** (`frontend/e2e`, CI job `browser journeys`): the built app in a real browser on the local
    stack, signed in with a stack-minted token, PostgREST serving the supabase-js reads. Every page opens clean; the
    rates, FX and digital-asset tickets go from pricing through XVA, capital, booking and confirmation; the results
    must be on a laptop screen.
  - **The pinned sample book** (`tests/integration/test_golden_book.py`): 66 figures on a fixed market, date and
    seeds; a figure moves only with a dated explanation.
  - `GET /api/ops/health` reports under `schema` which optional migrations are applied and what each gates.
- **Found by the first runs and fixed:**
  - PRICE pressed before the par rate had solved priced the swap's fixed leg at 0 % (a "par" swap worth $1.6m) and
    the XVA then ran with no IR01. The window now holds the click until the coupon arrives, or says why it cannot.
  - Twenty-eight calls on the market-data configuration pages used a relative `/api/…` path. On the hosted app that
    reaches the static host, which answers with the HTML shell, so stored skew, SABR and cap-vol data silently did not
    load. They go through one helper (`lib/api.js`); a lint rule forbids a relative API path.
  - The XVA results fell below the fold whenever the inputs column was tall (a bilateral CSA with the collateral
    block). The chart and the results now set the panel's height and the inputs scroll on their own.
  - A non-admin's System page asked for the admin usage figures (a 403 on every visit); a rounded-zero bp figure
    printed "+-0.0bp"; the on-chain NPV cell clipped its value.
  - The local stack's seed lacked the platform firm, so the messenger's rooms call failed on every page there.

## 0.11.0 · 4 November 2026

- Collateral in the book, phase C3 of the collateral plan:
  - **Risk → COLLATERAL:** per counterparty the schedule in force, today's variation-margin position and initial
    margin from the latest stored credit run, what each side is held in by instrument at its haircut, the carry per
    year over OIS, the rail; totals by instrument and by class, the on-chain share; the book under regimes (the
    report that was Risk → CAPITAL) below it. `GET /api/collateral/book`.
  - **Risk → CAPITAL** is regulatory stock only for the CSA as booked (RWA, K CCR, K CVA, EAD, IM, leverage
    exposure, HQLA of IM), per counterparty and in total.
  - **ColVA in the book:** the credit engine's components, the P&L's XVA reserves, the incremental charge and the
    regimes report's metrics carry it; a regime's cost is −(CVA + FVA + KVA + MVA + ColVA).
  - The COLLATERAL module switch is real (it was listed as planned): Risk → COLLATERAL and the ticket's collateral
    block.
  - Stated as not done: collateral yields as IPV inputs and a realised carry line in P&L (`docs/collateral.md` §6).

## 0.10.0 · 4 November 2026

- Collateral on the ticket, phase C2 of the collateral plan:
  - **ColVA**, the carry of the variation margin against cash at OIS, in the waterfall (`docs/xva.md` §7b): posted
    margin in an asset earning more than OIS earns the excess, held margin in an asset earning less than the OIS
    rebate costs the shortfall; cash on both sides is zero, so every figure that predates instruments is unchanged
    (tests on the closed form). Every instrument enters as its carry over OIS; the IM pickup in MVA comes from the
    posted side's eligible part instead of a typed number (the field stays as an override).
  - **SETTLEMENT & COLLATERAL** on the rates, FX and digital-asset XVA panels: what the margin is posted and received
    in, from the firm's instruments with their carries; the counterparty's schedule is the default when one is
    recorded; the ColVA cell in the strip; the on-chain comparison on by default with the **saving on chain** in money
    and in bp of notional, upfront and running.
  - The three XVA routes take `collateral: {posted, received, im_posted?, rail?}`; the book's credit engine uses the
    schedule's economic CSA for a counterparty (MPoR, pickup, carries).
  - Both Excel replications carry the two carries as inputs and ColVA as a column; methodology v1.4 (ColVA, the
    instruments and schedules subsection).

## 0.9.0 · 4 November 2026

- Collateral as a first-class object, phase C1 of the collateral plan (`docs/collateral.md`):
  - **Instruments.** A public seed (USD/EUR/GBP cash, Treasury bills and notes, Bunds, Gilts, USDC, USDT, PYUSD, a
    generic tokenised money-market fund share, a generic tokenised Treasury-bill claim, BTC, ETH, SOL), each with its
    regulatory class, rail (bilateral or on chain with token address) and yield source (a curve's short rate plus a
    spread, a fixed rate, or none), resolved from the account's market every time it is read. A firm adds its own rows
    under Configurations → Collateral Instruments; a firm row with a seed's code replaces that entry for the firm.
  - **Schedules.** The CSA's eligible-collateral annex per counterparty, versioned by effective date: admitted
    instruments (for VM, for IM, a negotiated haircut, a concentration limit), what is posted and received by instrument,
    the rail. Edited on the counterparty page beside the CSA terms; a new counterparty starts from cash and government
    paper of its CSA currency. The record's class-level fields follow the schedule.
  - **The regime is derived.** The counterparty's regime (the first column of the ticket's CAPITAL tab, the BASELINE of
    Risk → CAPITAL) comes from its schedule: classes from the instruments, the on-chain rail setting the on-chain MPoR
    state, each class's yield the weighted yield of the instruments posted in it. A cash schedule on the bilateral rail
    reproduces the previous regime field for field.
  - **CAPITAL tab is stock only:** IM, EAD, RWA, K CCR, K CVA, leverage exposure, HQLA of IM. KVA, MVA, CVA, FVA and the
    quote line leave the grid; they are prices and move to the XVA tab in C2.
  - Migration `docs/migrations/2026-11-05_collateral.sql` (two tables); a deploy ahead of it serves the seed and no
    schedules. Routes under `/api/collateral`. Tests: unit (`tests/test_collateral_instruments.py`) and integration
    (`tests/integration/test_collateral.py`).

## 0.8.4 · 4 November 2026

- CAPITAL tab on the ticket: the regime and counterparty-type chips are whole blocks that wrap as a row (they broke
  mid-label and ran off the column, which also drew a horizontal scrollbar); the paths field is a plain number
  field clamped to the route's 200–5,000; a footer figure that rounds to zero reads "$0" on every product (rates, FX,
  crypto) instead of "−$0" or "-0".

## 0.8.3 · 4 November 2026

- Hotfix: the rates XVA tab crashed with "fit_details.map is not a function" whenever it loaded a stored calibration
  instead of a fresh one (a new sign-in, or a cleared session). The calibration row stores the fit table inside an
  object (with converged, iterations and the surface errors) while the calibrate response carries it as a list; the
  latest-calibration endpoint now returns the response shape, and the tab normalises whichever shape it is given.
  Tests on both ends.

## 0.8.2 · 3 November 2026

- The "is the migration applied" checks for the counterparty capital attributes, the module switches and IPV no
  longer cache a negative answer for the life of the process, so a migration applied while the API runs is seen at
  the next request. The five pending migrations were applied in production on 3 November (role check, counterparty
  capital, margin terms, firm modules, IPV); `2026-11-03_jobs.sql` waits for the Render Blueprint sync.

## 0.8.1 · 3 November 2026

- Hotfix: 0.7.3 shipped two undefined variables that the build does not catch (the app shell's route guard read the
  module store without importing it, so P&L and RISK crashed with "Can't find variable: modules"; the home page read
  the switches in the wrong component). Fixed; the linter (`npm run lint --quiet`) is now a CI step, so an
  undefined variable fails the build.

## 0.8.0 · 3 November 2026

- Independent price verification (P&L → IPV, `backend/ipv`, `/api/ipv/*`): the inputs the book is priced on are
  derived from the trades in scope (every curve, funding level, vol surface and spot they read), each laddered per
  pillar through the production pricers (one quote bumped, the dependent trades repriced); a curve verifies by
  pillar, a swaption surface by expiry × tenor point, an FX surface by tenor and quote type, a spot as one cell;
  an independent mark (a controller's upload, or a self-host's second feed; `ipv_independent_marks`) gives each
  pillar a gap and a status against the firm's tolerance rules (`ipv_tolerances`, most specific wins, defaults
  otherwise); an override is a market-data event with author and reason (`ipv_overrides`) and carries its
  first-order impact (sensitivity × shift); APPLY reprices the book on the overrides and shows the residual as
  second order; inputs are VERIFIED, OVERRIDDEN, APPROVED, WAIVED (automatically when immaterial at tolerance,
  or by decision with a reason) or PENDING; the gate (no pending input, no unvalued trade) then the controller's
  sign-off writes the official P&L (`ipv_runs`, a `pnl_signoffs` row with role IPV), shown as FLASH / OFFICIAL on
  the trading P&L. Scope GLOBAL / DESK / BOOK. The run goes to the worker (`ipv_run`) or a thread; `live=1` for
  small books. Migration `docs/migrations/2026-11-05_ipv.sql`.
- P&L gains its navigation: TRADING P&L | XVA RESERVES (the reserve book: levels per counterparty and component,
  the day's change, netted against memo per the firm's policy) | IPV; Configurations → P&L & CONTROL → IPV
  TOLERANCES. The module switches IPV and XVA RESERVES are live.

## 0.7.3 · 3 November 2026

- Module switches per firm (Configurations → Operations → MODULES, admins; `GET/PUT /api/modules`,
  `backend/modules.py`): on-chain confirmation, P&L, XVA on the ticket, market risk, counterparty credit, capital,
  Prometheus, news, with collateral, XVA reserves and IPV listed as planned. A switch hides the module's pages and
  tabs (the app bar, the risk tabs, the ticket's XVA, CAPITAL and CONFIRM tabs, the home page's P&L tile), sends a
  direct visit to its route home, and skips its nightly batch for the firm's accounts; it never deletes anything.
  Presets DEALER, CORPORATE, FUND, CLASSROOM. Every change is a `module_events` row with who, when, before and
  after; `docs/migrations/2026-11-04_firm_modules.sql`, until which every module is on.

## 0.7.2 · 3 November 2026

- Configurations → Counterparties: EDIT TERMS on every row (ISDA, CSA type, currency, threshold, MTA, discount curve,
  IM model, type, rating, CVA sector, eligible collateral, enforceability, UMR scope, margin frequency, disputes)
  through `PUT /api/counterparties/{id}`, which now accepts the CSA terms and validates them; the row shows the
  terms the credit report and Risk → CAPITAL read. Risk → CAPITAL: shorter column headers that fit, a reduction
  in green and an increase in red throughout.

## 0.7.1 · 3 November 2026

- Risk → CAPITAL: the book under collateral regimes (`GET/POST /api/capital/portfolio`, `ccr/capital_report.py`, the
  `capital_run` job on the worker). Every netting set is simulated once and re-collateralised step by step from the
  CSA as booked to an on-chain CSA under today's rules (zero threshold and MTA, daily margining, no dispute doubling,
  recognised collateral, eligible IM at its yield), then to the forward-looking states (the cleared-floor margin
  period of risk, a tokenised sovereign claim as IM, Level 1 liquidity); each step's difference is its channel's
  attribution and the steps add up to the columns exactly; per counterparty and for the book, every capital
  metric, the change against the baseline and the quote in bp; the invariants (initial margin, market-risk capital) stated
  on the page. The counterparty record gains margin frequency and dispute state
  (`docs/migrations/2026-11-04_counterparty_margin_terms.sql`); the credit report's MPoR follows them.

## 0.7.0 · 3 November 2026

- Capital on the ticket (CAPITAL tab, `POST /api/capital/trade`): the trade's initial margin, SA-CCR EAD, RWA, CCR and
  CVA capital, KVA, MVA, CVA, FVA, leverage exposure and the HQLA value of the margin posted under every collateral
  regime and counterparty type, as the counterparty's netting set with the trade, without it (common random
  numbers) and the trade alone; a derivation drawer per cell with the formula, the regime's two CSAs, the inputs
  and the SA-CCR snapshot per trade and hedging set; the regime's cost against the first column in bp.
- Collateral classes and regimes (`pricing/collateral.py`): cash, government securities, a tokenised sovereign
  claim, tokenised fund shares, payment stablecoins and cryptoassets with their recognition (CRE22, SCO60.94),
  haircuts (CRE22.49), margin eligibility (CFTC §23.156), liquidity level (LCR30) and SCO60 group; a regime derives a
  regulatory CSA and an economic CSA; four presets.
- SA-CCR by asset class (`pricing/sa_ccr.py`, CRE52): interest rates with maturity buckets, FX, the cryptoasset
  class (SCO60.98), credit, equity and commodity; supervisory deltas for options; the Basel Committee's five worked
  examples reproduced unrounded as the reference suite. The waterfall's KVA leg now uses it along the path for
  every product (before: the interest-rate factor for all) and gains the CVA-capital leg (MAR50.14–50.16) with the
  counterparty's CRE20 risk weight; defaults reproduce 0.6.0 exactly.
- Counterparty record: type, rating bucket, risk-weight override, CVA sector, UMR scope, eligible collateral,
  compositions, enforceability (`docs/migrations/2026-11-04_counterparty_capital.sql`; read and written only once
  applied). Methodology v1.3 (§16); `docs/capital.md`.

## 0.6.0 · 2 November 2026 (launch candidate)

- Staging layer: a Docker-free local stack (`backend/stack`: the Supabase pieces stubbed on a plain PostgreSQL 16,
  the schema and the dated migrations applied statement by statement with a ledger, a seed with two users, a firm and
  fixed market data of 2026-11-02, a local ES256 key set the API reads through `RIJEKA_JWKS_FILE`); 59 API-level
  integration tests (every product booked with the app's own bodies and priced, tenancy, XVA for every style, the
  three reports, the methodology workbooks, confirmation with the `NullBackend`, 401/403) on a `postgres:16` service
  in CI; `docker-compose.yml` with GoTrue for sign-in as the one-command self-host (unexecuted by its author; CI
  smoke-tests `db` + `migrate`).
- Worker tier and asynchronous confirm: a `jobs` table and a `python -m worker` Render service take the counterparty-credit RUN NOW and the risk backfill off the API (routes fall back to in-process threads without the table or the worker); `POST /api/chain/confirm` waits 25 s for the receipt, then answers 202 with the transaction and `chain/pending.py` applies the CONFIRMED transition once the registry has it (`chain_reconcile` every scheduler cycle, `POST /api/chain/reconcile/{trade_id}` polled by the trade window); migration `docs/migrations/2026-11-03_jobs.sql`.
- Vol along the exposure paths: the surface's ATM term structure drives the simulated spots and an option is valued at
  each date at the forward vol for its remaining life and the smile at its moneyness (sticky-delta), in the ticket's
  XVA and in the credit engine alike; the credit engine's risk-neutral spot vol comes from the pair's surface instead
  of a desk default. RE-ROLL, seed and engine time on every XVA tab.
- XVA on every ticket: an incremental charge from the credit engine (the counterparty's netting set with
  the trade and without it, same paths) for rates, FX and digital-asset products, options included; the
  stand-alone forward XVA reads the pair's own vol surface; a stand-alone option XVA for every FX and
  digital-asset style (the option valued along simulated paths with the credit engine's model), with the
  simulated paths drawn behind the profiles and the on-chain comparison on the FX and crypto tickets as on
  the rates tab; Excel replications of the FX and digital-asset forward XVA with the engine's draws.
- Licence: the market-risk, counterparty-credit and P&L engines (`backend/risk`, `backend/ccr`, `backend/pnl`)
  move from the platform (BSL 1.1) to the engine side (Apache-2.0), alongside pricing and chain.
- Launch audit: three independent reviews, the S1 list fixed the same day (tenant scope on the
  cashflow bulk write, a BOOKED event for every trade however created, no driver or RPC text to
  clients, rate limits on every expensive handler, a Prometheus daily allowance, admin gate on
  platform analytics, logging configured; the app's global error handler no longer erases a mounted
  desk; confirm works on a fresh cap/floor/collar/swaption booking). Architecture page, environment
  reference, model inventory, glossary, this changelog, one version constant.
- XVA replication for rates: the Hull-White Monte Carlo rebuilt in Excel from the engine's own draws,
  the swaption calibration with an RMSE grid, the CSA bridge and the waterfall; a live mode.
- Methodology v1.2: market-risk and counterparty-credit chapters; the app serves the current PDF.
- Digital-asset options (BTC, ETH, SOL) in every style on the FX option engine; CRY01, IR01 as
  discounting, FUND01; vol surfaces as VaR factors; VOL stress scenarios.
- FX options: European, American, digital, barrier, double barrier, touch, each against QuantLib;
  FX vol surfaces; the VOL step in P&L; Excel replications for every style but American.
- Open-box replications: cover, ticket rebuilt in cells, derivation ledger, scenario chart, Checks
  sheet; SHOW MATH on the ticket; legacy spreadsheet functions only.
- Blotter follows the trades table live; the counterparty's booking of a product trade needs no legs.
- Deploy chain: Render deploys every commit on main; `release` follows main on frontend-only and
  docs-only pushes.

## 1 November 2026

- QuantLib reference suite: every product repriced independently on every commit (424 comparisons);
  the pricing fixes it found; methodology v1.1 with the Independent reference section.

## 30–31 October 2026

- Counterparty credit: netting sets on shared paths, two measures, historical block sampling, PFE
  and credit limits, caps, floors and swaptions on the exposure paths; XVA on the P&L page.
- Market risk: full-revaluation historical VaR, stress, limits, backtesting; stored daily runs.
- P&L: an AMEND step; sign-off policy per firm.
- Security pass: roles from the database, tenant-scoped legs, no token in errors, relayer budget,
  report-only content security policy, no runtime CDN scripts, PyJWT and Vite updates.
- Batches and the release move run inside the API; browser errors reported to a System page; usage
  beacons without cookies; auth email through Resend.

## 28–29 October 2026

- FX spot, forwards and NDFs on the G10 pairs and digital-asset NDFs on one interest-rate-parity
  model; one risk taxonomy across rates, FX and crypto; quoted forward curves and the basis.
- P&L attribution by sequential full revaluation with end of day and sign-off; market risk (ladder,
  VaR, stress, limits); Prometheus book brief with audited numbers; news summaries.
- Demo market data rebuilt daily from public sources; the policy path; the desk globe; the week
  ahead.

## Before 27 October 2026

Rates desk: OIS bootstrap, IRS / OIS / basis, European swaptions and SABR, caps and floors,
Bermudans, XVA under CSA, a margin estimate, on-chain confirmation on Sepolia, the messenger, the hosted demo.
Released under MIT until 27 October 2026 (tags up to `v0.5.4`), under Apache-2.0 / BSL 1.1 since.
