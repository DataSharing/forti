```python
#!/usr/bin/env python3
"""
Récupère automatiquement les FortiSwitch et FortiAP associés
à un FortiGate dans FortiManager.

FortiSwitch :
    /pm/config/adom/<ADOM>/obj/fsp/managed-switch

FortiSwitch status :
    /pm/config/adom/<ADOM>/_controller/status/fsw

FortiAP :
    /pm/config/adom/<ADOM>/obj/wireless-controller/wtp

Authentification :
    Bearer Token FortiManager

.env attendu :
    FMG_IP=192.168.1.10
    FMG_PORT=443
    FMG_TOKEN=xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx

Usage :
    python fmg_get_switches_aps.py --adom root --device FGT-HQ-01

Optionnel :
    --vdom root
"""

import argparse
import json
import os
import sys
from typing import Any, Dict, List

import requests
import urllib3
from dotenv import load_dotenv


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

load_dotenv()

FMG_IP = os.getenv("FMG_IP")
FMG_PORT = os.getenv("FMG_PORT", "443")
FMG_TOKEN = os.getenv("FMG_TOKEN")

if not FMG_IP or not FMG_TOKEN:
    sys.exit(
        "Erreur : FMG_IP et FMG_TOKEN doivent être définis dans le .env"
    )

BASE_URL = f"https://{FMG_IP}:{FMG_PORT}/jsonrpc"

HEADERS = {
    "Authorization": f"Bearer {FMG_TOKEN}",
    "Content-Type": "application/json",
}


# ---------------------------------------------------------------------------
# Appel générique FortiManager
# ---------------------------------------------------------------------------

def fmg_call(
    method: str,
    url: str,
    data: Any = None,
    verbose: bool = False,
) -> Any:
    """
    Effectue un appel JSON-RPC directement sur FortiManager.

    Exemple :
        fmg_call(
            "get",
            "/pm/config/adom/root/obj/fsp/managed-switch"
        )
    """

    payload = {
        "id": 1,
        "method": method,
        "params": [
            {
                "url": url,
            }
        ],
    }

    if data is not None:
        payload["params"][0]["data"] = data

    if verbose:
        print("\n--- FortiManager REQUEST ---")
        print(json.dumps(payload, indent=2, ensure_ascii=False))

    response = requests.post(
        BASE_URL,
        headers=HEADERS,
        json=payload,
        verify=False,
        timeout=30,
    )

    response.raise_for_status()

    body = response.json()

    if verbose:
        print("\n--- FortiManager RESPONSE ---")
        print(json.dumps(body, indent=2, ensure_ascii=False))

    result = body.get("result", [])

    if not result:
        raise RuntimeError(
            f"Réponse FortiManager invalide : {body}"
        )

    result_entry = result[0]

    status = result_entry.get("status", {})

    if status.get("code") != 0:
        raise RuntimeError(
            f"Erreur FortiManager sur {url} : "
            f"{status.get('code')} - {status.get('message')}"
        )

    return result_entry.get("data", [])


# ---------------------------------------------------------------------------
# FortiSwitch
# ---------------------------------------------------------------------------

def get_managed_switches(
    adom: str,
    device: str,
    vdom: str = "root",
) -> List[Dict[str, Any]]:
    """
    Récupère les FortiSwitch associés à un FortiGate.

    Le scope member est volontairement envoyé comme objet :

        "scope member": {
            "name": "<FortiGate>",
            "vdom": "<VDOM>"
        }

    FortiManager accepte cette forme pour filtrer le résultat.
    """

    url = (
        f"/pm/config/adom/{adom}/obj/fsp/managed-switch"
    )

    data = {
        "scope member": {
            "name": device,
            "vdom": vdom,
        }
    }

    result = fmg_call(
        method="get",
        url=url,
        data=data,
    )

    if isinstance(result, list):
        return result

    return []


def get_switch_status(
    adom: str,
    device: str,
    vdom: str = "root",
) -> List[Dict[str, Any]]:
    """
    Récupère le statut des FortiSwitch depuis le controller FortiManager.
    """

    url = (
        f"/pm/config/adom/{adom}/_controller/status/fsw"
    )

    data = {
        "scope member": {
            "name": device,
            "vdom": vdom,
        }
    }

    result = fmg_call(
        method="get",
        url=url,
        data=data,
    )

    if isinstance(result, list):
        return result

    return []


# ---------------------------------------------------------------------------
# FortiAP
# ---------------------------------------------------------------------------

def get_managed_aps(
    adom: str,
    device: str,
    vdom: str = "root",
) -> List[Dict[str, Any]]:
    """
    Récupère les FortiAP centralisés dans l'ADOM.

    On récupère les WTP depuis la base FortiManager et on filtre
    ensuite sur le FortiGate demandé.

    Selon la version FortiManager/FortiOS, les informations
    d'association peuvent être représentées différemment.
    """

    url = (
        f"/pm/config/adom/{adom}/obj/wireless-controller/wtp"
    )

    data = {
        "scope member": {
            "name": device,
            "vdom": vdom,
        }
    }

    result = fmg_call(
        method="get",
        url=url,
        data=data,
    )

    if isinstance(result, list):
        return result

    return []


# ---------------------------------------------------------------------------
# Fonctions utilitaires
# ---------------------------------------------------------------------------

def first_value(obj: Dict[str, Any], *keys: str) -> Any:
    """
    Retourne la première valeur existante parmi plusieurs clés.
    """

    for key in keys:
        value = obj.get(key)

        if value not in (None, "", [], {}):
            return value

    return None


def print_separator():
    print("-" * 90)


def print_switches(
    switches: List[Dict[str, Any]],
    statuses: List[Dict[str, Any]],
):
    """
    Affichage des FortiSwitch.
    """

    print()
    print("FORTISWITCH")
    print_separator()

    if not switches:
        print("Aucun FortiSwitch trouvé.")
        return

    # Index des statuts par switch-id / serial / name
    status_index = {}

    for status in statuses:
        keys = [
            status.get("switch-id"),
            status.get("serial"),
            status.get("name"),
        ]

        for key in keys:
            if key:
                status_index[str(key)] = status

    for switch in switches:

        name = first_value(
            switch,
            "name",
            "switch-id",
            "serial",
        )

        switch_id = first_value(
            switch,
            "switch-id",
            "serial",
        )

        serial = first_value(
            switch,
            "serial",
            "switch-id",
        )

        platform = first_value(
            switch,
            "platform",
            "model",
        )

        state = first_value(
            switch,
            "state",
        )

        config_status = first_value(
            switch,
            "status",
        )

        vlan_interface = first_value(
            switch,
            "vlan-interface",
        )

        # Recherche du statut opérationnel
        status_obj = None

        for key in [switch_id, serial, name]:
            if key and str(key) in status_index:
                status_obj = status_index[str(key)]
                break

        operational_status = None

        if status_obj:
            operational_status = first_value(
                status_obj,
                "status",
                "state",
                "connection-state",
                "connection_state",
            )

        print(f"Nom              : {name or '?'}")
        print(f"Switch ID        : {switch_id or '?'}")
        print(f"Serial           : {serial or '?'}")
        print(f"Modèle           : {platform or '?'}")
        print(f"État configuration: {config_status or '?'}")
        print(f"État opérationnel : {operational_status or '?'}")
        print(f"State            : {state if state is not None else '?'}")
        print(f"VLAN interface   : {vlan_interface or '?'}")

        if status_obj:
            ip_address = first_value(
                status_obj,
                "ip",
                "ip-address",
                "ip_address",
                "management-ip",
            )

            if ip_address:
                print(f"IP               : {ip_address}")

        print_separator()


def print_aps(
    aps: List[Dict[str, Any]],
):
    """
    Affichage des FortiAP.
    """

    print()
    print("FORTIAP")
    print_separator()

    if not aps:
        print("Aucun FortiAP trouvé.")
        return

    for ap in aps:

        name = first_value(
            ap,
            "name",
            "wtp-id",
            "serial",
        )

        serial = first_value(
            ap,
            "serial",
            "wtp-id",
        )

        platform = first_value(
            ap,
            "platform",
            "model",
            "wtp-mode",
        )

        status = first_value(
            ap,
            "status",
            "state",
            "connection-state",
            "connection_state",
        )

        ip_address = first_value(
            ap,
            "ip",
            "ip-address",
            "ip_address",
            "management-ip",
        )

        profile = first_value(
            ap,
            "wtp-profile",
            "profile",
        )

        print(f"Nom              : {name or '?'}")
        print(f"Serial / WTP ID  : {serial or '?'}")
        print(f"Modèle           : {platform or '?'}")
        print(f"État             : {status or '?'}")
        print(f"IP               : {ip_address or '?'}")
        print(f"Profil            : {profile or '?'}")

        print_separator()


# ---------------------------------------------------------------------------
# Export JSON optionnel
# ---------------------------------------------------------------------------

def build_inventory(
    device: str,
    adom: str,
    vdom: str,
    switches: List[Dict[str, Any]],
    switch_status: List[Dict[str, Any]],
    aps: List[Dict[str, Any]],
) -> Dict[str, Any]:

    return {
        "fortigate": {
            "name": device,
            "adom": adom,
            "vdom": vdom,
        },
        "fortiswitch": switches,
        "fortiswitch_status": switch_status,
        "fortiap": aps,
    }


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():

    parser = argparse.ArgumentParser(
        description=(
            "Récupère les FortiSwitch et FortiAP "
            "associés à un FortiGate via FortiManager"
        )
    )

    parser.add_argument(
        "--adom",
        required=True,
        help="Nom de l'ADOM FortiManager (ex: root)",
    )

    parser.add_argument(
        "--device",
        required=True,
        help="Nom du FortiGate dans FortiManager",
    )

    parser.add_argument(
        "--vdom",
        default="root",
        help="VDOM cible (défaut: root)",
    )

    parser.add_argument(
        "--json",
        action="store_true",
        help="Affiche également l'inventaire JSON complet",
    )

    args = parser.parse_args()

    print()
    print("=" * 90)
    print("INVENTAIRE FORTINET")
    print("=" * 90)
    print(f"FortiGate : {args.device}")
    print(f"ADOM      : {args.adom}")
    print(f"VDOM      : {args.vdom}")
    print("=" * 90)

    # ------------------------------------------------------------------
    # FortiSwitch
    # ------------------------------------------------------------------

    try:
        switches = get_managed_switches(
            args.adom,
            args.device,
            args.vdom,
        )

        try:
            switch_status = get_switch_status(
                args.adom,
                args.device,
                args.vdom,
            )
        except Exception as e:
            print()
            print(
                f"Attention : impossible de récupérer "
                f"le statut des FortiSwitch : {e}"
            )
            switch_status = []

        print_switches(
            switches,
            switch_status,
        )

    except Exception as e:

        print()
        print("ERREUR FORTISWITCH")
        print_separator()
        print(str(e))
        switches = []
        switch_status = []

    # ------------------------------------------------------------------
    # FortiAP
    # ------------------------------------------------------------------

    try:

        aps = get_managed_aps(
            args.adom,
            args.device,
            args.vdom,
        )

        print_aps(aps)

    except Exception as e:

        print()
        print("ERREUR FORTIAP")
        print_separator()
        print(str(e))
        aps = []

    # ------------------------------------------------------------------
    # JSON complet
    # ------------------------------------------------------------------

    if args.json:

        inventory = build_inventory(
            device=args.device,
            adom=args.adom,
            vdom=args.vdom,
            switches=switches,
            switch_status=switch_status,
            aps=aps,
        )

        print()
        print("=" * 90)
        print("JSON COMPLET")
        print("=" * 90)

        print(
            json.dumps(
                inventory,
                indent=2,
                ensure_ascii=False,
            )
        )


if __name__ == "__main__":
    main()
```
