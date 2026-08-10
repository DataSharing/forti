#!/usr/bin/env python3
"""
Récupère la liste des FortiSwitch et FortiAP managés par un FortiGate,
via le proxy JSON de FortiManager (endpoint sys/proxy/json).

.env attendu :
    FMG_IP=192.168.1.10
    FMG_PORT=443
    FMG_TOKEN=xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx

Usage :
    python fmg_get_switches_aps.py --adom root --device FGT-HQ-01
"""

import argparse
import json
import os
import sys

import requests
import urllib3
from dotenv import load_dotenv

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

load_dotenv()

FMG_IP = os.getenv("FMG_IP")
FMG_PORT = os.getenv("FMG_PORT", "443")
FMG_TOKEN = os.getenv("FMG_TOKEN")

if not all([FMG_IP, FMG_TOKEN]):
    sys.exit("Erreur : FMG_IP et FMG_TOKEN doivent être définis dans le .env")

BASE_URL = f"https://{FMG_IP}:{FMG_PORT}/jsonrpc"

HEADERS = {
    "Authorization": f"Bearer {FMG_TOKEN}",
    "Content-Type": "application/json",
}


def fmg_proxy_call(adom: str, device: str, resource: str, vdom: str = "root"):
    """
    Effectue un appel proxy FortiManager -> FortiGate (GET, via sys/proxy/json).
    Retourne le payload de la réponse FortiOS (déjà désimbriqué).
    """
    payload = {
        "id": 1,
        "method": "exec",
        "params": [
            {
                "url": "/sys/proxy/json",
                "data": {
                    "action": "get",
                    "resource": f"{resource}?vdom={vdom}",
                    "target": [f"adom/{adom}/device/{device}"],
                },
            }
        ],
        # Avec l'auth par token, "session" n'est pas requis
    }

    resp = requests.post(BASE_URL, headers=HEADERS, json=payload, verify=False, timeout=30)
    print(json.dumps(resp.json(), indent=2, ensure_ascii=False))
    resp.raise_for_status()
    body = resp.json()

    result = body.get("result", [{}])[0]
    status = result.get("status", {})
    if status.get("code") != 0:
        raise RuntimeError(f"Erreur FortiManager sur {resource} : {status}")

    # La réponse du proxy est imbriquée : result[0]["data"] contient un
    # tableau (un élément par target) avec le status HTTP du FortiGate
    # et sa réponse dans "response".
    proxy_results = result.get("data", [])
    if not proxy_results:
        raise RuntimeError(f"Réponse proxy vide pour {resource}")

    proxy_entry = proxy_results[0]
    http_status = proxy_entry.get("status", {}).get("code")
    if http_status not in (200, None):
        raise RuntimeError(
            f"Le FortiGate a répondu {http_status} pour {resource} : {proxy_entry}"
        )

    raw_response = proxy_entry.get("response")
    if isinstance(raw_response, str):
        raw_response = json.loads(raw_response)

    return raw_response


def get_managed_switches(adom: str, device: str, vdom: str = "root"):
    data = fmg_proxy_call(
        adom,
        device,
        "/api/v2/monitor/switch-controller/managed-switch/status",
        vdom
    )
    return data.get("results", data)


def get_managed_aps(adom: str, device: str, vdom: str = "root"):
    data = fmg_proxy_call(
        adom,
        device,
        "/api/v2/monitor/wifi/managed_ap",
        vdom
    )
    return data.get("results", data)


def main():
    parser = argparse.ArgumentParser(description="Liste FortiSwitch / FortiAP managés par un FortiGate via FortiManager")
    parser.add_argument("--adom", required=True, help="Nom de l'ADOM FortiManager (ex: root)")
    parser.add_argument("--device", required=True, help="Nom du device FortiGate dans FortiManager")
    parser.add_argument("--vdom", default="root", help="VDOM cible (défaut: root)")
    args = parser.parse_args()

    print(f"== FortiSwitch managés par {args.device} ({args.adom}/{args.vdom}) ==")
    try:
        switches = get_managed_switches(args.adom, args.device, args.vdom)
        if not switches:
            print("  Aucun FortiSwitch trouvé.")
        for sw in switches:
            name = sw.get("name") or sw.get("switch-id", "?")
            status = sw.get("status", "?")
            model = sw.get("os-version") or sw.get("connecting-from", "")
            print(f"  - {name} | status={status} | {model}")
    except Exception as e:
        print(f"  Erreur : {e}")

    print()
    print(f"== FortiAP managés par {args.device} ({args.adom}/{args.vdom}) ==")
    try:
        aps = get_managed_aps(args.adom, args.device, args.vdom)
        if not aps:
            print("  Aucun FortiAP trouvé.")
        for ap in aps:
            name = ap.get("name", "?")
            status = ap.get("status") or ap.get("connection_state", "?")
            model = ap.get("wtp_mode") or ap.get("os_version", "")
            print(f"  - {name} | status={status} | {model}")
    except Exception as e:
        print(f"  Erreur : {e}")


if __name__ == "__main__":
    main()
