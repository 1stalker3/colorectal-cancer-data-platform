import pytest

from ingestion.src import download_gdc_enriched as downloader


def valid_api_record():
    return {
        "file_id": "11111111-1111-4111-8111-111111111111",
        "file_name": "sample.txt",
        "data_format": "TXT",
        "access": "open",
        "data_category": "Clinical",
        "data_type": "Clinical Supplement",
        "cases": [
            {
                "case_id": "22222222-2222-4222-8222-222222222222",
                "project": {"project_id": "TCGA-READ"},
                "samples": [{"sample_id": "33333333-3333-4333-8333-333333333333"}],
            }
        ],
    }


def test_validate_api_response_accepts_valid_record():
    downloader.validate_api_response(valid_api_record())


def test_validate_api_response_rejects_non_object():
    with pytest.raises(TypeError, match="must be an object"):
        downloader.validate_api_response([])


@pytest.mark.parametrize(
    "field",
    ["file_id", "file_name", "data_format", "access", "data_category", "data_type"],
)
def test_validate_api_response_rejects_missing_required_field(field):
    record = valid_api_record()
    del record[field]

    with pytest.raises(TypeError, match="missing required fields"):
        downloader.validate_api_response(record)


@pytest.mark.parametrize("value", [None, "", "   ", 123])
def test_validate_api_response_rejects_invalid_file_id(value):
    record = valid_api_record()
    record["file_id"] = value

    with pytest.raises(TypeError, match="file_id"):
        downloader.validate_api_response(record)


def test_validate_api_response_rejects_non_list_cases():
    record = valid_api_record()
    record["cases"] = {}

    with pytest.raises(TypeError, match="Invalid cases structure"):
        downloader.validate_api_response(record)


def test_validate_api_response_rejects_non_object_case():
    record = valid_api_record()
    record["cases"] = ["invalid"]

    with pytest.raises(TypeError, match="case must be an object"):
        downloader.validate_api_response(record)


def test_validate_api_response_rejects_missing_case_id():
    record = valid_api_record()
    record["cases"][0]["case_id"] = None

    with pytest.raises(TypeError, match="without case_id"):
        downloader.validate_api_response(record)


def test_validate_api_response_rejects_missing_project():
    record = valid_api_record()
    del record["cases"][0]["project"]

    with pytest.raises(TypeError, match="project"):
        downloader.validate_api_response(record)


def test_validate_api_response_rejects_foreign_project():
    record = valid_api_record()
    record["cases"][0]["project"]["project_id"] = "TCGA-COAD"

    with pytest.raises(ValueError, match="TCGA-READ"):
        downloader.validate_api_response(record)


def test_validate_api_response_rejects_invalid_project_structure():
    record = valid_api_record()
    record["cases"][0]["project"] = []

    with pytest.raises(TypeError, match="project"):
        downloader.validate_api_response(record)


def test_validate_api_response_rejects_non_list_samples():
    record = valid_api_record()
    record["cases"][0]["samples"] = {}

    with pytest.raises(TypeError, match="Invalid samples structure"):
        downloader.validate_api_response(record)


def test_validate_api_response_rejects_non_object_sample():
    record = valid_api_record()
    record["cases"][0]["samples"] = ["invalid"]

    with pytest.raises(TypeError, match="sample must be an object"):
        downloader.validate_api_response(record)


def test_validate_api_response_rejects_missing_sample_id():
    record = valid_api_record()
    record["cases"][0]["samples"][0]["sample_id"] = None

    with pytest.raises(TypeError, match="without sample_id"):
        downloader.validate_api_response(record)


def test_validate_api_response_accepts_case_without_samples():
    record = valid_api_record()
    record["cases"][0]["samples"] = []

    downloader.validate_api_response(record)


def test_calculate_sha256_for_file(tmp_path):
    import hashlib

    input_file = tmp_path / "catalog.jsonl"
    content = b'{"file_id":"test"}\n'
    input_file.write_bytes(content)

    assert (
        downloader.calculate_sha256(input_file) == hashlib.sha256(content).hexdigest()
    )


def test_calculate_sha256_for_empty_file(tmp_path):
    import hashlib

    input_file = tmp_path / "empty.jsonl"
    input_file.write_bytes(b"")

    assert downloader.calculate_sha256(input_file) == hashlib.sha256(b"").hexdigest()


