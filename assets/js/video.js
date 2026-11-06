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
    var hls = null, wanted = false, disposed = false, generation = 0;
    var retryTimer = null, attempts = 0, lastProgress = 0, lastTime = -1;
    var listeners = new AbortController();
    var options = { signal: listeners.signal };

    function icon(button, name, label) {
        button.querySelector('use').setAttribute('href', '/assets/icons/video.svg#' + name);
        button.setAttribute('aria-label', label);
        button.title = label;
    }
    function release() {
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
        status.textContent = message || '';
    }
    function retry() {
        if (!wanted || disposed || retryTimer !== null) return;
        release();
        var delay = Math.min(30000, 1000 * Math.pow(2, Math.min(attempts++, 5)));
        status.textContent = 'Нет соединения. Повтор через ' + delay / 1000 + ' с…';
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
        status.textContent = 'Буферизация';
        try {
            if (video.canPlayType('application/vnd.apple.mpegurl')) {
                video.src = source;
                play(id);
            } else {
                var Hls = await videoLoadLibrary();
                if (!wanted || disposed || id !== generation) return;
                if (!Hls.isSupported()) {
                    stop('Этот браузер не поддерживает HLS-видео');
                    return;
                }
                hls = new Hls({ maxBufferLength: 20, backBufferLength: 15 });
                hls.on(Hls.Events.MANIFEST_PARSED, function() { play(id); });
                hls.on(Hls.Events.ERROR, function(event, data) {
                    if (id !== generation) return;
                    // hls.js retries individual segments itself. Recreate the session
                    // once those retries fail; the watchdog also catches silent stalls.
                    if (data.fatal) retry();
                });
                hls.loadSource(source);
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
        if (wanted) status.textContent = 'Прямой эфир';
    }, options);
    video.addEventListener('waiting', function() {
        if (wanted && retryTimer === null) status.textContent = 'Буферизация';
    }, options);
    video.addEventListener('error', retry, options);
    video.addEventListener('ended', retry, options);
    window.addEventListener('online', function() { if (wanted) connect(); }, options);
    document.getElementById('tv-fullscreen').addEventListener('click', function() {
        var action;
        if (document.fullscreenElement) action = document.exitFullscreen();
        else if (player.requestFullscreen) action = player.requestFullscreen();
        else if (video.webkitEnterFullscreen) video.webkitEnterFullscreen();
        if (action && action.catch) action.catch(function() {});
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
        listeners.abort();
        clearInterval(watchdog);
        release();
    };
}
