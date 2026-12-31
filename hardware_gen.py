"""Generate editable KiCad carrier and schematic; independent grid-connectivity checks.
No KiCad native ERC/DRC or fabrication assertion is made by this script."""
from pathlib import Path
from dataclasses import dataclass
from collections import defaultdict
import math,heapq,uuid,json,csv,html
ROOT=Path(__file__).resolve().parent
HW=ROOT/"hardware"; DOC=ROOT/"docs"; RES=ROOT/"results"
W,H=72,58; STEP=.25; NX=int(W/STEP)+1; NY=int(H/STEP)+1
def q(s):return json.dumps(str(s))
def uid(s):return str(uuid.uuid5(uuid.NAMESPACE_URL,"esp-telemetry-carrier/"+s))
ROOT_ID=uid("schematic")
def f(x):return f"{x:.4f}".rstrip("0").rstrip(".")
@dataclass
class Part:
    ref:str; value:str; kind:str; xy:tuple; pins:list; offsets:list; sizes:list; names:list; footprint:str
    @property
    def through(self):return self.kind in ("header","buck","button")
parts=[]
def part(ref,value,kind,xy,pins,offsets,sizes,names=None,fp=None):
    parts.append(Part(ref,value,kind,xy,pins,offsets,sizes,names or [str(i+1) for i in range(len(pins))], fp or kind))
def passive(ref,value,xy,pins,kind="res",d=2.0,size=(1.2,1.45),fp=None):
    part(ref,value,kind,xy,pins,[(-d/2,0),(d/2,0)],[size]*2,fp=fp or ("Capacitor_SMD:C_0805_2012Metric" if kind=="cap" else "Resistor_SMD:R_0805_2012Metric"))
def header(ref,value,xy,pins):
    part(ref,value,"header",xy,pins,[(0,2.54*i) for i in range(len(pins))],[(1.75,1.75)]*len(pins),fp=f"Connector_PinHeader_2.54mm:PinHeader_1x{len(pins):02}_P2.54mm_Vertical")
header("J1","7-12V DC", (6,43),["VIN","GND"])
passive("F1","500mA fuse",(12,43),["VIN","VFUSED"],"fuse",3.2,(1.45,1.8),"Fuse:Fuse_1206_3216Metric")
passive("D1","SS34",(20,43),["VPROT","VFUSED"],"diode",4.6,(2.2,2.5),"Diode_SMD:D_SMB")
part("U2","TSR 1-2433","buck",(28,45),["VPROT","GND","3V3"],[(0,0),(2.54,0),(5.08,0)],[(1.75,1.75)]*3,["VIN","GND","VOUT"],"Converter_DCDC:Converter_DCDC_TRACO_TSR-1_THT")
passive("C1","22uF 25V",(22,49),["VPROT","GND"],"cap",3.2,(1.5,2.0),"Capacitor_SMD:C_1206_3216Metric")
passive("C2","22uF 10V",(37,45),["3V3","GND"],"cap",3.2,(1.5,2.0),"Capacitor_SMD:C_1206_3216Metric")
# Module footprint: common 18-mm-wide pin geometry; PCB antenna protrudes above board edge.
mpins=["3V3","EN","SCL","SDA","GPIO6","GPIO7","STRAP8","BOOT","GND","GPIO10","UART_RX","UART_TX",None,None,"GPIO3","STRAP2","ADC1","GPIO0","GND"]
mnames=["3V3","EN","IO4","IO5","IO6","IO7","IO8","IO9","GND","IO10","RXD","TXD","IO18","IO19","IO3","IO2","IO1","IO0","EPAD"]
offsets=[(-8.75,-6+1.5*i) for i in range(9)]+[(8.75,6-1.5*i) for i in range(9)]+[(.96,.2)]
part("U1","ESP32-C3-WROOM-02 / 02U","module",(36,7.5),mpins,offsets,[(1.5,.9)]*18+[(2.9,2.9)],mnames,"Telemetry:ESP32-C3-WROOM-common")
passive("C3","10uF",(18,3.5),["3V3","GND"],"cap",3.2,(1.5,2.0),"Capacitor_SMD:C_1206_3216Metric")
passive("C4","100nF",(18,7),["3V3","GND"],"cap")
passive("R1","10k",(19,11),["3V3","EN"])
passive("C5","1uF",(19,14.5),["EN","GND"],"cap")
passive("R2","10k",(19,18),["3V3","BOOT"])
passive("R3","10k",(26,22),["3V3","STRAP8"])
passive("R4","10k",(49,17),["3V3","STRAP2"])
# 2-pin remote switch header, no questionable custom switch geometry.
header("J2","RESET switch",(7,12),["EN","GND"])
header("J3","BOOT switch",(7,21),["BOOT","GND"])
header("J4","UART 3V3",(65,12),["GND","UART_TX","UART_RX"])
header("J5","I2C 3V3",(7,29),["3V3","GND","SDA","SCL"])
passive("R5","4.7k",(17,28),["3V3","SDA"])
passive("R6","4.7k",(17,32),["3V3","SCL"])
header("J6","GPIO expansion",(65,26),["GND","GPIO0","GPIO3","GPIO6","GPIO7","GPIO10"])
header("J7","Analog 0-3.3V",(65,45),["3V3","GND","ADC_RAW"])
passive("R7","1k",(51,37),["ADC_RAW","ADC1"])
passive("C6","100nF",(50,30),["ADC1","GND"],"cap")
header("J8","Rail test",(42,52),["3V3","GND"])
# Distinct local draft footprints, not mislabeled as unmodified stock libraries.
for p in parts:
    if p.kind=="module": name="ESP32-C3-WROOM-common"
    elif p.kind=="header": name="HDR_"+str(len(p.pins))
    elif p.kind=="buck": name="SIP3_BUCK"
    elif p.kind=="diode": name="SMB_DIODE"
    elif p.kind=="fuse": name="FUSE_1206"
    elif p.sizes[0]==(1.5,2.0): name="CAP_1206"
    elif p.kind=="cap": name="CAP_0805"
    else: name="RES_0805"
    p.footprint="Telemetry:"+name
