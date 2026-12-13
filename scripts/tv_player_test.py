"""Player integration QA with real, locally generated HLS variants.
Requires ffmpeg, Playwright and Chromium; run build.py and serve.py first.
No video services or chat messages are used by this test.
"""
import os
from pathlib import Path
import subprocess
import tempfile
from playwright.sync_api import sync_playwright

with tempfile.TemporaryDirectory(prefix='provodach-hls-') as folder:
    root = Path(folder)
    variants = [(1080, 1920, 'navy'), (720, 1280, 'green'), (480, 854, 'maroon'), (240, 426, 'purple')]
    master = '#EXTM3U\n'
    for height, width, color in variants:
        output = root / str(height)
        output.mkdir()
        subprocess.run([
            'ffmpeg', '-hide_banner', '-loglevel', 'error',
            '-f', 'lavfi', '-i', f'color=c={color}:s={width}x{height}:r=10',
            '-f', 'lavfi', '-i', 'sine=frequency=440:sample_rate=44100',
            '-t', '30', '-c:v', 'libx264', '-preset', 'ultrafast', '-g', '20',
            '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-f', 'hls', '-hls_time', '2',
            '-hls_list_size', '0', str(output / 'stream.m3u8')], check=True)
        master += f'#EXT-X-STREAM-INF:BANDWIDTH={height * 4000},RESOLUTION={width}x{height}\n{height}/stream.m3u8\n'
    (root / 'master.m3u8').write_text(master)
    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=os.environ.get('CHROMIUM_PATH', '/usr/bin/chromium-browser'),
            headless=True, args=['--no-sandbox'])
        for name, viewport, mobile in [('desktop', {'width': 1280, 'height': 900}, False),
                                       ('mobile', {'width': 390, 'height': 844}, True),
                                       ('small-mobile', {'width': 320, 'height': 640}, True)]:
            context = browser.new_context(viewport=viewport, is_mobile=mobile, has_touch=mobile)
            context.add_init_script('window.WebSocket = class { send() {} close() {} };')
            requests = []
            def hls_route(route):
                path = route.request.url.split('/vod/', 1)[1].split('?', 1)[0]
                requests.append(path)
                if path == 'status.json':
                    route.fulfill(json={'state': 'programme', 'title': 'Потехе — сас',
                                        'media': 'Название текущего ролика — длинная строка для проверки панели.mp4'})
                    return
                file = root / path
                if file.is_file() and file.is_relative_to(root):
                    route.fulfill(body=file.read_bytes(), content_type='application/vnd.apple.mpegurl' if file.suffix == '.m3u8' else 'video/mp2t', headers={'Access-Control-Allow-Origin': '*'})
                else:
                    route.fulfill(status=404, headers={'Access-Control-Allow-Origin': '*'})
            context.route('**/vod/**', hls_route)
            page = context.new_page()
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto('http://127.0.0.1:8000/tv', wait_until='domcontentloaded')
            page.wait_for_function('!!window.sariaSocket')
            page.evaluate('saria_getCommand("AUTH READONLY")')
            page.click('#tv-quality-toggle')
            page.wait_for_function('document.getElementById("tv-quality").options.length === 5')
            assert page.locator('#tv-reconnect use').get_attribute('href').endswith('#bolt')
            page.locator('#tv-quality').select_option('480')
            assert page.locator('#tv-quality-label').text_content() == '480'
            page.click('#tv-toggle')
            page.wait_for_function('document.getElementById("tv-video").videoHeight === 480 && document.getElementById("tv-video").currentTime > 0', timeout=30000)
            for quality in ['240', '720', '1080']:
                page.click('#tv-quality-toggle')
                page.locator('#tv-quality').select_option(quality)
                assert page.locator('#tv-quality-label').text_content() == ('HD' if quality == '1080' else quality)
                page.wait_for_function(f'document.getElementById("tv-video").videoHeight === {quality}', timeout=30000)
            assert any(path.startswith('480/') for path in requests)
            assert any(path.startswith('720/') for path in requests)
            assert any(path.startswith('1080/') for path in requests)
            page.click('#tv-quality-toggle')
            page.locator('#tv-quality').select_option('auto')
            page.wait_for_function('document.getElementById("tv-quality-label").textContent === (document.getElementById("tv-video").videoHeight === 1080 ? "HD" : String(document.getElementById("tv-video").videoHeight))')
            # Actual Fullscreen API, not a simulated class.
            page.click('#tv-fullscreen')
            page.wait_for_function('document.fullscreenElement === document.getElementById("tv-player")')
            page.wait_for_timeout(250)
            assert page.locator('.tv-controls').evaluate('(el) => getComputedStyle(el).opacity') == '0'
            assert page.locator('#tv-video').evaluate('(el) => el.getBoundingClientRect().height === innerHeight && el.getBoundingClientRect().width === innerWidth')
            page.screenshot(path=f'/tmp/tv-fullscreen-{name}.png')
            if mobile:
                page.locator('#tv-video').tap(position={'x': 100, 'y': 100})
                page.wait_for_timeout(200)
                assert page.locator('.tv-controls').evaluate('(el) => getComputedStyle(el).opacity') == '1'
                page.locator('#tv-video').tap(position={'x': 100, 'y': 100})
                page.wait_for_timeout(200)
                assert page.locator('.tv-controls').evaluate('(el) => getComputedStyle(el).opacity') == '0'
                page.locator('#tv-video').tap(position={'x': 100, 'y': 100})
            else:
                page.mouse.move(100, 100)
                page.mouse.move(100, page.evaluate('innerHeight - 10'))
                page.wait_for_timeout(200)
                assert page.locator('.tv-controls').evaluate('(el) => getComputedStyle(el).opacity') == '1'
                page.click('#tv-quality-toggle')
                assert page.locator('#tv-quality-menu').is_visible()
                assert page.locator('#tv-quality-menu').evaluate('(el) => {let r=el.getBoundingClientRect(); return r.left >= 0 && r.right <= innerWidth}')
                page.mouse.move(100, 100)
                page.wait_for_timeout(200)
                assert page.locator('.tv-controls').evaluate('(el) => getComputedStyle(el).opacity') == '0'
                page.mouse.move(100, page.evaluate('innerHeight - 10'))
            page.click('#tv-fullscreen')
            page.wait_for_function('!document.fullscreenElement && !document.getElementById("tv-player").classList.contains("tv-fullscreen")')
            page.wait_for_function('getComputedStyle(document.querySelector(".tv-controls")).opacity === "1"')
            if not page.locator('#tv-detach').is_disabled():
                page.click('#tv-detach')
                page.wait_for_function('document.body.classList.contains("tv-detached")')
                assert page.evaluate('document.pictureInPictureElement === document.getElementById("tv-video")')
                assert page.locator('#tv-player').is_hidden()
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
                assert page.locator('#chat-messages').evaluate('(el) => el.getBoundingClientRect().height > innerHeight - 150')
                assert page.evaluate('document.documentElement.scrollHeight <= innerHeight + 1')
                page.screenshot(path=f'/tmp/tv-detached-{name}.png', full_page=True)
                page.click('#tv-detach')
                page.wait_for_function('!document.body.classList.contains("tv-detached")')
                assert page.locator('#tv-player').is_visible()
                assert page.locator('.tv-controls #tv-detach').count() == 1
            # Closing the floating window itself must also restore the page.
            if not page.locator('#tv-detach').is_disabled():
                page.click('#tv-detach')
                page.wait_for_function('!!document.pictureInPictureElement')
                page.evaluate('document.exitPictureInPicture()')
                page.wait_for_function('!document.body.classList.contains("tv-detached")')
                assert page.locator('#tv-player').is_visible()
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            page.screenshot(path=f'/tmp/tv-player-{name}.png', full_page=True)
            assert not errors, errors
            print(f'PASS {name}: real 240/480/720/1080 decoding, quality labels, auto mode, fullscreen controls, PiP and chat expansion', flush=True)
            context.close()
        browser.close()
