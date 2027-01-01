"""The `analysis` job: CT3-T10 (one at a time, cancel leaves no files) and CT5-T08, on the
synthetic fixture and through the real subprocess."""

import json
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq
import pytest
from conftest import Service
from test_ct3_common_rules import assert_error
from test_ct3_jobs import batch, cancel, events, result, rid, status, submit, wait
from test_ct5_analysis import ANSWERS, FIXTURE, MANIFEST_FIELDS, ROSTER

from hp_inference import jobs

SLOW_S = 60


def analysis(kind: str, **changes: object) -> dict[str, Any]:
    return {
        "request_id": rid(),
        "type": "analysis",
        "kind": kind,
        "roster": list(ROSTER),
        **changes,
    }


@pytest.fixture
def data(tmp_path: Path) -> Path:
    """The service's data directory, holding the synthetic export."""
    parquet = tmp_path / "parquet"
    parquet.mkdir()
    for name in ("episodes.parquet", "probes.parquet", "manifest.json"):
        shutil.copy(FIXTURE / name, parquet / name)
    return tmp_path


def left_in(data: Path) -> list[str]:
    root = data / "analysis"
    return sorted(p.name for p in root.iterdir()) if root.exists() else []


def logs(service: Service, job_id: str) -> list[str]:
    return [e["payload"]["message"] for e in events(service, job_id) if e["type"] == "log"]


@pytest.fixture
def started(monkeypatch: pytest.MonkeyPatch) -> list[subprocess.Popen[str]]:
    """Every subprocess the job runner starts."""
    found: list[subprocess.Popen[str]] = []
    real = subprocess.Popen

    def record(*args: Any, **kwargs: Any) -> subprocess.Popen[str]:
        process = real(*args, **kwargs)
        found.append(process)
        return process

    monkeypatch.setattr(subprocess, "Popen", record)
    return found


def replace_analysis(monkeypatch: pytest.MonkeyPatch, code: str) -> None:
    """Run ``code`` with the same arguments instead of ``python -m hp_analysis``."""
    real = subprocess.Popen

    def start(command: list[str], **kwargs: Any) -> subprocess.Popen[str]:
        assert command[1:3] == ["-m", "hp_analysis"]
        return real([sys.executable, "-c", code, *command[3:]], **kwargs)

    monkeypatch.setattr(subprocess, "Popen", start)


def test_ct5_t08_job_sees_the_freeze_manifest(service: Service, data: Path) -> None:
    (data / "freeze").mkdir()
    shutil.copy(FIXTURE / "manifest.json", data / "freeze" / "MANIFEST.json")
    job = submit(service, analysis("calibration"))
    assert wait(service, job, timeout_s=60)["state"] == "succeeded"
    assert result(service, job)["result"]["manifest"]["dataset_frozen"] is True


def test_ct3_t10_calibration_then_main(service: Service, data: Path) -> None:
    calibration = submit(service, analysis("calibration"))
    final = wait(service, calibration, timeout_s=60)
    assert (final["type"], final["state"], final["error"]) == ("analysis", "succeeded", None)
    assert final["progress"] == {"done": 1, "total": 1}
    locked = result(service, calibration)["result"]
    assert locked["type"] == "analysis"
    assert locked["manifest"]["tau"]["value"] == ANSWERS["tau"]["value"]

    main = submit(service, analysis("main", tau_analysis_id=locked["analysis_id"]))
    assert wait(service, main, timeout_s=60)["state"] == "succeeded"
    found = result(service, main)["result"]
    manifest = found["manifest"]
    assert manifest.keys() >= MANIFEST_FIELDS
    assert manifest["analysis_id"] == found["analysis_id"]
    assert manifest["analysis_config"]["seed"] == 20261102
    assert manifest["tau"]["analysis_id"] == locked["analysis_id"]

    directory = data / "analysis" / found["analysis_id"]
    assert json.loads((directory / "analysis_manifest.json").read_text("utf-8")) == manifest
    assert pq.read_metadata(directory / "units.parquet").num_rows == 72
    assert left_in(data) == sorted([locked["analysis_id"], found["analysis_id"]])


def test_main_without_a_locked_tau_fails_with_its_code(service: Service, data: Path) -> None:
    for body in (analysis("main"), analysis("main", tau_analysis_id="an-20261224-101500-0a1b2c")):
        job_id = submit(service, body)
        final = wait(service, job_id, timeout_s=60)
        assert final["state"] == "failed"
        assert final["error"]["code"] == "ANL_TAU_NOT_LOCKED"
        last = events(service, job_id)[-1]["payload"]
        assert last == {"state": "failed", "error": final["error"]}
        request_id = rid()
        response = service.http.get(f"/v1/jobs/{job_id}/result", params={"request_id": request_id})
        assert_error(response, "BAD_REQUEST", request_id)
    assert left_in(data) == []


