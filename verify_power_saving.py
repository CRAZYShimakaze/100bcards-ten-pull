"""Compare baseline and optimized rendering in isolated mobile browser contexts.

Usage: python verify_power_saving.py BEFORE_HTML AFTER_HTML OUTPUT_DIRECTORY
"""

import hashlib
import json
import re
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright


before, after = [Path(path).read_text() for path in sys.argv[1:3]]
output = Path(sys.argv[3])
output.mkdir(parents=True, exist_ok=True)
bridge = """
window.powerTest = {
  binder: () => {
    save.keys = Array.from({length:20}, (_,i) => personKey(drawPerson(i+1)));
    showBinder();
  },
  home: () => prepareNext(),
  hidden: value => {
    Object.defineProperty(document, 'hidden', {configurable:true, get:()=>value});
    document.dispatchEvent(new Event('visibilitychange'));
  }
};
"""
probe = """window.renderProbe={packFrames:0,draws:0,paints:0};
const originalRaf = window.requestAnimationFrame;
window.requestAnimationFrame=function(fn) {
  return originalRaf.call(window, function(now) {
    if (fn.name === 'packFrame') window.renderProbe.packFrames++;
    return fn(now);
  });
};
const originalDraw = WebGLRenderingContext.prototype.drawArrays;
WebGLRenderingContext.prototype.drawArrays=function(...args) {
  window.renderProbe.draws++;
  return originalDraw.apply(this,args);
};
const originalPaint = CanvasRenderingContext2D.prototype.putImageData;
CanvasRenderingContext2D.prototype.putImageData=function(...args) {
  window.renderProbe.paints++;
  return originalPaint.apply(this,args);
};"""


def instrument(html):
    def patch(match):
        opening, code, closing = match.groups()
        if "const STORE='human-archive-pixel-2';" not in code:
            return match.group()
        tail = re.search(r'\}\)\(\);\s*$', code)
        return opening + code[:tail.start()] + bridge + code[tail.start():] + closing
    return re.sub(r'(<script\b[^>]*>)([\s\S]*?)(</script\s*>)', patch, html, flags=re.I)


def measure(page):
    page.evaluate('window.renderProbe={packFrames:0,draws:0,paints:0}')
    page.wait_for_timeout(3000)
    return page.evaluate("""({ ...window.renderProbe,
      runningInfinite:document.getAnimations().filter(animation =>
        animation.playState === 'running' && animation.effect.getTiming().iterations === Infinity).length,
      packDpr:document.getElementById('pack3d').clientWidth ?
        document.getElementById('pack3d').width / document.getElementById('pack3d').clientWidth : null
    })""")


results = {}
with sync_playwright() as playwright:
    browser = playwright.chromium.launch(headless=True, args=['--no-sandbox'])
    for label, html in [('before', before), ('after', after)]:
        context = browser.new_context(viewport={'width':390,'height':844}, is_mobile=True,
            has_touch=True, device_scale_factor=3, locale='zh-CN', reduced_motion='no-preference',
            user_agent=playwright.devices['iPhone 13']['user_agent'])
        context.add_init_script(probe)
        fixture = instrument(html)
        context.route('**/*', lambda route: route.fulfill(body=fixture, content_type='text/html')
                      if route.request.url == 'https://100bcards.test/' else route.abort())
        page = context.new_page()
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.goto('https://100bcards.test/', wait_until='domcontentloaded')
        page.wait_for_selector('#basicTenPull')
        page.wait_for_timeout(1500)
        idle = measure(page)
        if label == 'after':
            assert idle['draws'] == 0 and idle['packFrames'] == 0, idle
            assert idle['runningInfinite'] == 0 and idle['packDpr'] <= 1.26, idle
            page.locator('#basicTenPull').click()
            page.wait_for_function("document.getElementById('resultProgress').textContent === '1 / 10'", timeout=20000)
            page.wait_for_selector('#againButton:visible', timeout=15000)
            page.wait_for_timeout(250)
            result_idle = measure(page)
            assert result_idle['runningInfinite'] == 0 and result_idle['paints'] == 0, result_idle
            saved = page.evaluate("JSON.parse(localStorage.getItem('human-archive-pixel-2'))")
            assert len(saved['keys']) == 10 and saved['packs'].get('base:1',0) == 0, saved
        page.evaluate('powerTest.binder()')
        page.wait_for_selector('#binderList .binder-card')
        page.wait_for_timeout(400)
        binder = measure(page)
        page.evaluate('powerTest.hidden(true)')
        hidden = measure(page)
        if label == 'after':
            assert hidden['paints'] == 0 and hidden['runningInfinite'] == 0, hidden
            page.evaluate('powerTest.hidden(false)')
            resumed = measure(page)
            assert resumed['paints'] > 0, resumed
            page.evaluate('powerTest.home()')
            page.wait_for_timeout(3000)
            returned = measure(page)
            assert returned['draws'] == 0 and returned['packFrames'] == 0, returned
        assert not errors, errors
        results[label] = {'idle':idle,'binder':binder,'hidden':hidden}
        print(label, json.dumps(results[label]), flush=True)
        context.close()
    browser.close()

assert results['before']['idle']['draws'] > 0, results
assert results['after']['binder']['paints'] < results['before']['binder']['paints'] * .45, results
report = {'seconds_per_sample':3, 'html_sha256':hashlib.sha256(after.encode()).hexdigest(), 'results':results}
(output/'power-results.json').write_text(json.dumps(report, indent=2))
print('PASS idle rendering, DPR budget, portrait throttling, background pause, resume and real ten-pull accounting', flush=True)
