<div id="chat-messages">
</div>
<div id="chat-panel">
		<div id="chat-authorized">
			<textarea id="chat-text" placeholder="сообщение" autocomplete="off"></textarea>
            <button id="chat-send" type="button" aria-label="Отправить сообщение" title="Отправить сообщение">
                <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="/assets/icons/send.svg#send"></use></svg>
            </button>
		</div>
		
		<div id="chat-readonly">
			Чтобы писать в чат нужно пройти авторизацию <a href="https://oauth.vk.com/authorize?client_id=5216648&display=page&redirect_uri=https://api.nay.su/airin/auth&response_type=code">через ВК</a> или <a href="https://t.me/provodach_bot" target="_blank">через Telegram</a>.
		</div>
</div>

<!-- Mrr :3 -->
<div hidden>
<audio id="message-sound" preload="auto">
		<source src="/assets/snd/mrr.ogg" type="audio/ogg">
		<source src="/assets/snd/mrr.mp3" type="audio/mpeg">
</audio>
</div>
