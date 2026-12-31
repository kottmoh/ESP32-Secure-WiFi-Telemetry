import json, socket, threading, unittest, random
from pathlib import Path
from cryptography.exceptions import InvalidTag
from protocol import *
from simulator import State, serve_connection
from client import exchange

PSK=bytes(range(32))
class Tests(unittest.TestCase):
    def setUp(self):
        self.keys=derive(PSK,bytes(range(32,64)),bytes(range(64,96)))
    def test_known_vector(self):
        v=json.loads((Path(__file__).resolve().parents[1]/"results/vector.json").read_text())
        self.assertEqual(b"".join(self.keys).hex(),v["keys"])
        self.assertEqual(seal(self.keys[0],COMMAND,1,b"\x03\x01").hex(),v["frame"])
    def test_direction_separation(self):
        self.assertNotEqual(*self.keys)
        frame=seal(self.keys[0],COMMAND,1,b"\x01")
        with self.assertRaises(InvalidTag): open_frame(self.keys[1],COMMAND,0,frame)
    def test_hello_changes_keys(self):
        self.assertNotEqual(self.keys,derive(PSK,b"X"*32,b"Y"*32))
    def test_every_frame_bit(self):
        frame=seal(self.keys[0],COMMAND,1,b"\x03\x01")
        for pos in range(len(frame)*8):
            wrong=bytearray(frame);wrong[pos//8]^=1<<(pos%8)
            with self.assertRaises((ValueError,InvalidTag)): open_frame(self.keys[0],COMMAND,0,bytes(wrong))
    def test_wrong_psk(self):
        frame=seal(self.keys[0],COMMAND,1,b"\x01")
        wrong=derive(b"Z"*32,bytes(range(32,64)),bytes(range(64,96)))
        with self.assertRaises(InvalidTag): open_frame(wrong[0],COMMAND,0,frame)
    def test_replay(self):
        frame=seal(self.keys[0],COMMAND,1,b"\x01")
        self.assertEqual(open_frame(self.keys[0],COMMAND,0,frame),(1,b"\x01"))
        with self.assertRaises(ValueError): open_frame(self.keys[0],COMMAND,1,frame)
    def test_replay_across_sessions(self):
        frame=seal(self.keys[0],COMMAND,1,b"\x01")
        with self.assertRaises(InvalidTag): open_frame(derive(PSK,b"Z"*32,b"Y"*32)[0],COMMAND,0,frame)
    def test_skipped_sequence(self):
        with self.assertRaises(ValueError): open_frame(self.keys[0],COMMAND,0,seal(self.keys[0],COMMAND,2,b"\x01"))
    def test_bounds(self):
        for s,msg in [(0,b"x"),(CAP+1,b"x"),(1,b""),(1,b"x"*65)]:
            with self.assertRaises(ValueError): seal(self.keys[0],COMMAND,s,msg)
        for n in (1,64):
            frame=seal(self.keys[0],COMMAND,CAP,b"x"*n)
            self.assertEqual(open_frame(self.keys[0],COMMAND,CAP-1,frame)[1],b"x"*n)
    def test_truncated_and_extended(self):
        frame=seal(self.keys[0],COMMAND,1,b"x")
        for f in (frame[:-1],frame+b"x",frame[:5]):
            with self.assertRaises(ValueError): open_frame(self.keys[0],COMMAND,0,f)
    def test_random_roundtrip(self):
        rng=random.Random(2026)
        for seq in range(1,257):
            msg=rng.randbytes(rng.randint(1,64))
            self.assertEqual(open_frame(self.keys[0],COMMAND,seq-1,seal(self.keys[0],COMMAND,seq,msg)),(seq,msg))
    def test_socket_commands(self):
        client,server=socket.socketpair();state=State()
        th=threading.Thread(target=serve_connection,args=(server,PSK,state));th.start()
        try:
            keys=client_hello(client,PSK)
            self.assertEqual(exchange(client,keys,1,b"\x01")["status"],0)
            self.assertEqual(exchange(client,keys,2,b"\x03\x01")["mode"],1)
            self.assertEqual(exchange(client,keys,3,b"\x02")["mode"],1)
            self.assertEqual(exchange(client,keys,4,b"\x03\x09")["status"],1)
            self.assertEqual(state.mode,1)
        finally: client.close();th.join(6)
        self.assertFalse(th.is_alive())
    def test_tamper_does_not_dispatch(self):
        client,server=socket.socketpair();state=State()
        th=threading.Thread(target=serve_connection,args=(server,PSK,state));th.start()
        try:
            keys=client_hello(client,PSK)
            frame=bytearray(seal(keys[0],COMMAND,1,b"\x03\x01"));frame[-1]^=1
            client.sendall(frame);self.assertEqual(client.recv(1),b"")
        finally: client.close();th.join(6)
        self.assertEqual(state.mode,0)
    def test_fragmentation(self):
        client,server=socket.socketpair(); state=State()
        th=threading.Thread(target=serve_connection,args=(server,PSK,state));th.start()
        try:
            keys=client_hello(client,PSK)
            for byte in seal(keys[0],COMMAND,1,b"\x03\x01"): client.sendall(bytes([byte]))
            _,data=read_frame(client,keys[1],RESPONSE,0)
            self.assertEqual(decode_status(data)["mode"],1)
        finally: client.close();th.join(6)
if __name__=="__main__": unittest.main()
