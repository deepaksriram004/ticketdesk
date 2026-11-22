"""Unit tests for the Lambda file processor. Run: python -m pytest lambda/"""
import sys
import types
from unittest.mock import MagicMock

# Stub boto3 so tests run without AWS credentials or the boto3 package
fake_boto3 = types.ModuleType("boto3")
fake_boto3.client = MagicMock()
sys.modules.setdefault("boto3", fake_boto3)

import handler  # noqa: E402


def _event(key="attachments/42/screen+shot.png"):
    return {"Records": [{"s3": {"bucket": {"name": "b"}, "object": {"key": key}}}]}


def test_validate_accepts_allowed_type():
    assert handler.validate(1024, "image/png") == ("validated", "ok")


def test_validate_rejects_bad_type():
    status, _ = handler.validate(1024, "application/x-msdownload")
    assert status == "rejected"


def test_validate_rejects_large_file():
    status, reason = handler.validate(50 * 1024 * 1024, "image/png")
    assert status == "rejected" and "larger" in reason


def test_handler_tags_object_and_decodes_key():
    handler.s3 = MagicMock()
    handler.s3.head_object.return_value = {"ContentLength": 2048, "ContentType": "image/png"}
    out = handler.lambda_handler(_event(), None)
    assert out["processed"] == 1 and out["errors"] == 0
    handler.s3.head_object.assert_called_with(Bucket="b", Key="attachments/42/screen shot.png")
    tags = handler.s3.put_object_tagging.call_args.kwargs["Tagging"]["TagSet"]
    assert {"Key": "status", "Value": "validated"} in tags


def test_sns_notification_sent_when_topic_configured():
    handler.s3 = MagicMock()
    handler.sns = MagicMock()
    handler.SNS_TOPIC_ARN = "arn:aws:sns:ap-southeast-2:123:topic"
    handler.s3.head_object.return_value = {"ContentLength": 10, "ContentType": "image/png"}
    handler.lambda_handler(_event("attachments/7/abc-shot.png"), None)
    kwargs = handler.sns.publish.call_args.kwargs
    assert "ticket #7" in kwargs["Subject"] and "validated" in kwargs["Subject"]
    handler.SNS_TOPIC_ARN = ""


def test_handler_counts_errors_without_crashing():
    handler.s3 = MagicMock()
    handler.s3.head_object.side_effect = Exception("boom")
    out = handler.lambda_handler(_event(), None)
    assert out["errors"] == 1 and out["processed"] == 0
