import json,sys
S=json.load(open("sched.json")); w=S["wipe"]; o={}
for i,g in enumerate(S["seg"]):
    o.setdefault(g["L"],[]).append((g["a"],g["b"]-1))
    if i: o.setdefault(S["seg"][i-1]["L"],[]).append((g["a"],g["a"]+w-1))
o[6]+= [(c["a"],c["b"]-1) for c in S["cuts"]]
for L in ([int(sys.argv[1])] if len(sys.argv)>1 else [0,1,2,3,4,5,6]): print(L, ",".join("%d-%d"%r for r in sorted(o[L])))
