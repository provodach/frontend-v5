import os
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH', '/usr/bin/chromium-browser'), headless=True, args=['--no-sandbox'])
    page=browser.new_page(viewport={'width':1280,'height':900})
    errors=[]
    page.on('pageerror',lambda e: errors.append(str(e)))
    # External services are out of scope: give the news API a deterministic empty response.
    page.route('**/crawley/post?**',lambda r:r.fulfill(json={'status':0,'payload':{'posts':[]}}))
    page.route('**/public/current?**', lambda r:r.fulfill(json={'status':0, 'payload':{'artist':'Test', 'title':'Track'}}))
    page.add_init_script('window.WebSocket = class { close() {} send() {} };')
    page.goto('http://127.0.0.1:8000/about',wait_until='domcontentloaded')
    page.wait_for_function('playerReady === true')
    page.evaluate('window.testMarker = {}; radioPlayer = document.createElement("audio"); window.testPlayer = radioPlayer;')
    page.click('#menu-item-contribute')
    page.wait_for_function('currentSitePage === "contribute"')
    assert page.evaluate('radioPlayer === testPlayer && !!testMarker')
    page.go_back()
    page.wait_for_function('currentSitePage === "about"')
    page.click('#menu-item-chat')
    page.wait_for_function('currentSitePage === "chat" && !!sariaStatus')
    page.click('#menu-item-about')
    page.wait_for_function('currentSitePage === "about" && sariaSocket === null')
    assert page.evaluate('radioPlayer === testPlayer')
    page.screenshot(path='/tmp/provodach-desktop.png',full_page=True)
    page.set_viewport_size({'width':390,'height':844})
    page.screenshot(path='/tmp/provodach-mobile.png',full_page=True)
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    for path in ['/', '/news?post=-1001079623045_1','/chat?auth=abc123','/contribute','/404','/missing','/listen.m3u']:
        response=page.request.get('http://127.0.0.1:8000'+path)
        assert response.status==(404 if path=='/missing' else 200),(path,response.status)
    page.click('#menu-item-news')
    page.wait_for_selector('#crawley-feed', state='attached')
    assert page.evaluate('radioPlayer === testPlayer')
    page.goto('http://127.0.0.1:8000/chat?auth=abc123', wait_until='domcontentloaded')
    page.wait_for_function('localStorage.auth_code === "abc123"')
    assert page.url.endswith('/chat')
    page.goto('http://127.0.0.1:8000/chat?auth=bad%21', wait_until='domcontentloaded')
    page.wait_for_function('!!sariaStatus')
    assert page.evaluate('localStorage.auth_code') == 'abc123'
    assert not errors, errors
    print('PASS: direct routes, auth route, 404 status, navigation, back, chat cleanup, persistent audio identity, mobile width, no JS errors')
    browser.close()
