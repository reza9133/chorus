"""Checks chapter seeking on a server WITHOUT Range support (blob fallback) and one WITH Range support."""
import functools, http.server, re, subprocess, threading, time, pathlib
from playwright.sync_api import sync_playwright
ROOT = pathlib.Path(__file__).resolve().parents[2]
CHAPTER = 10  # the chapter the test clicks; its start time is read from src/chapters.js so a re-recorded video cannot desync the test
CHAPTER_T = [int(t) for t in re.findall(r'\bt:\s*(\d+)', (ROOT / 'src/chapters.js').read_text(encoding='utf-8'))][CHAPTER]
class NoRange(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
    def handle(self):
        try: super().handle()
        except (ConnectionResetError, BrokenPipeError): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 4193), functools.partial(NoRange, directory=str(ROOT / 'dist'))); threading.Thread(target=srv.serve_forever, daemon=True).start()
vp = subprocess.Popen(['npx', 'vite', 'preview', '--port', '4194', '--strictPort'], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); time.sleep(3)
ok = True
with sync_playwright() as p:
    b = p.chromium.launch()
    for name, base in (('no-Range server', 'http://127.0.0.1:4193'), ('Range server', 'http://localhost:4194')):
        for page_name in ('demo.html', 'index.html'):
            pg = b.new_page(viewport={'width': 1280, 'height': 900}); errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
            pg.goto(f'{base}/{page_name}'); pg.wait_for_timeout(1500)
            vsel = '#v' if page_name == 'demo.html' else '#demo-video'
            pg.locator('.chapter').nth(CHAPTER).click(); pg.wait_for_timeout(9000 if 'no-Range' in name else 3500)
            t = pg.evaluate(f"document.querySelector('{vsel}').currentTime"); paused = pg.evaluate(f"document.querySelector('{vsel}').paused")
            src = pg.evaluate(f"document.querySelector('{vsel}').currentSrc.slice(0,5)")
            active = pg.inner_text('.chapter.on') if pg.locator('.chapter.on').count() else ''
            # simulate dragging the native progress bar
            pg.evaluate(f"document.querySelector('{vsel}').currentTime = 120"); pg.wait_for_timeout(2500)
            t2 = pg.evaluate(f"document.querySelector('{vsel}').currentTime")
            good = CHAPTER_T <= t <= CHAPTER_T + 18 and not paused and 119 <= t2 <= 126 and not errs
            ok &= good
            print('PASS' if good else 'FAIL', name, page_name, f'chapter->{t:.1f}s playing={not paused} src={src} active="{active.splitlines()[-1] if active else ""}" scrub->{t2:.1f}s', errs[:1])
            pg.close()
    b.close()
vp.kill(); srv.shutdown(); print('ALL PASS' if ok else 'SOME FAILED')
