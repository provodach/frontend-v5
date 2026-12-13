<div id="tv-player" class="tv-player">
    <video id="tv-video" playsinline preload="none" aria-label="Авторское телеВИDение"></video>
    <div class="tv-controls">
        <button id="tv-toggle" type="button" aria-label="Включить видео" title="Включить видео"><svg viewBox="0 0 24 24" aria-hidden="true"><use href="/assets/icons/video.svg#play"></use></svg></button>
        <button id="tv-reconnect" type="button" aria-label="Переподключиться" title="Переподключиться"><svg viewBox="0 0 24 24" aria-hidden="true"><use href="/assets/icons/video.svg#bolt"></use></svg></button>
        <span id="tv-status" role="status" aria-live="polite"></span>
        <div class="tv-quality-control">
            <button id="tv-quality-toggle" type="button" aria-label="Качество видео" title="Качество видео" aria-expanded="false" aria-controls="tv-quality-menu"><svg viewBox="0 0 24 24" aria-hidden="true"><use href="/assets/icons/video.svg#quality"></use><text id="tv-quality-label" x="12" y="12.5" text-anchor="middle" dominant-baseline="middle">HD</text></svg></button>
            <div id="tv-quality-menu" hidden><label for="tv-quality">Качество видео</label><select id="tv-quality"><option value="auto">Авто</option></select></div>
        </div>
        <button id="tv-detach" type="button" aria-label="Открепить видео" title="Открепить видео"><svg viewBox="0 0 24 24" aria-hidden="true"><use href="/assets/icons/video.svg#detach"></use></svg></button>
        <button id="tv-fullscreen" type="button" aria-label="На весь экран" title="На весь экран"><svg viewBox="0 0 24 24" aria-hidden="true"><use href="/assets/icons/video.svg#fullscreen"></use></svg></button>
    </div>
</div>
<noscript>Для просмотра видео включите JavaScript.</noscript>
