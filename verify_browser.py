"""Browser regression checks against the downloaded original page in an isolated profile.

Usage: python verify_browser.py ORIGINAL_HTML USER_SCRIPT OUTPUT_DIRECTORY
Requires Playwright and Chromium. No live game account or network requests are used.
"""

import json
import re
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright


original = Path(sys.argv[1]).read_text()
userscript = Path(sys.argv[2]).read_text()
output = Path(sys.argv[3])
output.mkdir(parents=True, exist_ok=True)
store = "human-archive-pixel-2"
results = []

# Only the test fixture exposes closure state, for assertions and fault injection.
# The shipped HTML and userscript do not contain this bridge.
getters = ['save', 'STORE', 'screen', 'revealTotal', 'revealQueue', 'canAdvanceResult']
mutable = ['autoTear', 'animateTear', 'syncCurrentPack', 'createPending']
bridge = 'Object.defineProperties(window, {' + ','.join(
    json.dumps(name) + ':{configurable:true,get:()=> ' + name +
    (',set:value=>{' + name + '=value}' if name in mutable else '') + '}'
    for name in getters + mutable
) + '});'


def instrument(match):
    opening, code, closing = match.groups()
    if "const STORE='human-archive-pixel-2';" not in code:
        return match.group()
    tail = re.search(r'\}\)\(\);\s*$', code)
    assert tail
    return opening + code[:tail.start()] + '\n' + bridge + '\n' + code[tail.start():] + closing


original = re.sub(r'(<script\b[^>]*>)([\s\S]*?)(</script\s*>)', instrument, original, flags=re.I)


