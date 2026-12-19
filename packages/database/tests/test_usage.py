from unittest.mock import Mock

import pytest
from botocore.exceptions import EndpointConnectionError

from hiristai_database import usage


@pytest.mark.parametrize(
    "pages, objects, total",
    [
        ([{}], 0, 0),
        (
            [{"Contents": [{"Size": 123}, {"Size": 3}]}, {"Contents": [{"Size": 4}]}],
            3,
            130,
        ),
    ],
)
def test_usage_reads_all_pages(pages, objects, total):
    storage = Mock()
    paginator = storage.get_paginator.return_value
    paginator.paginate.return_value = iter(pages)
    report = usage.bucket_usage(storage, "resume")
    paginator.paginate.assert_called_once_with(Bucket="resume")
    assert report["objects"] == objects
    assert report["bytes"] == total


def test_partial_scan_reports_unknown(monkeypatch):
    def interrupted_pages():
        yield {"Contents": [{"Size": 123}]}
        raise EndpointConnectionError(endpoint_url="https://example.invalid")

    storage = Mock()
    storage.get_paginator.return_value.paginate.return_value = interrupted_pages()
    monkeypatch.setattr(usage, "create_storage_client", lambda _: storage)
    report = usage.report_usage({"RESUME_BUCKET": "resume"})
    assert report["storage"] == {"status": "unknown"}
    assert report["postgres"] == {"status": "unknown"}
    storage.close.assert_called_once()
