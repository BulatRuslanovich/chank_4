"""Checks shared by archive creation, inspection and cold restores."""
import stat
import zipfile
import zlib

WORLDS = ('world', 'world_nether', 'world_the_end')


def regular_files(root):
    """Unlike glob, fail if any subtree cannot be listed or a file is special."""
    pending = [root]
    while pending:
        directory = pending.pop()
        if directory.is_symlink():
            raise ValueError('В каталоге сервера обнаружена символическая ссылка')
        for path in directory.iterdir():
            info = path.lstat()
            if stat.S_ISDIR(info.st_mode):
                pending.append(path)
            elif stat.S_ISREG(info.st_mode) and not path.is_symlink():
                yield path, info.st_size
            else:
                raise ValueError('Недопустимый тип файла или ссылка · ' + path.name)


def verify(archive, *, capacity=None):
    """Validate the entire ZIP before any files can be moved or older backups rotated."""
    files = set()
    directories = set()
    size = 0
    try:
        for entry in archive.infolist():
            name = entry.filename.rstrip('/')
            parts = name.split('/')
            mode = entry.external_attr >> 16
            if (parts[0] not in WORLDS or any(p in ('', '.', '..') for p in parts)
                    or '\\' in name or entry.orig_filename != entry.filename
                    or stat.S_IFMT(mode) not in (0, stat.S_IFDIR if entry.is_dir() else stat.S_IFREG)
                    or entry.flag_bits & 1):
                raise ValueError('Недопустимый путь или тип файла в архиве')
            for index in range(1, len(parts)):
                directories.add('/'.join(parts[:index]))
            if entry.is_dir():
                if entry.file_size:
                    raise ValueError('Недопустимый каталог в архиве')
                directories.add(name)
                continue
            if name in files or len(parts) < 2:
                raise ValueError('Неверная структура архива')
            files.add(name)
            size += entry.file_size
            if capacity is not None and size > capacity:
                raise ValueError('Не хватает места для распаковки архива')
        if files & directories or 'world/level.dat' not in files or not archive.getinfo('world/level.dat').file_size:
            raise ValueError('Неверная структура мира или отсутствует level.dat')
        if archive.testzip() is not None:
            raise ValueError('Контрольная сумма файла не совпадает')
    except (zipfile.BadZipFile, EOFError, zlib.error, NotImplementedError) as exc:
        raise ValueError('Не удалось прочитать данные архива') from exc
    return dict(files=len(files), size=size, atlas='world/chank4/atlas.json' in files)


def check(path):
    try:
        with zipfile.ZipFile(path) as archive:
            return verify(archive)
    except zipfile.BadZipFile as exc:
        raise ValueError('Повреждённый ZIP-архив') from exc
