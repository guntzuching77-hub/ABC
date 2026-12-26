"""Layanan luar diuji lewat jaringan sungguhan ke server tiruan: bentuk permintaan, kunci, dan cara menangani galat."""
import json
import socketserver
import ssl
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from app import config, mailer, providers, whatsapp
from app.adaptive import params
from scripts import check_services

from .content_helpers import voice


@pytest.fixture
def world(monkeypatch):
    """Meta, Azure, dan Claude tiruan. seen = permintaan yang diterima, reply = kode jawaban."""
    seen, reply = [], {"code": 200}

    class Fake(BaseHTTPRequestHandler):
        def answer(self, content=b""):
            seen.append({"path": self.path, "headers": {k.lower(): v for k, v in self.headers.items()}, "body": content})
            if "/stt/" in self.path:
                out = {"RecognitionStatus": "Success", "NBest": [{"Display": "I like my school.", "AccuracyScore": 81, "FluencyScore": 60}]}
            elif self.path.startswith("/v1/messages"):
                keys = json.loads(content)["output_config"]["format"]["schema"]["required"]
                data = {k: {"score": 75, "note": "Baik"} for k in keys if k != "feedback"} | {"feedback": "Teruskan"}
                out = {"id": "msg_1", "type": "message", "role": "assistant", "model": "claude-opus-5-6", "stop_reason": "end_turn",
                       "stop_sequence": None, "content": [{"type": "text", "text": json.dumps(data)}], "usage": {"input_tokens": 1, "output_tokens": 1}}
            else:
                out = {"verified_name": "E-TALE", "messages": [{"id": "wamid.1"}]}
            body = json.dumps(out if reply["code"] == 200 else {"error": {"message": "ditolak"}}).encode()
            self.send_response(reply["code"])
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            self.answer(self.rfile.read(int(self.headers["Content-Length"])))

        def do_GET(self):
            self.answer()

        def log_message(self, *_):
            pass

    server = HTTPServer(("127.0.0.1", 0), Fake)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}"
    for name, value in {"WHATSAPP_URL": url, "WHATSAPP_TOKEN": "token-wa", "WHATSAPP_PHONE_ID": "123", "AZURE_SPEECH_ENDPOINT": url,
                        "AZURE_SPEECH_KEY": "kunci-azure", "SPEAKING_PROVIDER": "azure", "WRITING_PROVIDER": "claude"}.items():
        monkeypatch.setattr(config, name, value)
    monkeypatch.setenv("ANTHROPIC_BASE_URL", url)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "kunci-claude")
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    yield seen, reply
    server.shutdown()
    server.server_close()


def test_whatsapp_request(world):
    seen, reply = world
    whatsapp.send("0812-3456-7890", "Tugas\nbaru", "Baris satu\n\n\tbaris dua     jauh", "en")
    sent = json.loads(seen[0]["body"])
    assert seen[0]["path"] == f"/{config.WHATSAPP_VERSION}/123/messages" and seen[0]["headers"]["authorization"] == "Bearer token-wa"
    assert sent["to"] == "6281234567890" and sent["template"]["language"] == {"code": "en"}
    assert [p["text"] for p in sent["template"]["components"][0]["parameters"]] == ["Tugas baru", "Baris satu baris dua jauh"]
    reply["code"] = 401
    with pytest.raises(OSError):
        whatsapp.send("0812", "a", "b")


def test_speaking_goes_to_azure_then_claude(world, tmp_path):
    seen, _ = world
    (tmp_path / "voice").write_bytes(voice(2))
    name, scores, feedback = providers.speaking({"prompt": "Tell me", "data": {}}, tmp_path / "voice", params.DEFAULTS["speaking"])
    assert "azure" in name and scores["pronunciation"]["score"] == 75 and scores["fluency"]["score"] == 50 and scores["grammar"]["score"] == 75
    assert feedback == "Teruskan"
    assert seen[0]["body"][:4] == b"RIFF" and seen[0]["headers"]["ocp-apim-subscription-key"] == "kunci-azure"
    assert any("kunci-claude" in v for v in seen[1]["headers"].values()) and b"I like my school." in seen[1]["body"]


def test_check_reports_each_service_without_secrets(world, monkeypatch, capsys, client):
    monkeypatch.setattr(config, "SMTP_HOST", "")
    assert check_services.main([]) == 0
    text = capsys.readouterr().out
    assert text.count("BAIK") == 5 and "KOSONG Email" in text
    world[1]["code"] = 400
    assert check_services.main([]) == 1
    text += capsys.readouterr().out
    assert "GAGAL  WhatsApp" in text and "GAGAL  Nilai suara" in text and "HTTP 400" in text
    for secret in ("token-wa", "kunci-azure", "kunci-claude"):
        assert secret not in text


@pytest.fixture
def post_office(tmp_path, monkeypatch):
    """Server email tiruan dengan STARTTLS dan login."""
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=localhost",
                    "-addext", "subjectAltName=DNS:localhost", "-keyout", tmp_path / "key", "-out", tmp_path / "cert"], check=True, capture_output=True)
    secure = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    secure.load_cert_chain(tmp_path / "cert", tmp_path / "key")
    seen = []

    class Fake(socketserver.BaseRequestHandler):
        def handle(self):
            line, locked = self.request, False
            line.sendall(b"220 localhost\r\n")
            try:
                read = line.makefile("rb")
                while command := read.readline().decode().strip():
                    seen.append(("tls " if locked else "") + command)
                    word = command.split()[0].upper()
                    if word == "EHLO":
                        line.sendall(b"250-localhost\r\n250 AUTH PLAIN\r\n" if locked else b"250-localhost\r\n250 STARTTLS\r\n")
                    elif word == "STARTTLS":
                        line.sendall(b"220 ok\r\n")
                        line, locked = secure.wrap_socket(line, server_side=True), True
                        read = line.makefile("rb")
                    elif word == "AUTH":
                        line.sendall(b"235 ok\r\n")
                    elif word == "DATA":
                        line.sendall(b"354 ok\r\n")
                        while (part := read.readline()) != b".\r\n":
                            seen.append(part.decode().strip())
                        line.sendall(b"250 ok\r\n")
                    elif word == "QUIT":
                        line.sendall(b"221 ok\r\n")
                    else:
                        line.sendall(b"250 ok\r\n")
            except OSError:
                pass

    server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Fake)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    for name, value in {"SMTP_HOST": "localhost", "SMTP_PORT": server.server_address[1], "SMTP_USER": "u", "SMTP_PASSWORD": "p"}.items():
        monkeypatch.setattr(config, name, value)
    yield seen, tmp_path / "cert"
    server.shutdown()
    server.server_close()


def test_email_is_encrypted_and_server_is_checked(post_office, monkeypatch):
    seen, certificate = post_office
    with pytest.raises(ssl.SSLCertVerificationError):  # server palsu: password tidak pernah dikirim
        mailer.send("a@example.test", "Halo", "Isi")
    assert not any("AUTH" in s for s in seen)
    monkeypatch.setenv("SSL_CERT_FILE", str(certificate))
    mailer.send("a@example.test", "Halo", "Isi")
    assert any(s.startswith("tls AUTH") for s in seen) and "To: a@example.test" in seen and "Isi" in seen
