"""Explicit receipt-backed collector delivery to the continuous loopback app.

No capture, source scanning, noise model, time mapping or automatic retry. Call
submit_packet again with identical bytes after an unknown acknowledgement.
"""

import argparse
import base64
import hashlib
import http.client
import math
from urllib.parse import urlsplit

from observation_ingest.receipts import (
    PACKET_BYTES,
    RECEIPT_BYTES,
    bounded_read,
    canonical,
    decode,
    decode_packet,
    text,
)

FORMAT = "labspace-receipted-packet-v1"
MAX_REQUEST = 6 * 1024 * 1024
MAX_REPLY = 64 * 1024


def pack(raw, receipt, *, session, owner, uncertainties):
    """Keep original bytes exact; uncertainty keys explicitly select rows."""
    decode_packet(raw, receipt, session=session, owner=owner)
    if (
        not isinstance(uncertainties, dict)
        or not 1 <= len(uncertainties) <= 100
        or len(canonical(uncertainties)) > PACKET_BYTES
    ):
        raise ValueError("Bounded explicit row uncertainty selection required")
    result = canonical(
        {
            "format": FORMAT,
            "session": session,
            "owner": owner,
            "packet_base64": base64.b64encode(raw).decode("ascii"),
            "receipt_base64": base64.b64encode(receipt).decode("ascii"),
            "uncertainties": uncertainties,
        }
    )
    if len(result) > MAX_REQUEST:
        raise ValueError("Collector request exceeds budget")
    return result


def unpack(body):
    if type(body) is not bytes or not 0 < len(body) <= MAX_REQUEST:
        raise ValueError("Bounded collector request required")
    value = decode(body)
    if (
        not isinstance(value, dict)
        or set(value)
        != {
            "format",
            "session",
            "owner",
            "packet_base64",
            "receipt_base64",
            "uncertainties",
        }
        or value["format"] != FORMAT
    ):
        raise ValueError("Exact receipted-packet envelope required")
    for key, limit in [
        ("packet_base64", PACKET_BYTES),
        ("receipt_base64", RECEIPT_BYTES),
    ]:
        encoded = value[key]
        if not isinstance(encoded, str) or len(encoded) > 4 * ((limit + 2) // 3):
            raise ValueError("Encoded packet/receipt exceeds budget")
    raw = base64.b64decode(value["packet_base64"], validate=True)
    receipt = base64.b64decode(value["receipt_base64"], validate=True)
    # Also bounds declarations, rejects wrong identities and non-canonical base64.
    if pack(
        raw,
        receipt,
        session=value["session"],
        owner=value["owner"],
        uncertainties=value["uncertainties"],
    ) != canonical(value):
        raise ValueError("Non-canonical packet encoding")
    return raw, receipt, {k: value[k] for k in ("session", "owner", "uncertainties")}


def submit_packet(address, raw, receipt, *, session, owner, uncertainties, timeout=5.0):
    """One explicit local send; fresh token, bounded replies, no redirect/retry.

    Network failure may follow durable acceptance. The caller retains its source
    archive and may repeat exact original bytes; the application deduplicates.
    """
    parsed = urlsplit(address)
    if (
        parsed.scheme != "http"
        or parsed.hostname != "127.0.0.1"
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path not in ("", "/")
        or parsed.query
        or parsed.fragment
        or parsed.port is None
        or not 1 <= parsed.port <= 65535
    ):
        raise ValueError("Explicit http://127.0.0.1:PORT application address required")
    if (
        type(timeout) not in (float, int)
        or not math.isfinite(timeout)
        or not 0 < timeout <= 30
    ):
        raise ValueError("Positive timeout at most 30 seconds required")
    body = pack(raw, receipt, session=session, owner=owner, uncertainties=uncertainties)

    def request(method, path, data=None, headers=None):
        connection = http.client.HTTPConnection(
            "127.0.0.1", parsed.port, timeout=timeout
        )
        try:
            connection.request(method, path, body=data, headers=headers or {})
            response = connection.getresponse()
            length = response.getheader("Content-Length")
            if length is None or not 0 <= int(length) <= MAX_REPLY:
                raise ValueError("Bounded response length required")
            reply = response.read(MAX_REPLY + 1)
            if len(reply) != int(length) or len(reply) > MAX_REPLY:
                raise ValueError("Incomplete/oversized collector reply")
            result = decode(reply)
            if response.status != 200:
                raise ValueError(
                    f"Collector request refused ({response.status}): {result}"
                )
            return result
        finally:
            connection.close()

    token_reply = request("GET", "/session")
    if not isinstance(token_reply, dict) or set(token_reply) != {"token"}:
        raise ValueError("Invalid session response")
    token = text(token_reply["token"])
    result = request(
        "POST",
        "/packets",
        body,
        {"Content-Type": "application/json", "X-Labspace-Token": token},
    )
    if (
        not isinstance(result, dict)
        or set(result) != {"accepted", "added", "sha256", "selected"}
        or result["accepted"] is not True
        or type(result["added"]) is not int
        or not 0 <= result["added"] <= len(uncertainties)
        or type(result["selected"]) is not int
        or result["selected"] != len(uncertainties)
        or result["sha256"] != hashlib.sha256(raw).hexdigest()
    ):
        raise ValueError("Acknowledgement does not match submitted packet")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--application", required=True)
    parser.add_argument("--packet", required=True)
    parser.add_argument("--receipt", required=True)
    parser.add_argument(
        "--uncertainties", required=True, help="JSON row-id to explicit uncertainty"
    )
    parser.add_argument("--session", required=True)
    parser.add_argument("--owner", required=True)
    args = parser.parse_args()
    result = submit_packet(
        args.application,
        bounded_read(args.packet, PACKET_BYTES),
        bounded_read(args.receipt, RECEIPT_BYTES),
        session=args.session,
        owner=args.owner,
        uncertainties=decode(bounded_read(args.uncertainties, PACKET_BYTES)),
    )
    print(canonical(result).decode())


if __name__ == "__main__":
    main()
