"""Same-volume directory swaps for Paper switches and offline world restores."""
from contextlib import contextmanager
from pathlib import Path
import shutil
import zipfile

from store import write
import worldzip
import world_version


class StagedChange:
    """Only an identified transaction may move or discard data in a staging area."""

    def __init__(self, folder, stage, retired):
        self.game = folder
        self.stage = folder.parent / stage
        self.candidate = self.stage / 'candidate'
        self.previous = self.stage / 'previous'
        self.marker = self.stage / 'transaction'
        self.retired = folder.parent / retired
        self.owned = False

    def begin(self):
        self.check_free()
        self.stage.mkdir()
        write(self.marker, 'chank4-v1')
        self.owned = True

    def marked(self, directory):
        marker = directory / 'transaction'
        return (not directory.is_symlink() and not marker.is_symlink()
                and marker.is_file() and marker.read_text() == 'chank4-v1')

    def recover(self):
        # A committed tree needs cleanup only. Never undo a verified switch.
        self.cleanup()
        if not self.stage.exists() and not self.stage.is_symlink():
            return False
        if not self.marked(self.stage):
            raise ValueError(f'Неизвестный каталог {self.stage.name}. Проверь хранилище')
        self.owned = True
        self.rollback()
        self.cleanup()
        return True

    def check_free(self):
        if any(path.exists() or path.is_symlink() for path in (self.stage, self.retired)):
            raise ValueError('Не завершена предыдущая операция с миром')

    def rollback(self):
        if not self.owned or not self.marked(self.stage):
            raise ValueError('Не подтверждён каталог переключения. Проверь хранилище')
        self.revert()
        self.commit()

    def revert(self):
        raise NotImplementedError

    def commit(self):
        self.stage.rename(self.retired)
        self.owned = False

    def cleanup(self):
        if self.marked(self.retired):
            # Keep the marker until all other entries are removed. A second
            # restart during cleanup can then finish it without guessing.
            for path in self.retired.iterdir():
                if path.name != 'transaction':
                    if path.is_dir() and not path.is_symlink():
                        shutil.rmtree(path)
                    else:
                        path.unlink()
            (self.retired / 'transaction').unlink()
            self.retired.rmdir()


class WorldSlot(StagedChange):
    """The manifest moves with game/. Retain every original file until the trial is healthy."""

    def __init__(self, folder):
        super().__init__(folder, 'paper-switch', 'paper-retired')

    @contextmanager
    def source(self, path, target):
        """Validate before downtime, then extract from the same open descriptor."""
        self.check_free()
        if not path:
            yield None
            return
        try:
            with zipfile.ZipFile(path) as archive:
                world_version.archived(archive).check(target, exact=True)
                report = worldzip.verify(archive, capacity=shutil.disk_usage(self.game).free)
                yield archive, report['size']
        except zipfile.BadZipFile as exc:
            raise ValueError('Повреждённый ZIP-архив') from exc

    def check_capacity(self, mode, source, *, before_backup=False):
        size = source[1] if source else 0
        for path, length in worldzip.regular_files(self.game):
            in_world = path.relative_to(self.game).parts[0] in worldzip.WORLDS
            if mode == 'current' or not in_world:
                size += length
            if in_world and before_backup:
                size += length  # Budget an uncompressed ZIP before we stop Java.
        required = size + 1024**3
        if required > shutil.disk_usage(self.game).free:
            gib = required / 1024**3
            raise ValueError(f'Нужно около {gib:.2f} ГиБ с запасом на копирование. Освободи место на диске')

    def prepare(self, target, mode, source=None):
        self.check_free()
        if mode not in ('current', 'fresh', 'archive'):
            raise ValueError('Выбери источник мира')
        if (mode == 'archive') != (source is not None):
            raise ValueError('Выбери совместимую копию')
        level = world_version.current(self.game)
        if level and mode == 'current':
            level.check(target)
        self.check_capacity(mode, source)
        self.begin()

        def ignore(folder, names):
            if Path(folder) == self.game and mode != 'current':
                return worldzip.WORLDS
            return ()

        shutil.copytree(self.game, self.candidate, ignore=ignore)
        if source:
            source[0].extractall(self.candidate)

    def activate(self):
        self.game.rename(self.previous)
        self.candidate.rename(self.game)

    def revert(self):
        if self.previous.exists():
            if self.game.exists():
                self.game.rename(self.stage / 'failed')
            self.previous.rename(self.game)
        if not self.game.is_dir():
            raise ValueError('Нет исходной папки game. Проверь paper-switch')


class WorldRestore(StagedChange):
    """Replace world roots only. Plugin data and the selected server stay in place."""

    def __init__(self, folder):
        super().__init__(folder, 'world-restore', 'world-retired')

    def replace(self, archive):
        # The caller already checked the complete archive on this open descriptor.
        self.begin()
        try:
            archive.extractall(self.candidate)
            self.previous.mkdir()
            for name in worldzip.WORLDS:
                self.install_root(name)
            self.commit()
        except Exception:
            if self.owned:
                self.rollback()
            raise
        finally:
            self.cleanup()

    def install_root(self, name):
        live = self.game / name
        if live.is_symlink():
            raise ValueError('Папка мира не должна быть символической ссылкой')
        if live.exists():
            live.rename(self.previous / name)
        else:
            (self.previous / (name + '.absent')).touch(exist_ok=False)
        incoming = self.candidate / name
        if incoming.exists():
            incoming.rename(live)

    def revert(self):
        for name in worldzip.WORLDS:
            old = self.previous / name
            live = self.game / name
            if not (old.exists() or (self.previous / (name + '.absent')).is_file()):
                continue  # This root has not moved, or recovery has already put it back.
            if live.exists():
                live.rename(self.candidate / name)
            if old.exists():
                old.rename(live)
