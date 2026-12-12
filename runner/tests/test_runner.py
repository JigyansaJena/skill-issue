"""Runner validation (always) and isolated execution (only when Docker + image are present)."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import run  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
HAVE_DOCKER = run.docker_available() and run.image_available(run.DEFAULT_IMAGE)
needs_docker = pytest.mark.skipif(not HAVE_DOCKER, reason="Docker daemon or skill-issue-runner:local image not available")


def test_rejects_too_many_tests():
    with pytest.raises(run.RunnerError):
        run.validate_tests([{"input": "1"}] * 9)


def test_rejects_oversized_input_and_source():
    with pytest.raises(run.RunnerError):
        run.validate_tests([{"input": "x" * (run.MAX_INPUT_BYTES + 1)}])
    with pytest.raises(run.RunnerError):
        run.validate_source("x" * (run.MAX_SOURCE_BYTES + 1))
    with pytest.raises(run.RunnerError):
        run.validate_source("   ")


def test_rejects_unknown_role_and_bad_limits(tmp_path):
    with pytest.raises(run.RunnerError):
        run.validate_tests([{"input": "1", "role": "rm -rf /"}])
    with pytest.raises(run.RunnerError):
        run.docker_cmd("img", tmp_path, tmp_path, "c++98", False, 2, 1, "n")
    with pytest.raises(run.RunnerError):
        run.docker_cmd("img", tmp_path, tmp_path, "c++17", False, 99, 1, "n")


def test_docker_command_is_locked_down(tmp_path):
    cmd = run.docker_cmd("img", tmp_path, tmp_path, "c++17", True, 2, 3, "n")
    joined = " ".join(cmd)
    for flag in ("--network none", "--read-only", "--cap-drop ALL", "no-new-privileges", "--pids-limit", "--memory",
                 "--user 65534:65534", ":/job:ro"):
        assert flag in joined
    assert "docker.sock" not in joined
    assert cmd[-4:] == ["c++17", "1", "2", "3"]  # only allow-listed tokens reach the container


def test_refuses_without_docker(monkeypatch, tmp_path):
    monkeypatch.setattr(run, "docker_available", lambda: False)
    assert run.main(["--job", str(tmp_path), "--out", str(tmp_path / "o.json")]) == 3


@needs_docker
def test_timeout_is_enforced():
    r = run.run_job("int main(){ while(true){} }", ["\n"], image=run.DEFAULT_IMAGE, time_limit=1)
    assert r["runs"][0]["timed_out"]


@needs_docker
def test_output_is_capped():
    code = '#include <cstdio>\nint main(){ for(int i=0;i<2000000;i++) std::putchar(\'x\'); }'
    r = run.run_job(code, ["\n"], image=run.DEFAULT_IMAGE)
    assert len(r["runs"][0]["stdout"]) <= 65536


@needs_docker
def test_no_network_inside_runner():
    code = ('#include <sys/socket.h>\n#include <netinet/in.h>\n#include <arpa/inet.h>\n#include <cstdio>\n'
            'int main(){int s=socket(AF_INET,SOCK_STREAM,0);sockaddr_in a{};a.sin_family=AF_INET;a.sin_port=htons(53);'
            'inet_pton(AF_INET,"1.1.1.1",&a.sin_addr);printf("%d\\n",connect(s,(sockaddr*)&a,sizeof a));}')
    r = run.run_job(code, ["\n"], image=run.DEFAULT_IMAGE)
    assert r["runs"][0]["stdout"].strip() == "-1"


@needs_docker
def test_receipt_reproduces_off_by_one(tmp_path):
    receipt = run.build_receipt(ROOT / "demo_data" / "problems" / "window_total", run.DEFAULT_IMAGE)
    ce = receipt["tests"][0]
    assert ce["status"] == "reproduced" and ce["expected"].strip() == "6" and ce["actual"].strip() == "3"
    assert all(t["fixed_matches"] for t in receipt["tests"])


def test_committed_receipts_are_well_formed():
    for f in (ROOT / "demo_data" / "receipts").glob("*.json"):
        r = json.loads(f.read_text())
        assert r["schema"] == "skill-issue-receipt/v1" and r["executed"] is True
        assert r["runner"]["network"] == "none" and len(r["tests"]) <= run.MAX_TESTS
