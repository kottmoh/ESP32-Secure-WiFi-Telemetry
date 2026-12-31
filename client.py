"""Laptop CLI: use an explicitly supplied local ESP32 IP or simulator address."""
import argparse, json, socket
from protocol import *

def exchange(sock,keys,seq,payload):
    sock.sendall(seal(keys[0],COMMAND,seq,payload))
    received,data=read_frame(sock,keys[1],RESPONSE,seq-1)
    answer=decode_status(data)
    if received!=seq or answer["command"]!=payload[0]:
        raise ValueError("Response does not match request")
    return answer

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host")
    parser.add_argument("command",choices=["ping","status","mode0","mode1"])
    parser.add_argument("--port",type=int,default=8765)
    args=parser.parse_args()
    payload={"ping":b"\x01","status":b"\x02","mode0":b"\x03\x00","mode1":b"\x03\x01"}[args.command]
    with socket.create_connection((args.host,args.port),timeout=5) as sock:
        keys=client_hello(sock,key_from_env())
        print(json.dumps(exchange(sock,keys,1,payload),indent=2))
if __name__=="__main__": main()
