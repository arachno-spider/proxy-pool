"""解析层单测：用原站点的 HTML 结构做 fixture。"""

from proxy_pool.parsers import parse, parse_generic, parse_goubanjia, parse_ip66, parse_xici

XICI_HTML = """
<table id="ip_list">
  <tr><th>国家</th><th>IP</th><th>端口</th><th>地址</th><th>匿名</th><th>类型</th></tr>
  <tr>
    <td><img alt="Cn" /></td>
    <td>112.85.131.10</td>
    <td>6666</td>
    <td><a>江苏南通</a></td>
    <td>高匿</td>
    <td>HTTP</td>
  </tr>
</table>
"""

GOUBANJIA_HTML = """
<div id="list">
  <table>
    <tr>
      <td><span>183.129.207.70</span><span>:18118</span></td>
      <td><a>高匿</a></td>
      <td><a>HTTP</a></td>
    </tr>
  </table>
</div>
"""

IP66_HTML = """
<table>
  <tr><td>1.1.1.1</td><td>8080</td><td>浙江杭州</td><td>高匿</td></tr>
  <tr><td>2.2.2.2</td><td>3128</td><td>广东深圳</td><td>透明</td></tr>
</table>
"""


def test_parse_xici():
    proxies = parse_xici(XICI_HTML)
    assert len(proxies) == 1
    proxy = proxies[0]
    assert proxy.host == "112.85.131.10"
    assert proxy.port == 6666
    assert proxy.scheme == "http"
    assert proxy.anonymity == "高匿"
    assert proxy.address == "江苏南通"
    assert proxy.url == "http://112.85.131.10:6666"


def test_parse_goubanjia_handles_split_ip_port():
    proxies = parse_goubanjia(GOUBANJIA_HTML)
    assert len(proxies) == 1
    assert proxies[0].ip_port == "183.129.207.70:18118"
    assert proxies[0].anonymity == "高匿"


def test_parse_ip66():
    proxies = parse_ip66(IP66_HTML)
    assert [p.ip_port for p in proxies] == ["1.1.1.1:8080", "2.2.2.2:3128"]
    assert proxies[1].anonymity == "透明"


def test_parse_generic_dedupes_and_filters_invalid():
    html = "<p>1.2.3.4:8080 1.2.3.4:8080 999.1.1.1:80 5.6.7.8:99999 9.9.9.9:3128</p>"
    proxies = parse_generic(html, "mimvp")
    assert [p.ip_port for p in proxies] == ["1.2.3.4:8080", "9.9.9.9:3128"]


def test_parse_dispatch_unknown_source_falls_back_to_generic():
    proxies = parse("unknown-site", "<div>8.8.8.8:8888</div>")
    assert proxies[0].source == "unknown-site"
    assert proxies[0].ip_port == "8.8.8.8:8888"


def test_parse_xici_https_type_sets_capability_not_transport():
    html = """
    <table id="ip_list">
      <tr><td></td><td>1.2.3.4</td><td>8080</td><td>北京</td><td>高匿</td><td>HTTPS</td></tr>
    </table>
    """
    proxy = parse_xici(html)[0]
    assert proxy.supports_https is True
    assert proxy.scheme == "http"
    assert proxy.url == "http://1.2.3.4:8080"
