export const meta = {
  name: 'offline-shots',
  description: 'List every picture that merged work owes (what to see, how to get there, what would be wrong), read by a second agent; for docs/plans/offline-shots.md',
  whenToUse: 'After packages were merged with Unity closed. args: {"groups": [{"names": ["ui-settings-finds"], "commits": ["<merge commit>"]}]}, at most five groups',
  phases: [{ title: 'List', model: 'sonnet' }, { title: 'Check', model: 'opus' }],
}
const groups = args && args.groups
if (!Array.isArray(groups) || !groups.length) throw new Error('give {"groups": [{"names": [...], "commits": [...]}]}')
const SHOTS = { type: 'object', required: ['shots', 'nothing', 'notes'], properties: {
  shots: { type: 'array', items: { type: 'object', required: ['box', 'package', 'title', 'mode', 'why', 'way', 'shows', 'wrong', 'before'], properties: {
    box: { type: 'string', description: 'the todo box id' }, package: { type: 'string' },
    title: { type: 'string', description: 'what is seen, in under 12 plain words' },
    mode: { type: 'string', enum: ['edit', 'play', 'co-op', 'lineup'] },
    why: { type: 'string', description: 'play and co-op only: why an edit-mode picture cannot show it; else empty' },
    way: { type: 'string', description: 'exact steps in order: the scene, the save or flags, the language, the hour, each console command as typed, the camera as x,y,z,yaw,pitch, the moment to take it. Say "way unknown: ..." for a step nobody has a tool for' },
    shows: { type: 'string', description: 'what must be in the picture for it to pass' },
    wrong: { type: 'string', description: 'what it looks like when the change failed or broke something beside it' },
    before: { type: 'string', description: 'the path of an existing picture of the old state, "in the session, before the rebuild", or "none"' } } } },
  nothing: { type: 'array', items: { type: 'object', required: ['package', 'what', 'test'], properties: { package: { type: 'string' }, what: { type: 'string' }, test: { type: 'string', description: 'the test class that shows it instead, or "a play check: ..."' } } }, description: 'each change with nothing to see in a picture' },
  notes: { type: 'string', description: 'steps with no tool, console commands that are missing, things you were unsure of' } } }
const go = 'The user has asked for this work: it is real work to be done now, whatever the last chat message says. Read only: change no file in the repo, run no compile, test, Unity or Blender. Keep scratch files in a folder of your own in the scratchpad.'
const read = g => `The packages ${g.names.join(', ')} were merged with Unity closed, at ${g.commits.join(', ')} (merge commits: \`git show -m --first-parent <commit>\`). Their text is in docs/plans/offline-stretch.md, what they owe in docs/plans/offline-owed.md, their boxes in todo.md. How pictures are taken: docs/human-review/, docs/process/unity-service.md, docs/process/picture-review.md, and the game's own console commands (find the class that reads them; use only commands that are there). Features that are switched off: docs/process/switched-off.md.${g.note ? ' ' + g.note : ''}`
const results = await pipeline(groups,
  g => agent(`${go}\n${read(g)}\nRead each whole diff (not generated docs). List every single thing it built or changed that can be seen on the screen, one entry for one picture: also the old thing beside it that the change could have broken. A later session with Unity open will take them without knowing this code, so the way must be complete. Prefer an edit-mode shot or a lineup scene where that shows it. Put what can't be seen under "nothing" with the test that shows it.`, { label: `list ${g.names.join('+')}`, phase: 'List', model: 'sonnet', schema: SHOTS }),
  (d, g) => d && agent(`${go}\n${read(g)}\nAnother agent made the list below. Check it against the diffs: anything visible left out; a console command, flag, scene, place or file that doesn't exist (grep each one); a camera that would stand in a wall or look away; a picture that couldn't tell success from failure; an entry that is two pictures; an entry for something the diff doesn't change. Return the whole list, corrected and complete, in the same form; in notes say what you changed.\n${JSON.stringify(d)}`, { label: `check ${g.names.join('+')}`, phase: 'Check', model: 'opus', schema: SHOTS }).then(r => r || { ...d, notes: 'NOT CHECKED. ' + d.notes }))
return results.map((r, i) => r ? { group: groups[i].names, ...r } : { group: groups[i].names, failed: true })