NETS=sorted({n for p in parts for n in p.pins if n}); NET={n:i+1 for i,n in enumerate(NETS)}
class Pad:
    def __init__(self,p,i):
        self.ref=p.ref; self.i=i+1; self.net=p.pins[i]
        self.x=p.xy[0]+p.offsets[i][0];self.y=p.xy[1]+p.offsets[i][1]
        self.w,self.h=p.sizes[i];self.through=p.through
        self.grid=(round(self.x/STEP),round(self.y/STEP))
        self.layers=(0,1) if self.through else (0,)
pads=[Pad(p,i) for p in parts for i in range(len(p.pins))]
tr=[]; vias=[]; unresolved=[]
def width(n): return .45 if n in ("VIN","VFUSED","VPROT","3V3","GND") else .25
def box(mask,l,x0,y0,x1,y1):
    for j in range(max(0,math.ceil(y0/STEP)),min(NY-1,math.floor(y1/STEP))+1):
        a=max(0,math.ceil(x0/STEP));b=min(NX-1,math.floor(x1/STEP)); 
        if a<=b:mask[l][j*NX+a:j*NX+b+1]=b"\1"*(b-a+1)
def mask_for(net):
    masks=[bytearray(NX*NY),bytearray(NX*NY)];vm=[bytearray(NX*NY)]
    margin=.20+width(net)/2+.055
    for l in (0,1):
        box(masks,l,0,0,W,.45);box(masks,l,0,H-.45,W,H);box(masks,l,0,0,.45,H);box(masks,l,W-.45,0,W,H)
    box(vm,0,0,0,W,.65);box(vm,0,0,H-.65,W,H);box(vm,0,0,0,.65,H);box(vm,0,W-.65,0,W,H)
    # pads are conservatively rectangular obstacles even when round
    for p in pads:
        for l in p.layers:
            if p.net!=net:box(masks,l,p.x-p.w/2-margin,p.y-p.h/2-margin,p.x+p.w/2+margin,p.y+p.h/2+margin)
        vmargin=.2+.35+.05
        box(vm,0,p.x-p.w/2-vmargin,p.y-p.h/2-vmargin,p.x+p.w/2+vmargin,p.y+p.h/2+vmargin)
    for n,l,a,b in tr:
        if n==net:continue
        r=width(n)/2+margin
        box(masks,l,min(a[0],b[0])-r,min(a[1],b[1])-r,max(a[0],b[0])+r,max(a[1],b[1])+r)
        s=width(n)/2+.2+.35+.055
        box(vm,0,min(a[0],b[0])-s,min(a[1],b[1])-s,max(a[0],b[0])+s,max(a[1],b[1])+s)
    for n,x,y in vias:
        if n!=net:
            r=.35+margin
            for l in (0,1):box(masks,l,x-r,y-r,x+r,y+r)
            box(vm,0,x-.95,y-.95,x+.95,y+.95)
    return masks,vm[0]
