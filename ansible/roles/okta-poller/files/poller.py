#!/usr/bin/env python3
import json
import logging
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
import boto3
import requests
from botocore.exceptions import ClientError
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

POLL_INTERVAL_SECONDS = 60
LOG_FILE = Path("/opt/okta-poller/logs/okta-events.log")
POLLER_ID = "okta-siem-poller-v1"
DYNAMO_TABLE = "okta-siem-cursor"
AWS_REGION = "us-east-1"
SECRET_ID = "okta/siem/api_token"
OKTA_LOGS_URL = "https://{domain}/api/v1/logs"

def configure_logging():
    log = logging.getLogger("okta-poller")
    log.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s %(levelname)s - %(message)s", datefmt="%Y-%m-%dT%H:%M:%SZ")
    fmt.converter = time.gmtime
    h = logging.StreamHandler(sys.stdout)
    h.setFormatter(fmt)
    log.addHandler(h)
    return log

log = configure_logging()

def get_aws_clients():
    s = boto3.Session(region_name=AWS_REGION)
    return s.client("secretsmanager"), s.resource("dynamodb"), s.client("ssm")

@retry(retry=retry_if_exception_type(ClientError), wait=wait_exponential(multiplier=2, min=4, max=30), stop=stop_after_attempt(5))
def fetch_api_token(secrets_client):
    log.info("Fetching API token from Secrets Manager...")
    response = secrets_client.get_secret_value(SecretId=SECRET_ID)
    raw = response.get("SecretString", "")
    try:
        parsed = json.loads(raw)
        token = parsed.get("okta_token") or parsed.get("api_token") or parsed.get("token") or raw
    except (json.JSONDecodeError, AttributeError):
        token = raw.strip()
    if not token:
        raise ValueError("Empty token returned.")
    log.info("API token retrieved.")
    return token

@retry(retry=retry_if_exception_type(ClientError), wait=wait_exponential(multiplier=2, min=4, max=30), stop=stop_after_attempt(5))
def fetch_okta_domain(ssm_client):
    log.info("Reading Okta domain from SSM...")
    response = ssm_client.get_parameter(Name="/okta-siem/okta_domain")
    domain = response["Parameter"]["Value"].strip()
    log.info(f"Okta domain: {domain}")
    return domain

def read_cursor(table):
    try:
        response = table.get_item(Key={"poller_id": POLLER_ID})
        cursor = response.get("Item", {}).get("cursor")
        log.info(f"Cursor: {cursor}" if cursor else "No cursor - starting from now.")
        return cursor
    except ClientError as e:
        log.warning(f"Could not read cursor: {e}")
        return None

def write_cursor(table, cursor):
    try:
        table.put_item(Item={"poller_id": POLLER_ID, "cursor": cursor})
    except ClientError as e:
        log.warning(f"Failed to write cursor: {e}")

def write_events(events):
    if not events:
        return 0
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with LOG_FILE.open("a", encoding="utf-8") as f:
        for event in events:
            # Extract and normalize the actor object
            actor = event.get("actor", {})
            if isinstance(actor, dict):
                login = actor.get("login")
                alternate_id = actor.get("alternateId")

                # Ensure primary identifier resolution fallback
                actor["login"] = login or alternate_id
                actor["alternateId"] = alternate_id

                if not actor["login"] and not actor["alternateId"]:
                    log.warning(f"Event {event.get('uuid', '<no uuid>')} has actor with no login or alternateId")

                # Mutate event with sanitized actor block
                event["actor"] = actor
            else:
                # actor exists but isn't a dict (e.g. null) -- normalize into the
                # same shape as the dict case so Glue/Athena sees a consistent
                # struct, but keep the original value around under "raw" since
                # this shape has never been observed in real data and would be
                # worth inspecting if it ever shows up
                log.warning(f"Event {event.get('uuid', '<no uuid>')} has non-dict actor ({type(actor).__name__}): {actor!r}")
                event["actor"] = {"login": None, "alternateId": None, "raw": actor}

            f.write(json.dumps(event, ensure_ascii=False) + "\n")
    log.info(f"Wrote {len(events)} events to {LOG_FILE}")
    return len(events)

def fetch_events(domain, token, since):
    url = OKTA_LOGS_URL.format(domain=domain)
    headers = {
        "Authorization": f"SSWS {token}",
        "Accept": "application/json",
        "Content-Type": "application/json",
    }
    params = {"limit": 1000}
    if since:
        params["since"] = since
    all_events = []
    next_url = url
    while next_url:
        response = requests.get(
            next_url,
            headers=headers,
            params=params if next_url == url else None,
            timeout=30,
        )
        if response.status_code == 429:
            retry_after = int(response.headers.get("Retry-After", 60))
            log.warning(f"Rate limit. Sleeping {retry_after}s...")
            time.sleep(retry_after)
            continue
        response.raise_for_status()
        page_events = response.json()
        all_events.extend(page_events)
        log.info(f"Fetched {len(page_events)} events (total: {len(all_events)})")
        next_url = None
        if page_events:
            for part in response.headers.get("Link", "").split(","):
                part = part.strip()
                if "rel=\"next\"" in part:
                    next_url = part.split(";")[0].strip().strip("<>")
                    break
    next_since = all_events[-1].get("published") if all_events else None
    return all_events, next_since

def main():
    log.info("Okta SIEM Poller starting up")
    log.info(f"Log file : {LOG_FILE}")
    log.info(f"DynamoDB : {DYNAMO_TABLE}")
    log.info(f"Interval : {POLL_INTERVAL_SECONDS}s")
    secrets_client, dynamo_resource, ssm_client = get_aws_clients()
    cursor_table = dynamo_resource.Table(DYNAMO_TABLE)
    api_token   = fetch_api_token(secrets_client)
    okta_domain = fetch_okta_domain(ssm_client)
    cursor      = read_cursor(cursor_table)
    if cursor is None:
        cursor = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        log.info(f"First run - cursor set to: {cursor}")
    log.info("Entering poll loop...")
    while True:
        cycle_start = time.monotonic()
        try:
            events, next_cursor = fetch_events(okta_domain, api_token, cursor)
            if events:
                write_events(events)
                if next_cursor:
                    cursor = next_cursor
                    write_cursor(cursor_table, cursor)
            else:
                log.info("No new events this cycle.")
        except requests.exceptions.RequestException as e:
            log.error(f"HTTP error: {e}")
        except ClientError as e:
            log.error(f"AWS error: {e}")
        except Exception as e:
            log.exception(f"Unexpected error: {e}")
        elapsed = time.monotonic() - cycle_start
        sleep_for = max(0, POLL_INTERVAL_SECONDS - elapsed)
        log.info(f"Cycle complete. Sleeping {sleep_for:.1f}s...")
        time.sleep(sleep_for)

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        log.info("Poller stopped by user.")
        sys.exit(0)
