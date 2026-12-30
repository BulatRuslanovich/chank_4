"""A small structured format for both MiniMOTD and the always-on status proxy."""
import json
from pathlib import Path
import re
import addons

from store import write

ICON_PATH = Path(__file__).with_name('server-icon.png')
DEFAULT = {
    'name': dict(text='Chank 4', color='#ffce79', end='#f89170', bold=True, italic=False, underlined=False),
    'online': dict(text='Выживание • мир открыт', color='#b6e4de', end='', bold=False, italic=False, underlined=False),
    'sleep': dict(text='Подключись для запуска', color='#b9cdf5', end='', bold=False, italic=False, underlined=False),
}
STATES = {
    'off': 'Мир выключен', 'starting': 'Идёт загрузка мира', 'backup': 'Работа с копией мира',
    'stopping': 'Остановка мира', 'switching': 'Обновление сервера',
    'error': 'Ошибка запуска', 'stale': 'Нет ответа от сервера',
}
FORMATS = ('bold', 'italic', 'underlined')


def validate(data):
    if not isinstance(data, dict) or set(data) != set(DEFAULT):
        raise ValueError('Укажи название, приветствие и текст во сне')
    result = {}
    for key in DEFAULT:
        line = data[key]
        if not isinstance(line, dict) or set(line) != set(DEFAULT[key]):
            raise ValueError('Проверь оформление строки')
        text = line['text']
        maximum = {'name': 36, 'online': 48, 'sleep': 38}[key]
        if (not isinstance(text, str) or not text.strip() or len(text) > maximum or not text.isprintable()
                or '§' in text or any(ord(char) > 0xffff for char in text)):
            raise ValueError(f'Введи одну строку до {maximum} символов без кодов § и эмодзи')
        for field in ('color', 'end'):
            if field == 'end' and line[field] == '':
                continue
            if not isinstance(line[field], str) or not re.fullmatch('#[0-9a-fA-F]{6}', line[field]):
                raise ValueError('Проверь цвет в формате #RRGGBB')
        if any(type(line[flag]) is not bool for flag in FORMATS):
            raise ValueError('Неизвестный стиль текста')
        result[key] = dict(line, text=text.strip())
    return result


def styled_lines(config, status):
    if status == 'online':
        second = config['online']
    elif status == 'sleep':
        second = dict(config['sleep'], text='Спит • ' + config['sleep']['text'])
    else:
        second = dict(DEFAULT['sleep'], text=STATES.get(status, 'Мир недоступен'))
    return config['name'], second


def components(line):
    style = {k: line[k] for k in FORMATS if line[k]}
    text = line['text']
    if not line['end'] or len(text) == 1:
        return [dict(text=text, color=line['color'], **style)]
    start, end = (bytes.fromhex(line[k][1:]) for k in ('color', 'end'))
    pieces = []
    for i, char in enumerate(text):
        ratio = i / (len(text) - 1)
        color = bytes(int(a + (b - a) * ratio + .5) for a, b in zip(start, end))
        pieces.append(dict(text=char, color='#' + color.hex(), **style))
    return pieces


def description(config, status):
    first, second = styled_lines(config, status)
    return dict(text='', extra=[*components(first), {'text': '\n'}, *components(second)])


def mini_message(line):
    # Text is always literal. Never let a user supply a MiniMessage tag, click
    # event or placeholder. HOCON string escaping happens separately below.
    text = line['text'].replace('\\', '\\\\').replace('<', '\\<')
    tags = [key for key in FORMATS if line[key]]
    tags.append('gradient:' + line['color'] + ':' + line['end'] if line['end'] else line['color'])
    for tag in reversed(tags):
        text = f"<{tag}>{text}</{tag.split(':')[0]}>"
    return text


def install(plugins, config):
    icons = addons.directory(plugins, 'MiniMOTD', 'icons')
    directory = icons.parent
    file = directory / 'main.conf'
    original = directory / 'main.conf.before-chank'
    if file.is_symlink() or original.is_symlink():
        raise ValueError('Недопустимая ссылка в конфигурации MiniMOTD')
    if file.exists() and not original.exists() and not file.read_text(encoding='utf8').startswith('# Chank 4'):
        addons.copy(file, original)
    icon = icons / 'chank4.png'
    if not icon.exists():
        addons.copy(ICON_PATH, icon)
    first, second = styled_lines(config, 'online')
    motds = [dict(line1=mini_message(first), line2=mini_message(second), icon='chank4')]
    # HOCON supports JSON values. Keep player counts truthful on direct pings.
    write(file, '# Chank 4 • managed by the panel\nmotds=' + json.dumps(motds, ensure_ascii=False)
          + '\nmotd-enabled=true\nicon-enabled=true\nplayer-count-settings { max-players-enabled=false }\n')
