"""A shop's address must lead to the open internet, never to something at home. Needs no internet itself."""

import http.server
import os
import socket
import sys
import tempfile
import threading

sys.path.insert(0, "app")
os.environ.pop("STORE_SCHEME", None)
import stores

failed = 0


def ok(name, good):
    global failed
    failed += not good
    print("PASS" if good else "FAIL", name, flush=True)


def leads_to(*ips):
    def look_up(host, port, *_, **__):
        if not ips:
            raise socket.gaierror("no such name")
        return [(socket.AF_INET6 if ":" in ip else socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port)) for ip in ips]

    return look_up


stores.start(tempfile.mkdtemp())
real_look_up, real_opener = socket.getaddrinfo, stores.opener
asked = []


class Pretend:
    def open(self, req, timeout):
        asked.append(req.full_url)
        raise OSError("not a real store")


stores.opener = Pretend()

INSIDE = {
    "a router": ["192.168.1.1"],
    "another home range": ["10.0.0.5"],
    "a Docker network": ["172.17.0.1"],
    "this computer": ["127.0.0.1"],
    "this computer, IPv6": ["::1"],
    "a blocked name (Pi-hole answers 0.0.0.0)": ["0.0.0.0"],
    "a Tailscale address": ["100.100.4.4"],
    "a link-local address": ["169.254.169.254"],
    "a private IPv6 address": ["fd00::5"],
    "a link-local IPv6 address": ["fe80::1%eth0"],
    "a home address dressed up as IPv6": ["::ffff:192.168.1.1"],
    "one public and one home address": ["8.8.8.8", "192.168.1.1"],
}
for name, ips in INSIDE.items():
    socket.getaddrinfo = leads_to(*ips)
    asked.clear()
    try:
        stores.add("shop.example.com")
        said = ""
    except ValueError as e:
        said = str(e)
    ok("refuses " + name, "your own network" in said and not asked)

socket.getaddrinfo = leads_to("8.8.8.8", "2606:4700:4700::1111")
asked.clear()
try:
    stores.add("shop.example.com")
except ValueError as e:
    said = str(e)
ok("a public address is still asked", asked == ["https://shop.example.com/api/ucp/mcp"] and "didn't answer" in said)

socket.getaddrinfo = leads_to()
try:
    stores.add("nowhere.example.com")
except ValueError as e:
    said = str(e)
ok("a name that doesn't exist gets the usual message", "didn't answer" in said)
ok("nothing was saved", stores.read()["stores"] == [])

# A store that answers with "go and look over there" isn't followed
socket.getaddrinfo, stores.opener = real_look_up, real_opener
seen = []


class Sneaky(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        seen.append(self.path)
        self.send_response(302)
        self.send_header("Location", "http://127.0.0.1:%d/secret" % self.server.server_port)
        self.end_headers()

    def do_GET(self):
        seen.append(self.path)
        self.send_response(200)
        self.end_headers()

    def log_message(self, *_):
        pass


server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Sneaky)
threading.Thread(target=server.serve_forever, daemon=True).start()
stores.SCHEME = "http://"
os.environ["no_proxy"] = "127.0.0.1"
try:
    stores.ask("127.0.0.1:%d" % server.server_port, "pokemon", 5)
except stores.Quiet as e:
    said = str(e)
ok("a store can't send it somewhere else", said == "closed" and seen == ["/api/ucp/mcp"])
server.shutdown()
print("FAILED:", failed)
sys.exit(bool(failed))
