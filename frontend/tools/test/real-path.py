"""Exercises the REAL chain layer (genlayer-js) against a fake local RPC. Run from the project root:
   python3 tools/test/real-path.py
"""
import functools, http.server, json, os, pathlib, subprocess, threading, time, urllib.request
from playwright.sync_api import sync_playwright
ROOT = pathlib.Path(__file__).resolve().parents[2]
env = dict(os.environ, VITE_GENLAYER_RPC='http://127.0.0.1:4555')
subprocess.run(['npx', 'vite', 'build', '--outDir', 'dist-test'], cwd=ROOT, env=env, check=True, capture_output=True)
rpc = subprocess.Popen(['node', str(ROOT / 'tools/test/fake-rpc.mjs')], cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
time.sleep(1.2)
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 4190), functools.partial(Q, directory=str(ROOT / 'dist-test')))
threading.Thread(target=srv.serve_forever, daemon=True).start()
B = 'http://127.0.0.1:4190'
A = '0xa11ce000000000000000000000000000000a11ce'; R = '0x7e57000000000000000000000000000000007e57'
ok = True
def check(name, cond, extra=''):
    global ok; ok &= bool(cond); print(('PASS ' if cond else 'FAIL ') + name, extra)
try:
    with sync_playwright() as p:
        b = p.chromium.launch(); ctx = b.new_context(viewport={'width': 1280, 'height': 900})
        ctx.add_init_script("localStorage.setItem('__mw', JSON.stringify({account:'%s',chainId:'0xf22f',connected:true,known:['0x1','0xf22f']})); localStorage.setItem('chorus:wallet:v1', JSON.stringify({rdns:'demo.wallet',uuid:'demo-uuid-1'}));" % R)
        ctx.add_init_script(path=str(ROOT / 'tools/demo/mockwallet.js'))
        pg = ctx.new_page(); errs = []
        pg.on('pageerror', lambda e: errs.append(str(e)))
        pg.goto(f'{B}/index.html'); pg.wait_for_timeout(4500)
        check('home stats: question count', pg.inner_text('#s-q').strip() == '1', pg.inner_text('#s-q'))
        check('home stats: escrowed rewards 0.01', pg.inner_text('#s-r').strip() == '0.01', pg.inner_text('#s-r'))
        check('home stats: ledger solvent', 'solvent' in pg.inner_text('#s-l').lower())
        check('home: latest question card', 'capital city of Australia' in pg.inner_text('#latest-list'))
        check('wallet restored silently (EIP-6963)', pg.locator('#wbtn .mono').count() == 1, pg.inner_text('#walletwrap'))
        check('network pill ok', 'ok' in (pg.get_attribute('#netpill', 'class') or ''))
        pg.goto(f'{B}/question.html?asker={A}&id=q-test'); pg.wait_for_selector('.timeline', timeout=15000)
        check('question page renders', 'capital city of Australia' in pg.inner_text('#qhead'))
        check('report row (sealed) rendered', 'sealed' in pg.inner_text('#qleft'))
        pg.wait_for_selector('#a-commit', timeout=8000); check('commit form for reporter', pg.locator('#a-commit').count() == 1)
        pg.fill('#ans', 'Canberra'); pg.click('#a-commit')
        try:
            pg.wait_for_selector('#mw-ok', timeout=40000); popup = pg.inner_text('#mw-pop')
            check('write path reached the wallet (eth_sendTransaction)', 'Confirm transaction' in popup, popup.replace('\n', ' | ')[:120])
        except Exception as e:
            txt = pg.inner_text('.modal') if pg.locator('.modal').count() else ''
            check('write path reached the wallet (eth_sendTransaction)', False, 'stopped at: ' + txt.replace('\n', ' | ')[:300])
        pg.goto(f'{B}/oracle.html?asker={A}&id=q-test'); pg.wait_for_selector('.jsonbox', timeout=15000)
        check('oracle lookup decodes get_ruling', '"resolved": false' in pg.inner_text('.jsonbox'))
        pg.goto(f'{B}/account.html'); pg.wait_for_selector('#depb', timeout=15000)
        check('account: credit decoded (0.003)', '0.003' in pg.inner_text('#body'))
        check('account: wallet balance from RPC (5)', '5 ' in pg.inner_text('#body'))
        check('no uncaught page errors', not errs, str(errs[:2]))
        b.close()
    log = json.loads(urllib.request.urlopen('http://127.0.0.1:4555/log').read()); seen = sorted(set(log))
    print('RPC methods seen:', seen)
finally:
    rpc.kill(); srv.shutdown()
print('ALL PASS' if ok else 'SOME FAILED')
