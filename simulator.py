"""Local TCP behavioral emulator; no RF, device timing or hardware is simulated."""
import argparse, socket, time
from protocol import *
from cryptography.exceptions import InvalidTag

class State:
    def __init__(self):
        self.mode=0
        self.start=time.monotonic()
    def dispatch(self,payload,seq):
        cmd=payload[0]
        ok=cmd in (1,2) and len(payload)==1
        if cmd==3 and len(payload)==2 and payload[1] in (0,1):
            self.mode=payload[1]; ok=True
        uptime=int((time.monotonic()-self.start)*1000)&0xffffffff
        return TELEMETRY.pack(0 if ok else 1,cmd,self.mode,-127,uptime,seq)

def serve_connection(sock,psk,state):
    sock.settimeout(5)
    try:
        keys=server_hello(sock,psk)
        last=0
        while last<CAP:
            seq,payload=read_frame(sock,keys[0],COMMAND,last)
            last=seq
            sock.sendall(seal(keys[1],RESPONSE,seq,state.dispatch(payload,seq)))
    except (EOFError,OSError,ValueError,InvalidTag):
        pass
    finally:
        sock.close()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port",type=int,default=8765)
    args=p.parse_args()
    with socket.socket() as listener:
        listener.bind(("127.0.0.1",args.port)); listener.listen(4)
        print("Loopback simulator on port",args.port,flush=True)
        state=State()
        while True:
            sock,_=listener.accept(); serve_connection(sock,key_from_env(),state)
if __name__=="__main__": main()