def _snapshot_fixture(tmp_path):
    import hashlib

    partial_file = tmp_path / "files.jsonl.partial"
    output_file = tmp_path / "files.jsonl"
    manifest_file = tmp_path / "manifest.json"

    content = b'{"file_id":"new-file"}\n'
    partial_file.write_bytes(content)

    manifest = {
        "project_id": "TCGA-READ",
        "sha256_algorithm": "sha256",
        "sha256": hashlib.sha256(content).hexdigest(),
    }

    return partial_file, output_file, manifest_file, manifest


def test_publish_snapshot_publishes_jsonl_and_manifest(tmp_path):
    import json

    partial, output, manifest_path, manifest = _snapshot_fixture(tmp_path)

    downloader.publish_snapshot(partial, output, manifest_path, manifest)

    assert output.read_bytes() == b'{"file_id":"new-file"}\n'
    assert json.loads(manifest_path.read_text()) == manifest
    assert not partial.exists()


def test_publish_snapshot_restores_previous_files_on_manifest_failure(
    tmp_path, monkeypatch
):
    partial, output, manifest_path, manifest = _snapshot_fixture(tmp_path)

    old_output = b'{"file_id":"old-file"}\n'
    old_manifest = '{"project_id":"OLD"}\n'
    output.write_bytes(old_output)
    manifest_path.write_text(old_manifest)

    real_replace = downloader.os.replace
    calls = 0

    def failing_replace(source, destination):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise OSError("simulated manifest publication failure")
        return real_replace(source, destination)

    monkeypatch.setattr(downloader.os, "replace", failing_replace)

    with pytest.raises(OSError, match="simulated manifest publication failure"):
        downloader.publish_snapshot(partial, output, manifest_path, manifest)

    assert output.read_bytes() == old_output
    assert manifest_path.read_text() == old_manifest


def test_publish_snapshot_removes_new_output_on_manifest_failure(tmp_path, monkeypatch):
    partial, output, manifest_path, manifest = _snapshot_fixture(tmp_path)

    real_replace = downloader.os.replace
    calls = 0

    def failing_replace(source, destination):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise OSError("simulated manifest publication failure")
        return real_replace(source, destination)

    monkeypatch.setattr(downloader.os, "replace", failing_replace)

    with pytest.raises(OSError, match="simulated manifest publication failure"):
        downloader.publish_snapshot(partial, output, manifest_path, manifest)

    assert not output.exists()
    assert not manifest_path.exists()


def test_publish_snapshot_attempts_manifest_rollback_if_output_rollback_fails(
    tmp_path, monkeypatch
):
    partial, output, manifest_path, manifest = _snapshot_fixture(tmp_path)

    old_output = b'{"file_id":"old-file"}\n'
    old_manifest = '{"project_id":"OLD"}\n'
    output.write_bytes(old_output)
    manifest_path.write_text(old_manifest)

    real_replace = downloader.os.replace
    calls = 0

    def failing_replace(source, destination):
        nonlocal calls
        calls += 1

        if calls in (2, 3):
            message = (
                "simulated manifest publication failure"
                if calls == 2
                else "simulated output rollback failure"
            )
            raise OSError(message)

        return real_replace(source, destination)

    monkeypatch.setattr(downloader.os, "replace", failing_replace)

    with pytest.raises(ExceptionGroup) as exc_info:
        downloader.publish_snapshot(partial, output, manifest_path, manifest)

    errors = exc_info.value.exceptions
    assert any("manifest publication failure" in str(error) for error in errors)
    assert any("output rollback failure" in str(error) for error in errors)

    # Даже если восстановление JSONL не удалось, манифест должен
    # получить отдельную попытку восстановления.
    assert manifest_path.read_text() == old_manifest


def test_publish_snapshot_preserves_backups_when_rollback_is_incomplete(
    tmp_path, monkeypatch
):
    partial, output, manifest_path, manifest = _snapshot_fixture(tmp_path)

    old_output = b'{"file_id":"old-file"}\n'
    old_manifest = '{"project_id":"OLD"}\n'
    output.write_bytes(old_output)
    manifest_path.write_text(old_manifest)

    real_replace = downloader.os.replace
    calls = 0

    def failing_replace(source, destination):
        nonlocal calls
        calls += 1

        if calls in (2, 3, 4):
            raise OSError(f"simulated filesystem failure #{calls}")

        return real_replace(source, destination)

    monkeypatch.setattr(downloader.os, "replace", failing_replace)

    with pytest.raises(ExceptionGroup) as exc_info:
        downloader.publish_snapshot(partial, output, manifest_path, manifest)

    errors = exc_info.value.exceptions
    recovery_error = next(
        error
        for error in errors
        if isinstance(error, RuntimeError)
        and "Recovery backups retained at:" in str(error)
    )
    backup_dir = __import__("pathlib").Path(
        str(recovery_error).split("Recovery backups retained at:", 1)[1].strip()
    )

    assert backup_dir.is_dir()
    assert (backup_dir / "output.backup").read_bytes() == old_output
    assert (backup_dir / "manifest.backup").read_text() == old_manifest


