"""No live network traffic: test the resolver policy and a pinned loopback fixture."""
import socket
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

import pytest

from app.services import rss_parser as parser


@pytest.mark.parametrize("address", ["127.0.0.1","10.1.2.3","192.168.1.1","172.16.1.1",
                                    "169.254.169.254","100.64.0.10","0.0.0.0","::1",
                                    "fc00::1","fe80::1","::ffff:127.0.0.1","64:ff9b::7f00:1","224.0.0.1"])
def test_unsafe_destination(address):
    with pytest.raises((ValueError,OSError)):
        parser._resolve_public_ips(address,80)


def test_mixed_dns_answer_rejected(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a,**kw:[
        (socket.AF_INET,socket.SOCK_STREAM,6,"",("93.184.215.14",80)),
        (socket.AF_INET,socket.SOCK_STREAM,6,"",("192.168.1.1",80)),
    ])
    with pytest.raises(ValueError):
        parser._resolve_public_ips("mixed.invalid",80)


@pytest.mark.parametrize("url",["ftp://example.org/rss","http://user:secret@example.org/rss","file:///etc/passwd"])
def test_wrong_scheme_or_credentials(url):
    with pytest.raises(parser.FeedError):
        parser.fetch_and_parse(url)


def test_pinned_socket_and_redirect_revalidated(monkeypatch):
    calls=[]
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            calls.append((self.path,self.headers['Host']))
            if self.path=="/redirect":
                self.send_response(302);self.send_header("Location","http://127.0.0.1:1/internal")
                self.end_headers();return
            body=b'<rss version="2.0"><channel><title>Test</title><item><title>Headline</title><guid>x</guid></item></channel></rss>'
            self.send_response(200);self.send_header("Content-Type","application/rss+xml")
            self.send_header("Content-Length",str(len(body)));self.end_headers();self.wfile.write(body)
    with ThreadingHTTPServer(("127.0.0.1",0),Handler) as server:
        thread=Thread(target=server.serve_forever,daemon=True);thread.start()
        original=parser._resolve_public_ips
        # Only this one exact synthetic host/port may hit the test fixture.
        monkeypatch.setattr(parser,"_resolve_public_ips",
            lambda host,port:["127.0.0.1"] if (host,port)==("fixture.invalid",server.server_port) else original(host,port))
        try:
            url=f"http://fixture.invalid:{server.server_port}"
            assert parser.fetch_and_parse(url+"/feed")[0].title=="Headline"
            with pytest.raises(parser.FeedError):parser.fetch_and_parse(url+"/redirect")
            assert calls==[("/feed",f"fixture.invalid:{server.server_port}"),("/redirect",f"fixture.invalid:{server.server_port}")]
        finally:server.shutdown();thread.join()
