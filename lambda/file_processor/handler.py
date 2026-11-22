"""
TicketDesk attachment processor.

Triggered by S3 ObjectCreated events on the attachments/ prefix.
For each new file it:
  1. Reads object metadata (size, content type)
  2. Validates against allowed types and max size
  3. Tags the object with status=validated or status=rejected (+ reason)
  4. Writes a structured JSON log line to CloudWatch
"""
import json
import logging
import os
import urllib.parse

import boto3

logger = logging.getLogger()
logger.setLevel(logging.INFO)

s3 = boto3.client("s3")
sns = boto3.client("sns")
SNS_TOPIC_ARN = os.environ.get("SNS_TOPIC_ARN", "")

MAX_FILE_MB = float(os.environ.get("MAX_FILE_MB", "10"))
ALLOWED_TYPES = {
    t.strip() for t in os.environ.get(
        "ALLOWED_TYPES", "image/png,image/jpeg,application/pdf,text/plain"
    ).split(",") if t.strip()
}


def validate(size_bytes: int, content_type: str):
    """Return (status, reason). Pure function so it is easy to unit test."""
    if content_type not in ALLOWED_TYPES:
        return "rejected", f"content type {content_type} not allowed"
    if size_bytes > MAX_FILE_MB * 1024 * 1024:
        return "rejected", f"file larger than {MAX_FILE_MB} MB"
    return "validated", "ok"


def process_record(record: dict) -> dict:
    bucket = record["s3"]["bucket"]["name"]
    # Keys arrive URL-encoded (spaces become '+')
    key = urllib.parse.unquote_plus(record["s3"]["object"]["key"])

    head = s3.head_object(Bucket=bucket, Key=key)
    size = head["ContentLength"]
    content_type = head.get("ContentType", "application/octet-stream")

    status, reason = validate(size, content_type)

    s3.put_object_tagging(
        Bucket=bucket,
        Key=key,
        Tagging={"TagSet": [
            {"Key": "status", "Value": status},
            {"Key": "reason", "Value": reason[:250]},
        ]},
    )

    result = {
        "event": "attachment_processed",
        "bucket": bucket,
        "key": key,
        "size_bytes": size,
        "content_type": content_type,
        "status": status,
        "reason": reason,
    }
    logger.info(json.dumps(result))
    notify(result)
    return result


def notify(result: dict) -> None:
    """Email notification via SNS. Best effort: never fails the processing."""
    if not SNS_TOPIC_ARN:
        return
    parts = result["key"].split("/")
    ticket = parts[1] if len(parts) > 2 else "?"
    try:
        sns.publish(
            TopicArn=SNS_TOPIC_ARN,
            Subject=f"TicketDesk: attachment {result['status']} on ticket #{ticket}"[:100],
            Message=(
                f"A file was uploaded to ticket #{ticket}.\n\n"
                f"File: {parts[-1]}\nType: {result['content_type']}\n"
                f"Size: {result['size_bytes']} bytes\nResult: {result['status']} ({result['reason']})\n"
            ),
        )
    except Exception:
        logger.exception("SNS notification failed")


def lambda_handler(event, context):
    results, errors = [], 0
    for record in event.get("Records", []):
        try:
            results.append(process_record(record))
        except Exception:  # log and continue with remaining records
            errors += 1
            logger.exception("Failed to process record: %s", json.dumps(record))
    return {"processed": len(results), "errors": errors, "results": results}