def test_main_removes_partial_file_and_closes_session_on_download_failure(
    tmp_path, monkeypatch
):
    class FailingSession:
        closed = False

        def post(self, *args, **kwargs):
            raise RuntimeError("simulated GDC request failure")

        def close(self):
            self.closed = True

    output_dir = tmp_path / "gdc"
    partial_file = output_dir / "files.jsonl.partial"
    session = FailingSession()

    monkeypatch.setattr(downloader, "OUTPUT_DIR", output_dir)
    monkeypatch.setattr(downloader, "OUTPUT_FILE", output_dir / "files.jsonl")
    monkeypatch.setattr(downloader, "PARTIAL_FILE", partial_file)
    monkeypatch.setattr(downloader, "MANIFEST_FILE", output_dir / "manifest.json")
    monkeypatch.setattr(downloader, "create_session", lambda: session)

    with pytest.raises(RuntimeError, match="simulated GDC request failure"):
        downloader.main()

    assert not partial_file.exists()
    assert session.closed


def test_main_preserves_previous_snapshot_on_download_failure(tmp_path, monkeypatch):
    class FailingSession:
        def post(self, *args, **kwargs):
            raise RuntimeError("simulated GDC request failure")

        def close(self):
            pass

    output_dir = tmp_path / "gdc"
    output_file = output_dir / "files.jsonl"
    partial_file = output_dir / "files.jsonl.partial"
    manifest_file = output_dir / "manifest.json"

    output_dir.mkdir()
    old_output = b'{"file_id":"previous-snapshot"}\n'
    old_manifest = b'{"project_id":"TCGA-READ","version":"previous"}\n'

    output_file.write_bytes(old_output)
    manifest_file.write_bytes(old_manifest)

    monkeypatch.setattr(downloader, "OUTPUT_DIR", output_dir)
    monkeypatch.setattr(downloader, "OUTPUT_FILE", output_file)
    monkeypatch.setattr(downloader, "PARTIAL_FILE", partial_file)
    monkeypatch.setattr(downloader, "MANIFEST_FILE", manifest_file)
    monkeypatch.setattr(downloader, "create_session", FailingSession)

    with pytest.raises(RuntimeError, match="simulated GDC request failure"):
        downloader.main()

    assert output_file.read_bytes() == old_output
    assert manifest_file.read_bytes() == old_manifest
    assert not partial_file.exists()


@pytest.mark.parametrize(
    ("response_data", "error_message"),
    [
        ([], "top-level JSON object"),
        ({"data": {"pagination": [], "hits": []}}, "pagination must be an object"),
        ({"data": {"pagination": {"total": 0}, "hits": {}}}, "hits must be a list"),
    ],
)
def test_main_rejects_invalid_gdc_response_structure(
    tmp_path, monkeypatch, response_data, error_message
):
    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return response_data

    class FakeSession:
        closed = False

        def post(self, *args, **kwargs):
            return FakeResponse()

        def close(self):
            self.closed = True

    output_dir = tmp_path / "gdc"
    session = FakeSession()

    monkeypatch.setattr(downloader, "OUTPUT_DIR", output_dir)
    monkeypatch.setattr(downloader, "OUTPUT_FILE", output_dir / "files.jsonl")
    monkeypatch.setattr(downloader, "PARTIAL_FILE", output_dir / "files.jsonl.partial")
    monkeypatch.setattr(downloader, "MANIFEST_FILE", output_dir / "manifest.json")
    monkeypatch.setattr(downloader, "create_session", lambda: session)

    with pytest.raises((TypeError, RuntimeError), match=error_message):
        downloader.main()

    assert not (output_dir / "files.jsonl.partial").exists()
    assert session.closed


