from unittest.mock import patch


def make_link(case, link, target):
    """Use a real symlink on Linux. Unprivileged Windows cannot always create one."""
    try:
        link.symlink_to(target)
    except OSError as exc:
        if getattr(exc, 'winerror', None) != 1314:
            raise
        # The stand-in is a real, otherwise accessible file in the temp folder.
        # Only the OS link metadata is simulated on these machines.
        link.write_bytes(target.read_bytes())
        cls = type(link)
        is_link = cls.is_symlink
        case.enterContext(patch.object(cls, 'is_symlink', lambda path: path == link or is_link(path)))
