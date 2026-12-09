import urllib.request
from annapurna.network import opener


def test_transport_never_uses_native_macos_proxy_discovery(monkeypatch):
    def forbidden():
        raise AssertionError('Native system proxy discovery is unsafe after fork')
    monkeypatch.setattr(urllib.request,'getproxies',forbidden)
    monkeypatch.setenv('https_proxy','http://proxy.example:3128')
    transport=opener()
    proxy=next(h for h in transport.handlers if isinstance(h,urllib.request.ProxyHandler))
    assert proxy.proxies['https']=='http://proxy.example:3128'
