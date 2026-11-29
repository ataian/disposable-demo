#!/usr/bin/env python3
"""Check a synthetic fixture login and role claims without printing credentials."""

import argparse
import base64
import http.client
import ipaddress
import json
from pathlib import Path
import sys
from urllib.parse import quote, urlencode, urlsplit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("demo_dir", type=Path, help="installed demo directory containing .runtime/accounts.json")
    parser.add_argument("origin", help="fixture HTTP origin: loopback IP and explicit port, no path")
    parser.add_argument("username", help="synthetic username in the private account record")
    parser.add_argument("--realm", required=True)
    parser.add_argument("--login-client", required=True, help="fixture client with direct access grants")
    parser.add_argument("--realm-role", required=True, help="expected realm role")
    parser.add_argument("--role-client", required=True, help="client owning the expected client role")
    parser.add_argument("--client-role", required=True, help="expected client role")
    args = parser.parse_args()

    try:
        url = urlsplit(args.origin)
        if (url.scheme != "http" or not url.hostname or not ipaddress.ip_address(url.hostname).is_loopback
                or not url.port or args.origin != f"http://{url.netloc}" or url.username is not None):
            parser.error("origin must be HTTP on a loopback IP with an explicit port and no credentials, path, query, or fragment")
    except ValueError:
        parser.error("origin must be HTTP on a loopback IP with an explicit port and no credentials, path, query, or fragment")

    try:
        saved = json.loads((args.demo_dir / ".runtime/accounts.json").read_text(encoding="utf-8"))["accounts"][args.username]
        realm_path = "/realms/" + quote(args.realm, safe="")
        body = urlencode({"grant_type": "password", "client_id": args.login_client,
                          "username": args.username, "password": saved["password"]})
        conn = http.client.HTTPConnection(url.hostname, url.port, timeout=10)
        try:
            conn.request("POST", realm_path + "/protocol/openid-connect/token", body,
                         {"Content-Type": "application/x-www-form-urlencoded"})
            response = conn.getresponse()
            if response.status != 200:
                sys.exit("Fixture login failed")
            payload = json.load(response)["access_token"].split(".")[1]
        finally:
            conn.close()
        claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        if (claims["iss"] != args.origin + realm_path or claims["preferred_username"] != args.username
                or args.realm_role not in claims["realm_access"]["roles"]
                or args.client_role not in claims["resource_access"][args.role_client]["roles"]):
            sys.exit("Fixture login or role check failed")
    except (OSError, ValueError, KeyError, TypeError, IndexError, http.client.HTTPException):
        sys.exit("Fixture login or role check failed")
    print("Fixture login and role checks passed")


if __name__ == "__main__":
    main()
