# After screenshot

- [ ] Are pictures read **one per image**, never tiled into a contact sheet? A sheet of sixteen hid a model that was inside out.

- [ ] Has the world been rebuilt since the report? If so, is the subject still at the report's spot in today's world (checked by a sample: a raycast, the terrain's paint, the object by name) before the shot is queued, with the new spot noted if it moved? (A rebuild can move a feature: an "after" shot of an empty place proves nothing.)
- [ ] Is it the **same camera, time of day and size** as the before (or does the note say why not and what the new spot is)?
- [ ] Is it taken through the open editor only (edit shots queued with `request.py` and served by the unity-agent, play shots in the editor's play mode through the bridge), and never by the Unity command line, computer-use or a whole-screen capture?
- [ ] Is it an edit-mode shot, or does it have a *Why play:* line (live characters, effects, UI, moving collisions, the sky's clock, interiors' lights)?
- [ ] Has streamed content loaded and the exposure settled (a view that looks half-loaded re-shot before calling it a change)?
- [ ] Have you **read it yourself** at full size, and is the fix visible?
- [ ] Is nothing new wrong in it (the subject hidden, floating, inside something, black, magenta)?
- [ ] A creature or a person: is it **solid**, its near side in front of its far side? Enlarge its face and wherever something sits on it: both of a rider's legs showing, or a hollow face, means the model is inside out. `python tools/blender/check_inside_out.py <name>` settles it.
- [ ] If the fix isn't visible: has it gone back in the queue, not just been noted?
- [ ] Does the note say in one or two lines what the picture shows and whether the fix took (*Claude: ...*)?
- [ ] For a world change: are the before and after overview images (the map or snapshot your project makes) there too?
- [ ] Is it saved as `docs/human-review/<date>/<box>-after.jpg` (1280 wide, JPG q78), with the pair added to today's file under the task's section?
- [ ] For a fix about one thing passing through another (a pole, a chair, a wheel, a hand), have you **cropped the contact point, enlarged it about three times** and read that, before ticking? At full frame a 5 cm crossing is a few pixels.
