"""Do a walker's feet slide? How fast the foot that's down goes back under it, against the speed it moves at, in the open editor.

    python tools/unity/foot_speed.py <Assets/.../A.prefab> [more.prefab] <speed> [more speeds] [--param Speed] [--feet Toes.L,Toes.R]

Play mode isn't needed: each prefab is copied, its Animator stepped by hand with the float parameter (--param) at each speed in m/s, and the bones named
(--feet) watched while they're within 1.5 cm of their lowest. "feet" should be the speed; "worst" is the most one sample was off by; the last figure is
how many samples a foot was down for. In step they agree to about 0.1. A blend of a walk and a run slides if their left feet come down at different
times: offset one of them in the blend tree (ChildMotion.cycleOffset).
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "service"))
import serve  # noqa: E402

CODE = r'''using System.Linq; using UnityEngine; using UnityEditor;
var sb=new System.Text.StringBuilder(); var names=new string[]{FEET};
foreach(var f in new string[]{FILES}){ var pre=AssetDatabase.LoadAssetAtPath<GameObject>(f); if(pre==null){ sb.AppendLine(f+": no such prefab"); continue; }
 var g=Object.Instantiate(pre); g.hideFlags=HideFlags.HideAndDontSave; g.transform.SetPositionAndRotation(Vector3.zero,Quaternion.identity);
 try{ var an=g.GetComponentsInChildren<Animator>(true).FirstOrDefault(x=>x.runtimeAnimatorController!=null); if(an==null){ sb.AppendLine(pre.name+": no animator"); continue; }
  an.applyRootMotion=false; an.cullingMode=AnimatorCullingMode.AlwaysAnimate; an.Rebind();
  var feet=an.GetComponentsInChildren<Transform>(true).Where(t=>names.Contains(t.name)).ToArray(); if(feet.Length==0){ sb.AppendLine(pre.name+": no such bones"); continue; }
  sb.Append(pre.name.PadRight(20)); const float dt=1f/60f; const int N=180;
  foreach(var sp in new float[]{SPEEDS}){ void Step(){ an.SetFloat(PARAM,sp); an.Update(dt); }
   for(int i=0;i<120;i++) Step(); var tr=new Vector3[feet.Length,N]; for(int k=0;k<N;k++){ Step(); for(int s=0;s<feet.Length;s++) tr[s,k]=feet[s].position; }
   double sum=0,worst=0; int c=0; for(int s=0;s<feet.Length;s++){ float low=Enumerable.Range(0,N).Min(k=>tr[s,k].y); for(int k=1;k<N;k++) if(tr[s,k].y<low+0.015f&&tr[s,k-1].y<low+0.015f){ float back=-(tr[s,k].z-tr[s,k-1].z)/dt; sum+=back; worst=System.Math.Max(worst,System.Math.Abs(back-sp)); c++; } }
   sb.Append(" | "+sp.ToString("0.0#")+" m/s: feet "+(c>0?(sum/c).ToString("0.00"):"never down")+" worst "+worst.ToString("0.0")+" ("+c+")"); }
  sb.AppendLine(); } finally{ Object.DestroyImmediate(g); } }
return sb.ToString();'''


def option(args, name, default):
    if name not in args:
        return default
    i = args.index(name)
    value = args[i + 1]
    del args[i:i + 2]
    return value


def main():
    args = sys.argv[1:]
    param, feet = option(args, "--param", "Speed"), option(args, "--feet", "Toes.L,Toes.R")
    files, speeds = [a for a in args if a.endswith(".prefab")], [a for a in args if not a.endswith(".prefab")]
    if not files or not speeds or "-h" in args or "--help" in args:
        sys.exit(__doc__)
    editor = serve.editor()
    if editor is None:
        sys.exit("The editor isn't open or isn't answering.")
    text = lambda items: ",".join(json.dumps(i) for i in items)
    code = (CODE.replace("FILES", text(files)).replace("SPEEDS", ",".join(f"{float(s)}f" for s in speeds))
            .replace("FEET", text(feet.split(","))).replace("PARAM", json.dumps(param)))
    print(serve.unquote(serve.Bridge(*editor).eval(code, timeout=100)).replace("\\r", "").replace("\\n", "\n"))


if __name__ == "__main__":
    main()
