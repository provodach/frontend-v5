"""Build trusted Markdown and HTML sources into dist/."""
from pathlib import Path
import hashlib
import shutil
import markdown
from jinja2 import Environment, FileSystemLoader, StrictUndefined

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'dist'
MENU = {'news': 'Новости', 'chat': 'Чат', 'about': 'О радио', 'contribute': 'Поддержать'}

TITLES = {**MENU, 'tv': 'Авторское телеВИDение'}

def build():
    env = Environment(loader=FileSystemLoader(ROOT / 'templates'), autoescape=True,
                      undefined=StrictUndefined)
    template = env.get_template('base.html')
    tv_template = env.get_template('tv.html')
    chat_body = markdown.markdown((ROOT / 'content/chat.md').read_text(),
                                  extensions=['extra', 'sane_lists'])
    version = hashlib.sha256(b''.join(f.read_bytes() for f in sorted((ROOT / 'assets').rglob('*')) if f.is_file())).hexdigest()[:12]
    # Only this generated directory is removed; sources are never touched.
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir()
    shutil.copytree(ROOT / 'assets', OUT / 'assets')
    for filename in ['favicon.ico', 'listen.m3u']:
        shutil.copy2(ROOT / filename, OUT / filename)
    for source in sorted((ROOT / 'content').glob('*.md')):
        page = source.stem
        body = markdown.markdown(source.read_text(), extensions=['extra', 'sane_lists'])
        title = TITLES.get(page, '404') + ' – Радио «Проводач»'
        rendered = (tv_template if page == 'tv' else template).render(
            page=page, title=title, body=body, chat_body=chat_body, menu=MENU, version=version)
        (OUT / f'{page}.html').write_text(rendered)
        if page == 'news':
            (OUT / 'index.html').write_text(rendered)
    print(f'Built {OUT}')

if __name__ == '__main__':
    build()