@pytest.mark.parametrize(
    "invalid_total",
    [None, -1, "0", True, 0.5],
)
def test_main_rejects_invalid_gdc_pagination_total(
    tmp_path, monkeypatch, invalid_total
):
    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {
                "data": {
                    "pagination": {"total": invalid_total},
                    "hits": [],
                }
            }

    class FakeSession:
        closed = False

        def post(self, *args, **kwargs):
            return FakeResponse()

        def close(self):
            self.closed = True

    output_dir = tmp_path / "gdc"
    session = FakeSession()

    monkeypatch.setattr(downloader, "OUTPUT_DIR", output_dir)
    monkeypatch.setattr(downloader, "OUTPUT_FILE", output_dir / "files.jsonl")
    monkeypatch.setattr(downloader, "PARTIAL_FILE", output_dir / "files.jsonl.partial")
    monkeypatch.setattr(downloader, "MANIFEST_FILE", output_dir / "manifest.json")
    monkeypatch.setattr(downloader, "create_session", lambda: session)

    with pytest.raises(RuntimeError, match="invalid total file count"):
        downloader.main()

    assert not (output_dir / "files.jsonl.partial").exists()
    assert session.closed


def test_main_rejects_gdc_total_change_between_pages(tmp_path, monkeypatch):
    class FakeResponse:
        def __init__(self, total, hits):
            self.total = total
            self.hits = hits

        def raise_for_status(self):
            pass

        def json(self):
            return {
                "data": {
                    "pagination": {"total": self.total},
                    "hits": self.hits,
                }
            }

    class FakeSession:
        closed = False

        def __init__(self):
            self.responses = [
                FakeResponse(2, [valid_api_record()]),
                FakeResponse(3, []),
            ]
            self.call_count = 0

        def post(self, *args, **kwargs):
            response = self.responses[self.call_count]
            self.call_count += 1
            return response

        def close(self):
            self.closed = True

    output_dir = tmp_path / "gdc"
    partial_file = output_dir / "files.jsonl.partial"
    session = FakeSession()

    monkeypatch.setattr(downloader, "OUTPUT_DIR", output_dir)
    monkeypatch.setattr(downloader, "OUTPUT_FILE", output_dir / "files.jsonl")
    monkeypatch.setattr(downloader, "PARTIAL_FILE", partial_file)
    monkeypatch.setattr(downloader, "MANIFEST_FILE", output_dir / "manifest.json")
    monkeypatch.setattr(downloader, "create_session", lambda: session)

    with pytest.raises(
        RuntimeError, match="total file count changed during pagination"
    ):
        downloader.main()

    assert session.call_count == 2
    assert not partial_file.exists()
    assert session.closed


def test_main_downloads_and_publishes_valid_snapshot(tmp_path, monkeypatch):
    import hashlib
    import json

    record = valid_api_record()

    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {
                "data": {
                    "pagination": {"total": 1},
                    "hits": [record],
                }
            }

    class FakeSession:
        closed = False
        call_count = 0

        def post(self, *args, **kwargs):
            self.call_count += 1
            return FakeResponse()

        def close(self):
            self.closed = True

    output_dir = tmp_path / "gdc"
    output_file = output_dir / "files.jsonl"
    partial_file = output_dir / "files.jsonl.partial"
    manifest_file = output_dir / "manifest.json"
    session = FakeSession()

    monkeypatch.setattr(downloader, "OUTPUT_DIR", output_dir)
    monkeypatch.setattr(downloader, "OUTPUT_FILE", output_file)
    monkeypatch.setattr(downloader, "PARTIAL_FILE", partial_file)
    monkeypatch.setattr(downloader, "MANIFEST_FILE", manifest_file)
    monkeypatch.setattr(downloader, "create_session", lambda: session)
    monkeypatch.setattr(downloader, "REQUEST_DELAY", 0)

    downloader.main()

    output_content = output_file.read_bytes()
    downloaded_records = [
        json.loads(line) for line in output_content.decode("utf-8").splitlines()
    ]
    manifest = json.loads(manifest_file.read_text(encoding="utf-8"))

    assert downloaded_records == [record]
    assert manifest["project_id"] == "TCGA-READ"
    assert manifest["sha256_algorithm"] == "sha256"
    assert manifest["sha256"] == hashlib.sha256(output_content).hexdigest()
    assert manifest["total_files_reported_by_gdc"] == 1
    assert manifest["files_processed"] == 1
    assert manifest["unique_file_ids"] == 1
    assert manifest["data_categories"] == {"Clinical": 1}
    assert manifest["data_formats"] == {"TXT": 1}
    assert session.call_count == 1
    assert session.closed
    assert not partial_file.exists()
