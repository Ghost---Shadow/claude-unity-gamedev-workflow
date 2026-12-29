"""
`python tools/lint/lint.py --selftest`: for each rule a planted bad file it must catch, and the right way it must leave alone. The
planted files are a tree of their own (lint.Tree(planted=...)): nothing is read from or written to the disk. A new rule in rules.py
gets its case here, or the selftest fails.
"""
import lint
import rules

C = rules.CODE

WALKER = """public class Walker : MonoBehaviour
{
    private void Update()
    {
        transform.position += Vector3.forward * Time.deltaTime;
    }
    private IEnumerator Lunge()
    {
        transform.position = Vector3.zero;
        yield return null;
    }
    public static Walker Spawn(Vector3 at)
    {
        var made = new GameObject().AddComponent<Walker>();
        made.transform.position = at;
        return made;
    }
}
"""

# rule -> (planted files, each with what one of its faults must say), (files it must find nothing in)
CASES = {
    "unity-null": (
        [({f"{C}/A.cs": "var a = GetComponent<Animator>() ?? AddComponent<Animator>();"}, "A.cs:1: ?? after GetComponent"),
         ({f"{C}/A.cs": "private static Material _glow, _flame;\n_flame ??= Make();\n"}, "A.cs:2: _flame ??=")],
        [{f"{C}/A.cs": "private static Material _flame;\nif (_flame == null) _flame = Make();\n"},
         {f"{C}/A.cs": "private static Dictionary<string, int> _table;\n_table ??= Read();\n"}]),
    "steady-search": (
        [({f"{C}/Editor/A.cs": "foreach (var x in Object.FindObjectsByType<Door>()) Save(x);"}, "A.cs:1:")],
        [{f"{C}/Editor/A.cs": "// FindObjectsByType<Door> comes in no order\nvar d = Sorted();"},
         {f"{C}/A.cs": "Object.FindObjectsByType<Door>();"},
         {f"{C}/Editor/KitTools/A.cs": "Object.FindObjectsByType<Door>();"}]),
    "purpose-lines": (
        [({f"{C}/A.cs": "using System;\n"}, f"{C}/A.cs"),
         ({f"{C}/A.cs": "// Purpose: \nclass A {}\n"}, f"{C}/A.cs"),
         ({f"{C}/A.cs": "// Purpose: " + "x" * 141 + "\n"}, f"{C}/A.cs")],
        [{f"{C}/A.cs": "\ufeff// Purpose: " + "x" * 140 + "\r\n"}]),
    "stable-hash": (
        [({f"{C}/A.cs": "int seed = name.GetHashCode();"}, "A.cs:1:"),
         ({f"{C}/A.cs": "list.Sort((a, b) => a.GetInstanceID().CompareTo(b.GetInstanceID()));"}, "object's id")],
        [{f"{C}/A.cs": "public override int GetHashCode() => 1;\n// name.GetHashCode() changes"}]),
    "body-mover": (
        [({f"{C}/A.cs": WALKER}, "A.cs:5 (Update)"),
         ({f"{C}/A.cs": WALKER}, "A.cs:9 (Lunge)"),
         ({f"{C}/A.cs": WALKER}, "2 time(s)")],
        [{f"{C}/A.cs": "public class A\n{\n    public void Spawn()\n    {\n        transform.position = at;\n    }\n}\n"},
         {f"{C}/Editor/A.cs": WALKER}]),
}


def main():
    wrong = []
    for name, rule, _ in rules.RULES:
        if name not in CASES:
            wrong.append(f"{name}: no planted case in selftest.py")
            continue
        bad, good = CASES[name]
        for planted, says in bad:
            faults = rule(lint.Tree(planted=planted))
            if not any(says in f for f in faults):
                wrong.append(f"{name}: missed {planted!r:.120} (wanted {says!r}, got {faults})")
        for planted in good:
            faults = rule(lint.Tree(planted=planted))
            if faults:
                wrong.append(f"{name}: faulted {planted!r:.120}: {faults}")
    for line in wrong:
        print(line)
    print("SELFTEST FAILED" if wrong else f"SELFTEST OK: {len(rules.RULES)} rules")
    return 1 if wrong else 0
