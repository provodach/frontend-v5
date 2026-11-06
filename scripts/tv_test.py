"""Browser QA against the live TV stream; run after build.py and serve.py.
Requires Playwright and Chromium. Simulates segment failure and network loss.
"""
import os
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser = p.chromium.launch(
        executable_path=os.environ.get('CHROMIUM_PATH', '/usr/bin/chromium-browser'),
        headless=True, args=['--no-sandbox'])
    for name, viewport, mobile in [
        ('desktop', {'width': 1280, 'height': 900}, False),
        ('mobile', {'width': 390, 'height': 844}, True),
        ('small-mobile', {'width': 320, 'height': 640}, True),
    ]:
        context = browser.new_context(viewport=viewport, is_mobile=mobile, has_touch=mobile)
        page = context.new_page()
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.route('**/public/current?**', lambda r: r.fulfill(json={
            'status': 0, 'payload': {'artist': 'Test', 'title': 'Track'}}))
        page.goto('http://127.0.0.1:8000/tv', wait_until='domcontentloaded')
        assert page.locator('h1').get_attribute('aria-label') == 'Авторское телеВИDение'
        assert page.locator('#menu-item-tv').count() == 0
        assert page.locator('#tv-status').inner_text() == ''
        assert page.evaluate('!window.Hls'), 'HLS library should load on demand'
        page.click('#tv-toggle')
        page.wait_for_function('document.getElementById("tv-video").currentTime > 1', timeout=45000)
        assert page.locator('#tv-status').inner_text() == 'Прямой эфир'
        assert page.evaluate('document.getElementById("tv-video").videoWidth > 0')
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), name
        page.click('#settings-icon')
        page.locator('#volume-control').fill('23')
        assert page.evaluate('document.getElementById("tv-video").volume') == 0.23
        page.locator('#volume-control').fill('0')
        assert page.evaluate('document.getElementById("tv-video").volume') == 0
        page.locator('#volume-control').fill('42')
        page.click('#settings-header-close')
        # Starting the radio stops TV; starting TV stops the radio.
        page.click('#player')
        assert page.evaluate('radioPlayer !== null && document.getElementById("tv-video").paused')
        assert page.evaluate('radioPlayer.volume') == 0.42
        assert page.locator('#tv-status').inner_text() == ''
        page.click('#tv-toggle')
        page.wait_for_function('document.getElementById("tv-video").currentTime > 1', timeout=45000)
        assert page.evaluate('radioPlayer === null')
        page.screenshot(path=f'/tmp/provodach-tv-{name}.png', full_page=True)
        page.click('#tv-toggle')
        assert page.evaluate('!document.getElementById("tv-video").getAttribute("src")')
        assert page.locator('#tv-status').inner_text() == ''

        # A transient missing segment should recover without user intervention.
        failed = []
        def segment(route):
            if not failed:
                failed.append(route.request.url)
                route.fulfill(status=503, headers={'Access-Control-Allow-Origin': '*'})
            else:
                route.continue_()
        page.route('**/*.m4s', segment)
        page.click('#tv-toggle')
        page.wait_for_function('document.getElementById("tv-video").currentTime > 1', timeout=45000)
        assert failed, 'The segment failure was not exercised'
        page.unroute('**/*.m4s', segment)
        # Repeated failures exhaust HLS retries and trigger session recreation.
        page.route('**/vod/**', lambda route: route.abort())
        page.click('#tv-reconnect')
        page.wait_for_function('document.getElementById("tv-status").textContent.includes("Повтор через")', timeout=45000)
        page.click('#tv-toggle')
        assert page.locator('#tv-status').inner_text() == ''
        page.wait_for_timeout(1500)
        assert page.evaluate('!document.getElementById("tv-video").getAttribute("src")')
        page.unroute('**/vod/**')
        page.click('#tv-toggle')
        page.wait_for_function('document.getElementById("tv-video").currentTime > 1', timeout=45000)
        page.click('#tv-reconnect')
        page.wait_for_function('document.getElementById("tv-video").currentTime > 1', timeout=45000)
        page.evaluate('window.oldVideo = document.getElementById("tv-video")')
        page.click('#menu-item-about')
        page.wait_for_function('currentSitePage === "about"')
        assert page.evaluate('oldVideo.paused && !oldVideo.getAttribute("src")')
        page.go_back()
        page.wait_for_function('currentSitePage === "tv"')
        assert page.locator('#tv-toggle').get_attribute('aria-label') == 'Включить видео'
        assert page.evaluate('document.getElementById("tv-video").volume') == 0.42
        assert not errors, errors
        print(f'PASS {name}: live frames, stop/start, shared volume, mutual exclusion, segment retry, reconnect, navigation cleanup, layout, no JS errors', flush=True)
        context.close()
    browser.close()
