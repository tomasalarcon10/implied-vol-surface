"""Film the LinkedIn demo from the built app: outputs/demo.mp4 (1920x1080, 30 fps, silent, captions drawn in the page).

    python src/video.py          # needs playwright (chromium) and ffmpeg; run src/run.py first

Each scene is drawn frame by frame, screenshotted as JPEG and piped into ffmpeg; scenes are joined with the concat demuxer."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
W, H, FPS = 1920, 1080, 30
VW, VH = 1536, 864   # filmed at 80% and scaled up, so text stays readable on a phone
ENC = ["-c:v", "libx264", "-crf", "20", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-r", str(FPS)]
CDN = {"https://cdnjs.cloudflare.com/ajax/libs/plotly.js/2.35.2/plotly.min.js": "PLOTLY_JS"}
CAPTION_CSS = """
#cap{position:fixed;left:50%;bottom:26px;transform:translateX(-50%);background:rgba(31,36,48,.92);color:#fff;font:600 26px Calibri,Carlito,Arial;
padding:14px 28px;border-radius:12px;z-index:99;box-shadow:0 6px 24px rgba(0,0,0,.25);white-space:nowrap}
#cap:empty{display:none}
#cap b{color:#7FD3DE}
"""


def card(title, lines, foot):
    return f"""<html><body style="margin:0;width:{VW}px;height:{VH}px;background:#1F2430;color:#fff;font-family:Calibri,Carlito,Arial;
display:flex;flex-direction:column;justify-content:center;padding:0 120px;box-sizing:border-box">
<div style="font-size:24px;color:#7FD3DE;font-weight:700;letter-spacing:1px">{foot}</div>
<div style="font-size:64px;font-weight:700;margin:18px 0 30px;line-height:1.05">{title}</div>
{''.join(f'<div style="font-size:31px;color:#D5DAE3;margin:10px 0">{l}</div>' for l in lines)}
</body></html>"""


def picture(path, caption):
    return f"""<html><body style="margin:0;width:{VW}px;height:{VH}px;background:#fff;display:flex;align-items:center;justify-content:center">
