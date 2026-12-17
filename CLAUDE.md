# Working on Rijeka

Rijeka is an open OTC derivatives desk (its engine is open source): a FastAPI backend (`backend/`, Render), a React/Vite frontend
(`frontend/`, Netlify from the `release` branch), one hosted Supabase database (the owner's
own environment points at it; contributors, tests and journeys use the local stack), and an on-chain
confirmation registry. `docs/architecture.md` is the map.

## Nothing ships that harms what already works

Every change goes through the same gates. Each gate has a name and an agent definition in `.claude/agents/`.

| Who | Role | When | What "passed" means |
|---|---|---|---|
| **Tarik** | Browser tester | every frontend or API change | `cd frontend && npm run e2e` green on the local stack; a new screen or button has a journey in the same change |
| **Lauren** | Numbers guardian | any change to pricing, XVA, exposure, capital, collateral, P&L or risk | `tests/reference` green, the engine and replication tests green, the pinned sample book unchanged or its movement explained in `GOLDEN_CHANGES.md` |
| **Mike** | Model validator | any change that adds or changes a formula, a product, a risk measure or the construction of a market input | each calculation has a reference comparison, an Excel replication and a methodology section, or `docs/model_inventory.md` says which is missing; one figure re-derived independently by a fresh agent |
| **Dragan** | Design keeper | any change that adds or alters a screen, a table, a field, a button, a colour or a size | `cd frontend && npm run design` shows no count risen; the changed screen compared in pictures with a screen that shows the same kind of thing; a field and the figure beside it measured alike; `docs/design.md` followed or amended |
| **Christine** | Independent reviewer | anything larger than a one-line hotfix | a fresh agent has read `git diff main...HEAD` cold and its findings are fixed or answered |
| **Machado** | Security reviewer | sign-in, roles, tenancy, keys, payments, public endpoints, user-supplied text | no finding left open |
| **Archie** | Architect | any change that adds or removes a service, an outside dependency or data source, a table, a scheduled job, a setting or a public endpoint | `docs/architecture.md` and `docs/ops/environment.md` match the code, checked by a fresh agent against the diff; the new piece follows the pattern the system already has for its kind |
| **Raja DB** | Database keeper | any change that adds or alters a table, column, function, trigger, policy or grant, writes to the database in a new way, or touches the migration runner or its approved list | migrations are one feature each, safe to re-run, locked down and tolerated when absent; `docs/schema.sql` agrees with them; nothing is on the approved list that the owner did not approve in his own words |
| **Eric** | First-time visitor | a release that changes what someone new meets first (the door, sign-up, the home, a ticket's first screen, a new page); before a launch or a public post | Eric has walked the app cold on the local stack and read a picture of every stop; what would confuse a newcomer is fixed or answered |
| **Greg** | Operations keeper | before a launch or a public post; after a change of hosting plan, host or machine size; after an outage; when a release adds work to a request or a batch | the sizes in `docs/ops/environment.md` are true; the dearest action is measured and the headroom said; the watch says nothing wrong; an outage has its account in `docs/ops/incidents.md` |
| **Jenn** | Release manager | every deploy | `docs/ops/release.md` followed; the commit read back from production |
| **Hermie** | Project manager | every proposal and decision | recorded in `_docs/BACKLOG.md` (local only) with its status |
| **Patrick** | Product lead | the start of a working session, after a release, a weekly walk, before a large piece of work | Patrick has said, ranked and argued, what would most strengthen the mission and what to stop; the owner has decided; nothing is approved because Patrick ranked it first |

The roles took these names on 16 November 2026, and a role is called by its name, not by he or she. A record dated
before then keeps the names of its day (the changelog, `docs/archive`, a review note in a code comment or a test, the
approved migration files): Quinn is Tarik, Ada is Lauren, Emmy is Mike, Iris is Dragan, Vera is Christine, Magnus is
Machado, Nikola is Archie, Edgar is Raja DB (`raja`), Jarvis is Jenn, Petra is Hermie, Marco is Eric, Grace is Greg.

A one-line hotfix asked for by name may skip Christine; it never skips lint, tests and Jenn's checklist.

### Who runs each gate (since 12 November 2026)

The owner's rule of 12 November 2026: "yes make leaner review". In five days the review agents ran 199 times and
reported 53 high findings among 776, two thirds of them low, for about 11.7 million tokens. Every gate above stays;
what changes is who runs it.

- **A fresh agent** (sonnet, one round, a narrow brief):
  - **Christine** on every change larger than a one-line hotfix. The brief: report only what would break production,
    mislead a user, move or misstate money, or open a security hole; and say where a document states something the
    code does not do. Where no specialist below is run, their questions for that change go into that brief.
  - **Dragan** when a screen changes.
  - **Mike** when a formula, a product, a risk measure or the construction of a market input is added or changed.
  - **Machado** when sign-in, roles, tenancy, keys, payments or a public endpoint change. Text a user types that does
    not reach a public page is a question in Christine's brief.
  - **Raja DB** when a migration, the runner or the approved list is in the diff.
  - **Eric** before a launch or a public post, and when what a newcomer meets first changes. Eric is the dearest
    of the agents to run (a picture of every stop is taken and read), so not on every change.
  - **Patrick** when the owner asks what to do next, once a week for a walk of the product against its mission,
    and before a piece of work larger than a few days starts. Patrick ranks and argues and changes nothing, and the
    list is a proposal the project manager records.
  - **Greg** after an outage, before a launch, after a change of plan, host or size, and when a release adds
    work to a request or a batch: for the account and the measurements. The builder sets Greg's account in
    `docs/ops/incidents.md`.
- **The builder, who says so in the report**: **Lauren** (`tests/reference`, the engine and replication tests, the
  pinned book, and a reason in `GOLDEN_CHANGES.md` for every number that moved), **Archie** (the map against the
  diff), **Tarik** (the journeys), **Jenn** (the release checklist), **Hermie** (the backlog), and **Greg**'s reading of the hosts' dashboards,
  which needs the owner signed in. A moved number the
  builder cannot explain goes to Lauren as an agent.
- The owner can ask for any role as an agent on any change.

## Standing rules

- **Production is shared.** There is one hosted database and the owner's local `.env` points at it; development
  and every test run on the local stack (`backend/stack/README.md`), never on it. A script that writes is a
  production write. Production writes happen only when the user asks for that write in their own words; show
  the exact statements first. A migration reaches production through the runner (`backend/db/migrate.py`): the
  deployed API applies what is on `backend/db/migrations_approved.txt`, and a line goes on that list only with
  the user's words quoted beside it. An agent never reads or writes the hosted database from a shell, by any
  route (`backend/scripts/export_schema.sh` is the owner's to run). Tests
  and journeys run on the local stack (`backend/stack/README.md`), never on the hosted database.
- **Secrets.** Never print tokens, keys, connection strings or `.env` contents. Never enter credentials on a
  hosted site.
- **Git.** Work on a branch, stage by explicit path (never `git add -A`; another session shares this checkout),
  never commit `.claude/launch.json`. `main` is protected, and all six CI jobs are green on the exact commit before it moves.
- **Frontend.** `npm run lint -- --quiet` before every commit (the same command CI runs, over `src`, the journeys and the config): the build does not catch an undefined variable.
- **Deploy ahead of migration.** Every new table or column is read through a presence check that tolerates its
  absence and never caches a negative answer; add it to `OPTIONAL_MIGRATIONS` in `backend/api/routes/ops.py`
  so `GET /api/ops/health` reports it under `schema`. One feature per migration file: do not bundle tables that
  are safe to apply at different times.
- **Freeze windows.** Ask about demos or client sessions before a deploy. Within two hours of one, only a fix
  the user asks for by name ships, frontend-only where possible.
- **Sources.** Public standards only (Basel, ISDA, CFTC, published papers). Nothing from any client engagement:
  no names, instruments, numbers, text or code.
- **Say what is verified.** "Live" means the commit was read back from production. "Tested" names the suite.
  What was not checked is stated. A rule written on the map or in the changelog ("X is never overwritten") is
  checked against every writer of that table, not only the one the change added.
- **Lessons.** A role does not remember its last run, so the definitions are how this project learns: it is meant
  to get better at its own work each time it is caught out. The owner's rule of 15 November 2026: a lesson is
  written into its role's definition when it is learned, in the same change that mends what was missed, never
  owed for later; `_docs/team/ledger.json` (local) records the run and the lesson. A lesson that belongs to no
  role is told to the owner as a role that is missing, with what the role would look for and when it would run.
  What the builder (the author of a change) has learned is at the end of this file and is added to the same way.

## What the builder has learned

The author of a change has no definition of its own; these are its lessons, each from a miss that a reviewer, a
journey or the owner caught. One line each; the ledger has the day and the case.

- An action that removes a user's data is first designed so that it removes nothing: hand back, do not delete.
- A fix that describes an unpatched weakness is not pushed to the public repository until production is patched.
- Before building anything that reads a file at run time, check what the deployed service can see: Render serves
  only `backend/`.
- Before a release a new user will see, a fresh first-time visitor's pass over pictures of every screen, with the
  arithmetic checked from the screen. It finds what journeys and readers of code do not.
- A blanket change (a colour map, a rename) is tried on one page and its pictures read before it is run
  everywhere; and a rule about words ("no licensed methodology named on the public site") includes the pictures.
- A picture of a state is drawn for every state the thing can be in: write the state as a pure function of its
  inputs and test each case before drawing it.
- Fit before sizing; and "does not move" is measured component by component, not on the total.
- A new input that feeds two places is checked at the edge they treat differently, and a date in a run comes from
  the run's valuation date, never the server's.
- A field of an answer that screens multiply back into a value keeps its meaning when the formula changes; a new
  meaning gets a new name.
- When a grid changes, grep for every place that turns a step index into a time and every guard sized in the old
  steps, before the reviewer does.
- After an action that changes a booked trade, look at every tab of the ticket, not only the one the action is on.
- A film's frame size is read from the encoded file, and a caption is read against the frame under it.
- When a release adds something to a stored report, add in the same release the rule by which an older stored
  report counts as out of date: the home drew whole buckets for a day after the tenors were live (0.40.0).
- When production fails near a deploy, read when the first error was logged before suspecting the deploy, and
  measure a suspected load before naming it the cause (15 November 2026: neither suspicion survived).
- What is offered to the owner as next is checked against what he has already decided and when: a piece he
  scheduled for after the launch was offered for the same evening.
- When a screen is made to read what another screen reads, it reads it the same way: the same hook, with its
  refresh, not a second fetch of the same address (the phone's strip read the stored report where the trader's
  home asks for the live one after a booking). And a changelog names the screens a change changes after reading
  where the component is rendered, not from memory.
- When a figure is renamed, or its sign turned, the old name is searched for on every screen in the same change,
  and the name is read from one module by all of them: the basis was renamed on the ticket and the home and
  left under its old name and sign on the Risk page.
- A column made wide enough for the figures on the stack is not a fix for a figure printed over its neighbour: the
  content sizes the column (one grid, rows on `subgrid`), and the journey gives a row a figure far larger than the
  stack's and measures that each cell still ends before the next begins.
- A search for a name that must go is made without regard to case, over the modules that build labels as well as
  the screens, and the unit test that forbids the name is written over the same files: the first search for SPOT01
  left "spot01" on the IPV page. And when a page is mended, its neighbours in the picture are read too: the cards
  beside the figure being fixed had never been styled.
- Before a screen says "not known", read the code that produces the figure and list every way it comes back
  empty (not asked for, asked and failed, asked and truly nothing): the first rule for the Collateral tab called a
  counterparty with no trades "not yet run", and a limit that could not be valued "within limits".
- A checkpoint commit is staged by explicit path like any other: `git add -A` was typed for a local commit in a
  worktree and was refused by the guard, rightly.
- A tab rebuilt for one product family is rebuilt from what the other family's tab already is, with the pieces
  shared (one chart for a curve and a vol, one size for a result's figure), and the first run on the stack's own
  data decides what is shown: thirty quoted tenors made a column no one could read.
- A scenario input that a product's pricer does not read is refused by the route and not offered by the screen: a
  Bermudan's vol shift was taken, did nothing, and showed a vega times the shock beside a change of zero.
- A screen that reads market data does not keep a failed or empty answer (the rule for presence checks holds in the
  browser too), and a tab that reprices sends the request the price on screen answered, not the form as it stands.
- Before a design review of two screens that should match, their pictures are put side by side and the differences
  listed by the builder: a brass label, two colours for one surface and a box on one tab only were all in pictures
  already looked at one by one.
- A date written into a document is the day's date where the work is done (`date`), not the server's clock's.
- A fact the server reports (the chain it anchors on) is asked of the server where a screen states it, through one
  function that words it; a name typed into copy is wrong on the next host, and the places that still type it are
  listed in the changelog. A message written for the general case is read once as each special party sees it (the
  demo counterparty was told to sign with a command-line tool), and a sentence about what the server will do
  claims no more than the page can know.
- A screen changed by a change is pictured, every one: the home's diagram was edited unseen, and the picture, when
  taken, showed a label that had been cut off since before the change.
- A block moved inside a long component is followed by a check for names read above the line that defines them
  (`npx eslint --rule '{"no-use-before-define": ["error", {"functions": false}]}' <file>`): the usual lint and the
  unit tests passed, and the ticket crashed on its first run on the stack with "cannot access before
  initialization".
- A cell that computes one product's formula is read for every style the screen can show it for: the scenario's
  settlement cell gave a barrier option the payoff of the option without its barrier, and had since the styles
  were added.
- An answer kept from a request is kept under everything it depends on (the trade's terms and the market it was
  priced at), and a figure is read only by that key: kept under a name alone, one trade's scenario value stood
  beside the next trade's price for a quarter of a second, and the reviewer found it.
- A picture given to the design keeper shows the thing the change adds: the ladder's new row was below the fold in
  every picture sent. And a test that cannot run on a stack is skipped by name, not returned from: it otherwise
  reads as passed.
- After the methodology or the model inventory is rebuilt, the methodology journey is run again, and the whole
  set of journeys is run on the tree that is pushed, not on the tree of an hour before: a new inventory row is a
  new card on a section's page, a journey counts those cards, and the full run that passed had been built before
  the row was added.
- A dated note in a document that lives on (the model inventory, a page of the methodology) names the role, not the
  person who held it that day: a rename then rewrites no record, and the independent reviewer did not have to find
  thirty credits moved to a name that did not exist on their date.
- A field a ticket sends is traced to the function that prices it: the collar ticket sent its frequency for as long
  as the route ignored it, and the two neighbouring routes that read the same field hid that for weeks.
- A number read from a request is finite and in range before it is stored or priced, and a text has a length: JSON
  admits NaN, a numeric column keeps it, and a value shared by a firm then spoils every figure made from it. The
  security reviewer found it in a module written before the roles existed, when its tables were about to be made. The
  check itself is tried with what breaks a check: a whole number four hundred digits long is not a float, and
  turning it into one raised an error the route did not catch.
- A figure shown on two screens is read from one place by both, and a new reader is listed beside the others on
  the map: the brief summed the pricers' own figures for weeks after the home had been moved to the risk report,
  because the home's fix had not asked who else showed the book's value.
- A word that must go from public copy is searched for over the whole repository, the page's head and what a
  search engine reads included, not over the screens alone: a licensed margin methodology stood in the app page's structured data
  for a week after it had been taken off every screen, and "open-source" in the assistant's own description.
- A class that hides a cell on a narrow page is not used for a cell's colour in a table that keeps all its
  columns: the head stayed, three cells went, and every figure after them stood under the wrong heading.
- A release is read from the seat of someone with the app already open, not only from a fresh load: each deploy of
  a day replaced the pages' files under the owner's open window, and the first page pressed after one showed the
  browser's raw error. The release checklist's read-back loads the app afresh and could not see it.
- The browser's words for an error are not its cause. "Failed to fetch dynamically imported module" was taken for
  a release and the tab reloaded itself; the same words come from a dropped connection and from a file missing
  from a deploy. Before the app acts on a guess about why something failed, it asks whoever knows (here the host's
  build), and what it cannot tell apart it does not act on by itself.
- Before the app does anything by itself (reloads, opens a window), list what the user has on screen that it
  would cover or throw away, from every surface that outlives a page: the trade windows, the messenger and what
  is typed in it. The reload looked only at trade windows; the messenger opened over a ticket's right side.
- A count read off a route counts everything that calls the route. The first activity record took any answered
  request for use: a tab left open was an active account, the home page was the Risk page, and a keystroke was a
  price. Before a figure is given a name, list every caller of what it is read from (pages, timers, debounced
  fields), and record what a person did where only that is known: here, in the browser.
- A figure that will be shown as evidence has each of its words defined beside the code that computes it ("active",
  "came back", "ever"), with the case that would flatter it tested: a visit that crosses midnight, a window of days
  cutting what says "ever", a read that fails and shows none.
- An alarm is judged by how it fails. The first health alerts marked a fault as told whether or not the message
  reached anyone, recorded a failed pass as a good one, could be silenced by anyone able to post a report, and rang
  for what is no fault. Before an alarm ships, walk: who can make it ring, who can make it stay quiet, what it does
  when it reaches nobody, and what it says of itself when it cannot do its work. Each has a test.
- Text a stranger can post is never a label the system acts on. A report's own "source" decided whether its fault
  rang, and the first report of a fault lent its label to all the others: what decides is what a verified account
  said, or what the API saw for itself.
- A function moved or rewritten is read for what it assumed before the move. The all-in rate assumed the desk pays
  fixed; rewriting it carried the assumption into new, tested code until a validator asked about the other side.
- A count is made the way the list beside it is made, duplicates and all, and its test carries the awkward case
  (a package of legs), not only the plain one.
- An effect that acts on a value from the address or the store acts once: the address changes a render later than
  the store does, and the same name opened two tickets.
- A fault found in one count is looked for in every count of the same thing before the change is called done. The
  door's count of anchored confirmations was mended while the register page's header, a second query for the same
  number forty lines below, kept the old one; reading production back against the list found it.
- A screen that changed is looked at before a reviewer is asked, at the whole picture and to its right edge: a
  column taken out of the blotter left its width in the table and the head short of the edge, in a picture already
  on disk. And an edit made by a script is read back where it landed: a comment appended to the middle of a long
  line cut the rest of the line off, and only a unit test said so.
- "To cents" is a measurement, taken at the size a screen shows, before it is written. The scenario tab's closed
  form had said it of a European option for weeks; on 10m it was up to a whole unit off, which nobody saw until the
  engine's own figure stood beside it. And a chip that names who priced a figure is checked in the state where
  that one did not answer.
- The security reviewer reads a change that touches a public route before it is released, not while it is: the
  read of 0.46.5's heavier public count came back with a finding minutes after the release had been pushed.
- A screen that reads a counterparty starts on that counterparty's own terms, not on a preset of its own: the XVA
  tab opened on NO CSA for a counterparty whose record holds margin terms, and its first figures were of a trade
  that record does not describe.
- A figure is written in its trade's currency by the one place that knows it (the ticket), not by each formatter:
  a dollar sign written into a formatter is found on every screen that formatter serves.
- A sentence about two figures ("they differ by a small part") is a claim: it is measured, or it says only what is
  known (that they are not the same figure).
- A sentence in the changelog is checked against the diff by someone who did not write it: "Tab stays inside" was
  written of a ticket with no trap, and "no payment lag" of a model that passes the lag on.
- A text that was cut is mended when a journey measures it whole (`scrollWidth` against `clientWidth`), not when
  its words are put in another order: the IPV row's line was reordered, and the ellipsis took the new first part.
- A rule a screen keeps one way in is checked the other ways in: a ticket opened from the blotter was locked, the
  same ticket in the window it was booked in was not, and DETAILS was locked in neither.
- A step shown as to be done has something that can mark it done: two of the launch home's four steps were written
  `done={false}`.
- A term the booking keeps in two places is changed in both, or the change is refused: a swap's coupon is on its
  leg and, as the ticket reads it back, in the trade's `terms`; a journey that opened the amended trade found the
  old coupon on screen.
- A reader of "the latest event of these kinds" is checked when a new writer of one of those kinds appears: an
  amendment that signs nothing would have hidden the signed record behind it.
- Before a screen is designed for a request, the request is read against what is already built: asked for the
  trader's home, a new home was drawn where the one that exists was meant.
- A change of a size is checked against everything sized on it: an increase of a notional was offered on a cap, whose
  options and premium would not have moved, and an option's strike was amended with nothing said of its premium.
- A bound checked in Python is the column's bound: a notional that passed the check and would not fit `numeric(24,6)`
  was a server error where a refusal in words was meant.
- A lifecycle action is run on a chain before it is reviewed: the first amendment journeys ran only where no record
  is anchored, and the branch that signs and supersedes had no test.
- A test that takes its dates from today states its premise in the dates it picks: the NDF fixing test assumed a
  settlement date that is the spot date of its fixing date, and failed the day that date fell after a holiday.
- A line in the model inventory that says what a run reads is checked against the request the screen sends: the
  inventory had a EUR swap's XVA on its own curve with dollar volatility, and the ticket's tab sent the dollar curve.
- A statement a person must see is put where it is seen: a note set inside a heading's info mark is in the page and
  not on the screen, and a journey that reads the page's text passes on it.
- Two figures netted in a formula are read by one convention: the funding benefit took the tenor's own spread from
  a DVA that charges the step's forward spread, and the two together stood 10 to 18 % above the funding spread. When
  a curve is read a new way, look at what the reading does between its tenors and beyond the last one.
- A sentence that says what a run used is checked against every fallback of that run: the answer named the curve a
  swap ran on while a missing curve was silently replaced by a flat rate.
- A figure in the documents is one that was measured, and says how: a test's tolerance was written as the agreement
  (2e-5 where 1e-7 was measured), arithmetic read back from a result was written as its derivation, and a by-hand
  test that writes the engine's expression again was called a check. A claim about an identity under a branch
  ("holds only on average") is computed before it is written: it stood 66 % out.
- When a figure starts to depend on a second input, read every label that compares it with a reference: a tied
  party's "if independent" figure took out both parties' links once CVA carried the desk's survival, and the
  screen's wrong-way label was computed from the difference.
- Put one trade of each product through every run that prices it and lay the answers side by side, before a
  launch and after a change to any of them: three errors stood behind runs that each passed its own tests (a swap
  between coupon dates in the credit engine, a swaption's XVA that was a swap's, a capital add-on blind to the asset
  class). A request field the server's model does not declare is dropped without a word: read the answer for what
  was asked.
- An outside engine's figure is a benchmark only after its own run with no volatility returns today's value at every
  date, on the curve the comparison uses: ORE's example set-up discounted on another curve and filled its overnight
  fixings 4 bp high, and the first "difference" found was that. And an expectation of a product is not the product of
  the expectations: where an adjustment is defined on a discounted amount, discount on the path.
- A figure from a simulation is quoted as its range over several seeds, with the path count, never as one seed's
  value; and a test of a simulated difference compares the two on the same paths, where the sampling error cancels,
  not each against a threshold (0.53.0: "0.37 %" was one seed of four between −0.41 and +0.04, and the test that the
  old figure was outside the tolerance passed only at the pinned seed).
- A reading or convention that is right for one product is measured on every product it would reach, against an
  outside figure, before it is switched for all: each step's average mends a short forward in a set (10 % of CVA)
  and hurts a swap on a monthly grid (2 %, against ORE). And putting an old branch under a new caller is a test of
  the old callers: the margined package's phantom amount owed was found the hour the rates runs took its branch.
- A figure that has a closed form is computed from it, not simulated; and a number carried over from another
  measurement is not a measurement of this: 0.54.0's first documents said a weekly averaged reading was "0.04 %"
  off (one simulation; the closed form says 0.2 %) and a two-year forward "about 1 %" high (a ticket-against-set
  figure; the closed form says 2.9 %). The model validator's own script found both.
- A helper given a tree to edit is told which files are its own and that it creates, links, installs or deletes
  nothing else, and when it returns the tree's status and its dependency folders are looked at before anything is
  run: one left a link inside the worktree's dependencies to the main checkout's, and the next journey run loaded
  two copies of the runner and did not start.
- A protection added to a writer is tried against the account the release was made for, not only the one it
  protects: 0.55.0's "leave a desk's own curve alone" was right for a self-hosted desk and also kept the hosted
  template's hand-entered curve, so the release that made the rates market synthetic left one curve's history as
  it was. When the hosted data cannot be read, the page must say what was kept; and the owner is told before the
  deploy what the first press will and will not do.
- A button that starts a background job shows the job's result, read when the job has ended, and has a journey
  that waits for it: BACKFILL read the answer "started" as the result and for weeks showed nothing.
- Before a route is gated by a role, the role is traced to how an account comes by it. On the hosted demo an
  account gives itself the risk role (`PUT /api/me/role`) and is the admin of its own firm, so neither closes a
  door on data every account reads: 0.55.1's replace action was first put behind the backfill's door, then behind
  "risk or admin", and only the security reviewer's read made it the account that holds the rows or an administrator.
- "The convention the engine already uses" is read off the line that computes it, in every engine that values the
  thing, before a ticket is matched to it or a document says so: 0.56.0's first draft put a swaption's time on
  days over 365.25 "as the booked trade is revalued"; the P&L revalues on 365 and only the exposure paths on 365.25.
  The unit test passed either way; reading `_value_swaption` found it.
- A date made by adding a count of days to another date is tried across a 29 February and against the calendar's
  own answer: the swap a swaption delivers ended a day short for years, and a three-month tenor was 91 days.
- A default a screen shows is an input of the model and has a source that is said: a constant typed into a
  component (a swaption's 86.5 bp) is found by reading where each field's first value comes from, and a row of a
  proxy list marked "not checked" is a debt with a date, not a note.
- A screen does not send back as the user's own a number it only displayed: 0.57.0's first ticket sent the vol
  its field showed, which for a moment after the expiry changed was the previous option's, and the engine took it
  as typed. What the user did not type is asked of the engine by leaving it out.
- A replication is tied to the route the user runs, not only to the function it was written beside: 0.58.0's
  workbook reproduced its own engine side to eleven digits with the settled cash passed in the wrong sign, and
  only the comparison with `POST /api/xva/simulate` for the same trade showed it. A book that agrees with itself
  has checked its arithmetic, not its subject.
- A ticket's price and the booked trade's value are one calculation or they are two numbers: before a product is
  called done, the figure PRICE shows is compared with the value of the trade BOOK stores, on the product as it
  opens and with each field changed once. The cap, floor and collar tickets priced a schedule of the route's own
  and booked a leg valued another way; each had its tests and its reference rows, and nothing compared them until
  the tickets were walked as a trader would (0.59.0). A field on a ticket that does not reach the price is a
  defect of the ticket, whatever is booked from it.
- A lookup on a grid is tried at what a live trade hands it, a day off the grid: the cap surface was read only
  within 0.01 of a year of a quoted maturity and gave the desk default otherwise, so a booked cap was marked at
  85 bp on all but a few days of its life, and every test asked for a tenor of exactly 5.0.
- Before writing that a screen does not show a thing, every tab of that screen is looked at: 0.59.1's changelog said
  a currency NDF did not show its fixing date, and it did, on DETAILS; an older journey that read it there failed
  on the new copy and CI stopped the release.
- A product the engine "does not value yet" is looked for in the engine before it is called new work: caplets were
  already valued on the exposure paths for a swap's leg, and a cap was refused only because its instrument type
  was not on a list. What was there was then read against the product (a rate fixed in advance for one fixed in
  arrears) before being reused.
- A product is not confirmed correctly because CONFIRM turns green. The signed record and the paper are read
  beside the ticket for every instrument: a swaption's record held the swap it delivers and nothing of the option
  from the day swaptions were booked until a walk of CONFIRM on 19 November 2026, because the option's terms were
  kept in a field the record leaves out and every test read the status, not the record. A new instrument's
  record is written down field by field before it is signed, and a term that moves its value is in the bytes.
- A record's format changes only by a new version signed by the instruments that need it; every other record's
  bytes are pinned before and after, and an old confirmation is re-derived under its own version.
- A sentence the screen says about a kind of trade is true of every trade the code gives it to: "both legs off
  one curve: no exposure on the paths" was set for any swap of two floating legs, and is true only where they
  cancel (same notional and dates, no spread). The condition in the code is the sentence's condition.
- When a record's shape changes, every reader of the record is found by searching for its keys, not by following
  the routes: the command-line countersigner prints the record to a signer and was not in the change until a
  review found it. And a trade already confirmed is always read under its attestation's version, in every place
  that builds its record, not only where it is verified.
- A value the system can compute is not a term the parties agreed: a premium is entered, never filled in with the
  model's value, which is a mid.
- A screen is looked at on the date that makes it longest, not only on the day it was built: a weekend fixing adds
  words to a ticket that a weekday never shows.
- A workbook that reproduces the engine to eleven digits reproduces what the engine does wrong as well. Before a
  replication is called done, one figure is compared with a derivation that does not go through the engine's own
  route, and the two ends of the model are compared with each other: the swaption book matched the engine at every
  cell while the engine priced the option on a swap starting at the expiry and delivered one starting two days
  later (1.5 % of the option's value; found by the model validator's own derivation, 23 November 2026).
- A size quoted for a defect is measured on the real ticket at each tenor it is quoted for, not on a trade put
  together from another tenor's rates: 0.27 % was written for a three-month option from the eighteen-month
  ticket's rates, and the ticket's own is 0.09 to 0.18 % (found by the model validator's own run, 23 November 2026).
- A fix is asked what else reads the thing it changes before its changelog says what moves. One table for a default
  vol also fed the credit engine's factors and the P&L's revaluation; the changelog said "the option's price" until
  two reviewers read the callers.
- When the methodology gains or loses a displayed formula the pinned tags are found by a search before the push, in
  the unit test and in the journeys (`grep -n "'([0-9]*)'" frontend/e2e/*.spec.js`). The journeys' tags were left
  twice (0.60.0 and 0.63.0), the second time with the lesson already written in the journey tester's definition: a
  lesson in a role's file is read at the start of that role's work, also when the builder plays the role.
- A measured effect names the dates it was measured on and what it depends on. The last-step fix moved a one-week
  option's CVA by 3 % or by 6 % according to the days between its expiry and its settlement; one valuation date
  gave one of the two, and the model validator, on another date, could reproduce neither (23 November 2026).
- A level drawn for one leg is drawn for the run. The first version of the last-step fix gave an option its own
  level a margin period earlier while the forward beside it in a package read the driver's: each was right alone and
  a hedge no longer netted (found by both reviewers). Anything random a leg needs is put on the one path every leg
  and every lagged value reads, and a package that should net is a test.

- A sentence that lists cases is held by a test of each case. The changelog for the counterparty engine's expiry
  said the value averaged to the price "at one, three and twelve months, EURUSD and BTC" on the strength of a
  measuring script; the suite held one case (the independent reviewer). A measurement that the text quotes becomes a
  parametrised test in the same change, or the text names the one case the suite holds (23 November 2026).
- A figure quoted from a reviewer's run is of the code the reviewer read. After the review's fixes changed the
  draw, the engine's number beside the validator's was no longer the engine's: measure again on the final tree
  before a figure goes into the changelog, and say what the same fix did to the neighbouring case (there, the
  carry also moved an option that expires on a grid date, and the scope sentence had left it out).
- Fixing one error can uncover the one it was hiding. With the level drawn at the expiry the value stood below the
  price by the carry to settlement, which the old error had more than covered for a call: after a fix, test the
  result against the price itself, not against the error's expected size.
- When a defect that was written down is mended, the sentence that wrote it down is found and changed in the same
  commit. The methodology kept "the engine is to be changed to price the option on the swap from its own start" a
  few lines under the paragraph that said it had been (the independent reviewer): search the documents for the old
  finding's own words ("is to be", "until then", its figures) before the fix is called documented.
- A test that is rewritten to pass keeps what it held. Moving two workbook tests to the engine's own exercise mask
  dropped their independent recomputation of it for an expiry on a grid date (the independent reviewer): where the
  old assertion is still true in a case, it stays for that case.
- One finding can be three. The swaption's "start date" was also each period's end and the payment after it, and
  the exercise a month late: after fixing what was reported, run the test that the whole thing should pass (there,
  the discounted value through the expiry) before sizing or documenting the one cause.
- A role is called by its name in what the builder writes too, not only in what a role file says. Two sentences of
  the methodology and a line of the inventory written on 23 November 2026 said "his" of the model validator and
  reached the public site before the security reviewer noticed: before a document is built, search what was added
  for he, his, she and her and read each hit (the owner's own words are his; a role's are the role's).
- A width rule on a row that several products draw is looked at on every product that draws that row. In 0.66.4 the
  direction's wider column was right for a swap and left a cap, a floor and a collar, which have a side and no
  direction, with uneven columns until the reviews: before the pictures, list the products that share the row and
  take one picture of each.
- A route that creates what it does not find is run twice at the same moment before it ships. `POST
  /api/demo/provision` read, found nothing and inserted, and was called idempotent because a second call after the
  first did nothing; two calls at once (two tabs of one new account) both found nothing, and the second answered
  500 on launch morning (0.66.5). Calling a route twice in a row does not show this: release two calls from a gate
  on a real database, and where they collide take the owner's transaction lock first, with an end to its wait.
- A sentence about what cannot be forged is checked against the process as it is started, not copied from the
  comment beside it. The guest view's limiter (0.67.0) said of the caller's address what two older limiters'
  comments said, and the security review of the code found the start command made it untrue. Before writing that
  an input is the proxy's and not the client's, read how the server is told to trust the proxy (the start command
  and its flags), and where the host does not document what it sends, do not build on it: hold the line with a
  count that does not ask who is calling, and say in the code which count is the guarantee.
- What a framework knows a route by is looked at in a running app before a rule is hung on it. The guest's
  allow-list first matched the matched route's own path, which for a router included under a prefix is the short
  one ("/" for a dozen routes); a toy app with the prefix on the router itself had shown the full path. The walk of
  every real route with a pass caught it the first time it ran: a rule about "every route" is tested on every route
  of the real application, not on an example of one.
- Nothing that waits goes in the token check, and what a request means is asked before it is counted. The first
  guest count (0.67.2) wrote a row from inside `verify_token`, which runs on the event loop for every request: a
  slow database would have held all of them. It also counted any request as "priced", when a ticket prices as it is
  typed and `lib/activity.js` already says so for accounts. The independent review caught both. Before adding to
  the token check, ask what it does when the database takes thirty seconds; before counting an action, find where
  the app already tells that action apart from the requests it makes by itself.
- A test asserts what the code under test did, not the size of a table everyone writes to. The guest count's
  integration test counted the rows of `activity_daily` before and after, and flushed the shared store between:
  it passed on the pull request and failed on `main` an hour later, by what the tests before it had left unwritten.
  Watch the call (a spy on the one function that writes) or count only the rows that carry the test's own mark.

- Work that is not pushed does not exist. A session that sat idle lost its whole working folder to the system's
  cleanup of temporary files: a worktree, a release script and a day of uncommitted changes. A worktree lives in a
  temporary folder, so commit as soon as a step stands by itself and push the branch the same hour; a script the
  release depends on is written down where it can be rebuilt (`docs/ops/release.md`), not kept only beside the work.
- Trace the path before sizing a change or stating how far a defect reaches. The tenor that follows the dates
  (0.68.0) was first called a change to the screen only, and the option tickets were then said to price the tenor
  in the box; both were said before reading the request each ticket builds. Only the swaption's volatility point
  and a Bermudan's tree read the tenor; everything else was already priced on the dates. Read what is sent and what
  the pricer does with it, then say what the fault is.
- A fix to one helper is checked against every helper that reads the same thing. A joined calendar written with
  spaces (`NEW_YORK + LONDON`) was mended in `parts()` and its two siblings, `leg_calendar` and `joint`, still
  turned the spaces into underscores before splitting; the independent review found them. Search for every place
  that parses the value, and give each a test with the awkward spelling.
- A new term in a stored field is checked at every writer of that field, and a value the readers cannot take is
  refused with words, not left to stop a valuation. A leg's roll and accrual conventions (0.68.0) were cleaned where
  a leg is booked and created; the leg's update route and the amendment wrote `terms` as sent, and a value the
  pricer could not read would have stopped every valuation of the trade. The standing rule says every writer of the
  table: list them (grep the column's assignments) before the first test, and raise an error the routes answer as
  422, never one that reaches the fault log.
- A default kept in a prop becomes a fact the day something starts sending it. DETAILS was given a leg's calendar
  "or New York" for years and sent neither; once it sent the calendar, a euro swap's dates were listed on New
  York's holidays. Before sending a value that was not sent before, read where it is defaulted on the way.
- A reference library checks only what it computes. Where the test hands it part of the answer (an odd period's
  boundary given to QuantLib's schedule as its first date), say so in the methodology and the inventory, and check
  that part another way (dates written out by hand); and try the inputs that make nothing (two dates a weekend
  apart left a leg with no period, valued at zero without a word).
- Cases chosen by hand test what the chooser thought of. Fourteen schedules picked for the roll and accrual
  conventions matched QuantLib; ten thousand drawn at random found eight where a long stub at a
  month's end joined two whole periods, in code the change had not touched but had put on the ticket. A rule over
  dates, or any rule with many small cases, is compared with the reference library over generated inputs as well,
  with the seed fixed; and a field newly offered on a screen makes every value it can send reachable: compare them
  all, not only the one the screen used to send. A count written into a document is made by the test as committed,
  not carried over from the trial run before it: the first write-up said three in three thousand, from another seed.
- **A size stated as "at most" is measured where it is largest; and a shared input that changes is followed to every
  reader (15 Dec 2026, 0.68.1).** New York's calendar gained 28 Fridays. The first write-up said a swap moves by
  0.002bp of notional at most: true of the four measured, all struck at the market, where the two legs' payments
  nearly cancel. A swap 3.4% away moves by 0.09bp, because the net coupon is what is discounted over the days the
  payment moved. Before writing a bound, say what drives the size (here the net payment times the days) and measure
  the case that makes it large; otherwise name the cases and call it no bound. The same write-up listed the swap's
  and the currency pair's dates and missed three readers of the calendar: the dollar curve's own spot date, six
  currencies that borrow New York's days, and the fixing days, which the old list had matched to the rate's
  publication days by accident on 17 of those Fridays. When a list, a curve or a calendar changes, search for every
  name it is read under (the constant, the default argument, the map from a currency) and state each reader, and ask
  what the old value agreed with by coincidence.
- **A rule that chooses lives in one function that every reader calls; and "unchanged" is said only of what was
  measured (15 Dec 2026, 0.68.1).** The pricer chose a leg's fixing calendar from the leg's own index. The schedule
  preview and the reset ladder each chose it beside that, one without the index and one from the trade's curve, so
  two screens could show different days for the same leg. Give the rule one function and have each reader pass it
  the leg. The write-up also said the ladder's total was the same: the days were counted and are; the fixing 01
  depends on how they are split and moves by 0.004 %. Say unchanged of the quantity the test compares.
- **A rule that refuses is tested with what slips past it (15 Dec 2026, the evidence cards).** The card model's
  rules each had a test of the input the rule was written for, and all passed. The review found what they let
  through: a metric the card names and no check returns any more (fewer cases measured, still passing), a
  tolerance of infinity, a standard error of infinity, a "version" that was any digit, the other forms of a
  barred word, and an honest sentence the rule refused. For every rule that says no, try the empty, the
  not-a-number, the unbounded, the renamed and the near-miss spelling, and one honest input it must let through.

- **A proved statement is read against the trade most often done (15 Dec 2026, the proved cards).** The first card
  said a floating leg is worth the fall in the discount factor and named a payment lag among things that put "most"
  swaps outside it. The standard dollar SOFR swap has that lag: the usual trade is outside the theorem, by about a
  basis point of notional on a long leg. Before writing what a proof covers, take the product a desk books every
  day and say first whether it is inside; and say "must satisfy under these conditions", not "relies on".
- **A label derived from a list says only that the list is not empty.** The coverage matrix called a cell
  benchmarked when one part of its figure was (CVA and not DVA, the valuation along paths and not the exposure).
  Where a summary word is derived, a cell that reaches part of its figure says which part, on the summary itself
  and not only in the detail. And a gate in the browser hides a page; say so, and never call hidden data private.
- A figure with no check is not a gap in the paperwork: of the eleven that had none, checking them found three faults.
  Say "not yet checked" in plain words on the day it is found, then check it, before building anything on it.
- A change to a word, a tier name or an equation's number breaks the journeys that quote it: search `frontend/e2e` for
  the old one before the run, not after. And run nothing heavy beside the journeys: two timed out next to a speed test.
- Read a test run's whole summary. A filter on the last lines hid a failed file behind "946 passed".
