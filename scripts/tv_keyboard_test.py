"""Simulate a mobile visual viewport shrinking/panning for the keyboard.
Run build.py and serve.py first. Physical iOS/Android QA is still needed.
"""
import os
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser = p.chromium.launch(
        executable_path=os.environ.get('CHROMIUM_PATH', '/usr/bin/chromium-browser'),
        headless=True, args=['--no-sandbox'])
    for width, height in [(390, 844), (320, 640), (844, 390)]:
        context = browser.new_context(viewport={'width': width, 'height': height},
                                      is_mobile=True, has_touch=True)
        context.add_init_script('''
            window.WebSocket = class { send() {} close() {} };
            const viewport = new EventTarget();
            viewport.height = innerHeight;
            viewport.offsetTop = 0;
            Object.defineProperty(window, 'visualViewport', {value: viewport});
            window.keyboardViewport = (height, top = 0) => {
                viewport.height = height;
                viewport.offsetTop = top;
                viewport.dispatchEvent(new Event('resize'));
                viewport.dispatchEvent(new Event('scroll'));
            };
        ''')
        page = context.new_page()
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.route('**/vod/status.json', lambda route: route.fulfill(json={
            'state': 'bg', 'title': 'Радио «Проводач»', 'media': 'Artist — Track'}))
        page.goto('http://127.0.0.1:8000/tv?auth=testtoken', wait_until='domcontentloaded')
        page.wait_for_function('!!sariaSocket')
        page.evaluate('saria_getCommand("INIT Airin test"); saria_getCommand("AUTH OK")')
        page.evaluate('for(let i=1;i<40;i++) saria_getCommand(`CONTENT ${i} 1700000000 Test FFFFFF #Message ${i}`)')
        # The init script runs before the mobile viewport meta is processed.
        page.evaluate('(height) => keyboardViewport(height)', height)
        page.wait_for_timeout(100)
        original_height = page.locator('#tv-video').bounding_box()['height']
        page.locator('#chat-text').fill('Набираемый текст')
        visible_height = 360 if height > 700 else 280
        top = 60
        page.evaluate('([height, top]) => keyboardViewport(height, top)', [visible_height, top])
        page.wait_for_timeout(100)
        for selector in ['#chat-text', '#chat-send', '#chat-panel', '#chat-messages']:
            box = page.locator(selector).bounding_box()
            assert box and box['y'] >= top and box['y'] + box['height'] <= top + visible_height + 1, (selector, box)
        assert page.locator('#chat-messages').bounding_box()['height'] >= 60
        assert page.locator('#tv-video').bounding_box()['height'] < original_height
        assert page.locator('#chat-text').input_value() == 'Набираемый текст'
        assert page.locator('#chat-messages').evaluate('(e) => e.scrollHeight - e.scrollTop - e.clientHeight < 2')
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        page.screenshot(path=f'/tmp/tv-keyboard-{width}.png')
        page.locator('#chat-text').evaluate('(e) => e.blur()')
        page.evaluate('(height) => keyboardViewport(height)', height)
        page.wait_for_timeout(100)
        restored_height = page.locator('#tv-video').bounding_box()['height']
        assert abs(restored_height - original_height) < 1, (original_height, restored_height, page.evaluate('({h:visualViewport.height, active:document.activeElement.id, css:document.getElementById("container").getAttribute("style")})'))
        assert page.locator('#chat-text').input_value() == 'Набираемый текст'
        page.evaluate('videoDestroy()')
        old_height = page.locator('#container').bounding_box()['height']
        page.evaluate('keyboardViewport(220)')
        page.wait_for_timeout(100)
        assert page.locator('#container').bounding_box()['height'] == old_height
        assert not errors, errors
        print(f'PASS {width}x{height}: keyboard resize/pan, input, recent messages, compact video, restore and cleanup', flush=True)
        context.close()
    browser.close()
