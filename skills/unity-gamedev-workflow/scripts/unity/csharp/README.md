# Kit C# (namespace `KitTools`)

Generic Unity-side helpers the Unity service (`tools/unity/service/serve.py`), the test tooling and the model pipeline
(`tools/blender/`) call: the picture helpers, the scene audits (z-fighting, missing colliders, untextured materials), the
colliders and LODs authored in a model's `.blend`, and the compare-then-apply import helpers. Plain Unity code for Unity 2022 and
Unity 6; no render-pipeline types (the pipeline-specific parts are hooks, below). Not compiled by the kit: if a file doesn't
compile in your Unity version, fix it in place and keep the public names, the Python snippets and batch calls name them.

## Where each file installs

| File here | Install to | Notes |
|---|---|---|
| `Editor/KitCapture.cs` | `<Unity project>/Assets/Scripts/Editor/` | pictures of the open scene from a temporary camera |
| `Editor/KitLineup.cs` | same | prefabs side by side on a metre ruler; **replaces the open scene** (`NewScene`) |
| `Editor/KitStreaming.cs` | same | optional: only if the project streams additive scenes |
| `Editor/KitImportChanges.cs` | same | compare-then-apply helpers ("build only the delta"): importer settings, assets, files, and generated prefabs saved only when their contents changed (`AssetContents`, `PrefabRecords`, `UnityYaml`, `KitSaveOnlyChanged`) |
| `Editor/SceneAudit.cs` | same | batch and menu scene audits: untextured materials, boxes in one plane, per-triangle z-fights (`Run`, `ZFight`, `Collisions`) |
| `Editor/SceneProbe.cs` | same | lists what a scene has where, by name or position, in batch (the env var `KIT_PROBE`; a Unity editor reads no `kit.config.json`) |
| `Editor/BlendColliders.cs`, `Editor/BlendLods.cs` | same | on model import, the `.blend`'s `COL_*` objects become colliders and its `_LOD1/_LOD2` copies one `LODGroup` |
| `Editor/MaterialFiles.cs`, `Editor/ModelClipReport.cs` | same | every file holding a material; every animated model's imported clips beside the takes in the file |
| `Editor/ThirdPartyNotices.cs` | same | every player build gets a third-party notices file beside its exe |
| `Runtime/ZFightScan.cs`, `Runtime/CollisionScan.cs`, `Runtime/ModelColliders.cs`, `Runtime/ModelLods.cs`, `Runtime/BlendCollider.cs` | `<Unity project>/Assets/Scripts/KitTools/` | the runtime half: the scanners (usable from tests, the editor and a dev console), the collider and LOD naming rules, the marker component |
| `Tests/OneCameraTests.cs` | `<Unity project>/Assets/Tests/EditMode/` | one camera per scene, none in a prefab or model, the capture's camera is gone |
| `Tests/KitScanTests.cs` | same | the scanners, the `COL_` names and the LOD names |
| `Tests/TestMemoryLog.cs` | same | per-test memory CSV when the env var `KIT_TEST_MEMLOG` names a file |

