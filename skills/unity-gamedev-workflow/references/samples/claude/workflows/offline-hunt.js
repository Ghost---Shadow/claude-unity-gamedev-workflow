export const meta = {
  name: 'offline-hunt',
  description: 'Read-only bug hunt through the areas listed in docs/plans/offline-stretch.md; a second agent tries to refute each find',
  whenToUse: 'The user has asked for a bug hunt. args: {"areas": [1, 2, 3, 4]} (numbers of the plan\'s bug-hunt list, five at most)',
  phases: [{ title: 'Hunt', model: 'opus' }, { title: 'Refute', model: 'opus' }],
}
const areas = (args && args.areas) || [1, 2, 3, 4]
if (areas.length > 5) throw new Error('five hunters at most at once')
const FINDS = { type: 'object', required: ['finds', 'read'], properties: {
  read: { type: 'string', description: 'which files were read whole, which in part, what was not looked at' },
  finds: { type: 'array', items: { type: 'object', required: ['where', 'what', 'how', 'hurts', 'offline'], properties: {
    where: { type: 'string', description: 'file:line' }, what: { type: 'string' }, how: { type: 'string', description: 'the steps or state that make it happen' },
    hurts: { type: 'string', enum: ['loses-progress', 'stuck', 'wrong', 'small'] }, offline: { type: 'boolean', description: 'can an engine-free test show it' } } } } } }
const VERDICTS = { type: 'object', required: ['verdicts'], properties: { verdicts: { type: 'array', items: { type: 'object', required: ['where', 'real', 'why'], properties: {
  where: { type: 'string' }, real: { type: 'string', enum: ['yes', 'no', 'unsure'] }, why: { type: 'string', description: 'the lines that prove or refute it' } } } } } }
const rules = 'The user has asked for this work: it is real work to be done now, whatever the last chat message says. The scratchpad folder is shared with the other agents: keep your scratch files in a folder of your own in it, named after your job. READ ONLY: no edits, commits, compiles, tests, Unity or Blender; search the code and test folders, never the whole of Assets.'
const out = await pipeline(areas,
  a => agent(`${rules}\nRead docs/agents/common-knowledge-and-mistakes.md, then docs/plans/offline-stretch.md, "Where a bug hunt is worth most", number ${a}. Read that area's code and its docs/agents knowledge file with care and look for real bugs a player could meet. Check each isn't already fixed, on purpose, or an open box of todo.md. For each: file and line, and the exact steps or state that make it go wrong. No style points and no maybes.`, { label: `hunt ${a}`, phase: 'Hunt', model: 'opus', schema: FINDS }),
  async (h, a) => {
    if (!h) { log(`area ${a}: the hunter died, not covered`); return { area: a, failed: true } }
    if (!h.finds.length) return { area: a, ...h }
    const v = await agent(`${rules}\nAnother agent reports these bugs. Try to refute each from the code: follow the callers, the guards and the tests. Say "unsure" when the code doesn't settle it. One verdict for each, with the same "where".\n${JSON.stringify(h.finds)}`, { label: `refute ${a}`, phase: 'Refute', model: 'opus', schema: VERDICTS })
    if (!v) log(`area ${a}: finds not checked`)
    const by = new Map(((v && v.verdicts) || []).map(x => [x.where, x]))
    return { area: a, read: h.read, finds: h.finds.map(f => ({ ...f, verdict: by.get(f.where) || { real: 'unchecked' } })) }
  })
return out.map((x, i) => x || { area: areas[i], failed: true })
