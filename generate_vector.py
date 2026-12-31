"""Generate deterministic interoperability vectors; never use fixture keys in deployment."""
from pathlib import Path
import json
from protocol import derive,seal,COMMAND
ROOT=Path(__file__).resolve().parent
v={"PSK":bytes(range(32)),"SERVER":bytes(range(32,64)),"CLIENT":bytes(range(64,96)),"PLAIN":bytes([3,1])}
v["KEYS"]=b"".join(derive(v["PSK"],v["SERVER"],v["CLIENT"]))
v["FRAME"]=seal(v["KEYS"][:32],COMMAND,1,v["PLAIN"])
lines=["/* Deterministic public test vectors only. Do not provision these keys. */","#pragma once","#include <stdint.h>"]
for k,b in v.items(): lines.append("static const uint8_t V_"+k+"[]={"+",".join(f"0x{i:02x}" for i in b)+"};")
(ROOT/"main"/"test_vector.h").write_text("\n".join(lines)+"\n")
(ROOT/"results"/"vector.json").write_text(json.dumps({k.lower():b.hex() for k,b in v.items()},indent=2)+"\n")