def route(net,first,second):
    mask,vm=mask_for(net);a=first.grid;b=second.grid
    starts=[(a[0],a[1],l) for l in first.layers];goals={(b[0],b[1],l) for l in second.layers}
    def heur(x,y,l): return abs(x-b[0])+abs(y-b[1])+(0 if l in second.layers else 7)
    initial={s:0 for s in starts};cost=initial.copy();parent={s:None for s in starts}
    queue=[(heur(*s),0,s) for s in starts];heapq.heapify(queue);goal=None
    while queue:
        _,g,u=heapq.heappop(queue)
        if g!=cost.get(u):continue
        if u in goals:goal=u;break
        x,y,l=u
        candidates=[(x+1,y,l,1),(x-1,y,l,1),(x,y+1,l,1),(x,y-1,l,1)]
        if not vm[y*NX+x]:candidates.append((x,y,1-l,17))
        for xx,yy,ll,w in candidates:
            if not (0<=xx<NX and 0<=yy<NY) or mask[ll][yy*NX+xx]:continue
            v=(xx,yy,ll);ng=g+w
            if ng<cost.get(v,10**9):
                cost[v]=ng;parent[v]=u;heapq.heappush(queue,(ng+heur(*v),ng,v))
    if goal is None:return False
    path=[];u=goal
    while u is not None:path.append(u);u=parent[u]
    path=path[::-1]
    mm=lambda u:(u[0]*STEP,u[1]*STEP)
    def add(l,a,b):
        if a!=b:tr.append((net,l,a,b))
    add(path[0][2],(first.x,first.y),mm(path[0]));add(path[-1][2],mm(path[-1]),(second.x,second.y))
    start=path[0];prev=path[0];direction=None
    for u in path[1:]:
        d=tuple(u[i]-prev[i] for i in range(3))
        if d[2]:
            add(prev[2],mm(start),mm(prev));vias.append((net,*mm(prev)));start=u;direction=None
        elif direction is None:direction=d
        elif d!=direction:add(prev[2],mm(start),mm(prev));start=prev;direction=d
        prev=u
    add(prev[2],mm(start),mm(prev))
    return True
# Break out every connected module land to a dedicated via outside the shield.
# Preserve pad identity in the physical netlist; use alternate virtual endpoints for routing.
from copy import copy
import random
base_tr=[];base_vias=[];groups=defaultdict(list)
for pad in pads:
    if not pad.net:continue
    if pad.ref=="U1":
        v=copy(pad)
        if pad.i==19: v.x=37;v.y=11.5
        else: v.x=24.25 if pad.i<=9 else 47.75;v.y=pad.y
        v.w=v.h=.7;v.through=True;v.layers=(0,1);v.grid=(round(v.x/STEP),round(v.y/STEP))
        if pad.i==19:
            base_tr.append((pad.net,0,(pad.x,pad.y),(37,pad.y)))
            base_tr.append((pad.net,0,(37,pad.y),(37,11.5)))
        else:base_tr.append((pad.net,0,(pad.x,pad.y),(v.x,v.y)))
        base_vias.append((pad.net,v.x,v.y))
        groups[pad.net].append(v)
    else:groups[pad.net].append(pad)
rng=random.Random(2026);best=None
for attempt in range(24):
    tr=base_tr[:];vias=base_vias[:];unresolved=[];edges=[]
    if attempt==0:order=sorted(groups,key=lambda n:(n in ("3V3","GND"),len(groups[n]),n))
    elif attempt==1:order=sorted(groups,key=lambda n:(n in ("3V3","GND"),-len(groups[n]),n))
    else:
        order=[n for n in groups if n not in ("3V3","GND")];rng.shuffle(order);order+=["3V3","GND"] if attempt%2 else ["GND","3V3"]
    for n in order:
        pending=groups[n][1:];done=groups[n][:1]
        while pending:
            a,b=min(((a,b) for a in done for b in pending), key=lambda ab:(ab[0].x-ab[1].x)**2+(ab[0].y-ab[1].y)**2)
            ok=route(n,a,b);edges.append((n,a.ref,a.i,b.ref,b.i,ok))
            if not ok:unresolved.append((n,a.ref,a.i,b.ref,b.i))
            pending.remove(b);done.append(b)
    score=(len(unresolved),len(vias),len(tr))
    if best is None or score<best[0]:best=(score,tr[:],vias[:],unresolved[:],edges[:])
    print("routing attempt",attempt+1,"unresolved",len(unresolved),flush=True)
    if not unresolved:break
