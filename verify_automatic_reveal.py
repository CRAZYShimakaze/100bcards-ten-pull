"""Verify one-click automatic basic ten-pulls and the ten-card summary.

Usage: python verify_automatic_reveal.py PUBLISHED_HTML OUTPUT_DIRECTORY
"""

import hashlib
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright


source = Path(sys.argv[1]).read_text()
output = Path(sys.argv[2])
output.mkdir(parents=True, exist_ok=True)
assert 'installPowerSaving' not in source
results = []

with sync_playwright() as playwright:
    browser = playwright.chromium.launch(headless=True, args=['--no-sandbox'])

    def setup(mobile=False, reduced=False, pack='base:1', count=23):
        context = browser.new_context(
            viewport={'width':390 if mobile else 1280,'height':844 if mobile else 900},
            is_mobile=mobile, has_touch=mobile, device_scale_factor=3 if mobile else 1,
            reduced_motion='reduce' if reduced else 'no-preference', locale='zh-CN',
            **({'user_agent':playwright.devices['iPhone 13']['user_agent']} if mobile else {}))
        context.route('**/*', lambda route: route.fulfill(body=source, content_type='text/html')
                      if route.request.url == 'https://100bcards.test/' else route.abort())
        seed = {'keys':[], 'packs':{pack:count}, 'baseLimited':True, 'currentPack':pack, 'sound':False}
        context.add_init_script("""if(location.origin==='https://100bcards.test'){
          if(!localStorage.getItem('human-archive-pixel-2'))
            localStorage.setItem('human-archive-pixel-2', SEED);
          localStorage.setItem('archive-lang','zh');
          window.autoProgress=[];window.autoFlips=[];
          document.addEventListener('DOMContentLoaded',()=>{
            const progress=document.getElementById('resultProgress');
            new MutationObserver(()=>{const text=progress.textContent;
              if(text&&!window.autoProgress.includes(text))window.autoProgress.push(text);
            }).observe(progress,{childList:true,characterData:true,subtree:true});
          });
          document.addEventListener('animationstart',event=>{
            if(event.target.classList.contains('card-body')&&event.animationName!=='sway')
              window.autoFlips.push({progress:document.getElementById('resultProgress').textContent,
                name:event.animationName,back:!!event.target.querySelector('.card-back')});
          });
        }""".replace('SEED', json.dumps(json.dumps(seed))))
        page = context.new_page()
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.goto('https://100bcards.test/', wait_until='domcontentloaded')
        page.wait_for_selector('#basicTenPull')
        return context, page, errors

    for mobile, reduced in [(True,False),(False,True)]:
        context, page, errors = setup(mobile=mobile, reduced=reduced)
        if mobile:
            assert page.evaluate("document.getElementById('pack3d').width / document.getElementById('pack3d').clientWidth") == 2
        page.locator('#basicTenPull').click()
        page.wait_for_function("document.getElementById('resultProgress').textContent==='1 / 10'")
        if mobile:
            # Opening an actual card dialog must pause progression.
            page.locator('[data-life-rank]').evaluate('button=>button.click()')
            page.wait_for_function("document.getElementById('dialog').open")
            page.wait_for_timeout(1800)
            assert page.locator('#resultProgress').inner_text() == '1 / 10'
            page.locator('#dialog').evaluate('dialog=>dialog.close()')
            page.wait_for_function("document.getElementById('resultProgress').textContent==='2 / 10'")
            page.evaluate("Object.defineProperty(document,'hidden',{configurable:true,get:()=>true});document.dispatchEvent(new Event('visibilitychange'))")
            page.wait_for_timeout(1800)
            assert page.locator('#resultProgress').inner_text() == '2 / 10'
            page.evaluate("Object.defineProperty(document,'hidden',{configurable:true,get:()=>false});document.dispatchEvent(new Event('visibilitychange'))")
        else:
            # Manual next remains safe while automatic progression is scheduled.
            page.locator('#againButton').click()
        page.wait_for_selector('#tenPullSummary:visible', timeout=60000)
        assert page.locator('#tenPullSummary [data-summary-index]').count() == 10
        assert page.locator('#tenPullSummary .binder-card').evaluate_all("cards=>cards.every(card=>getComputedStyle(card).opacity==='1')")
        assert page.evaluate('window.autoProgress') == [f'{i} / 10' for i in range(1,11)]
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        saved = page.evaluate("JSON.parse(localStorage.getItem('human-archive-pixel-2'))")
        assert len(saved['keys']) == 10 and saved['draws'] == 1 and saved['packs']['base:1'] == 13, saved
        flips = page.evaluate('window.autoFlips')
        if not reduced:
            assert len(flips) == 10 and all(item['back'] for item in flips), flips
        label = 'mobile' if mobile else 'desktop'
        page.screenshot(path=str(output / (label+'-summary.png')), full_page=True, scale='css')
        name = page.locator('#tenPullSummary .binder-meta strong').first.inner_text()
        page.locator('#tenPullSummary [data-summary-index]').first.click()
        page.wait_for_selector('#personName')
        assert page.locator('#personName').inner_text() == name
        assert page.locator('#resultBackLabel').inner_text() == '返回总览'
        page.locator('#resultBack').click()
        page.wait_for_selector('#tenPullSummary:visible')
        assert page.locator('#tenPullSummary [data-summary-index]').count() == 10
        page.locator('#tenPullSummaryDone').click()
        page.wait_for_selector('#basicTenPull:visible')
        page.wait_for_timeout(1800)
        assert page.evaluate("JSON.parse(localStorage.getItem('human-archive-pixel-2')).draws") == 1
        page.reload(wait_until='domcontentloaded')
        page.wait_for_selector('#basicTenPull')
        restored = page.evaluate("JSON.parse(localStorage.getItem('human-archive-pixel-2'))")
        assert restored['keys'] == saved['keys'] and restored['packs'] == saved['packs']
        assert not errors, errors
        results.append({'case':label,'automatic_cards':10,'summary_cards':10,'flips':flips,
                        'dialog_and_background_pause':mobile,'reload_preserved':True})
        print('PASS',label,'automatic ten cards, summary/details, exact cost, no next pack, reload',flush=True)
        context.close()

    for pack in ['base:1','asia:10']:
        context, page, errors = setup(reduced=True, pack=pack, count=1)
        page.locator('#pouch').click()
        page.wait_for_selector('#resultView:visible')
        name = page.locator('#personName').inner_text()
        page.wait_for_timeout(2200)
        assert page.locator('#personName').inner_text() == name
        assert not page.locator('#tenPullSummary').is_visible()
        assert not errors, errors
        results.append({'case':pack,'manual_flow_preserved':True})
        print('PASS manual presentation preserved:',pack,flush=True)
        context.close()
    browser.close()

(output/'automatic-results.json').write_text(json.dumps({
    'html_sha256':hashlib.sha256(source.encode()).hexdigest(),'passed':results
},ensure_ascii=False,indent=2))
