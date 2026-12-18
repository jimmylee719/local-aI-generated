"""iPhone 當 Blender 攝影機：手機開網頁 → 陀螺儀姿態即時送到這台 Mac → Blender（live_phone.py）跟著轉；
也可以在手機上按「錄」，停下時軌跡存成 handheld JSON，之後用 handheld.apply() 套到任何場景。
只用 Python 標準庫，不連外網。

    python3 -I server.py            # 只聽 127.0.0.1（本機測試，手機連不到）
    python3 -I server.py --lan      # 聽區域網路，手機才連得到（會印出網址）；用完就關

iPhone Safari 只在 https 網頁給陀螺儀，所以第一次會用 openssl 產生自簽憑證
（存在 ~/ai-studio/logs/phonecam/，不進 git）。手機打開網址時 Safari 會警告「不是私人連線」，
點「顯示詳細資訊 → 瀏覽此網站」即可；這個憑證只用在這台 Mac 和你的手機之間。
錄好的軌跡存到 AI素材/3d/handheld/tracks/<時間>.json。
"""
import argparse, json, os, socket, ssl, subprocess, threading, time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
STUDIO = os.environ.get("AI_STUDIO", os.path.expanduser("~/ai-studio"))
CERT_DIR = os.path.join(STUDIO, "logs", "phonecam")
LATEST = {"t": 0, "q": [1, 0, 0, 0], "pos": [0, 0, 0], "lens": 26, "rec": False, "seq": 0}
LOCK = threading.Lock()
FRAME = {"jpg": b""}


def output_dir():
    try:
        out = json.load(open(os.path.join(STUDIO, "settings.json"))).get("output")
    except Exception:
        out = None
    base = os.environ.get("AI_OUTPUT") or out or os.path.expanduser("~/Desktop/AI素材")
    d = os.path.join(base, "3d", "handheld", "tracks")
    os.makedirs(d, exist_ok=True)
    return d


def ensure_cert():
    os.makedirs(CERT_DIR, exist_ok=True)
    crt, key = os.path.join(CERT_DIR, "cert.pem"), os.path.join(CERT_DIR, "key.pem")
    if not os.path.exists(crt):
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "825",
                        "-keyout", key, "-out", crt, "-subj", "/CN=ai-studio-phonecam"], check=True,
                       capture_output=True)
        os.chmod(key, 0o600)
    return crt, key


class H(BaseHTTPRequestHandler):
    def log_message(self, fmt, *a):
        if not self.path.startswith(("/pose", "/latest", "/frame")) or LATEST["seq"] % 150 == 1:
            print(self.address_string(), fmt % a, flush=True)

    def _send(self, code, body, ctype="application/json"):
        b = body if isinstance(body, bytes) else body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            return self._send(200, open(os.path.join(HERE, "index.html"), "rb").read(), "text/html; charset=utf-8")
        if self.path.startswith("/frame.jpg"):
            if not FRAME["jpg"]:
                return self._send(204, b"", "image/jpeg")
            return self._send(200, FRAME["jpg"], "image/jpeg")
        if self.path == "/latest":
            with LOCK:
                return self._send(200, json.dumps(LATEST))
        self._send(404, "{}")

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0) or 0)
        if n > 20_000_000:
            return self._send(413, "{}")
        if self.path == "/frame":                      # Blender 送來的鏡頭畫面（只收本機）
            body = self.rfile.read(n)
            if self.client_address[0] == "127.0.0.1":
                FRAME["jpg"] = body
            return self._send(200, "{}")
        try:
            data = json.loads(self.rfile.read(n) or b"{}")
        except Exception:
            return self._send(400, '{"error":"bad json"}')
        if self.path == "/pose":
            with LOCK:
                for k in ("q", "pos", "lens", "rec"):
                    if k in data:
                        LATEST[k] = data[k]
                if data.get("reset"):
                    LATEST["reset"] = LATEST.get("reset", 0) + 1
                LATEST["t"] = time.time(); LATEST["seq"] += 1
            return self._send(200, "{}")
        if self.path == "/track":
            if not isinstance(data.get("samples"), list) or not data["samples"]:
                return self._send(400, '{"error":"no samples"}')
            data["source"] = "phone"
            p = os.path.join(output_dir(), f"{datetime.now():%Y%m%d_%H%M%S}.json")
            json.dump(data, open(p, "w"))
            print("存好軌跡：", p, len(data["samples"]), "筆")
            return self._send(200, json.dumps({"saved": os.path.basename(p)}))
        self._send(404, "{}")


def lan_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1)); return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        s.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lan", action="store_true", help="聽區域網路（手機要連時才開）")
    ap.add_argument("--port", type=int, default=8797)
    ap.add_argument("--http", action="store_true", help="不用 https（只給本機測試；iPhone 會拿不到陀螺儀）")
    a = ap.parse_args()
    host = "0.0.0.0" if a.lan else "127.0.0.1"
    # macOS 允許 127.0.0.1 和 0.0.0.0 同時綁同一個埠：舊的本機伺服器還開著時，Blender 會讀到舊的、手機送到新的
    with socket.socket() as chk:
        if chk.connect_ex(("127.0.0.1", a.port)) == 0:
            raise SystemExit(f"埠 {a.port} 已經有伺服器在跑（可能是上次沒關的），先關掉它再開。")
    srv = ThreadingHTTPServer((host, a.port), H)
    scheme = "http"
    if not a.http:
        crt, key = ensure_cert()
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); ctx.load_cert_chain(crt, key)
        srv.socket = ctx.wrap_socket(srv.socket, server_side=True); scheme = "https"
    shown = lan_ip() if a.lan else "127.0.0.1"
    print(f"手機打開：{scheme}://{shown}:{a.port}/   （Ctrl+C 結束）")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
