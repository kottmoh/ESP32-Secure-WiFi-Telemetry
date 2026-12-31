"""Wire protocol for a local, pre-shared-key engineering prototype."""
import os, socket, struct
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

HEADER = struct.Struct("!2sBBIHH")
TELEMETRY = struct.Struct("!BBBbIH")
TAG, MAX, CAP, COMMAND, RESPONSE = 16, 64, 4096, 1, 2
INFO = b"esp32-c3-telemetry/v1"

def key_from_env():
    raw = os.environ.get("TELEMETRY_PSK", "")
    if len(raw) != 64:
        raise ValueError("Set TELEMETRY_PSK to 64 hexadecimal characters")
    key = bytes.fromhex(raw)
    if len(key) != 32 or not any(key):
        raise ValueError("Expected a nonzero 32-byte PSK")
    return key

def derive(psk, server, client):
    if len(psk)!=32 or len(server)!=32 or len(client)!=32:
        raise ValueError("Invalid key/hello size")
    out=HKDF(algorithm=hashes.SHA256(), length=64, salt=server+client, info=INFO).derive(psk)
    return out[:32],out[32:]

def nonce(seq):
    return b"\0"*8 + struct.pack("!I",seq)

def seal(key, kind, seq, payload):
    if kind not in (COMMAND, RESPONSE) or not 1<=seq<=CAP or not 1<=len(payload)<=MAX:
        raise ValueError("Invalid frame")
    header=HEADER.pack(b"ST",1,kind,seq,len(payload),0)
    return header+AESGCM(key).encrypt(nonce(seq),payload,header)

def parse_header(header, kind, last):
    magic,version,typ,seq,n,pad=HEADER.unpack(header)
    if (magic,version,typ,pad)!=(b"ST",1,kind,0) or not 1<=n<=MAX or not (seq==last+1 and 1<=seq<=CAP):
        raise ValueError("Bad frame header or replay/out-of-order")
    return seq,n

def open_frame(key, kind, last, frame):
    if len(frame)<HEADER.size: raise ValueError("Truncated header")
    head=frame[:HEADER.size]
    seq,n=parse_header(head,kind,last)
    if len(frame)!=HEADER.size+n+TAG: raise ValueError("Bad frame length")
    return seq,AESGCM(key).decrypt(nonce(seq),frame[HEADER.size:],head)

def recv_exact(sock, count):
    data=bytearray()
    while len(data)<count:
        chunk=sock.recv(count-len(data))
        if not chunk: raise EOFError("Connection closed")
        data.extend(chunk)
    return bytes(data)

def read_frame(sock,key,kind,last):
    head=recv_exact(sock,HEADER.size)
    seq,n=parse_header(head,kind,last)
    return open_frame(key,kind,last,head+recv_exact(sock,n+TAG))

def client_hello(sock,psk):
    hello=recv_exact(sock,36)
    if hello[:4]!=b"ST1S": raise ValueError("Bad server hello")
    client=os.urandom(32)
    sock.sendall(b"ST1C"+client)
    return derive(psk,hello[4:],client)

def server_hello(sock,psk):
    server=os.urandom(32)
    sock.sendall(b"ST1S"+server)
    hello=recv_exact(sock,36)
    if hello[:4]!=b"ST1C": raise ValueError("Bad client hello")
    return derive(psk,server,hello[4:])

def decode_status(data):
    status,command,mode,rssi,uptime_ms,accepted=TELEMETRY.unpack(data)
    return dict(status=status,command=command,mode=mode,rssi_dBm=rssi,
                uptime_ms=uptime_ms,accepted_in_session=accepted)