<img src="{Path(path).resolve().as_uri()}" style="max-width:{VW - 120}px;max-height:{VH - 110}px"><div id="cap">{caption}</div>
<style>{CAPTION_CSS}</style></body></html>"""


class Scene:
    def __init__(self, page, tmp, name):
        self.page, self.name = page, name
        self.path, self.part = tmp / f"{name}.mp4", tmp / f"{name}.part.mp4"
        self.proc = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(FPS), "-c:v", "mjpeg", "-i", "-",
                                      "-vf", f"scale={W}:{H}:flags=lanczos", *ENC, str(self.part)], stdin=subprocess.PIPE)

    def frame(self, n=1):
        b = self.page.screenshot(type="jpeg", quality=92)
        for _ in range(n):
            self.proc.stdin.write(b)

    def hold(self, seconds):
        self.frame(int(seconds * FPS))

    def close(self):
        self.proc.stdin.close()
        if self.proc.wait() != 0:
            raise RuntimeError(f"ffmpeg failed on {self.name}")
        self.part.rename(self.path)
        return self.path


def ease(t):
    return t * t * (3 - 2 * t)


def main():
    from playwright.sync_api import sync_playwright
    m = json.loads((ROOT / "outputs" / "metrics.json").read_text())
    html = (ROOT / "outputs" / "vol_surface.html").read_text(encoding="utf-8")
    for url, env in CDN.items():
        if os.environ.get(env):
            html = html.replace(url, Path(os.environ[env]).resolve().as_uri())
    html = html.replace("</style>", CAPTION_CSS + "</style>").replace("<body>", "<body><div id='cap'></div>")
    tmp = Path(tempfile.mkdtemp())
    app = tmp / "app.html"
    app.write_text(html, encoding="utf-8")
    T, tot = m["tickers"], m["totals"]
    files = []
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=os.environ.get("BP") or None)
        page = b.new_page(viewport={"width": VW, "height": VH})
        cap = lambda s: page.evaluate("t => document.getElementById('cap').innerHTML = t", s)
        page.set_content(card("How does the options market price risk?", [f"{tot['quotes']:,} real option quotes on SPY and six large US stocks, {tot['expiries']} expiries.",
                                                                          "Implied vols by root-finding, an SVI smile per expiry, and a 3D surface."], "PORTFOLIO PROJECT 47"))
        s = Scene(page, tmp, "01_title"); s.hold(3.5); files.append(s.close())
        page.goto(app.as_uri()); page.wait_for_timeout(1500)
        page.evaluate("window.scrollTo(0, 150)")
        s = Scene(page, tmp, "02_spin")
        cap("<b>1</b> &nbsp;SPY: implied vol by strike and maturity, fitted to the market quotes (dots)")
        n = int(4.5 * FPS)
        for i in range(n):
            a = -0.69 + 0.9 * ease(i / n)
            page.evaluate("a => Plotly.relayout('surf', {'scene.camera.eye': {x: 2.2 * Math.cos(a), y: 2.2 * Math.sin(a), z: 0.7}})", a)
            s.frame()
        s.hold(1.0); files.append(s.close())
        s = Scene(page, tmp, "03_skew")
        cap(f"<b>2</b> &nbsp;Downside costs more: 90-day puts at 90% trade {T['SPY']['skew_90d'] * 100:.1f} vol pts above calls at 110%")
        s.hold(4.0); files.append(s.close())
        page.click('#tabs button[data-t="NVDA"]'); page.wait_for_timeout(500)
        s = Scene(page, tmp, "04_nvda")
        cap(f"<b>3</b> &nbsp;NVIDIA: {T['NVDA']['atm_30d'] * 100:.0f}% vol at 30 days, {T['NVDA']['atm_365d'] * 100:.0f}% at 1 year. Near-term risk is priced higher")
        s.hold(4.5); files.append(s.close())
        page.click('#tabs button[data-t="AAPL"]'); page.wait_for_timeout(500)
        s = Scene(page, tmp, "05_aapl")
        cap("<b>4</b> &nbsp;Apple, Microsoft, Amazon: a step up in vol at the late-January expiries, where earnings fall")
        s.hold(4.0); files.append(s.close())
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        page.fill("#cK", "320"); page.fill("#cD", "60"); page.select_option("#cC", "put"); page.wait_for_timeout(200)
        s = Scene(page, tmp, "06_calc")
        cap("<b>5</b> &nbsp;Calculator: read the surface, price the option, or turn any price back into a vol")
        s.hold(1.2)
        for txt in ("1", "10", "10.5", "10.50"):
            page.fill("#cP", txt); page.wait_for_timeout(60); s.frame(int(0.35 * FPS))
        s.hold(2.4); files.append(s.close())
        page.set_content(picture(ROOT / "outputs" / "charts" / "skew_90d.png", "<b>6</b> &nbsp;Relative to its level, the index skew is the steepest: crash protection is the priciest insurance"))
        page.wait_for_timeout(300)
        s = Scene(page, tmp, "07_chart"); s.hold(4.5); files.append(s.close())
        page.set_content(card("<span style='font-size:52px'>github.com/tomasalarcon10/<br>implied-vol-surface</span>",
                              ["Yahoo Finance option chains, forwards from put-call parity, Treasury rates",
                               f"Black-76 inversion, raw SVI, butterfly check on all {tot['expiries']} expiries",
                               "Python model and JavaScript app, parity-tested"], "OPEN SOURCE"))
        s = Scene(page, tmp, "09_end"); s.hold(4.0); files.append(s.close())
        b.close()
    lst = tmp / "list.txt"
    lst.write_text("".join(f"file '{f}'\n" for f in files))
    out, part = ROOT / "outputs" / "demo.mp4", ROOT / "outputs" / "demo.part.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", "-movflags", "+faststart", str(part)], check=True)
    part.replace(out)
    shutil.rmtree(tmp, ignore_errors=True)
    return out


if __name__ == "__main__":
    print(main())
