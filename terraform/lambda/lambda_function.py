"""
lambda_function.py — Firehose CloudWatch Logs Transformation
=============================================================
Unwraps the CloudWatch Logs subscription filter envelope that
Firehose receives, decompresses the gzipped payload, and returns
each Okta event as a individual clean JSON record.

CloudWatch -> Firehose record format:
  - Base64 encoded
  - Gzip compressed
  - JSON envelope: { messageType, owner, logGroup, logStream, logEvents: [...] }

Output: one Firehose record per Okta log event, plain JSON + newline.
"""

import base64
import gzip
import json


def lambda_handler(event, context):
    output_records = []

    for record in event["records"]:
        # Decode and decompress the CloudWatch Logs envelope
        compressed = base64.b64decode(record["data"])
        decompressed = gzip.decompress(compressed)
        envelope = json.loads(decompressed)

        # CONTROL_MESSAGE records are heartbeats — drop them
        if envelope.get("messageType") == "CONTROL_MESSAGE":
            output_records.append({
                "recordId": record["recordId"],
                "result": "Dropped",
                "data": record["data"],
            })
            continue

        # Extract individual log events from the envelope
        log_events = envelope.get("logEvents", [])
        transformed_lines = []

        for log_event in log_events:
            message = log_event.get("message", "").strip()
            if not message:
                continue
            # Each message is already a JSON Okta event written by poller.py
            # Validate it parses as JSON before passing through
            try:
                json.loads(message)
                transformed_lines.append(message)
            except json.JSONDecodeError:
                # Skip malformed records
                continue

        if transformed_lines:
            # Join all events with newlines and re-encode for Firehose
            combined = "\n".join(transformed_lines) + "\n"
            encoded = base64.b64encode(combined.encode("utf-8")).decode("utf-8")
            output_records.append({
                "recordId": record["recordId"],
                "result": "Ok",
                "data": encoded,
            })
        else:
            output_records.append({
                "recordId": record["recordId"],
                "result": "Dropped",
                "data": record["data"],
            })

    return {"records": output_records}
