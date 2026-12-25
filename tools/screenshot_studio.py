"""Ambil screenshot Edit Studio lewat Chrome DevTools Protocol.

Perlu server ClipForge jalan (default http://127.0.0.1:7860) dan Google Chrome
terpasang. Dipakai untuk bikin gambar di docs/ supaya README tidak pakai
screenshot manual yang cepat basi.

Contoh:
    python tools/screenshot_studio.py --job job_abc123
    python tools/screenshot_studio.py --job job_abc123 --seek 2.4 --tab teks
    python tools/screenshot_studio.py --job job_abc123 --all --out docs
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request

try:
    import websockets
except ImportError:  # pragma: no cover
    sys.exit("butuh paket 'websockets' (ikut terpasang lewat uvicorn[standard])")

CHROME_CANDIDATES = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    "/usr/bin/google-chrome",
    "/usr/bin/chromium",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
]

TABS = ["teks", "caption", "audio", "skill", "klip"]
DOC_TABS = ["teks", "caption", "skill", "klip"]  # yang dipakai README


def find_chrome() -> str:
    env = os.environ.get("CHROME")
    if env and os.path.exists(env):
        return env
    for path in CHROME_CANDIDATES:
        if os.path.exists(path):
            return path
    found = shutil.which("chrome") or shutil.which("google-chrome") or shutil.which("chromium")
    if found:
        return found
    sys.exit("Chrome tidak ditemukan. Set env CHROME ke path chrome.exe")


class Session:
    """Satu target tab + helper kirim/terima CDP."""

    def __init__(self, ws, sid: str):
        self.ws = ws
        self.sid = sid
        self._id = 0

    async def send(self, method: str, params: dict | None = None):
        self._id += 1
        mid = self._id
        msg = {"id": mid, "method": method, "params": params or {}}
        if self.sid:
            msg["sessionId"] = self.sid
        await self.ws.send(json.dumps(msg))
        while True:
            raw = json.loads(await self.ws.recv())
            if raw.get("id") != mid:
                continue
            if "error" in raw:
                raise RuntimeError(f"{method}: {raw['error']}")
            return raw.get("result", {})

    async def eval(self, expression: str):
        res = await self.send("Runtime.evaluate", {
            "expression": expression, "returnByValue": True, "awaitPromise": True,
        })
        return res.get("result", {}).get("value")

    async def wait_video(self, seek: float, timeout: float = 25.0) -> dict | None:
        """Tunggu <video> siap dan sudah di frame yang diminta."""
        deadline = time.time() + timeout
        probe = None
        while time.time() < deadline:
            probe = await self.eval("""(() => {
              const v = document.getElementById('stVideo');
              if (!v) return {err: 'no video'};
              return {rs: v.readyState, t: v.currentTime, w: v.videoWidth,
                      h: v.videoHeight, err: v.error && v.error.code,
                      paused: v.paused, open: !!document.getElementById('studio') &&
                      !document.getElementById('studio').classList.contains('hidden')};
            })()""")
            if probe and probe.get("open") and probe.get("rs", 0) >= 2 and probe.get("w"):
                if seek <= 0 or abs(probe.get("t", 0) - seek) <= 0.35:
                    # satu tick lagi supaya overlay caption sempat dilukis
                    await asyncio.sleep(0.35)
                    return probe
            await asyncio.sleep(0.25)
        return probe

    async def shot(self, path: str):
        await asyncio.sleep(0.15)
        geom = await self.eval("""(() => {
          const q = s => document.querySelector(s);
          const r = e => e ? [Math.round(e.getBoundingClientRect().top),
                              Math.round(e.getBoundingClientRect().height)] : null;
          return {vh: innerHeight, canvas: r(q('.st-canvas')), stage: r(q('.st-stage')),
                  tl: r(q('.st-tl')), gutter: r(q('.st-tl-gutter')),
                  scrollH: document.documentElement.scrollHeight};
        })()""")
        data = await self.send("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": False})
        os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
        with open(path, "wb") as f:
            f.write(base64.b64decode(data["data"]))
        self.geometry = geom
        return os.path.getsize(path)


async def shoot(url: str, out: str, wait: float, seek: float, chrome: str,
                width: int, height: int, scale: float, clicks: str = "") -> None:
    port = free_port()
    profile = os.path.join(os.environ.get("TEMP", "/tmp"), "clipforge-shot")
    os.makedirs(profile, exist_ok=True)
    proc = subprocess.Popen([
        chrome, "--headless=new", f"--remote-debugging-port={port}",
        f"--user-data-dir={profile}", f"--window-size={width},{height}",
        "--hide-scrollbars", "--no-first-run", "--no-default-browser-check",
        "--autoplay-policy=no-user-gesture-required",
        "--disable-features=CalculateNativeWinOcclusion",
        "about:blank",
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        version = None
        for _ in range(100):
            try:
                version = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=2))
                break
            except Exception:
                time.sleep(0.15)
        if not version:
            raise SystemExit("devtools chrome tidak siap")

        async with websockets.connect(version["webSocketDebuggerUrl"], max_size=64 << 20) as ws:
            root = Session(ws, "")
            target = await root.send("Target.createTarget", {"url": "about:blank"})
            attached = await root.send("Target.attachToTarget", {"targetId": target["targetId"], "flatten": True})
            page = Session(ws, attached["sessionId"])
            await page.send("Page.enable")
            await page.send("Runtime.enable")
            await page.send("Network.enable")
            await page.send("Network.setCacheDisabled", {"cacheDisabled": True})
            await page.send("Emulation.setDeviceMetricsOverride", {
                "width": width, "height": height, "deviceScaleFactor": scale, "mobile": False,
            })
            await page.send("Page.navigate", {"url": url})
            await asyncio.sleep(max(wait, 0))
            probe = await page.wait_video(seek)
            for sel in [c.strip() for c in clicks.split(";;") if c.strip()]:
                hit = await page.eval(
                    "(() => { const e = document.querySelector(%s); if (!e) return false;"
                    " e.click(); return true; })()" % json.dumps(sel))
                if not hit:
                    print(f"  ! selector tidak ketemu: {sel}")
                await asyncio.sleep(0.45)
            size = await page.shot(out)
            print(f"{out}  {size / 1024:.0f} KB  frame={probe.get('t') if probe else '?'}s "
                  f"{probe.get('w') if probe else '?'}x{probe.get('h') if probe else '?'}", flush=True)
            print(f"  viewport {page.geometry}", flush=True)
    finally:
        kill_tree(proc)


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def kill_tree(proc) -> None:
    """Chrome headless bikin banyak proses anak; matikan satu keluarga."""
    if proc.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        proc.terminate()
    try:
        proc.wait(timeout=8)
    except Exception:
        proc.kill()


def main() -> None:
    ap = argparse.ArgumentParser(description="Screenshot Edit Studio lewat CDP.")
    ap.add_argument("--base", default="http://127.0.0.1:7860")
    ap.add_argument("--job", required=True, help="id job, mis. job_c94e50538f")
    ap.add_argument("--clip", default="clip_1")
    ap.add_argument("--seek", type=float, default=2.4, help="detik frame yang mau ditampilkan")
    ap.add_argument("--tab", default="teks", choices=TABS)
    ap.add_argument("--all", action="store_true", help="render tab teks/caption/skill/klip ke studio-<tab>.png")
    ap.add_argument("--out", default="docs")
    ap.add_argument("--width", type=int, default=1440)
    ap.add_argument("--height", type=int, default=1000)
    ap.add_argument("--scale", type=float, default=1.0)
    ap.add_argument("--wait", type=float, default=4.0, help="jeda awal sebelum nunggu video")
    ap.add_argument("--click", default="", help="selector CSS yang diklik sebelum screenshot, pisah dengan ';;'")
    args = ap.parse_args()

    chrome = find_chrome()
    tabs = DOC_TABS if args.all else [args.tab]
    preset = {"teks": ".st-layer[data-st='sel-ov']"}
    for tab in tabs:
        url = (f"{args.base}/?cb={int(time.time())}&tab={tab}"
               f"#studio/{args.job}/{args.clip}?t={args.seek}")
        name = f"studio-{tab}.png" if args.all else os.path.basename(args.out)
        out = os.path.join(args.out, name) if args.all or os.path.isdir(args.out) else args.out
        clicks = args.click or (preset.get(tab, "") if args.all else "")
        try:
            asyncio.run(asyncio.wait_for(
                shoot(url, out, args.wait, args.seek, chrome,
                      args.width, args.height, args.scale, clicks),
                timeout=120))
        except (asyncio.TimeoutError, TimeoutError):
            print(f"{out}  ! timeout, chrome tidak merespons", flush=True)


if __name__ == "__main__":
    main()
