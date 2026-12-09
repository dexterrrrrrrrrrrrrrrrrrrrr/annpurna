"""HTTP transport safe in macOS forked workers, with environment proxy support."""
from urllib.request import build_opener, ProxyHandler, getproxies_environment


def opener(*handlers):
    # Default ProxyHandler invokes macOS SystemConfiguration after Gunicorn forks.
    # That can abort the worker when called in the background inference thread.
    # Explicit proxies preserve HTTP(S)_PROXY/NO_PROXY without calling _scproxy.
    return build_opener(ProxyHandler(getproxies_environment()), *handlers)


def urlopen(request, timeout):
    return opener().open(request, timeout=timeout)
