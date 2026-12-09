import json
import os
import pathlib
import statistics
import sys
import tempfile
import time
from playwright.sync_api import sync_playwright

HERE = pathlib.Path(__file__).resolve().parent
GAME = HERE.parent / 'index.html'
WORK = pathlib.Path(tempfile.mkdtemp(prefix='tangent-test-'))
SHOTS = WORK / 'shots'
SHOTS.mkdir()
BOT = (HERE / 'bot.js').read_text()


def inject(s, anchor, repl):
    if s.count(anchor) != 1:
        raise SystemExit('anchor not unique: ' + anchor)
    return s.replace(anchor, repl)


src = GAME.read_text()
src = inject(src, "const hot = win.claude && win.claude.hot ? win.claude.hot : null;", "window.__T={S:S,P:P,vLaunch:vLaunch,vOrbit:vOrbit,makePlanet:makePlanet,canvas:canvas};const hot = win.claude && win.claude.hot ? win.claude.hot : null;")
src = inject(src, "const update = (dt) => {", "const update = (dt) => {if (window.__BOT) window.__BOT(dt);")
src = inject(src, "acc += dt;", "acc += dt * (window.__SPEED || 1);")
(WORK / 'test.html').write_text(src)
URL = (WORK / 'test.html').as_uri()

errors = []
results = {}
failures = []
PHONE = dict(viewport={'width': 390, 'height': 844}, device_scale_factor=2, is_mobile=True, has_touch=True, color_scheme='light')
STATE_JS = "(() => { const S = window.__T.S, P = window.__T.P; return { mode: S.mode, score: S.score, circles: S.circles, tangents: S.tangents, stars: S.stars, cause: S.cause, forced: S.forced, curId: S.curId, pstate: P.state, planets: S.planets.filter(p => !p.dying).length }; })()"
LAYOUT_JS = "(() => { const S = window.__T.S; const A = S.planets.find(p => p.id === 1); const O = S.planets[0]; const sc = document.getElementById('frame').getBoundingClientRect().width / 360; return { aTop: Math.round((A.y - A.cr - S.camY) * sc), mastBottom: Math.round(document.querySelector('.mast').getBoundingClientRect().bottom), noteBottom: Math.round((O.y + O.or + 36 - S.camY) * sc), dockTop: Math.round(document.querySelector('.dock').getBoundingClientRect().top) }; })()"
GEN_JS = """(() => {
  const T = window.__T; let prev = null; let bad = 0;
  const list = [];
  for (let i = 0; i < 3000; i++) { const p = T.makePlanet(prev); list.push(p); prev = p; }
  for (let i = 0; i < list.length; i++) {
    const b = list[i];
    if (b.bx - b.amp - b.or < 12 || b.bx + b.amp + b.or > 348) bad++;
    if (i > 0 && list[i - 1].y - b.y < list[i - 1].cr + b.cr + 8) bad++;
  }
  return bad;
})()"""


def check(name, ok, detail=None):
    results[name] = {'ok': bool(ok), 'detail': detail}
    if not ok:
        failures.append(name)


def open_page(browser, tag, init=None, **kw):
    ctx = browser.new_context(**kw)
    page = ctx.new_page()
    page.on('console', lambda m: errors.append((tag, m.type, m.text)) if m.type in ('error', 'warning') else None)
    page.on('pageerror', lambda e: errors.append((tag, 'pageerror', str(e))))
    if init:
        page.add_init_script(init)
    page.goto(URL)
    page.wait_for_timeout(1200)
    return ctx, page


def state(page):
    return page.evaluate(STATE_JS)


def wait_mode(page, modes, timeout):
    end = time.time() + timeout
    while time.time() < end:
        s = state(page)
        if s['mode'] in modes:
            return s
        page.wait_for_timeout(150)
    return state(page)


def begin(page):
    mode = state(page)['mode']
    if mode == 'menu':
        page.click('#startBtn')
    elif mode == 'over':
        page.wait_for_function("!document.getElementById('againBtn').disabled", timeout=3000)
        page.click('#againBtn')
    elif mode == 'pause':
        page.click('#restartBtn')
    page.wait_for_timeout(50)


def bot_runs(page, mode, count, speed, limit):
    runs = []
    for _ in range(count):
        page.evaluate(BOT)
        page.evaluate("window.__BOTMODE = '" + mode + "'; window.__SPEED = " + str(speed) + ";")
        begin(page)
        s = wait_mode(page, ('over',), limit)
        if s['mode'] != 'over':
            s['alive_at_limit'] = True
            page.evaluate("window.__BOT = null;")
            wait_mode(page, ('over',), 60)
        runs.append(s)
    return runs