_,tr,vias,unresolved,edges=best
# Remove same-net drill clusters: retain one via and join nearby layer endpoints.
dedup=[]
for n,x,y in vias:
    nearby=next(((nn,xx,yy) for nn,xx,yy in dedup if n==nn and math.hypot(x-xx,y-yy)<.56),None)
    if nearby:
        _,xx,yy=nearby
        if (x,y)!=(xx,yy):
            for layer in (0,1):tr.append((n,layer,(x,y),(xx,yy)))
    else:dedup.append((n,x,y))
vias=dedup
def point_dist(p,a,b):
    dx=b[0]-a[0];dy=b[1]-a[1];d=dx*dx+dy*dy
    t=max(0,min(1,((p[0]-a[0])*dx+(p[1]-a[1])*dy)/d)) if d else 0
    return math.hypot(p[0]-a[0]-t*dx,p[1]-a[1]-t*dy)
vias=[(n,x,y) for n,x,y in vias if all(any(nn==n and ll==l and point_dist((x,y),a,b)<1e-5 for nn,ll,a,b in tr) for l in (0,1))]
# Native KiCad files
def pt(x,y):return f"{f(x)} {f(y)}"
def st(at):return pt(*at)
def property(k,v,x,y,hide=False):return f'(property {q(k)} {q(v)} (at {pt(x,y)} 0) (effects (font (size 1.1 1.1))'+(' (hide yes)' if hide else '')+'))'
layerdefs='(0 "F.Cu" signal)(4 "In1.Cu" power)(6 "In2.Cu" power)(2 "B.Cu" signal)(9 "F.Adhes" user)(11 "B.Adhes" user)(13 "F.Paste" user)(15 "B.Paste" user)(5 "F.SilkS" user)(7 "B.SilkS" user)(1 "F.Mask" user)(3 "B.Mask" user)(17 "Dwgs.User" user)(19 "Cmts.User" user)(25 "Edge.Cuts" user)(31 "F.CrtYd" user)(29 "B.CrtYd" user)(35 "F.Fab" user)(33 "B.Fab" user)'
board=['(kicad_pcb (version 20241229) (generator "telemetry-carrier") (general (thickness 1.6)) (paper "A4") (layers '+layerdefs+') (setup (pad_to_mask_clearance 0))']
board.extend(f'(net {num} {q("/"+n)})' for n,num in NET.items())
for p in parts:
    # Keep reference designators on silkscreen and values on fab layer.
    fp=[f'(footprint {q(p.footprint)} (layer "F.Cu") (at {st(p.xy)}) (uuid {q(uid("fp/"+p.ref))}) (path {q("/"+ROOT_ID+"/"+uid(p.ref))}) (attr {"through_hole" if p.through else "smd"})',
        f'(property "Reference" {q(p.ref)} (at 0 -{9 if p.kind=="module" else 2.1} 0) (layer "F.SilkS") (effects (font (size .85 .85) (thickness .13))))',
        f'(property "Value" {q(p.value)} (at 0 2 0) (layer "F.Fab") (hide yes) (effects (font (size .85 .85) (thickness .13))))']
    if p.kind=="module":
        # RF antenna region extends beyond carrier. Body outline on Fab layer only.
        rect=(-9,-13.1,9,7.15)
    elif p.kind=="header":rect=(-1.27,-1.27,1.27,2.54*(len(p.pins)-1)+1.27)
    elif p.kind=="buck":rect=(-1.5,-4,6.5,1.5)
    else:rect=(-max(abs(x) for x,y in p.offsets)-.6,-1,max(abs(x) for x,y in p.offsets)+.6,1)
    fp.append(f'(fp_rect (start {pt(rect[0],rect[1])}) (end {pt(rect[2],rect[3])}) (stroke (width .15) (type solid)) (fill none) (layer "F.Fab"))')
    for i,(xy,sz,n) in enumerate(zip(p.offsets,p.sizes,p.pins),1):
        net=f'(net {NET[n]} {q("/"+n)})' if n else ""
        if p.through:desc=f'thru_hole {"rect" if i==1 else "circle"} (at {st(xy)}) (size {st(sz)}) (drill 1) (layers "*.Cu" "*.Mask")'
        else:desc=f'smd rect (at {st(xy)}) (size {st(sz)}) (layers "F.Cu" "F.Paste" "F.Mask")'
        fp.append(f'(pad "{i}" {desc} {net} (uuid {q(uid(p.ref+str(i)))}))')
    board.append(" ".join(fp)+")")
