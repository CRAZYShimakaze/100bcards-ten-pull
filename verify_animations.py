"""Verify full-motion ten-card reveals, including consecutive N cards.

Usage: python verify_animations.py PUBLISHED_HTML OUTPUT_DIRECTORY
The fixture exposes only presentation controls; real drawing odds are unchanged.
"""

import hashlib
import json
import re
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright


source = Path(sys.argv[1]).read_text()
output = Path(sys.argv[2])
output.mkdir(parents=True, exist_ok=True)
bridge = """
window.animationTest = (tiers, total = tiers.length) => {
  const base = drawPerson(1);
  const people = tiers.map(tier => ({...base, tier}));
  revealTotal = total;
  revealQueue = people.slice(1);
  renderPerson(people[0], 'home', true);
};
"""


def instrument(match):
    opening, code, closing = match.groups()
    if "const STORE='human-archive-pixel-2';" not in code:
        return match.group()
    tail = re.search(r'\}\)\(\);\s*$', code)
    assert tail
    return opening + code[:tail.start()] + bridge + code[tail.start():] + closing


fixture = re.sub(r'(<script\b[^>]*>)([\s\S]*?)(</script\s*>)', instrument, source, flags=re.I)
tiers = [0, 0, 1, 2, 3, 4, 0, 0, 0, 0]
expected = ['ten-pull-flip', 'soft-flip', 'float-spin', 'bloom-spin', 'ten-pull-ur-arrive']
results = []

with sync_playwright() as playwright:
    browser = playwright.chromium.launch(headless=True, args=['--no-sandbox'])

    def setup(mobile=False, reduced=False):
        context = browser.new_context(
            viewport={'width': 390 if mobile else 1280, 'height': 844 if mobile else 900},
            is_mobile=mobile, has_touch=mobile, locale='zh-CN',
            reduced_motion='reduce' if reduced else 'no-preference',
            **({'user_agent': playwright.devices['iPhone 13']['user_agent']} if mobile else {}))
        context.route('**/*', lambda route: route.fulfill(body=fixture, content_type='text/html')
                      if route.request.url == 'https://100bcards.test/' else route.abort())
        context.add_init_script("""window.cardAnimations=[];
          document.addEventListener('animationstart',event=>{
            if (event.target.classList.contains('card-body')) window.cardAnimations.push({
              name:event.animationName, progress:document.getElementById('resultProgress').textContent,
              back:!!event.target.querySelector('.card-back')});
          });""")
        page = context.new_page()
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.goto('https://100bcards.test/', wait_until='domcontentloaded')
        page.wait_for_function("typeof window.animationTest === 'function'")
        return context, page, errors

    for mobile in [True, False]:
        context, page, errors = setup(mobile=mobile)
        page.evaluate('tiers => animationTest(tiers)', tiers)
        observed = []
        for index, tier in enumerate(tiers, 1):
            progress = f'{index} / 10'
            name = expected[tier]
            page.wait_for_function("([progress,name]) => window.cardAnimations.some(item => item.progress === progress && item.name === name)",
                                   arg=[progress, name], timeout=15000)
            item = page.evaluate("([progress,name]) => window.cardAnimations.find(item => item.progress === progress && item.name === name)", [progress, name])
            assert item['back'], item
            assert page.locator('#personCard .card-back').count() == 1
            keyframes = page.evaluate("name => document.querySelector('#personCard .card-body').getAnimations().find(animation => animation.animationName === name).effect.getKeyframes()", name)
            assert any('rotateY' in frame.get('transform', '') for frame in keyframes), keyframes
            observed.append(item)
            if index == 2:
                page.screenshot(path=str(output / ('mobile-flip.png' if mobile else 'desktop-flip.png')))
            page.wait_for_selector('#againButton:visible', timeout=15000)
            page.locator('#againButton').click()
        page.wait_for_selector('#basicTenPull:visible')
        assert not errors, errors
        label = 'mobile' if mobile else 'desktop'
        results.append({'case': label, 'cards': observed})
        print('PASS', label, 'all ten cards flip, including consecutive N cards and all rarities', flush=True)
        context.close()

    context, page, errors = setup(mobile=True, reduced=True)
    page.evaluate('animationTest([0,4])')
    assert not page.locator('.ten-pull-reveal').count()
    assert page.locator('#personCard .card-back').count() == 0
    page.locator('#againButton').click()
    page.wait_for_function("document.getElementById('resultProgress').textContent === '2 / 2'")
    assert not page.locator('.ten-pull-reveal').count()
    assert not errors, errors
    results.append({'case': 'reduced motion respected'})
    print('PASS reduced motion remains disabled', flush=True)
    context.close()

    context, page, errors = setup()
    page.evaluate('animationTest([0], 1)')
    page.wait_for_function("window.cardAnimations.some(item => item.name === 'rise-in')")
    assert not page.locator('.ten-pull-reveal').count()
    assert page.locator('#personCard .card-back').count() == 0
    assert not errors, errors
    results.append({'case': 'single-card reveal unchanged'})
    print('PASS original single-card presentation unchanged', flush=True)
    context.close()
    browser.close()

(output / 'animation-results.json').write_text(json.dumps({
    'html_sha256': hashlib.sha256(source.encode()).hexdigest(), 'passed': results
}, ensure_ascii=False, indent=2))