def layout_ok(lay):
    return lay['aTop'] >= lay['mastBottom'] - 20 and lay['noteBottom'] <= lay['dockTop'] + 6


with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.environ.get('CHROME_PATH') or None)

    ctx, page = open_page(browser, 'phone', **PHONE)
    page.screenshot(path=str(SHOTS / 'menu_phone.png'))
    check('menu opens', state(page)['mode'] == 'menu')
    lay = page.evaluate(LAYOUT_JS)
    check('menu layout phone', layout_ok(lay), lay)
    check('generated circles keep spacing and bounds', page.evaluate(GEN_JS) == 0)
    center = bot_runs(page, 'center', 3, 8, 30)
    circles = [r['circles'] for r in center]
    check('autopilot clears circles', statistics.mean(circles) >= 40, circles)
    graze = bot_runs(page, 'graze', 2, 8, 30)
    check('tangent bonus triggers', sum(r['tangents'] for r in graze) > 0, [r['tangents'] for r in graze])
    page.screenshot(path=str(SHOTS / 'over_phone.png'))
    page.evaluate("window.__BOT = null; window.__SPEED = 1;")
    begin(page)
    page.wait_for_timeout(600)
    page.click('#pauseBtn')
    page.wait_for_timeout(300)
    paused = state(page)['mode']
    page.click('#resumeBtn')
    page.wait_for_timeout(300)
    check('pause and resume', paused == 'pause' and state(page)['mode'] == 'play', paused)
    stored = page.evaluate("localStorage.getItem('tangent.notebook.v1')")
    best = json.loads(stored)['b'] if stored else 0
    page.reload()
    page.wait_for_timeout(900)
    check('best score persists', page.text_content('#menuBest') == str(best) and best > 0, best)
    tampered = json.loads(stored)
    tampered['b'] = tampered['b'] + 5000
    page.evaluate("localStorage.setItem('tangent.notebook.v1', " + json.dumps(json.dumps(tampered)) + ")")
    page.reload()
    page.wait_for_timeout(900)
    check('edited best score is rejected', page.text_content('#menuBest') == '0')
    page.evaluate("document.documentElement.setAttribute('data-theme', 'dark')")
    page.wait_for_timeout(300)
    px = page.evaluate("(() => { const c = document.getElementById('c'); const d = c.getContext('2d').getImageData(Math.floor(c.width * 0.12), Math.floor(c.height * 0.93), 1, 1).data; return [d[0], d[1], d[2]]; })()")
    check('theme switches live', px == [31, 43, 38], px)
    ctx.close()

    ctx, page = open_page(browser, 'hot', init="window.claude = { hot: { ready: function (fn) { setTimeout(function () { fn({}); }, 30); }, snapshot: function (fn) { window.__snap = fn; } } };", **PHONE)
    page.evaluate(BOT)
    page.evaluate("window.__BOTMODE = 'center'; window.__SPEED = 2;")
    page.click('#startBtn')
    page.wait_for_timeout(2500)
    page.evaluate("window.__BOT = null;")
    page.click('#pauseBtn')
    snap = page.evaluate("JSON.stringify(window.__snap())")
    before = state(page)
    ctx.close()
    ctx, page = open_page(browser, 'hot-restore', init="window.claude = { hot: { ready: function (fn) { setTimeout(function () { fn(" + snap + "); }, 30); }, snapshot: function (fn) { window.__snap = fn; } } };", **PHONE)
    after = state(page)
    same = all(before[k] == after[k] for k in ('mode', 'score', 'circles', 'curId', 'planets'))
    page.click('#resumeBtn')
    page.wait_for_timeout(500)
    check('hot reload restores the run', same and state(page)['mode'] == 'play', {'before': before, 'after': after})
    ctx.close()

    for tag, kw in (('small phone', dict(PHONE, viewport={'width': 375, 'height': 667})), ('desktop', dict(viewport={'width': 1280, 'height': 800})), ('dark phone', dict(PHONE, color_scheme='dark'))):
        ctx, page = open_page(browser, tag, **kw)
        page.screenshot(path=str(SHOTS / ('menu_' + tag.replace(' ', '_') + '.png')))
        lay = page.evaluate(LAYOUT_JS)
        check('menu layout ' + tag, layout_ok(lay), lay)
        ctx.close()
    browser.close()

check('no console errors', not errors, errors[:5])
for name, r in results.items():
    print(('PASS ' if r['ok'] else 'FAIL ') + name + ('' if r['ok'] or r['detail'] is None else '  ' + json.dumps(r['detail'], default=str)))
print('screenshots: ' + str(SHOTS))
sys.exit(1 if failures else 0)
