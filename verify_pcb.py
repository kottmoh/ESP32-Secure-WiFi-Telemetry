"""Independent check of exported KiCad text: exact track/via geometry and net connectivity.
Conservative rectangular pad geometry; not a substitute for KiCad native DRC."""
from pathlib import Path
import re,json,math,csv,itertools
ROOT=Path(__file__).resolve().parent;R=ROOT/"results";H=ROOT/"hardware"
board=(H/"carrier_routed_unfilled.kicad_pcb").read_text();sch=(H/"carrier.kicad_sch").read_text()
nets={int(k):v.lstrip("/") for k,v in re.findall(r'\(net (\d+) "([^"]+)"\)',board)}
def nums(s):return tuple(map(float,s.split()))
segments=[]
for a,b,w,l,n in re.findall(r'\(segment \(start ([^)]+)\) \(end ([^)]+)\) \(width ([^)]+)\) \(layer "([^"]+)"\) \(net (\d+)\)',board):
    segments.append((nums(a),nums(b),float(w)/2,l,nets[int(n)]))
vias=[(nums(a),float(w)/2,nets[int(n)]) for a,w,n in re.findall(r'\(via \(at ([^)]+)\) \(size ([^)]+)\) \(drill [^)]+\) \(layers "F.Cu" "B.Cu"\) \(net (\d+)\)',board)]
pads=[];csvmap={(r["ref"],r["pin"]):r for r in csv.DictReader((R/"pcb_netlist.csv").open())}
for fp in board.split("\n(footprint ")[1:]:
    fpline=fp.splitlines()[0];ref=re.search(r'\(property "Reference" "([^"]+)"',fpline).group(1)
    origin=nums(re.search(r'\(at ([^)]+)\)',fpline).group(1))
    for m in re.finditer(r'\(pad "(\d+)" (smd|thru_hole) (\w+) \(at ([^)]+)\) \(size ([^)]+)\)(.*?)\(uuid ',fpline):
        pin,typ,shape,coord,sz,tail=m.groups();x,y=nums(coord);w,h=nums(sz)
        match=re.search(r'\(net (\d+) ',tail);n=nets[int(match.group(1))] if match else "NC:"+ref+"."+pin
        at=(x+origin[0],y+origin[1]);want=csvmap[(ref,pin)]
        assert abs(at[0]-float(want["x_mm"]))<1e-6 and abs(at[1]-float(want["y_mm"]))<1e-6 and (n==want["net"] or n.startswith("NC:") and want["net"]=="NC")
        pads.append((ref,pin,at,(w,h),["F.Cu","B.Cu"] if typ=="thru_hole" else ["F.Cu"],n))
assert len(pads)==len(csvmap)
def dist(a,b):return math.hypot(a[0]-b[0],a[1]-b[1])
def pd(p,a,b):
    dx=b[0]-a[0];dy=b[1]-a[1];den=dx*dx+dy*dy
    t=max(0,min(1,((p[0]-a[0])*dx+(p[1]-a[1])*dy)/den)) if den else 0
    return dist(p,(a[0]+t*dx,a[1]+t*dy))
def sd(a,b,c,d):
    u=(b[0]-a[0],b[1]-a[1]);v=(d[0]-c[0],d[1]-c[1])
    den=u[0]*v[1]-u[1]*v[0]
    if abs(den)>1e-10:
        w=(c[0]-a[0],c[1]-a[1]);t=(w[0]*v[1]-w[1]*v[0])/den;s=(w[0]*u[1]-w[1]*u[0])/den
        if 0<=t<=1 and 0<=s<=1:return 0
    return min(pd(a,c,d),pd(b,c,d),pd(c,a,b),pd(d,a,b))
def rect(p):
    x,y=p[2];w,h=p[3];return [(x-w/2,y-h/2),(x+w/2,y-h/2),(x+w/2,y+h/2),(x-w/2,y+h/2)]
def inside(a,r):
    return r[0][0]-1e-9<=a[0]<=r[2][0]+1e-9 and r[0][1]-1e-9<=a[1]<=r[2][1]+1e-9