board.append(f'(gr_rect (start 0 0) (end {W} {H}) (stroke (width .05) (type default)) (fill none) (layer "Edge.Cuts") (uuid {q(uid("outline"))}))')
for n,l,a,b in tr:board.append(f'(segment (start {st(a)}) (end {st(b)}) (width {f(width(n))}) (layer "{["F.Cu","B.Cu"][l]}") (net {NET[n]}) (uuid {q(uid("seg"+str(len(board))))}))')
for n,x,y in vias:board.append(f'(via (at {pt(x,y)}) (size .7) (drill .3) (layers "F.Cu" "B.Cu") (net {NET[n]}) (uuid {q(uid("via"+str(len(board))))}))')
# Internal reference zones are deliberately unfilled until opened in KiCad.
for n,l in [("GND","In1.Cu"),("3V3","In2.Cu")]:
    board.append(f'(zone (net {NET[n]}) (net_name {q("/"+n)}) (layer "{l}") (uuid {q(uid(l))}) (hatch edge .5) (connect_pads (clearance .25)) (min_thickness .25) (fill yes (thermal_gap .25) (thermal_bridge_width .35)) (polygon (pts (xy .5 .5)(xy {W-.5} .5)(xy {W-.5} {H-.5})(xy .5 {H-.5}))))')
board.append(")");(HW/"carrier_routed_unfilled.kicad_pcb").write_text("\n".join(board))
# Schematic symbols each have explicit wire stubs with named nets. Exact pin mapping to footprint.
def pin_layout(p):
    if p.kind=="module":
        return [(i+1,(-12.7 if i<9 else 12.7),10.16-2.54*(i if i<9 else i-9),0 if i<9 else 180) for i in range(18)]+[(19,0,-15.24,90)]
    if p.kind in ("header","buck"):
        return [(i+1,-10.16,2.54*((len(p.pins)-1)/2-i),0) for i in range(len(p.pins))]
    return [(1,-5.08,0,0),(2,5.08,0,180)]
def libsym(p):
    pp=pin_layout(p);name="S_"+p.ref
    if p.kind=="module":body='(rectangle (start -10.16 12.7) (end 10.16 -12.7) (stroke (width .254) (type default)) (fill (type background)))'
    elif p.kind in ("header","buck"):
        h=max(3.81,len(p.pins)*1.27)
        body=f'(rectangle (start -7.62 {f(h)}) (end 7.62 {f(-h)}) (stroke (width .254) (type default)) (fill (type background)))'
    elif p.kind=="cap":body='(polyline (pts (xy -0.8 -1.8)(xy -0.8 1.8)) (stroke (width .254) (type default)) (fill (type none)))(polyline (pts (xy 0.8 -1.8)(xy 0.8 1.8)) (stroke (width .254) (type default)) (fill (type none)))'
    else:body='(rectangle (start -2.54 1.1) (end 2.54 -1.1) (stroke (width .254) (type default)) (fill (type none)))'
    pins=[]
    for num,x,y,ang in pp:
        nm=p.names[num-1]; kind="passive"
        if p.kind=="module":kind="power_in" if num in (1,9,19) else ("input" if num==2 else "bidirectional")
        if p.kind=="buck":kind="power_out" if num==3 else "power_in"
        pins.append(f'(pin {kind} line (at {pt(x,y)} {ang}) (length 2.54) (name {q(nm)} (effects (font (size .9 .9)))) (number "{num}" (effects (font (size .9 .9)))))')
    hide=' (pin_names (hide yes))' if len(p.pins)==2 and p.kind not in ("header","buck") else ' (pin_names (offset .5))'
    return f'(symbol {q("Telemetry:"+name)}{hide} (in_bom yes) (on_board yes) {property("Reference",p.ref,0,0)} {property("Value",p.value,0,0)} {property("Footprint",p.footprint,0,0,True)} (symbol "{name}_0_1" {body})(symbol "{name}_1_1" {" ".join(pins)}))'