with sync_playwright() as playwright:
    browser = playwright.chromium.launch(headless=True, args=["--no-sandbox"])

    def setup(count=10, mobile=False, install=True):
        context = browser.new_context(
            viewport={"width": 390 if mobile else 1280, "height": 844 if mobile else 900},
            reduced_motion="reduce",
            locale="zh-CN",
        )
        context.route("**/*", lambda route: route.fulfill(body=original, content_type="text/html")
                      if route.request.url == "https://100bcards.com/" else route.abort())
        seed = """if (location.origin === 'https://100bcards.com' && !localStorage.getItem('human-archive-pixel-2')) {
          localStorage.setItem('human-archive-pixel-2', JSON.stringify({
            keys:[], packs:{'base:1':COUNT}, baseLimited:true, currentPack:'base:1', sound:false
          }));
          localStorage.setItem('archive-lang','zh');
        }""".replace("COUNT", str(count))
        context.add_init_script(seed + ('\n' + userscript if install else ''))
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto("https://100bcards.com/", wait_until="commit")
        page.wait_for_function("typeof autoTear === 'function' && typeof save !== 'undefined'")
        if install:
            page.wait_for_selector("#basicTenPull")
        return context, page, errors

    def state(page):
        return page.evaluate("""() => ({keys:save.keys.slice(),packs:{...save.packs},
          draws:save.draws, pending:save.pending, parked:save.parked,
          total:revealTotal, queue:revealQueue.length,
          stored:JSON.parse(localStorage.getItem(STORE)),
          backup:JSON.parse(localStorage.getItem(STORE+':ten-pull-backup'))})""")

    def finish_case(context, errors, label):
        assert not errors, errors
        results.append(label)
        print("PASS", label, flush=True)
        context.close()

    context, page, errors = setup(mobile=True)
    assert page.locator("#basicTenPull").is_enabled()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.screenshot(path=str(output / "mobile-home.png"), full_page=True)
    page.locator("#basicTenPull").click()
    page.evaluate("document.getElementById('basicTenPull').click()")
    page.wait_for_function("screen === 'result' && revealTotal === 10", timeout=60000)
    s = state(page)
    assert len(s["keys"]) == 10 and s["queue"] == 9 and s["draws"] == 1, s
    assert s["packs"].get("base:1", 0) == 0 and s["packs"].get("base:10", 0) == 0, s
    assert len(s["stored"]["keys"]) == 10 and s["pending"] is None, s
    assert s["backup"]["packs"]["base:1"] == 10, s
    for shown in range(1, 11):
        page.wait_for_function("canAdvanceResult()", timeout=20000)
        assert page.locator("#resultProgress").inner_text() == f"{shown} / 10"
        if shown == 1:
            page.screenshot(path=str(output / "mobile-ten-pull.png"), full_page=True)
        page.locator("#againButton").click()
    page.wait_for_selector('#tenPullSummary:visible')
    page.locator('#tenPullSummaryDone').click()
    page.wait_for_function("screen === 'home'")
    assert page.locator("#basicTenPull").is_disabled()
    finish_case(context, errors, "mobile: ten cards, exact cost, duplicate click blocked, ten result pages")

    context, page, errors = setup(count=9)
    assert page.locator("#basicTenPull").is_disabled()
    before = state(page)
    page.evaluate("document.getElementById('basicTenPull').dispatchEvent(new MouseEvent('click'))")
    assert state(page) == before
    finish_case(context, errors, "insufficient inventory: no mutation even with a synthetic click")

    context, page, errors = setup(count=23)
    page.evaluate("createPending()")
    original_pending = page.evaluate("save.pending.cards[0]")
    page.locator("#basicTenPull").click()
    page.wait_for_function("screen === 'result' && revealTotal === 10", timeout=60000)
    s = state(page)
    assert s["packs"]["base:1"] == 13
    assert s["parked"]["base:1"]["cards"][0] == original_pending
    page.screenshot(path=str(output / "desktop-ten-pull.png"), full_page=True)
    finish_case(context, errors, "desktop: surplus packs and previously predrawn single card preserved")

    context, page, errors = setup()
    # Stop immediately before tearing, then reload without installing the userscript.
    page.evaluate("animateTear = () => {}")
    page.locator("#basicTenPull").click()
    s = state(page)
    assert len(s["pending"]["rest"]) == 9 and s["packs"]["base:10"] == 1, s
    predetermined = s["pending"]["cards"] + [card["key"] for card in s["pending"]["rest"]]
    page.evaluate("sessionStorage.setItem('100bcards-ten-pull-skip-once','1')")
    page.reload(wait_until="load")
    assert page.locator("#basicTenPull").count() == 0
    assert page.evaluate("save.currentPack") == "base:10"
    page.locator("#pouch").click()
    page.wait_for_function("screen === 'result' && revealTotal === 10", timeout=60000)
    s = state(page)
    assert s["keys"] == predetermined and s["packs"].get("base:10", 0) == 0, s
    finish_case(context, errors, "reload without userscript: original game restores all ten predetermined cards")

    context, page, errors = setup()
    before = state(page)
    page.evaluate("""() => {
      const originalSet = Storage.prototype.setItem;
      Storage.prototype.setItem = function(key, value) {
        if (key.endsWith(':ten-pull-backup')) throw new DOMException('Full', 'QuotaExceededError');
        return originalSet.call(this, key, value);
      };
    }""")
    page.locator("#basicTenPull").click()
    s = state(page)
    assert s["packs"] == before["packs"] and s["keys"] == before["keys"]
    assert s["stored"]["packs"] == before["stored"]["packs"]
    assert "卡包数量已恢复" in page.locator("#basicTenPullStatus").inner_text()
    finish_case(context, errors, "backup storage failure: inventory and saved progress preserved")

    context, page, errors = setup()
    page.evaluate("""() => {
      const originalSync = syncCurrentPack;
      let fail = true;
      syncCurrentPack = function() {
        if (fail) { fail = false; throw new Error('Injected render failure'); }
        return originalSync();
      };
    }""")
    page.locator("#basicTenPull").click()
    s = state(page)
    assert s["packs"] == {"base:1": 10} and s["stored"]["packs"] == {"base:1": 10}, s
    finish_case(context, errors, "conversion render failure: in-memory and persisted inventory rolled back")

    context, page, errors = setup()
    page.locator("#pouch").click()
    page.wait_for_function("screen === 'result'", timeout=60000)
    s = state(page)
    assert len(s["keys"]) == 1 and s["packs"]["base:1"] == 9 and s["total"] == 1, s
    finish_case(context, errors, "original single-pack opening remains functional")

    browser.close()

(output / "results.json").write_text(json.dumps({"passed": results}, ensure_ascii=False, indent=2))
print(f"{len(results)} browser scenarios passed", flush=True)
