"""Smoke-test both distributions without exposing any private game bindings.

Usage: python verify_loader.py ORIGINAL_HTML USER_SCRIPT LOCAL_HTML OUTPUT_DIRECTORY
"""

import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright


original, userscript, local_html = [Path(arg).read_text() for arg in sys.argv[1:4]]
output = Path(sys.argv[4])
output.mkdir(parents=True, exist_ok=True)
results = []

with sync_playwright() as playwright:
    browser = playwright.chromium.launch(headless=True, args=['--no-sandbox'])
    for variant in ['userscript', 'local HTML', 'fetch failure fallback']:
        context = browser.new_context(viewport={'width': 390, 'height': 844}, reduced_motion='reduce')
        requests = []

        def route(request_route):
            request = request_route.request
            requests.append(request.resource_type)
            if request.url != 'https://100bcards.com/':
                request_route.abort()
            elif variant == 'fetch failure fallback' and request.resource_type == 'fetch':
                request_route.fulfill(status=503, body='Unavailable')
            else:
                request_route.fulfill(body=local_html if variant == 'local HTML' else original,
                                      content_type='text/html')

        context.route('**/*', route)
        if variant != 'local HTML':
            context.add_init_script(userscript)
        page = context.new_page()
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.goto('https://100bcards.com/', wait_until='commit')
        if variant == 'fetch failure fallback':
            page.wait_for_function("""document.getElementById('langButton')?.textContent.length > 0 &&
              !window.__basicTenPullLoading && !sessionStorage.getItem('100bcards-ten-pull-skip-once')""")
            assert requests.count('document') == 2 and requests.count('fetch') == 1, requests
            assert page.locator('#basicTenPull').count() == 0
        else:
            page.wait_for_selector('#basicTenPull')
            assert page.evaluate("typeof window.createPending === 'undefined'")
            page.locator('#basicTenPull').click()
            page.wait_for_function("document.getElementById('resultProgress').textContent === '1 / 10'", timeout=60000)
            save = page.evaluate("JSON.parse(localStorage.getItem('human-archive-pixel-2'))")
            assert len(save['keys']) == 10 and save['packs'].get('base:1', 0) == 0, save
            assert save['packs'].get('base:10', 0) == 0
        assert not errors, errors
        results.append(variant)
        print('PASS uninstrumented:', variant, flush=True)
        context.close()
    browser.close()

(output / 'loader-results.json').write_text(json.dumps({'passed': results}, indent=2))
