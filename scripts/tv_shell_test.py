"""TV shell and shared Saria checks with a fake socket; no messages are sent online.
Run build.py and serve.py first. Requires Playwright and Chromium.
"""
import os
from playwright.sync_api import sync_playwright
MOCK = '''
window.testSockets = [];
window.WebSocket = class {
 constructor() { this.readyState = 1; this.sent = []; testSockets.push(this); }
 send(text) { this.sent.push(text); }
 close() { this.readyState = 3; }
};
'''
with sync_playwright() as p:
 b=p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH', '/usr/bin/chromium-browser'),headless=True,args=['--no-sandbox'])
 for width in [1280,390,320]:
  context=b.new_context(viewport={'width':width,'height':900})
  context.add_init_script(MOCK)
  page=context.new_page();errors=[]
  page.on('pageerror',lambda e:errors.append(str(e)))
  page.route('**/public/current?**',lambda r:r.fulfill(json={'status':0,'payload':{'artist':'Test','title':'Track'}}))
  page.goto('http://127.0.0.1:8000/tv?auth=testtoken',wait_until='domcontentloaded')
  page.wait_for_function('!!sariaSocket')
  assert page.url.endswith('/tv')
  assert page.locator('header').evaluate('(e)=>e.getBoundingClientRect().height')==32
  assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
  assert page.locator('#container').evaluate('(e)=>e.getBoundingClientRect().width')==min(width,800)
  assert page.locator('#tv-video').evaluate('(e)=>e.getBoundingClientRect().width')==min(width,800)-2
  assert page.locator('#player, #track, #player-vis').count()==0
  assert page.locator('#menu-item-tv').count()==0
  page.evaluate('saria_getCommand("INIT Airin test"); saria_getCommand("AUTH OK")')
  assert page.locator('#chat-authorized').is_visible()
  page.locator('#chat-text').fill('TV test')
  page.click('#chat-send')
  assert page.evaluate('testSockets[0].sent.some(t=>t.startsWith("CONTENT ") && t.endsWith("#TV test"))')
  page.evaluate('for(let i=1;i<60;i++) saria_getCommand(`CONTENT ${i} 1700000000 Test FFFFFF #Test message ${i}`)')
  assert page.locator('.chat-message').count()==59
  page.evaluate('saria_getCommand("CONREC " + sariaStatus.lastMessageCode + " 100")')
  assert page.locator('#chat-text').input_value()==''
  page.locator('#chat-text').fill('Keyboard test')
  page.locator('#chat-text').press('Enter')
  assert page.evaluate('testSockets[0].sent.some(t=>t.endsWith("#Keyboard test"))')
  assert page.evaluate('scrollY===0'), 'New chat messages must not scroll away the video'
  assert page.locator('#chat-messages').evaluate('(e)=>e.scrollTop>0')
  page.click('#settings-icon')
  assert page.locator('#chat-settings').is_visible()
  page.locator('#volume-control').fill('37')
  assert page.evaluate('document.getElementById("tv-video").volume')==.37
  page.click('#settings-header-close')
  page.locator('#settings-overlay').wait_for(state='hidden')
  page.screenshot(path=f'/tmp/tv-shell-{width}.png',full_page=True)
  page.evaluate('window.tvDocumentMarker=true')
  page.click('#menu-item-about')
  page.wait_for_url('**/about')
  page.wait_for_function('window.currentSitePage==="about" && window.playerReady')
  assert page.evaluate('!window.tvDocumentMarker && !document.body.classList.contains("tv-page")')
  page.go_back();page.wait_for_function('window.currentSitePage==="tv" && !!window.sariaSocket')
  assert page.locator('#chat-messages').count()==1
  # The shared reconnect path must also run while the active page is TV.
  page.clock.install()
  page.evaluate('saria_startReconnect()')
  page.clock.fast_forward(7000)
  assert page.evaluate('testSockets.length===2 && testSockets[0].readyState===3')
  page.evaluate('sariaSettings.authCode=""; sariaSettings.readonly=true; saria_getCommand("AUTH READONLY")')
  assert page.locator('#chat-readonly').is_visible()
  assert not page.locator('#chat-authorized').is_visible()
  assert not errors,errors
  print(f'PASS {width}: shell, auth, send, messages, independent scrolling, settings, full navigation and back',flush=True)
  context.close()
 b.close()
