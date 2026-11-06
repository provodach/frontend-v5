var
    localStorageAvailable = false,
    settings = {
        volume: 100,
        visualsActive: true
    };

function coreInit() {
    localStorageAvailable = isLSAvailable();

    settings.volume = getVal('volume');

    if (getVal('visuals_active') == null)
        setVal('visuals_active', 1);

    settings.visualsActive = (+getVal('visuals_active') === 1) ? true : false;

    $('#volume-control').on('input', function() {
        radioSetVolume(Number(this.value), true);
    });

    if (settings.visualsActive)
        $('#cbx-visuals').addClass('active');

    if (currentSitePage === 'chat') {
        $('#chat-settings').show();
    } else {
        $('#chat-settings').hide();
    }

    radioInit();
}

function toggleSettings() {
    var settingsOvr = $('#settings-overlay'),
        settingsWin = $('#settings');

    if (settingsWin.is(':visible')) {
        settingsOvr.fadeOut(200);
        settingsWin.fadeOut(150);

        // When user is on the Chat page and closes
        // it we'll save their username and sent it
        // to the server
        if (currentSitePage === 'chat' && typeof setUserName === 'function') {
            setUserName();
        }

    } else {
        settingsOvr.fadeIn(150);
        settingsWin.fadeIn(200);
        setVolValue(radioGetVolume());
    }
}

function mkactive(name) {
    $('.navi-link').removeClass('active');
    $('#menu-item-' + name).addClass('active');
}

var navigationId = 0;

function destroyPage() {
    if (currentSitePage === 'tv') videoDestroy();
    if (currentSitePage === 'chat') {
        saria_disconnect();
        clearInterval(titleTimer);
        $(document).off('.chat');
        $(window).off('.chat');
        $('#username').off('.chat');
        $('#chat-settings, #chat-settings-overlay').off('.chat');
    }
    if (lastStaticAudio) {
        radioStop();
        lastStaticAudio = null;
    }
}

function initPage() {
    $('#chat-settings').toggle(currentSitePage === 'chat');
    if (currentSitePage === 'chat') {
        var auth = new URLSearchParams(location.search).get('auth') || '';
        saria_init(/^[a-zA-Z0-9]+$/.test(auth) ? auth : '');
    } else if (currentSitePage === 'tv') {
        videoInit();
    } else if (currentSitePage === 'news') {
        crawley_state.currentPosition = 0;
        crawley_state.maxPosition = 0;
        crawley_audioDatabase = {};
        crawley_getPosts(0, new URLSearchParams(location.search).get('post'));
    }
}

async function navigatePage(address, push) {
    var id = ++navigationId;
    var url = new URL(address, location.href);
    var path = url.pathname.replace(/\/$/, '') || '/';
    var file = path === '/' ? '/index.html' : path + '.html';
    try {
        var response = await fetch(file);
        if (!response.ok) throw new Error('HTTP ' + response.status);
        var doc = new DOMParser().parseFromString(await response.text(), 'text/html');
        var content = doc.getElementById('content');
        if (!content) throw new Error('Missing page content');
        if (id !== navigationId) return;
        destroyPage();
        if (push) history.pushState(null, '', url.pathname + url.search + url.hash);
        currentSitePage = content.dataset.page;
        document.title = doc.title;
        oldDocumentTitle = doc.title;
        $('#content').attr('data-page', currentSitePage).html(content.innerHTML);
        mkactive(currentSitePage);
        window.scrollTo(0, 0);
        initPage();
        if (url.hash) document.getElementById(decodeURIComponent(url.hash.slice(1)))?.scrollIntoView();
    } catch (err) {
        if (id === navigationId) location.assign(url.href);
    }
}

function loadContent(name) {
    navigatePage('/' + name, true);
    return false;
}

$(document).ready(function() {
    coreInit();
    initPage();
    document.addEventListener('click', function(event) {
        var link = event.target.closest('a[href]');
        if (!link || event.defaultPrevented || event.button !== 0 || event.ctrlKey ||
            event.metaKey || event.shiftKey || event.altKey || link.target || link.hasAttribute('download')) return;
        var url = new URL(link.href, location.href);
        if (url.origin !== location.origin || !/^\/(news|chat|tv|about|contribute)?\/?$/.test(url.pathname)) return;
        if (url.pathname === location.pathname && url.search === location.search && url.hash) return;
        event.preventDefault();
        navigatePage(url.href, true);
    });
    window.addEventListener('popstate', function() { navigatePage(location.href, false); });
});