`install.py` does this copying (never overwriting a file that is already there). The Runtime files go in a runtime assembly (the
project's runtime asmdef, or the predefined `Assembly-CSharp`), which the Editor assembly must reference when you use asmdefs.
Assemblies: scripts in a folder named `Editor` compile into the editor-only predefined assembly, which is enough for the service.
The tests reference `KitCapture`, and an EditMode test assembly cannot reference the predefined assemblies, so put the Editor files
under an assembly definition (e.g. `Assets/Scripts/Editor/KitTools.Editor.asmdef`, include platform `Editor` only) and reference it
from the EditMode test asmdef (which also references `UnityEngine.TestRunner`, `UnityEditor.TestRunner` and `nunit.framework.dll`).
The service's `script eval` snippets name `KitTools.KitCapture` and `KitTools.KitLineup` directly, so the bridge must see that assembly.

## Public API

- `KitCapture.Capture(outDir, width, height, renders, view = "", time = "", reach = 0f, eyeHeight = 1.7f)` returns a log note.
  `view` is `"x,y,z,yaw,pitch"` (yaw 0 = +z, pitch positive down; written as `shot.png`, lifted to ground + eye height if below
  ground, noted as `lifted N m off the ground`) or part of a name in `KitCapture.Views` (one `<name>.png` each; empty = all).
  `time` is `noon|golden|night` (or `"pitch,yaw"`): the sun is rotated and restored. `reach > 0` opens `KitStreaming` scenes near the camera.
  Also `TryParseFree`, `Facing`, `GroundBelow`, `FindSun`, menu `Tools > Kit > Capture Views`, batch `CaptureBatch`.
- `KitLineup.Shoot(paths, output, width = 1920, height = 1080, renders = 24)` returns `Dictionary<string,float>` of heights (m);
  `KitLineup.Describe(heights)` formats them; batch `Batch` (`-lineup`, `-lineupOut`, optional `-lineupExtents <file>`: the lines
  `blender/mesh_extent.py --all` prints, so a model stands on Blender's own lowest point). Each model's feet and top are measured from
  a side-on picture of it alone against a key colour (layer 31), not from the baked mesh.
- `KitStreaming.OpenNear(position, reach)`, `CloseOpened()`, `Near(...)`, `OpenAll()`, `OpenNearTheView()`.
- `KitImportChanges.Apply(importer, differs, set)`, `CopyIfDifferent(fresh, existing)`, `WriteIfDifferent(path, bytes|text)`,
  `Sha256`, `Watch(asset)` (the whole file's objects), `LeaveOutUnchanged(paths)`, `SaveChanged()`, `ResetCounts()`, `Summary()`, counters
  `Reimported / Rewritten / FilesWritten / SavesSkipped / PrefabsKept / PrefabsPutBack / PrefabsSavedSame`. `AssetContents.SavePrefab(root, path)`
  saves a generated prefab only when what it would hold differs (a record in `Library/Kit/prefabs.keys`; a save that comes out the same
  but for Unity's file ids has its old bytes put back, so scenes using the prefab are not rebuilt for nothing); `AssetContents.Describe`,
  `Hierarchy`, `SamePrefab`, `FirstDifference`; `UnityYaml.Canonical/SameContents` compare two Unity YAML files without their ids;
  `KitSaveOnlyChanged` (an `AssetModificationProcessor`) leaves unchanged watched assets out of every save.
- `SceneAudit.Run / ZFight / Collisions` (batch `-executeMethod KitTools.SceneAudit.<name> [-auditScene path] [-auditSkip words]`, menu
  `Tools > Kit`), `ZFightScan.Pairs(renderers)`, `CollisionScan`, `SceneProbe.Run` (batch, `KIT_PROBE="Door;Lamp;@x,z"`, `-probeScene`),
  `ModelColliders` / `ModelLods` (the naming and sizing rules the importers use), `ModelClipReport.Run / ReimportAndRun`
  (`-clipFolders a,b`), `MaterialFiles.Paths(folder)`.

## PROJECT HOOKS (what a project supplies; each is marked `// PROJECT HOOK:` in the code)

1. `KitCapture.Views` - the named viewpoints (position, look-at). Ships with two invented examples.
2. `KitCapture.SunAngles` - sun rotation per time of day; edit the three presets if the scene's lighting wants other angles.
3. `KitCapture.HoldExposure` - `Func<IDisposable>` that snaps auto exposure for a still and restores it on `Dispose` (pipeline specific).
4. `KitCapture.ConfigureCamera` - `Action<Camera>` that gives the temporary camera its pipeline data (HDRP/URP additional camera data, antialiasing). Also used by `KitLineup`.
5. `KitStreaming.Scenes` - `Func<IEnumerable<(string scenePath, Vector3 position)>>` listing the streamed scenes; null = no streaming.
6. `KitLineup.IgnoredNameParts` and `KitLineup.MakeMaterial` - names left out of a prefab's height; the floor/ruler material.
7. `OneCameraTests.MaxCamerasPerScene` - how many cameras a scene may hold.

Set hooks 3-6 from an `[InitializeOnLoadMethod]` in your own editor file, so the service's shots pick them up after a domain reload.
