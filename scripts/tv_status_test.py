"""Status polling QA with fake media/API; run build.py and serve.py first."""
import os
from playwright.sync_api import sync_playwright, expect

with sync_playwright() as p:
    browser = p.chromium.launch(
        executable_path=os.environ.get('CHROMIUM_PATH', '/usr/bin/chromium-browser'),
        headless=True, args=['--no-sandbox'])
    page = browser.new_page()
    errors, requests = [], []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.add_init_script('''
        window.WebSocket = class { send() {} close() {} };
        HTMLMediaElement.prototype.canPlayType = () => 'probably';
        HTMLMediaElement.prototype.load = function() {};
        Object.defineProperty(HTMLMediaElement.prototype, 'src', {set(value) {}, get() { return ''; }});
        Object.defineProperty(HTMLMediaElement.prototype, 'paused', {get() { return false; }});
        Object.defineProperty(HTMLMediaElement.prototype, 'currentTime', {get() { return Date.now() / 1000; }});
        HTMLMediaElement.prototype.play = function() {
            this.dispatchEvent(new Event('playing'));
            return Promise.resolve();
        };
    ''')
    payload = {'state': 'bg', 'title': 'Радио «Проводач»', 'media': 'Artist — Track'}
    mode = 'ok'

    def respond(route):
        requests.append(route.request)
        if mode == 'partial':
            route.fulfill(body='{"state":', content_type='application/json')
        elif mode == 'error':
            route.fulfill(status=503)
        else:
            route.fulfill(json=payload)

    page.route('**/vod/master.m3u8', lambda route: route.fulfill(status=404))
    page.route('**/vod/status.json', respond)
    page.clock.install()
    page.goto('http://127.0.0.1:8000/tv', wait_until='domcontentloaded')
    page.wait_for_function('!!sariaSocket')
    status = page.locator('#tv-status')
    current = status.locator('.tv-status-line').last
    expect(status).to_have_text('')
    page.click('#tv-toggle')
    expect(current).to_have_text('В эфире: Радио «Проводач»')
    before = len(requests)
    page.clock.run_for(4900)
    expect(current).to_have_text('В эфире: Радио «Проводач»')
    assert len(requests) == before
    page.clock.run_for(100)
    expect(current).to_have_text('Artist — Track')
    assert current.locator('svg').count() == 0
    frames = current.evaluate('(e) => e.getAnimations()[0].effect.getKeyframes()')
    assert frames[0]['transform'] == 'translateY(-100%)'
    assert frames[-1]['transform'] == 'translateY(0px)'
    page.clock.run_for(5000)
    expect(current).to_have_text('В эфире: Радио «Проводач»')
    assert len(requests) == before + 1, 'Expected one request per 10 seconds'

    payload = {'state': 'programme', 'title': 'Потехе — сас', 'media': 'RYTP <b>эпизод</b>.mp4'}
    page.clock.run_for(10000)
    expect(current).to_have_text('В эфире: Потехе — сас')
    page.clock.run_for(5000)
    expect(current).to_have_text('RYTP <b>эпизод</b>.mp4')
    assert status.locator('b').count() == 0
    for mode in ['partial', 'error']:
        page.clock.run_for(10000)
        expect(current).to_have_text('RYTP <b>эпизод</b>.mp4')
    mode = 'ok'
    payload = {'state': 'live', 'title': 'прямое вещание', 'media': ''}
    page.clock.run_for(5000)
    expect(current).to_have_text('В эфире: прямое вещание')
    page.clock.run_for(5000)
    expect(current).to_have_text('В эфире: прямое вещание')
    assert current.locator('svg').count() == 0

    page.evaluate('document.getElementById("tv-video").dispatchEvent(new Event("waiting"))')
    payload = {'state': 'bg', 'title': 'Радио «Проводач»', 'media': 'New track'}
    page.clock.run_for(10000)
    expect(current).to_have_text('Буферизация')
    page.evaluate('document.getElementById("tv-video").dispatchEvent(new Event("playing"))')
    expect(current).to_have_text('В эфире: Радио «Проводач»')
    page.emulate_media(reduced_motion='reduce')
    page.clock.run_for(5000)
    expect(current).to_have_text('New track')
    assert current.evaluate('(e) => e.getAnimations().length') == 0
    page.click('#tv-toggle')
    page.clock.run_for(10000)
    expect(status).to_have_text('')
    page.evaluate('videoDestroy()')
    before = len(requests)
    page.clock.run_for(20000)
    assert len(requests) == before
    assert not errors, errors
    browser.close()
    print('PASS: 10s polling, 5s rotation, title/media, downward animation, empty media, JSON/HTTP errors, buffering, reduced motion and cleanup')