flaglib='(symbol "Telemetry:SupplyFlag" (pin_names (hide yes)) (in_bom no) (on_board no) (property "Reference" "#FLG" (at 0 0 0) (effects (font (size 1 1)) (hide yes))) (property "Value" "SUPPLY FLAG" (at 0 5.08 0) (effects (font (size 1 1)))) (symbol "SupplyFlag_0_1" (polyline (pts (xy 0 0)(xy 0 2.54)(xy -1.27 3.81)(xy 0 5.08)(xy 1.27 3.81)(xy 0 2.54)) (stroke (width .254) (type default)) (fill (type none)))) (symbol "SupplyFlag_1_1" (pin power_out line (at 0 -2.54 90) (length 2.54) (name "~" (effects (font (size 1 1)))) (number "1" (effects (font (size 1 1)))))))'
libs=[libsym(p) for p in parts]+[flaglib]
schem=[f'(kicad_sch (version 20250114) (generator "telemetry-carrier") (uuid {q(ROOT_ID)}) (paper "A2") (lib_symbols {" ".join(libs)})']
(HW/"Telemetry.kicad_sym").write_text('(kicad_symbol_lib (version 20231120) (generator "telemetry-carrier") '+" ".join(x.replace('(symbol "Telemetry:','(symbol "',1) for x in libs)+')',encoding="utf-8")
(HW/"sym-lib-table").write_text('(sym_lib_table (version 7) (lib (name "Telemetry") (type "KiCad") (uri "${KIPRJMOD}/Telemetry.kicad_sym") (options "") (descr "Local draft symbols")))\n',encoding="utf-8")
(HW/"fp-lib-table").write_text('(fp_lib_table (version 7) (lib (name "Telemetry") (type "KiCad") (uri "${KIPRJMOD}/Telemetry.pretty") (options "") (descr "Local draft footprints")))\n',encoding="utf-8")
snap=lambda v:round(v/1.27)*1.27
positions={"U1":(snap(75),snap(48))}
others=[p for p in parts if p.ref!="U1"]
for i,p in enumerate(others):positions[p.ref]=(snap(55+(i%6)*83),snap(118+(i//6)*62))
wired=[]
for p in parts:
    x,y=positions[p.ref];pp=pin_layout(p)
    top=16 if p.kind=="module" else (max(5.08,len(p.pins)*1.27)+4 if p.kind in ("header","buck") else 3.81)
    sy=[f'(symbol (lib_id {q("Telemetry:S_"+p.ref)}) (at {pt(x,y)} 0) (unit 1) (in_bom yes) (on_board yes) (dnp no) (uuid {q(uid(p.ref))})',
         property("Reference",p.ref,x,y-top-2.5),property("Value",p.value,x,y-top),property("Footprint",p.footprint,x,y,True),
         " ".join(f'(pin "{i+1}" (uuid {q(uid(p.ref+"pin"+str(i+1)))}))' for i in range(len(p.pins))),
         f'(instances (project "carrier" (path {q("/"+ROOT_ID)} (reference {q(p.ref)}) (unit 1)))))']
    schem.append(" ".join(sy))
    for num,px,py,ang in pp:
        n=p.pins[num-1];a=(x+px,y-py)
        if not n:
            schem.append(f'(no_connect (at {st(a)}) (uuid {q(uid(p.ref+"nc"+str(num)))}))');continue
        if ang==0:b=(a[0]-12.7,a[1]);angle=180;just="right"
        elif ang==180:b=(a[0]+12.7,a[1]);angle=0;just="left"
        else:b=(a[0],a[1]+7.62);angle=0;just="left"
        tag=p.ref+"wire"+str(num)
        schem.append(f'(wire (pts (xy {st(a)}) (xy {st(b)})) (stroke (width 0) (type default)) (uuid {q(uid(tag))}))')
        schem.append(f'(label {q(n)} (at {st(b)} {angle}) (effects (font (size 1.05 1.05)) (justify {just} bottom)) (uuid {q(uid(tag+"label"))}))')
        wired.append((p.ref,num,n,a,b))
# Explicit flags acknowledge external DC supply and return.
for i,(net,x,y) in enumerate([("VPROT",snap(195),snap(87)),("GND",snap(270),snap(87))],1):
    ref="#FLG0"+str(i);tag=uid(ref)
    schem.append(f'(symbol (lib_id "Telemetry:SupplyFlag") (at {pt(x,y)} 0) (unit 1) (in_bom no) (on_board no) (dnp no) (uuid {q(tag)}) {property("Reference",ref,x,y,True)} {property("Value","SUPPLY FLAG",x,y-5.08)} (pin "1" (uuid {q(uid(ref+"pin"))})) (instances (project "carrier" (path {q("/"+ROOT_ID)} (reference {q(ref)}) (unit 1)))))')
    a=(x,y+2.54);b=(x,y+7.62)
    schem.append(f'(wire (pts (xy {st(a)}) (xy {st(b)})) (stroke (width 0) (type default)) (uuid {q(uid(ref+"wire"))}))')
    schem.append(f'(label {q(net)} (at {st(b)} 0) (effects (font (size 1.05 1.05)) (justify left bottom)) (uuid {q(uid(ref+"label"))}))')
for msg,x,y in [("SECURE WIRELESS TELEMETRY | ESP32-C3 MODULE CARRIER",45,12),("U1: choose WROOM-02 onboard antenna OR WROOM-02U external U.FL",140,32),("7-12 V isolated input | 3.3 V UART, I2C, ADC and GPIO expansion",140,44),("Wire stubs with identical net labels are electrically connected. IO18/19 intentionally NC.",140,56),("Rev A engineering draft | native ERC / DRC and bench validation pending",140,68)]:
    schem.append(f'(text {q(msg)} (at {pt(x,y)} 0) (effects (font (size 1.7 1.7)) (justify left)) (uuid {q(uid(msg))}))')
schem.append(")");(HW/"carrier.kicad_sch").write_text("\n".join(schem))
# Audit connectivity: pad/wire pin-net parity and path graph per net.
parity={(p.ref,p.i,p.net) for p in pads if p.net}=={(ref,i,n) for ref,i,n,_,_ in wired}
graph=defaultdict(set)
for n,a,i,b,j,ok in edges:
    if ok:graph[(n,a,i)].add((n,b,j));graph[(n,b,j)].add((n,a,i))
connected=True
for n,ps in groups.items():
    start=(n,ps[0].ref,ps[0].i);seen={start};stack=[start]
    while stack:
        for v in graph[stack.pop()]-seen:seen.add(v);stack.append(v)
    connected &= len(seen)==len(ps)
audit={"check":"generator routing graph and pin/net parity; not KiCad ERC/DRC","parts":len(parts),"named_nets":len(NETS),"connected_pin_assignments":len(wired),"nc_pins":sum(p.net is None for p in pads),"tracks":len(tr),"vias":len(vias),"layers":4,"unresolved":unresolved,"graph_connected":connected,"schematic_pcb_pin_parity":parity,"plane_zones_filled":False}
(RES/"pcb_audit.json").write_text(json.dumps(audit,indent=2)+"\n")
with (RES/"pcb_netlist.csv").open("w",newline="") as ff:
    cw=csv.writer(ff);cw.writerow(["ref","pin","net","x_mm","y_mm"]);cw.writerows((p.ref,p.i,p.net or "NC",p.x,p.y) for p in pads)
with (RES/"pcb_bom.csv").open("w",newline="") as ff:
    cw=csv.writer(ff);cw.writerow(["ref","value","footprint"]);cw.writerows((p.ref,p.value,p.footprint) for p in parts)
# SVG board preview drawn exactly from generated tracks/pads, not a pretend photograph.
scale=12;M=69;X=lambda x:M+x*scale;Y=lambda y:112+y*scale
s=['<svg xmlns="http://www.w3.org/2000/svg" width="1010" height="870" viewBox="0 0 1010 870"><rect width="100%" height="100%" fill="#eff5f4"/><g font-family="Arial,sans-serif">','<text x="42" y="37" font-size="25" font-weight="bold" fill="#133842">Four-layer ESP32-C3 antenna carrier | Rev A</text><text x="42" y="61" font-size="14" fill="#48636d">Native CAD draft · actual generated routes · 72 × 58 mm · not fabrication-verified</text>',
   f'<rect x="{X(0)}" y="{Y(0)}" width="{W*scale}" height="{H*scale}" rx="3" fill="#124b42" stroke="#1c7761" stroke-width="2"/>']
for n,l,a,b in tr:
    s.append(f'<line x1="{X(a[0])}" y1="{Y(a[1])}" x2="{X(b[0])}" y2="{Y(b[1])}" stroke="{("#e6b359" if l==0 else "#68acd6")}" stroke-width="{width(n)*scale}" stroke-linecap="round" opacity=".79"/>')
for n,x,y in vias:s.append(f'<circle cx="{X(x)}" cy="{Y(y)}" r="4.2" fill="#d7b063" stroke="#3f4c47"/><circle cx="{X(x)}" cy="{Y(y)}" r="1.8" fill="#153c39"/>')
for p in parts:
    if p.kind=="module":
        x1,y1=X(p.xy[0]-9),Y(p.xy[1]-13.1);s.append(f'<rect x="{x1}" y="{y1}" width="{18*scale}" height="{20.25*scale}" fill="#a5bec0" fill-opacity=".6" stroke="#d3e3de" stroke-width="2"/><rect x="{x1}" y="{y1}" width="{18*scale}" height="{6*scale}" fill="#cc8040" stroke="#ffdb9f" stroke-width="2" stroke-dasharray="5 3"/><text x="{X(p.xy[0])}" y="{Y(-2.4)}" text-anchor="middle" fill="#20352a" font-size="12">PCB antenna overhang</text>')
    for i,(off,sz) in enumerate(zip(p.offsets,p.sizes),1):
        x,y=p.xy[0]+off[0],p.xy[1]+off[1]
        s.append(f'<rect x="{X(x-sz[0]/2)}" y="{Y(y-sz[1]/2)}" width="{sz[0]*scale}" height="{sz[1]*scale}" rx="2" fill="#ffe0a1" stroke="#815a23"/>')
        if p.through:s.append(f'<circle cx="{X(x)}" cy="{Y(y)}" r="5" fill="#183b38"/>')
    s.append(f'<text x="{X(p.xy[0])}" y="{Y(p.xy[1])+(-30 if p.kind=="module" else -11)}" font-size="12" fill="#e8fff3" font-weight="600" text-anchor="middle">{p.ref}</text>')
s.append(f'<text x="69" y="835" fill="#173041" font-size="14">Gold: top copper · blue: bottom copper · internal GND / 3V3 pours defined, unfilled · {len(tr)} track segments, {len(vias)} vias</text></g></svg>')
(DOC/"pcb_layout.svg").write_text("".join(s),encoding="utf-8")
# Wire-level schematic preview from same pin list, split into readable card columns.
ss=['<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="1145" viewBox="0 0 1200 1145"><rect width="100%" height="100%" fill="#f4f7fa"/><g font-family="Arial,sans-serif" fill="#173041"><text x="35" y="41" font-size="25" font-weight="bold">Carrier schematic | named nets and explicit pin wires</text><text x="35" y="66" font-size="14" fill="#536a79">Matching labels represent shared conductors; generated from the exact PCB pin map.</text>']
# module left full column
p=parts[[p.ref for p in parts].index("U1")]; bx,by=38,95
ss.append(f'<rect x="{bx}" y="{by}" width="365" height="535" rx="8" fill="white" stroke="#c7d4dc"/><text x="{bx+14}" y="{by+26}" font-size="16" font-weight="bold">U1 · ESP32-C3-WROOM</text><rect x="{bx+135}" y="{by+52}" width="95" height="455" fill="#dce9ed" stroke="#8ca6af"/>')
for i,(nm,n) in enumerate(zip(p.names,p.pins)):
    side=i<9 or i==18
    j=i if i<9 else i-9 if i<18 else 9
    y=by+78+j*42
    xa=bx+135 if side else bx+230;xb=bx+24 if side else bx+341;anchor="start" if side else "end"
    ss.append(f'<line x1="{xa}" y1="{y}" x2="{xb}" y2="{y}" stroke="#267d68" stroke-width="2"/><text x="{xb}" y="{y-5}" font-size="11" text-anchor="{anchor}">{html.escape(n or "NC")}</text><text x="{xa+(6 if side else -6)}" y="{y+13}" font-size="10" text-anchor="{anchor}">{i+1} {nm}</text>')
other=[x for x in parts if x.ref!="U1"]
for k,p in enumerate(other):
    col=k%3;row=k//3;x=420+col*252;y=95+row*128
    ss.append(f'<rect x="{x}" y="{y}" width="242" height="118" rx="5" fill="white" stroke="#c7d4dc"/><text x="{x+9}" y="{y+19}" font-size="13" font-weight="bold">{p.ref} · {html.escape(p.value)}</text>')
    for i,n in enumerate(p.pins):
        yy=y+34+i*12; ss.append(f'<rect x="{x+13}" y="{yy-5}" width="5" height="5" fill="#194a45"/><line x1="{x+18}" y1="{yy-2}" x2="{x+46}" y2="{yy-2}" stroke="#267d68" stroke-width="1.5"/><text x="{x+51}" y="{yy+1}" font-size="10">{i+1}  {html.escape(n or "NC")}</text>')
ss.append('<text x="38" y="665" font-size="15" font-weight="bold">Antenna options (one module only)</text><text x="38" y="688" font-size="12">WROOM-02: onboard PCB antenna projecting past edge.</text><text x="38" y="708" font-size="12">WROOM-02U: attach compliant 2.4 GHz external U.FL antenna.</text><text x="38" y="742" font-size="12">Power: current-limited isolated source, fuse,</text><text x="38" y="760" font-size="12">reverse diode, buck, local bypass.</text><text x="38" y="797" font-size="12">No physical antenna, EMC or safety certification.</text></g></svg>')
(DOC/"schematic.svg").write_text("".join(ss),encoding="utf-8")
print(json.dumps(audit,indent=2))






