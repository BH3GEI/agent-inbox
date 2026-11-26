"""Runtime environment: default paths for Lazycat (linux container) and for local runs.

Every value can be overridden with an env var (VAR / WORK / CACHE / BIND / PORT), which is what the
Lazycat container's start.sh does. Local runs keep everything under ~/.agent-inbox and bind to 127.0.0.1 only."""
import os
import sys

LAZYCAT = sys.platform not in ('win32', 'darwin') and os.path.isdir('/lzcapp')


def var_dir():
    if os.environ.get('VAR'):
        return os.environ['VAR']
    if LAZYCAT:
        return '/lzcapp/var'
    return os.path.join(os.path.expanduser('~'), '.agent-inbox')


def work_dir(var):
    if os.environ.get('WORK'):
        return os.environ['WORK']
    if os.path.isdir('/work') and os.access('/work', os.W_OK):   # tmpfs in the Lazycat container
        return '/work'
    return os.path.join(var, 'work')


def cache_dir(var):
    if os.environ.get('CACHE'):
        return os.environ['CACHE'] + '/media'
    if os.path.isdir('/lzcapp/cache'):
        return '/lzcapp/cache/media'
    return os.path.join(var, 'cache', 'media')


def bind_host():
    return os.environ.get('BIND') or ('0.0.0.0' if LAZYCAT else '127.0.0.1')


def app_name():
    return '消息收件箱'
