"""Use KiCad's bundled Python to export local footprints and fill reference planes."""
from pathlib import Path
import pcbnew as k
ROOT=Path(__file__).resolve().parent
H=ROOT/"hardware"; L=H/"Telemetry.pretty";L.mkdir(exist_ok=True)
board=k.LoadBoard(str(H/"carrier_routed_unfilled.kicad_pcb"))
seen=set()
for fp in board.GetFootprints():
    name=str(fp.GetFPID().GetLibItemName())
    if name in seen:continue
    seen.add(name)
    dup=k.FOOTPRINT(fp)
    dup.SetPosition(k.VECTOR2I(0,0))
    dup.SetReference("REF**")
    dup.SetValue(name)
    for pad in dup.Pads():pad.SetNetCode(0)
    k.PCB_IO_KICAD_SEXPR().FootprintSave(str(L),dup)
print("Local footprint files:",sorted(seen))
# KiCad assigns explicit single-pad net names to NC pins; preserve schematic parity.
for fp in board.GetFootprints():
    if fp.GetReference()=="U1":
        for pad in fp.Pads():
            number=str(pad.GetNumber())
            if number in ("13","14"):
                pin="IO18" if number=="13" else "IO19"
                net=k.NETINFO_ITEM(board,f"unconnected-(U1-{pin}-Pad{number})")
                board.Add(net);pad.SetNet(net)
# Save filled board separately; raw PCB remains the independently audited source.
k.ZONE_FILLER(board).Fill(board.Zones())
k.SaveBoard(str(H/"carrier.kicad_pcb"),board)
print("Filled board exported")




