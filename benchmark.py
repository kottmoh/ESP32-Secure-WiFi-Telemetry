"""Measure localhost round trips, not ESP32 radio performance."""
import socket,threading,time,statistics,json
from pathlib import Path
from protocol import *
from simulator import State,serve_connection
from client import exchange
ROOT=Path(__file__).resolve().parent
# Fixture PSK for local tests only; never use on deployment.
psk=bytes(range(32))
with socket.socket() as listener:
    listener.bind(("127.0.0.1",0));listener.listen(1)
    def serve():
        s,_=listener.accept();s.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
        serve_connection(s,psk,State())
    th=threading.Thread(target=serve);th.start()
    rtt=[]
    with socket.create_connection(listener.getsockname(),timeout=5) as c:
        c.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
        keys=client_hello(c,psk)
        for seq in range(1,521):
            t=time.perf_counter_ns(); reply=exchange(c,keys,seq,b"\x02")
            elapsed=(time.perf_counter_ns()-t)/1e6
            assert reply["status"]==0 and reply["accepted_in_session"]==seq
            if seq>20:rtt.append(elapsed)
    th.join(6);assert not th.is_alive()
rtt.sort()
summary={"environment":"localhost TCP Python client and Python behavioral simulator; excludes ESP32/RF",
         "warmup":20,"samples":len(rtt),"successful_responses":520,"median_ms":statistics.median(rtt),"p95_ms":rtt[int(.95*(len(rtt)-1))],"max_ms":max(rtt),
          "bytes_per_status_request":29,"bytes_per_status_response":38}
(ROOT/"results"/"loopback.json").write_text(json.dumps(summary,indent=2)+"\n")
print(json.dumps(summary,indent=2))
