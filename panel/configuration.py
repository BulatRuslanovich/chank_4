"""Panel-editable documents. Preserve comments and formatting exactly as submitted."""
from hashlib import sha256

import yaml

from store import write

CONFIGS = ('bukkit.yml', 'spigot.yml', 'config/paper-global.yml', 'config/paper-world-defaults.yml',
           'plugins/SkinsRestorer/config.yml')
MAX_BYTES = 256 * 1024


def path_for(root, name):
    if name not in CONFIGS:
        raise ValueError('Файл недоступен')
    path = root / name
    if not path.is_file() or path.resolve() != root.resolve() / name:
        raise ValueError('Файл недоступен')
    return path


def read(root, name):
    with path_for(root, name).open('rb') as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError('Размер конфигурации больше 256 КиБ')
    return dict(text=raw.decode('utf8'), revision=sha256(raw).hexdigest())


def validate(text):
    if not isinstance(text, str) or not text.strip() or len(text.encode()) > MAX_BYTES:
        raise ValueError('Ожидается непустая конфигурация до 256 КиБ')
    # Parse, never instantiate YAML objects. Reject aliases, repeated keys and
    # multiple documents so Paper cannot silently read a different value.
    try:
        loader = getattr(yaml, 'CSafeLoader', yaml.SafeLoader)
        depth = 0
        for i, event in enumerate(yaml.parse(text, Loader=loader)):
            if isinstance(event, yaml.AliasEvent):
                raise ValueError('Ссылки на YAML-якоря недоступны в редакторе')
            if isinstance(event, yaml.CollectionStartEvent):
                depth += 1
            if isinstance(event, yaml.CollectionEndEvent):
                depth -= 1
            if i > 32768 or depth > 64:
                raise ValueError('Слишком сложная структура YAML')
        root = yaml.compose(text, Loader=loader)
        if not isinstance(root, yaml.MappingNode):
            raise ValueError('В верхнем уровне YAML должны быть ключи и значения')
        nodes = [root]
        while nodes:
            node = nodes.pop()
            if isinstance(node, yaml.SequenceNode):
                nodes.extend(node.value)
            elif isinstance(node, yaml.MappingNode):
                seen = set()
                for key, value in node.value:
                    if not isinstance(key, yaml.ScalarNode) or key.value in seen:
                        raise ValueError(f'Некорректный или повторный ключ в строке {key.start_mark.line + 1}')
                    seen.add(key.value)
                    nodes.append(value)
        return root
    except yaml.YAMLError as exc:
        mark = getattr(exc, 'problem_mark', None)
        where = f' · строка {mark.line+1}, столбец {mark.column+1}' if mark else ''
        raise ValueError('Неверный формат YAML' + where) from exc


def update_folder(root):
    """Resolve the Bukkit updater setting without instantiating YAML objects."""
    config = root / 'bukkit.yml'
    if not config.exists() and not config.is_symlink():
        return 'update'
    doc = validate(read(root, 'bukkit.yml')['text'])
    problem = 'Проверь settings.update-folder в bukkit.yml. Укажи имя папки внутри plugins'
    settings = next((v for k, v in doc.value if k.value == 'settings'), None)
    if settings is None:
        return 'update'
    if not isinstance(settings, yaml.MappingNode):
        raise ValueError(problem)
    node = next((v for k, v in settings.value if k.value == 'update-folder'), None)
    if node is None:
        return 'update'
    if not isinstance(node, yaml.ScalarNode) or node.tag != 'tag:yaml.org,2002:str':
        raise ValueError(problem)
    if node.value in ('.', '..') or any(c in node.value for c in '/\\:\0'):
        raise ValueError(problem)
    return node.value


def save(root, name, text, revision):
    validate(text)
    previous = read(root, name)
    if previous['revision'] != revision:
        raise ValueError('Файл изменился после открытия. Скопируй правки и открой его заново')
    path = path_for(root, name)
    write(path.with_suffix('.yml.bak'), previous['text'])
    write(path, text)
    return dict(revision=sha256(text.encode()).hexdigest())
