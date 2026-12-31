"""Instruction-level RV32I source interpreter for the two assembly functions.
Not a native assembler, machine-code emulator or on-target test."""
import re,random,json
from pathlib import Path
ROOT=Path(__file__).resolve().parent
source=(ROOT/"main/wire_rv32.S").read_text()
ops=[]; labels={}
for raw in source.splitlines():
    line=raw.split("/*")[0].strip()
    if not line: continue
    if line.endswith(":"): labels[line[:-1]]=len(ops);continue
    if line.startswith("."): continue
    ops.append(re.split(r"[\s,]+",line))
MASK=0xffffffff
def run(name,a0,a1,mem=b""):
    r={"a0":a0,"a1":a1,"zero":0}; pc=labels[name]
    for _ in range(100):
        op,*a=ops[pc];pc+=1
        get=lambda n:r.get(n,0)
        if op=="ret":return get("a0")
        if op=="lbu":
            offset,reg=re.fullmatch(r"(\d+)\((\w+)\)",a[1]).groups();v=mem[get(reg)+int(offset)]
        elif op=="slli":v=get(a[1])<<int(a[2])
        elif op=="or":v=get(a[1])|get(a[2])
        elif op=="xor":v=get(a[1])^get(a[2])
        elif op=="addi":v=get(a[1])+int(a[2])
        elif op=="sltiu":v=int(get(a[1])<int(a[2]))
        elif op=="beq":
            if get(a[0])==get(a[1]):pc=labels[a[2]]
            continue
        else:raise ValueError(op)
        if a[0]!="zero":r[a[0]]=v&MASK
    raise RuntimeError("No return")
rng=random.Random(42); n=0
for v in [0,1,MASK,0x80000000,0x01020304]+[rng.getrandbits(32) for _ in range(10000)]:
    assert run("wire_load_be32",1,0,b"X"+v.to_bytes(4,"big"))==v;n+=1
seqs=0
for p in [0,1,4095,4096,MASK-1,MASK]+[rng.getrandbits(32) for _ in range(10000)]:
    for s in [p,(p+1)&MASK,(p+2)&MASK,0,rng.getrandbits(32)]:
        assert run("wire_seq_next",p,s)==int(p!=MASK and s==p+1);seqs+=1
out={"method":"RV32I source-level interpreter (not compiled nor hardware)","load_cases":n,"sequence_cases":seqs,"status":"pass"}
(ROOT/"results/assembly_check.json").write_text(json.dumps(out,indent=2)+"\n")
print(out)
