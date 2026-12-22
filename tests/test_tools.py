from app.tools import get_metrics, list_top_procs, restart_service
from app.graph import extract_server


def test_get_metrics_known_server():
    assert get_metrics.invoke({"server": "SERVER1"})["cpu_usage"] == 96


def test_list_top_processes_is_case_insensitive():
    assert list_top_procs.invoke({"server": "server1"})[0]["name"] == "docker"


def test_unknown_server_gets_default_data():
    assert get_metrics.invoke({"server": "DB99"})["cpu_usage"] == 20


def test_restart_service_returns_result():
    assert restart_service("SERVER1", "docker") == {"server": "SERVER1", "service": "docker", "status": "restarted"}


def test_extract_server():
    assert extract_server("High CPU on server SERVER1") == "SERVER1"
    assert extract_server("High CPU") == "UNKNOWN"