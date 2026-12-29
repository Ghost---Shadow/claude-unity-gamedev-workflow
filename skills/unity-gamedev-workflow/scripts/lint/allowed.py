"""The rules' lists of what may stay, each with why (rules.py reads them). Add a row with its reason rather than widen a rule.
An entry whose file or search is gone is itself a fault, so the lists don't rot."""

# (file name, what is searched for ("*": anything), why the order of this search reaches nothing saved)     rule steady-search
STEADY_SEARCH = (
    # ("SceneAudit.cs", "*", "a check: nothing is written"),
)

# file name -> why a number new at every launch is fine there                                               rule stable-hash
GET_HASH_CODE = {
    # "ChangeWatcher.cs": "a change signature, compared within one run",
}

# script (path under the code folder) -> (the most per-frame position writes it may hold, why)              rule body-mover
# The usual reasons: no solid collider (a mark, an effect, a camera), thrown or falling by design, or a teleport by design.
POSITION_WRITES = {
    # "Effects/Sparkle.cs": (2, "drawn only: no collider"),
}

# The kit's own editor tools search a scene to report on it, not to write: faults in a folder of this name are left out of steady-search.
CHECK_ONLY_FOLDERS = ("KitTools",)
