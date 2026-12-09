from app.services.storage import ExportStorage


def storage_with_bucket(bucket):
    instance = object.__new__(ExportStorage)
    instance._bucket = bucket
    return instance


def test_ping_lists_one_object_without_bucket_metadata_permission():
    calls = []

    class Bucket:
        def list_blobs(self, **kwargs):
            calls.append(kwargs)
            return iter([])

    assert storage_with_bucket(Bucket()).ping() is True
    assert calls and calls[0]["max_results"] == 1


def test_ping_returns_false_when_storage_rejects_the_call():
    class Bucket:
        def list_blobs(self, **kwargs):
            raise PermissionError("403 storage.objects.list")

    assert storage_with_bucket(Bucket()).ping() is False


def test_ping_never_uses_bucket_metadata_api():
    class Bucket:
        def exists(self):  # pragma: no cover - must not be called
            raise AssertionError("ping should not call bucket.exists()")

        def list_blobs(self, **kwargs):
            return iter([])

    assert storage_with_bucket(Bucket()).ping() is True
