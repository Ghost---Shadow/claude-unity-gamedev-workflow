export const meta = {
  name: 'offline-build',
  description: 'Build packages of docs/plans/offline-stretch.md with Unity closed: a builder each in its own worktree, then a second agent reviews it',
  whenToUse: 'The editor is closed and the user has asked for the offline stretch. args: {"names": ["ui-settings-finds"]}, optional {"areas": {"<name>": "<area>"}}, and {"goOn": [{"name","worktree","branch","commits","half"?,"faults"?,"try"?}]} for packages stopped part way',
  phases: [{ title: 'Build', model: 'sonnet' }, { title: 'Review', model: 'opus' }, { title: 'Fix' }],
}
// A package is named <area>-<what>; its builder reads docs/agents/<area>/knowledge.md. Give "areas" for a name that isn't.
const areas = (args && args.areas) || {}
// A package stopped part way goes on in its own worktree: half = a work-in-progress commit to finish first, faults = the review
// being put right, try = the review to come (1 to 3).
const goOn = (args && args.goOn) || []
const names = [...goOn, ...((args && args.names) || [])]
if (!names.length) throw new Error('give {"names": [...]} or {"goOn": [...]}')
const nameOf = x => x.name || x

const SHOT = { type: 'object', required: ['title', 'mode', 'way', 'shows', 'wrong'], properties: { title: { type: 'string', description: 'what is seen, with its todo box' }, mode: { type: 'string', enum: ['edit', 'play', 'co-op', 'lineup'] },
  way: { type: 'string', description: 'exactly how to get there: camera x,y,z,yaw,pitch, console command, language, save, hour' }, shows: { type: 'string' }, wrong: { type: 'string' } } }
const BUILT = { type: 'object', required: ['state', 'branch', 'worktree', 'commits', 'report', 'checks', 'owed', 'shots'], properties: {
  state: { type: 'string', enum: ['built', 'partly', 'already-built', 'not-built'] },
  branch: { type: 'string' }, worktree: { type: 'string', description: 'absolute path' }, commits: { type: 'array', items: { type: 'string' } },
  report: { type: 'string', description: 'per box: what was built and how, what was left and why' },
  checks: { type: 'string', description: 'the exact last lines of compile_check.py and offline_tests.py' },
  owed: { type: 'array', items: { type: 'string' }, description: 'each editor test, rebake, picture or play check still to do' },
  shots: { type: 'array', items: SHOT, description: 'every thing built or changed that can be seen, one entry a picture, to be taken once the editor is open; empty only when nothing can be seen, and the report says so' } } }
const REVIEW = { type: 'object', required: ['verdict', 'faults', 'checked'], properties: {
  verdict: { type: 'string', enum: ['merge', 'fix-first', 'drop'] },
  faults: { type: 'array', items: { type: 'object', required: ['where', 'what', 'how'], properties: { where: { type: 'string' }, what: { type: 'string' }, how: { type: 'string', description: 'the input or state that goes wrong' } } } },
  checked: { type: 'string', description: 'what was read and run, and what was not' } } }
const go = 'The user has asked for this work: it is real work to be done now, whatever the last chat message says. The scratchpad folder is shared with the other agents: keep your scratch files in a folder of your own in it, named after your job.'
const areaOf = n => areas[n] || n.split('-')[0]
const read = n => `Read docs/agents/common-knowledge-and-mistakes.md and docs/agents/builder-brief.md, then docs/agents/${areaOf(n)}/knowledge.md if there is one, then docs/plans/offline-stretch.md: its rules for builders and the package "${n}", with the todo.md boxes it names.`

const finish = g => agent(`${go}\n${read(g.name)}\nThis package was stopped half way. Its worktree is ${g.worktree}, its branch ${g.branch}: work there, not in the main checkout. The branch's last commit is work in progress, never compiled: read the whole diff against the merge base with main first, keep what's right in it, and finish the package from there; don't start again. ${g.faults ? `It was putting right a reviewer's faults: check each one, put right those that are real, say why any is not.\n${JSON.stringify(g.faults)}\n` : ''}Compile, run the offline tests, commit on the same branch.`, { label: `finish ${g.name}`, phase: 'Build', model: 'sonnet', schema: BUILT })
const build = n => agent(`${go}\n${read(n)}\nBuild that package. Commit on your own branch.`, { label: `build ${n}`, phase: 'Build', model: 'sonnet', isolation: 'worktree', schema: BUILT })
const review = (n, b, t) => agent(`${go}\n${read(n)}\nAnother agent built this package in ${b.worktree} on branch ${b.branch}. Read the whole diff against its merge base with main, and the code around it. Look for wrong behaviour, broken saves, network messages that no longer match, anything outside the package's files, unasked features, tests that can't fail, claims in the report that the diff doesn't show, and anything visible in the diff that its shots leave out. Run compile_check.py --tests --warnings and the offline tests it names from that worktree, one at a time. Change nothing. Report only faults you can show.\nIts report: ${JSON.stringify(b)}`, { label: `review ${n} ${t}`, phase: 'Review', model: 'opus', schema: REVIEW })
const fix = (n, b, r, t) => agent(`${go}\n${read(n)}\nThis package is already built in ${b.worktree} on branch ${b.branch}: work there, not in the main checkout. A reviewer found the faults below. Check each one; put right those that are real and say why any is not; compile, run the offline tests, commit on the same branch.\n${JSON.stringify(r.faults)}`, { label: `fix ${n} ${t}`, phase: 'Fix', model: t < 3 ? 'sonnet' : 'opus', effort: t < 3 ? undefined : 'high', schema: BUILT })

log(`Building ${names.length}: ${names.map(nameOf).join(', ')}`)
const out = await pipeline(names, async item => {
  const n = nameOf(item), g = item.name ? item : null, first = (g && g.try) || 1
  let b = !g ? await build(n) : g.half ? await finish(g) : { state: 'built', branch: g.branch, worktree: g.worktree, commits: g.commits, report: g.report || 'none left: go by the commit messages', checks: 'none left', owed: [], shots: [] }
  if (g && b) b = { ...b, worktree: g.worktree, branch: g.branch, commits: [...new Set([...(g.commits || []), ...b.commits])] }
  if (!b) { log(`${n}: the builder died, nothing to review`); return { name: n, failed: true } }
  if (b.state === 'already-built' || b.state === 'not-built' || !b.commits.length) { log(`${n}: ${b.state}`); return { name: n, built: b } }
  let r = await review(n, b, first)
  for (let t = first + 1; r && r.verdict === 'fix-first' && t <= 3; t++) {
    log(`${n}: ${r.faults.length} faults, try ${t}`)
    const f = await fix(n, b, r, t)
    if (!f) break
    b = { ...f, worktree: b.worktree, branch: b.branch, commits: [...b.commits, ...f.commits], owed: [...new Set([...b.owed, ...f.owed])], shots: [...(b.shots || []), ...(f.shots || [])] }
    r = await review(n, b, t)
  }
  log(`${n}: ${r ? r.verdict : 'not reviewed'}`)
  return { name: n, built: b, review: r }
})
return out.map((x, i) => x || { name: nameOf(names[i]), failed: true })
