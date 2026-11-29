"""配置层单测：环境变量覆盖与非法值回退。"""

from proxy_pool.config import DEFAULT_SOURCES, Settings


def test_sources_from_env(monkeypatch):
    monkeypatch.setenv("PROXY_SOURCES", '{"local": ["http://127.0.0.1:9000/proxies"]}')
    assert Settings.from_env().sources == {"local": ["http://127.0.0.1:9000/proxies"]}


def test_invalid_sources_falls_back(monkeypatch):
    monkeypatch.setenv("PROXY_SOURCES", "not-json")
    assert Settings.from_env().sources == DEFAULT_SOURCES


def test_optional_env_values(monkeypatch):
    monkeypatch.setenv("PROXY_MAX_AGE", "120")
    monkeypatch.setenv("PROXY_API_KEY", "secret")
    monkeypatch.setenv("PROXY_SCHEDULER", "0")
    settings = Settings.from_env()
    assert settings.max_age == 120
    assert settings.api_key == "secret"
    assert settings.scheduler_enabled is False


def test_invalid_sources_shape_falls_back(monkeypatch):
    monkeypatch.setenv("PROXY_SOURCES", '{"local": "http://127.0.0.1:9000/proxies"}')
    assert Settings.from_env().sources == DEFAULT_SOURCES