def sr(a,b,r):
    if inside(a,r) or inside(b,r):return 0
    return min(sd(a,b,c,d) for c,d in zip(r,r[1:]+r[:1]))
viol=[];minimum=999;count=0
def compare(d,details):
    global minimum,count
    minimum=min(d,minimum);count+=1
    if d<.199:viol.append({"clearance_mm":round(d,5),"objects":details})
# copper clearance between foreign net objects
for i,(a,b,r,l,n) in enumerate(segments):
    for j,(c,d,s,ll,m) in enumerate(segments[i+1:],i+1):
        if l==ll and n!=m:compare(sd(a,b,c,d)-r-s,[f"track {i} {n}",f"track {j} {m}"])
    for j,(p,s,m) in enumerate(vias):
        if m!=n:compare(pd(p,a,b)-r-s,[f"track {i} {n}",f"via {j} {m}"])
    for p in pads:
        if l in p[4] and n!=p[5]:compare(sr(a,b,rect(p))-r,[f"track {i} {n}",p[0]+"."+p[1]+" "+p[5]])
for i,(p,r,n) in enumerate(vias):
    for j,(q,s,m) in enumerate(vias[i+1:],i+1):
        if n!=m:compare(dist(p,q)-r-s,[f"via {i} {n}",f"via {j} {m}"])
    for a in pads:
        if n!=a[5]:compare(sr(p,p,rect(a))-r,[f"via {i} {n}",a[0]+"."+a[1]+" "+a[5]])
for i,a in enumerate(pads):
    for b in pads[i+1:]:
        if a[5]!=b[5] and set(a[4])&set(b[4]):
            ra,rb=rect(a),rect(b)
            d=min(sr(c,e,rb) for c,e in zip(ra,ra[1:]+ra[:1]))
            compare(d,[a[0]+"."+a[1],b[0]+"."+b[1]])
# Physical copper graph, using track endpoints/contact, pad contact and through vias.
objects=[]
for a,b,r,l,n in segments:objects.append(("track",n,{l},a,b,r,None))
for a,r,n in vias:objects.append(("via",n,{"F.Cu","B.Cu"},a,a,r,None))
for p in pads:
    if not p[5].startswith("NC:"):objects.append(("pad",p[5],set(p[4]),p[2],p[2],0,p))
parent=list(range(len(objects)))
def find(i):
    while parent[i]!=i:parent[i]=parent[parent[i]];i=parent[i]
    return i
def join(i,j):parent[find(i)]=find(j)
for i,u in enumerate(objects):
    for j,v in enumerate(objects[i+1:],i+1):
        if u[1]!=v[1] or not u[2]&v[2]:continue
        if u[0]=="pad" and v[0]=="pad":continue
        if u[0]=="pad":touch=sr(v[3],v[4],rect(u[6]))<=v[5]+1e-7
        elif v[0]=="pad":touch=sr(u[3],u[4],rect(v[6]))<=u[5]+1e-7
        else:touch=sd(u[3],u[4],v[3],v[4])<=u[5]+v[5]+1e-7
        if touch:join(i,j)
groups={}
for n in set(o[1] for o in objects):
    roots={find(i) for i,o in enumerate(objects) if o[1]==n and o[0]=="pad"};groups[n]=len(roots)
unconnected={n:v for n,v in groups.items() if v!=1}
# Schematic checks: every drawn stub count matches netlist and explicit NC count.
wire_count=len(re.findall(r'\(wire \(pts',sch));label_count=len(re.findall(r'\(label "',sch));nc_count=len(re.findall(r'\(no_connect ',sch))
assert wire_count==label_count==sum(r["net"]!="NC" for r in csvmap.values())+2
out={"checked_foreign_net_copper_pairs":count,"minimum_conservative_clearance_mm":round(minimum,5),"violations_below_0p2_mm":viol,
     "physical_pad_groups_by_net":groups,"unconnected_nets":unconnected,"pcb_pad_count":len(pads),"schematic_wire_count":wire_count,
     "schematic_label_count":label_count,"schematic_no_connect_count":nc_count,"native_erc_drc":"not run"}
(R/"pcb_geometry_check.json").write_text(json.dumps(out,indent=2)+"\n")
print(json.dumps(out,indent=2))


