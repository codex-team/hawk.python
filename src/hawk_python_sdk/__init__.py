__version__ = "3.6.0"

from .core import Hawk
from .types import HawkCatcherSettings

hawk = Hawk()


def init(*args, **kwargs):
    hawk.init(*args, **kwargs)


def send(*args, **kwargs):
    hawk.send(*args, **kwargs)


def flush(*args, **kwargs):
    return hawk.flush(*args, **kwargs)