def test_ct5_t08_bad_input_lists_the_findings(service: Service, data: Path) -> None:
    with (data / "parquet" / "probes.parquet").open("ab") as file:
        file.write(b"x")
    job_id = submit(service, analysis("calibration"))
    final = wait(service, job_id, timeout_s=60)
    assert (final["state"], final["error"]["code"]) == ("failed", "ANL_INPUT_INVALID")
    assert any(m.startswith("MRG_CHECKSUM_MISMATCH probes:") for m in logs(service, job_id))
    assert left_in(data) == []


def test_no_export_yet(service: Service, tmp_path: Path) -> None:
    final = wait(service, submit(service, analysis("calibration")), timeout_s=60)
    assert (final["state"], final["error"]["code"]) == ("failed", "ANL_INPUT_INVALID")


def test_long_finding_lists_are_cut(service: Service, monkeypatch: pytest.MonkeyPatch) -> None:
    finding = {"code": "REC_COLUMN_NULL", "dataset": "probes", "detail": "d"}
    refusal = {"code": "ANL_INPUT_INVALID", "message": "m", "findings": [finding] * 130}
    replace_analysis(monkeypatch, f"import sys; print({json.dumps(refusal)!r}); sys.exit(4)")
    job_id = submit(service, analysis("calibration"))
    assert wait(service, job_id)["error"] == {"code": "ANL_INPUT_INVALID", "message": "m"}
    messages = logs(service, job_id)
    assert messages.count("REC_COLUMN_NULL probes: d") == jobs.MAX_FINDINGS
    assert messages[-1] == "30 more findings"


def test_a_crash_is_an_internal_error(service: Service, monkeypatch: pytest.MonkeyPatch) -> None:
    replace_analysis(monkeypatch, "raise RuntimeError('boom')")
    final = wait(service, submit(service, analysis("calibration")))
    assert (final["state"], final["error"]["code"]) == ("failed", "INTERNAL_ERROR")
    # The traceback goes to the service log only.
    assert "boom" not in json.dumps(final)


def test_ct3_t10_cancel_stops_the_subprocess(
    service: Service, data: Path, started: list[subprocess.Popen[str]]
) -> None:
    job_id = submit(service, analysis("calibration"))
    deadline = time.monotonic() + 10
    while not started:
        assert time.monotonic() < deadline
        time.sleep(0.01)
    assert cancel(service, job_id)["state"] == "cancelled"
    assert started[0].poll() not in (None, 0)
    assert left_in(data) == []


def test_ct3_t10_cancel_leaves_no_partial_or_complete_directory(
    service: Service, data: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Cancelled after the rename but before the process ended: still no directory."""
    replace_analysis(
        monkeypatch,
        "import json, sys, time, pathlib\n"
        "config = json.loads(pathlib.Path(sys.argv[1]).read_text('utf-8'))\n"
        "root = pathlib.Path(config['analysis_root'])\n"
        "for name in ('.tmp-' + sys.argv[2], sys.argv[2]):\n"
        "    (root / name).mkdir(parents=True)\n"
        "    (root / name / 'units.parquet').write_bytes(b'x')\n"
        f"time.sleep({SLOW_S})\n",
    )
    earlier = data / "analysis" / "an-20261224-101500-0a1b2c"
    earlier.mkdir(parents=True)
    job_id = submit(service, analysis("calibration"))
    deadline = time.monotonic() + 10
    while len(list((data / "analysis").glob("*/units.parquet"))) < 2:
        assert time.monotonic() < deadline
        time.sleep(0.01)
    begun = time.monotonic()
    assert cancel(service, job_id)["state"] == "cancelled"
    assert time.monotonic() - begun < SLOW_S / 2
    # Other analyses are not touched.
    assert left_in(data) == [earlier.name]


def test_ct3_t10_one_analysis_at_a_time(
    attached: Service, data: Path, started: list[subprocess.Popen[str]]
) -> None:
    first = submit(attached, analysis("calibration"))
    second = submit(attached, analysis("calibration"))
    wait(attached, first, {"running"})
    assert status(attached, second)["state"] == "queued"
    ends = wait(attached, first, timeout_s=60)["finished_at"]
    assert wait(attached, second, timeout_s=60)["started_at"] >= ends
    assert len(started) == 2
    # The model is not needed for an analysis, and the next batch runs as usual.
    assert attached.mock.chat_requests() == []
    assert wait(attached, submit(attached, batch(1)))["state"] == "succeeded"


def test_invalid_analysis_submits(service: Service) -> None:
    good = analysis("calibration")
    for body in (
        {**good, "kind": "final"},
        {**good, "roster": []},
        {**good, "roster": ["syn_phi", "syn_phi"]},
        {**good, "roster": ["../x"]},
        {**good, "tau_analysis_id": "an-20261224-101500-0a1b2c"},
        analysis("main", tau_analysis_id="../../etc"),
        # Fixed by the contract, so not fields of the request.
        {**good, "seed": 1},
        {**good, "bootstrap_draws": 10},
        {**good, "dataset_location": "elsewhere"},
    ):
        response = service.http.post("/v1/jobs", json=body)
        assert_error(response, "BAD_REQUEST", body["request_id"])
