/* Native HLS first; the light hls.js build is loaded only when needed. */
var videoDestroy = function() {};
var videoStop = function() {};
var videoLibraryPromise = null;
function videoLoadLibrary() {
    if (window.Hls) return Promise.resolve(window.Hls);
    if (!videoLibraryPromise) {
        videoLibraryPromise = new Promise(function(resolve, reject) {
            var script = document.createElement('script');
            script.src = '/assets/vendor/hls.light.min.js';
            script.onload = function() { resolve(window.Hls); };
            script.onerror = function() {
                script.remove();
                videoLibraryPromise = null;
                reject(new Error('HLS library unavailable'));
            };
            document.head.appendChild(script);
        });
    }
    return videoLibraryPromise;
}

function videoInit() {
    videoDestroy();
    var video = document.getElementById('tv-video');
    if (!video) return;
    var player = document.getElementById('tv-player');
    var toggle = document.getElementById('tv-toggle');
    var status = document.getElementById('tv-status');
    var source = 'https://station.waveradio.org/vod/stream.m3u8';
    var master = new URL('master.m3u8', source).href;
    var statusUrl = new URL('status.json', source).href;
    var controls = player.querySelector('.tv-controls');
    var qualityButton = document.getElementById('tv-quality-toggle');
    var qualityMenu = document.getElementById('tv-quality-menu');
    var qualitySelect = document.getElementById('tv-quality');
    var detach = document.getElementById('tv-detach');
    var fullscreen = document.getElementById('tv-fullscreen');
    var selectedQuality = getVal('tv_quality', 'auto');
    var catalog = null, catalogPromise = null, availableQualities = [];
    var detached = false;
    var nativeHls = !!video.canPlayType('application/vnd.apple.mpegurl');
    var hls = null, wanted = false, disposed = false, generation = 0;
    var retryTimer = null, attempts = 0, lastProgress = 0, lastTime = -1;
    var listeners = new AbortController();
    var options = { signal: listeners.signal };
    var shell = document.getElementById('container');
    var chatPanel = document.getElementById('chat-panel');
    var chatText = document.getElementById('chat-text');
    var viewport = window.visualViewport;
    var layoutFrame = null;
    function updateLayout() {
        layoutFrame = null;
        if (disposed) return;
        var height = viewport ? viewport.height : window.innerHeight;
        var top = viewport ? viewport.offsetTop : 0;
        var headerHeight = shell.querySelector('header').getBoundingClientRect().height;
        var controlsHeight = controls.getBoundingClientRect().height;
        var composerHeight = chatPanel.getBoundingClientRect().height;
        // Reserve room for recent messages and the composer before allocating
        // video space. The visible viewport excludes the on-screen keyboard.
        var videoHeight = Math.max(0, height - headerHeight - controlsHeight - composerHeight - Math.min(160, height * .3) - 2);
        if (document.activeElement === chatText && window.matchMedia('(max-width: 1024px), (pointer: coarse)').matches) {
            videoHeight = Math.min(videoHeight, height * .22);
        }
        // A tiny sliver is less useful than more space for the conversation.
        if (videoHeight < 72) videoHeight = 0;
        shell.style.setProperty('--tv-viewport-height', height + 'px');
        shell.style.setProperty('--tv-viewport-top', top + 'px');
        shell.style.setProperty('--tv-video-max-height', videoHeight + 'px');
        if (typeof sariaStatus !== 'undefined' && sariaStatus &&
            (sariaStatus.allowAutoscroll || document.activeElement === chatText)) {
            sariaStatus.allowAutoscroll = true;
            sariaStatus.maxScrollPosition = -1;
            autoScroll();
        }
    }
    function scheduleLayout() {
        if (!disposed && layoutFrame === null) layoutFrame = requestAnimationFrame(updateLayout);
    }
    window.addEventListener('resize', scheduleLayout, options);
    if (viewport) {
        viewport.addEventListener('resize', scheduleLayout, options);
        viewport.addEventListener('scroll', scheduleLayout, options);
    }
    chatText.addEventListener('focus', scheduleLayout, options);
    chatText.addEventListener('blur', scheduleLayout, options);
    var layoutObserver = new ResizeObserver(scheduleLayout);
    layoutObserver.observe(controls);
    layoutObserver.observe(chatPanel);
    scheduleLayout();
    var airTitle = '', airMedia = '', playing = false, statusRequest = null;
    var mediaVisible = false, airRotation = null, statusKey = '', statusAnimations = [];

    function renderStatus(text, media, animate) {
        var key = (media ? 'media:' : 'text:') + text;
        if (key === statusKey) return;
        statusKey = key;
        statusAnimations.forEach(function(animation) { animation.cancel(); });
        statusAnimations = [];
        var previous = status.lastElementChild;
        var line = document.createElement('span');
        line.className = 'tv-status-line';
        line.appendChild(document.createTextNode(text));
        status.replaceChildren(line);
        status.title = text;
        if (animate && previous && !window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
            previous.setAttribute('aria-hidden', 'true');
            status.prepend(previous);
            var timing = { duration: 450, easing: 'ease-in-out' };
            statusAnimations = [
                previous.animate([{ transform: 'translateY(0)', opacity: 1 },
                                  { transform: 'translateY(100%)', opacity: 0 }], timing),
                line.animate([{ transform: 'translateY(-100%)', opacity: 0 },
                              { transform: 'translateY(0)', opacity: 1 }], timing)
            ];
            statusAnimations[0].finished.then(function() { previous.remove(); }).catch(function() {});
        }
    }
    function showAirStatus(animate) {
        if (wanted && playing && !disposed) {
            renderStatus(mediaVisible && airMedia ? airMedia : 'В эфире: ' + (airTitle || 'информация недоступна'),
                         mediaVisible && !!airMedia, animate);
        }
    }
    function stopAirRotation() {
        clearInterval(airRotation);
        airRotation = null;
        mediaVisible = false;
    }
    function startAirRotation() {
        stopAirRotation();
        showAirStatus(false);
        airRotation = setInterval(function() {
            if (!airMedia) return;
            mediaVisible = !mediaVisible;
            showAirStatus(true);
        }, 5000);
    }
    async function pollStatus() {
        if (disposed) return;
        // Bound slow requests to one polling interval; stale replies cannot win.
        if (statusRequest) statusRequest.abort();
        var request = new AbortController();
        statusRequest = request;
        try {
            var response = await fetch(statusUrl, { cache: 'no-store', signal: request.signal });
            if (!response.ok) return;
            var data = await response.json();
            if (disposed || request.signal.aborted || !data) return;
            if (!['bg', 'live', 'programme'].includes(data.state)) return;
            var title = typeof data.title === 'string' ? data.title.trim() : '';
            var media = typeof data.media === 'string' ? data.media.trim() : '';
            // Compatibility with broadcasters still publishing the old schema.
            if (!title) title = data.state === 'bg' ? 'Радио «Проводач»' :
                                data.state === 'live' ? 'прямое вещание' : 'передача';
            if (!media && !('media' in data) && data.state === 'programme' && typeof data.current_video === 'string') {
                media = data.current_video.trim();
            }
            var changedTitle = title !== airTitle;
            airTitle = title;
            airMedia = media;
            if (changedTitle || !airMedia) mediaVisible = false;
            if (changedTitle && wanted && playing) startAirRotation();
            else showAirStatus(false);
        } catch (error) {
            // Status is written in place: partial JSON or a failed request is
            // retried on the next poll, keeping the last successfully read title.
        } finally {
            if (statusRequest === request) statusRequest = null;
        }
    }
    var statusPoll = setInterval(pollStatus, 10000);
    pollStatus();

    function icon(button, name, label) {
        button.querySelector('use').setAttribute('href', '/assets/icons/video.svg#' + name);
        button.setAttribute('aria-label', label);
        button.title = label;
    }
    function updateQualityButton() {
        var height = selectedQuality === 'auto' ? video.videoHeight : Number(selectedQuality);
        qualityButton.querySelector('text').textContent = height && height !== 1080 ? String(height) : 'HD';
        var label = 'Качество видео: ' + (selectedQuality === 'auto' ? 'авто' : selectedQuality + 'p');
        qualityButton.title = label;
        qualityButton.setAttribute('aria-label', label);
    }
    video.addEventListener('resize', updateQualityButton, options);
    updateQualityButton();
    function qualityOptions(variants) {
        availableQualities = variants;
        qualitySelect.replaceChildren(new Option('Авто', 'auto'));
        variants.forEach(function(variant) {
            qualitySelect.add(new Option(variant.height + 'p', String(variant.height)));
        });
        if (!variants.some(function(v) { return String(v.height) === selectedQuality; })) selectedQuality = 'auto';
        qualitySelect.value = selectedQuality;
        updateQualityButton();
    }
    async function discoverQualities() {
        if (catalog) return catalog;
        if (catalogPromise) return catalogPromise;
        catalogPromise = (async function() {
            var request = new AbortController();
            var abort = function() { request.abort(); };
            listeners.signal.addEventListener('abort', abort, { once: true });
            var timeout = setTimeout(abort, 8000);
            try {
                var response = await fetch(master, { signal: request.signal, cache: 'no-cache' });
                if (!response.ok) return null;
                var text = await response.text();
                var lines = text.split(/\r?\n/), variants = [];
                for (var i = 0; i < lines.length; i++) {
                    var resolution = /^#EXT-X-STREAM-INF:.*RESOLUTION=\d+x(\d+)/.exec(lines[i]);
                    if (!resolution) continue;
                    var uri = lines.slice(i + 1).find(function(line) { return line.trim() && line[0] !== '#'; });
                    if (!uri) continue;
                    var url = new URL(uri.trim(), master);
                    if (url.origin !== new URL(source).origin || !url.pathname.endsWith('.m3u8')) continue;
                    variants.push({ height: Number(resolution[1]), url: url.href });
                }
                if (variants.length) catalog = variants;
                return catalog;
            } catch (error) {
                return null; // Older Muronaar installations expose only stream.m3u8.
            } finally {
                clearTimeout(timeout);
                listeners.signal.removeEventListener('abort', abort);
                catalogPromise = null;
            }
        })();
        return catalogPromise;
    }
    function applyQuality() {
        if (!hls) return;
        hls.nextLevel = selectedQuality === 'auto' ? -1 : hls.levels.findIndex(function(level) {
            return String(level.height) === selectedQuality;
        });
    }
    function closeQuality() {
        qualityMenu.hidden = true;
        qualityButton.setAttribute('aria-expanded', 'false');
    }
    qualityButton.addEventListener('click', async function() {
        var open = qualityMenu.hidden;
        qualityMenu.hidden = !open;
        qualityButton.setAttribute('aria-expanded', String(open));
        if (open && !availableQualities.length) {
            var variants = await discoverQualities();
            if (!disposed && variants) qualityOptions(variants);
        }
    }, options);
    qualitySelect.addEventListener('change', function() {
        selectedQuality = qualitySelect.value;
        setVal('tv_quality', selectedQuality);
        updateQualityButton();
        closeQuality();
        if (hls) applyQuality();
        else if (wanted) connect();
        qualityButton.focus();
    }, options);
    document.addEventListener('pointerdown', function(event) {
        if (!event.target.closest('.tv-quality-control')) closeQuality();
    }, options);
    player.addEventListener('keydown', function(event) {
        if (event.key === 'Escape' && !qualityMenu.hidden) {
            closeQuality();
            qualityButton.focus();
            event.preventDefault();
        }
    }, options);
    function setDetached(active) {
        detached = active;
        document.body.classList.toggle('tv-detached', active);
        player.hidden = active;
        closeQuality();
        icon(detach, active ? 'attach' : 'detach', active ? 'Вернуть видео' : 'Открепить видео');
        detach.classList.toggle('tv-dock', active);
        if (active) document.querySelector('.tv-page header').appendChild(detach);
        else controls.insertBefore(detach, fullscreen);
        updateDetachState();
        scheduleLayout();
        // Recalculate Saria's scroll position after the chat changes height.
        if (typeof sariaStatus !== 'undefined' && sariaStatus) {
            sariaStatus.maxScrollPosition = -1;
            autoScroll();
        }
    }
    var pipSupported = !!(document.pictureInPictureEnabled && video.requestPictureInPicture) ||
        !!(video.webkitSupportsPresentationMode && video.webkitSupportsPresentationMode('picture-in-picture'));
    function updateDetachState() {
        detach.disabled = !pipSupported || (!detached && video.readyState < 2);
        if (!pipSupported) detach.title = 'Открепление не поддерживается браузером';
        else if (detach.disabled) detach.title = 'Сначала включите видео';
        else detach.title = detached ? 'Вернуть видео' : 'Открепить видео';
    }
    updateDetachState();
    video.addEventListener('loadeddata', updateDetachState, options);
    video.addEventListener('emptied', updateDetachState, options);
    detach.addEventListener('click', async function() {
        try {
            if (detached) {
                if (document.pictureInPictureElement) await document.exitPictureInPicture();
                else if (video.webkitSetPresentationMode) video.webkitSetPresentationMode('inline');
            } else {
                if (video.readyState < 2) {
                    status.textContent = 'Сначала включите видео';
                    return;
                }
                if (document.fullscreenElement) await document.exitFullscreen();
                if (document.pictureInPictureEnabled && video.requestPictureInPicture) await video.requestPictureInPicture();
                else video.webkitSetPresentationMode('picture-in-picture');
            }
        } catch (error) {
            status.textContent = 'Не удалось открепить видео';
        }
    }, options);
    video.addEventListener('enterpictureinpicture', function() { setDetached(true); }, options);
    video.addEventListener('leavepictureinpicture', function() { setDetached(false); }, options);
    video.addEventListener('webkitpresentationmodechanged', function() {
        setDetached(video.webkitPresentationMode === 'picture-in-picture');
    }, options);
    function isFullscreen() {
        return document.fullscreenElement === player || document.webkitFullscreenElement === player;
    }
    function showControls(show) {
        player.classList.toggle('tv-controls-visible', show);
        if (!show) {
            closeQuality();
            if (controls.contains(document.activeElement)) document.activeElement.blur();
        }
    }
    function fullscreenChanged() {
        player.classList.toggle('tv-fullscreen', isFullscreen());
        icon(fullscreen, 'fullscreen', isFullscreen() ? 'Выйти из полного экрана' : 'На весь экран');
        if (isFullscreen() && player.contains(document.activeElement)) document.activeElement.blur();
        showControls(false);
    }
    document.addEventListener('fullscreenchange', fullscreenChanged, options);
    document.addEventListener('webkitfullscreenchange', fullscreenChanged, options);
    player.addEventListener('pointermove', function(event) {
        if (!isFullscreen() || event.pointerType !== 'mouse') return;
        var bounds = player.getBoundingClientRect();
        showControls(event.clientY >= bounds.bottom - Math.max(90, controls.offsetHeight + 20) || controls.contains(event.target));
    }, options);
    player.addEventListener('pointerleave', function(event) {
        if (isFullscreen() && event.pointerType === 'mouse') showControls(false);
    }, options);
    video.addEventListener('pointerup', function(event) {
        if (isFullscreen() && event.pointerType !== 'mouse') {
            showControls(!player.classList.contains('tv-controls-visible'));
        }
    }, options);
    controls.addEventListener('focusin', function() { if (isFullscreen()) showControls(true); }, options);

    function release() {
        playing = false;
        stopAirRotation();
        statusAnimations.forEach(function(animation) { animation.cancel(); });
        generation++;
        clearTimeout(retryTimer);
        retryTimer = null;
        if (hls) { hls.destroy(); hls = null; }
        video.pause();
        video.removeAttribute('src');
        video.load();
    }
    function stop(message) {
        wanted = false;
        release();
        icon(toggle, 'play', 'Включить видео');
        renderStatus(message || '', false, false);
    }
    function retry() {
        if (!wanted || disposed || retryTimer !== null) return;
        release();
        var delay = Math.min(30000, 1000 * Math.pow(2, Math.min(attempts++, 5)));
        renderStatus('Нет соединения. Повтор через ' + delay / 1000 + ' с…', false, false);
        retryTimer = setTimeout(function() { retryTimer = null; connect(); }, delay);
    }
    function play(id) {
        if (!wanted || disposed || id !== generation) return;
        var promise = video.play();
        if (promise) promise.catch(function(error) {
            if (!wanted || disposed || id !== generation) return;
            if (error.name === 'NotAllowedError') stop('Браузер заблокировал воспроизведение');
            else if (error.name !== 'AbortError') retry();
        });
    }
    async function connect() {
        if (!wanted || disposed) return;
        release();
        var id = generation;
        lastProgress = Date.now();
        lastTime = -1;
        renderStatus('Буферизация', false, false);
        try {
            var variants = await discoverQualities();
            if (!wanted || disposed || id !== generation) return;
            if (variants && nativeHls) qualityOptions(variants);
            var playbackSource = variants ? master : source;
            if (nativeHls) {
                var chosen = variants && variants.find(function(v) { return String(v.height) === selectedQuality; });
                video.src = chosen ? chosen.url : playbackSource;
                play(id);
            } else {
                var Hls = await videoLoadLibrary();
                if (!wanted || disposed || id !== generation) return;
                if (!Hls.isSupported()) {
                    stop('Этот браузер не поддерживает HLS-видео');
                    return;
                }
                hls = new Hls({ maxBufferLength: 20, backBufferLength: 15 });
                hls.on(Hls.Events.MANIFEST_PARSED, function() {
                    if (id !== generation) return;
                    qualityOptions(hls.levels.map(function(level) { return { height: level.height }; }).filter(function(v) { return v.height > 0; }));
                    applyQuality();
                    play(id);
                });
                hls.on(Hls.Events.ERROR, function(event, data) {
                    if (id !== generation) return;
                    // hls.js retries individual segments itself. Recreate the session
                    // once those retries fail; the watchdog also catches silent stalls.
                    if (data.fatal) retry();
                });
                hls.loadSource(playbackSource);
                hls.attachMedia(video);
            }
        } catch (error) {
            if (id === generation) retry();
        }
    }
    function start() {
        wanted = true;
        attempts = 0;
        icon(toggle, 'stop', 'Выключить видео');
        // Avoid playing the radio and TV audio together.
        if (typeof radioStop === 'function') radioStop();
        connect();
    }
    toggle.addEventListener('click', function() { if (wanted) stop(); else start(); }, options);
    document.getElementById('tv-reconnect').addEventListener('click', start, options);
    function syncVolume() {
        video.volume = radioGetVolume() / 100;
    }
    syncVolume();
    window.addEventListener('radiovolumechange', function(event) {
        video.volume = event.detail / 100;
    }, options);
    videoStop = function() { stop(); };
    video.addEventListener('playing', function() {
        playing = true;
        startAirRotation();
    }, options);
    video.addEventListener('waiting', function() {
        playing = false;
        stopAirRotation();
        if (wanted && retryTimer === null) renderStatus('Буферизация', false, false);
    }, options);
    video.addEventListener('error', retry, options);
    video.addEventListener('ended', retry, options);
    window.addEventListener('online', function() { if (wanted) connect(); }, options);
    fullscreen.addEventListener('click', function() {
        var action;
        if (document.fullscreenElement) action = document.exitFullscreen();
        else if (document.webkitFullscreenElement) action = document.webkitExitFullscreen();
        else if (player.requestFullscreen) action = player.requestFullscreen();
        else if (player.webkitRequestFullscreen) player.webkitRequestFullscreen();
        else if (video.webkitEnterFullscreen) video.webkitEnterFullscreen();
        if (action && action.catch) action.catch(function() { renderStatus('Не удалось открыть полный экран', false, false); });
    }, options);
    var watchdog = setInterval(function() {
        if (!wanted || disposed || retryTimer !== null) return;
        if (!video.paused && video.currentTime !== lastTime) {
            lastTime = video.currentTime;
            lastProgress = Date.now();
            // Reset backoff only after playback actually advances.
            if (video.currentTime > 0) attempts = 0;
        } else if (Date.now() - lastProgress > 20000) retry();
    }, 1000);
    videoDestroy = function() {
        disposed = true;
        wanted = false;
        videoStop = function() {};
        if (document.pictureInPictureElement === video) document.exitPictureInPicture().catch(function() {});
        if (detached) setDetached(false);
        listeners.abort();
        layoutObserver.disconnect();
        if (layoutFrame !== null) cancelAnimationFrame(layoutFrame);
        clearInterval(statusPoll);
        if (statusRequest) statusRequest.abort();
        clearInterval(watchdog);
        release();
    };
}
