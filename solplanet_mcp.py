#!/usr/bin/env python3
"""
Solplanet MCP Server voor ASW5-T omvormer.

Voer setup_solplanet.py éénmalig uit om het IP-adres in te stellen:
  python3 setup_solplanet.py

Of stel de env-variabele in:
  SOLPLANET_HOST=192.168.1.xxx python3 solplanet_mcp.py
"""

import json
import os
import sys
from pathlib import Path
from typing import Any

import httpx
from mcp.server.fastmcp import FastMCP

# ── Configuratie ────────────────────────────────────────────────────────────
CONFIG_PATH = Path.home() / ".solplanet_mcp.json"

def _load_host() -> str:
    # 1. Omgevingsvariabele heeft voorrang
    if os.environ.get("SOLPLANET_HOST"):
        return os.environ["SOLPLANET_HOST"]
    # 2. Config-bestand aangemaakt door setup_solplanet.py
    if CONFIG_PATH.exists():
        try:
            return json.loads(CONFIG_PATH.read_text()).get("host", "")
        except Exception:
            pass
    # 3. Geen config gevonden → instructie tonen en stoppen
    print(
        "Solplanet MCP: geen IP-adres geconfigureerd.\n"
        "Voer eerst het setup-script uit:\n"
        "  python3 setup_solplanet.py",
        file=sys.stderr,
    )
    sys.exit(1)

INVERTER_HOST = _load_host()
PORT = 8484
BASE_URL = f"http://{INVERTER_HOST}:{PORT}"

mcp = FastMCP("Solplanet ASW5-T")


# ── HTTP helpers ─────────────────────────────────────────────────────────────
async def _get(endpoint: str) -> dict:
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.get(f"{BASE_URL}/{endpoint}")
        resp.raise_for_status()
        return resp.json()


async def _post(endpoint: str, data: Any) -> dict:
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.post(f"{BASE_URL}/{endpoint}", json=data)
        resp.raise_for_status()
        return resp.json()


# ── Schaling helpers ─────────────────────────────────────────────────────────
def _scale(value, factor, unit=""):
    if value is None:
        return None
    result = round(value * factor, 3)
    return f"{result} {unit}".strip() if unit else result


# ── Tools: omvormer ──────────────────────────────────────────────────────────
@mcp.tool()
async def get_inverter_info() -> str:
    """
    Haal informatie op over de omvormer(s): serienummer, model, firmware,
    huidig vermogen en energieproductie.
    """
    raw = await _get("getdev.cgi?device=2")
    inverters = raw.get("inv", [])
    result = []
    for inv in inverters:
        result.append({
            "serienummer": inv.get("isn"),
            "model": inv.get("model"),
            "adres": inv.get("add"),
            "firmware_hoofd": inv.get("msw"),
            "firmware_slave": inv.get("ssw"),
            "firmware_derde": inv.get("tsw"),
            "huidig_vermogen_W": inv.get("pac"),
            "energie_vandaag_kWh": _scale(inv.get("etd"), 0.1),
            "energie_totaal_kWh": _scale(inv.get("eto"), 0.1),
            "foutcode": inv.get("err"),
        })
    return json.dumps({"omvormers": result, "aantal": raw.get("num")}, ensure_ascii=False, indent=2)


@mcp.tool()
async def get_inverter_data(serienummer: str) -> str:
    """
    Haal actuele meetwaarden op van de omvormer: vermogen, spanning, stroom,
    frequentie, temperatuur, energie en status.

    Args:
        serienummer: Serienummer van de omvormer (zie get_inverter_info)
    """
    raw = await _get(f"getdevdata.cgi?device=2&sn={serienummer}")
    return json.dumps({
        "tijdstip": raw.get("tim"),
        "status_code": raw.get("flg"),
        "temperatuur_C": _scale(raw.get("tmp"), 0.1),
        "netfrequentie_Hz": _scale(raw.get("fac"), 0.01),
        "actief_vermogen_W": raw.get("pac"),
        "schijnbaar_vermogen_VA": raw.get("sac"),
        "reactief_vermogen_VAr": raw.get("qac"),
        "vermogensfactor": _scale(raw.get("pf"), 0.01),
        "energie_vandaag_kWh": _scale(raw.get("etd"), 0.1),
        "energie_totaal_kWh": _scale(raw.get("eto"), 0.1),
        "draaiuren_totaal_h": raw.get("hto"),
        "waarschuwingscode": raw.get("wan"),
        "foutcode": raw.get("err"),
        "AC_spanning_V": [_scale(v, 0.1) for v in (raw.get("vac") or [])],
        "AC_stroom_A": [_scale(v, 0.1) for v in (raw.get("iac") or [])],
        "PV_spanning_V": [_scale(v, 0.1) for v in (raw.get("vpv") or [])],
        "PV_stroom_A": [_scale(v, 0.01) for v in (raw.get("ipv") or [])],
        "fase1_vermogen_W": raw.get("pac1"),
        "fase2_vermogen_W": raw.get("pac2"),
        "fase3_vermogen_W": raw.get("pac3"),
    }, ensure_ascii=False, indent=2)


# ── Tools: meetmeter ─────────────────────────────────────────────────────────
@mcp.tool()
async def get_meter_data() -> str:
    """
    Haal actuele meterwaarden op: netinvoer/-teruglevering en energietotalen.
    Positief vermogen = inkoop uit net, negatief = teruglevering aan net.
    """
    raw = await _get("getdevdata.cgi?device=3")
    return json.dumps({
        "tijdstip": raw.get("tim"),
        "status_code": raw.get("flg"),
        "netvermogen_W": raw.get("pac"),
        "inkoop_vandaag_kWh": _scale(raw.get("itd"), 0.01),
        "teruglevering_vandaag_kWh": _scale(raw.get("otd"), 0.01),
        "inkoop_totaal_kWh": _scale(raw.get("iet"), 0.1),
        "teruglevering_totaal_kWh": _scale(raw.get("oet"), 0.1),
        "modus": raw.get("mod"),
        "ingeschakeld": raw.get("enb"),
    }, ensure_ascii=False, indent=2)


@mcp.tool()
async def get_meter_info() -> str:
    """Haal configuratie-informatie van de meetmeter op."""
    raw = await _get("getdev.cgi?device=3")
    return json.dumps({
        "serienummer": raw.get("sn"),
        "fabrikant": raw.get("manufactory"),
        "naam": raw.get("name"),
        "type": raw.get("type"),
        "modus": raw.get("mod"),
        "ingeschakeld": raw.get("enb"),
        "exportmodus": raw.get("exp_m"),
        "totaal_vermogen_W": raw.get("total_pac"),
        "totale_frequentie_Hz": _scale(raw.get("total_fac"), 0.01),
    }, ensure_ascii=False, indent=2)


# ── Tools: accu ──────────────────────────────────────────────────────────────
@mcp.tool()
async def get_battery_data(serienummer: str) -> str:
    """
    Haal actuele accuwaarden op: laadstatus, vermogen, spanning, stroom en temperatuur.

    Args:
        serienummer: Serienummer van de omvormer (zie get_inverter_info)
    """
    raw = await _get(f"getdevdata.cgi?device=4&sn={serienummer}")
    return json.dumps({
        "tijdstip": raw.get("tim"),
        "status_code": raw.get("flg"),
        "accu_laadtoestand_pct": raw.get("soc"),
        "accu_gezondheid_pct": raw.get("soh"),
        "accu_vermogen_W": raw.get("pb"),
        "accu_spanning_V": _scale(raw.get("vb"), 0.01),
        "accu_stroom_A": _scale(raw.get("cb"), 0.1),
        "accu_temperatuur_C": _scale(raw.get("tb"), 0.1),
        "PV_vermogen_W": raw.get("ppv"),
        "PV_energie_vandaag_kWh": _scale(raw.get("etdpv"), 0.1),
        "PV_energie_totaal_kWh": _scale(raw.get("etopv"), 0.1),
        "laden_energie_kWh": _scale(raw.get("ebi"), 0.1),
        "ontladen_energie_kWh": _scale(raw.get("ebo"), 0.1),
        "max_laadstroom_A": _scale(raw.get("cli"), 0.1),
        "max_ontlaadstroom_A": _scale(raw.get("clo"), 0.1),
        "communicatie_status": raw.get("cst"),
        "accu_status": raw.get("bst"),
        "foutcode_1": raw.get("eb1"),
        "foutcode_2": raw.get("eb2"),
    }, ensure_ascii=False, indent=2)


@mcp.tool()
async def get_battery_info(serienummer: str) -> str:
    """
    Haal configuratie-informatie van het accusysteem op.

    Args:
        serienummer: Serienummer van de omvormer (zie get_inverter_info)
    """
    raw = await _get(f"getdev.cgi?device=4&sn={serienummer}")

    MODI = {
        2: "Zelfverbruik",
        3: "Reservevermogen",
        4: "Aangepaste modus",
        1: "Off-grid",
        5: "Tijdgebaseerd laden",
    }

    return json.dumps({
        "serienummer": raw.get("isn"),
        "werkingsmodus": MODI.get(raw.get("mod_r"), f"Onbekend ({raw.get('mod_r')})"),
        "werkingsmodus_code": raw.get("mod_r"),
        "type": raw.get("type"),
        "max_laadniveau_pct": raw.get("charge_max"),
        "min_ontlaadniveau_pct": raw.get("discharge_max"),
        "aantal_accu_eenheden": raw.get("num"),
        "fabrikant_code": raw.get("muf"),
    }, ensure_ascii=False, indent=2)


@mcp.tool()
async def set_battery_work_mode(serienummer: str, modus: str) -> str:
    """
    Stel de werkingsmodus van het accusysteem in.

    Args:
        serienummer: Serienummer van de omvormer
        modus: Een van: "zelfverbruik", "reservevermogen", "aangepast", "tijdgebaseerd"
    """
    modus_map = {
        "zelfverbruik": (2, 1),
        "reservevermogen": (3, 1),
        "aangepast": (4, 1),
        "tijdgebaseerd": (5, 1),
        "off-grid": (1, 2),
    }
    key = modus.lower().replace("-", "").replace(" ", "")
    # fuzzy match
    match = None
    for k, v in modus_map.items():
        if key in k or k in key:
            match = v
            break

    if match is None:
        return f"Onbekende modus '{modus}'. Kies uit: {', '.join(modus_map.keys())}"

    mod_r, bat_type = match

    # Huidige config ophalen
    raw = await _get(f"getdev.cgi?device=4&sn={serienummer}")
    payload = {
        "device": 4,
        "action": "setbattery",
        "value": {
            "type": bat_type,
            "mod_r": mod_r,
            "sn": raw.get("isn"),
            "muf": raw.get("muf"),
            "mod": raw.get("mod"),
            "num": raw.get("num"),
            "charge_max": raw.get("charge_max"),
            "discharge_max": raw.get("discharge_max"),
        },
    }
    result = await _post("setting.cgi", payload)
    return json.dumps({"status": "ok", "nieuwe_modus": modus, "reactie": result}, ensure_ascii=False)


@mcp.tool()
async def set_battery_soc_limits(
    serienummer: str, min_ontlaad_pct: int | None = None, max_laad_pct: int | None = None
) -> str:
    """
    Stel de minimum- en/of maximumgrens voor acculaadniveau in.

    Args:
        serienummer: Serienummer van de omvormer
        min_ontlaad_pct: Minimum laadniveau bij ontladen (bijv. 10 voor 10%)
        max_laad_pct: Maximum laadniveau bij laden (bijv. 95 voor 95%)
    """
    raw = await _get(f"getdev.cgi?device=4&sn={serienummer}")
    payload = {
        "device": 4,
        "action": "setbattery",
        "value": {
            "type": raw.get("type"),
            "mod_r": raw.get("mod_r"),
            "sn": raw.get("isn"),
            "muf": raw.get("muf"),
            "mod": raw.get("mod"),
            "num": raw.get("num"),
            "charge_max": max_laad_pct if max_laad_pct is not None else raw.get("charge_max"),
            "discharge_max": min_ontlaad_pct if min_ontlaad_pct is not None else raw.get("discharge_max"),
        },
    }
    result = await _post("setting.cgi", payload)
    return json.dumps({"status": "ok", "reactie": result}, ensure_ascii=False)


# ── Tools: laadschema ────────────────────────────────────────────────────────
@mcp.tool()
async def get_battery_schedule() -> str:
    """
    Haal het laadschema op van het accusysteem.
    Toont per dag de tijdslots voor laden/ontladen.
    """
    raw = await _get("getdefine.cgi")

    DAYS_NL = {
        "Mon": "Maandag", "Tus": "Dinsdag", "Wen": "Woensdag",
        "Thu": "Donderdag", "Fri": "Vrijdag", "Sat": "Zaterdag", "Sun": "Zondag",
    }

    schema = {}
    for day_en, day_nl in DAYS_NL.items():
        slots_raw = raw.get(day_en, [])
        slots = []
        for code in slots_raw[:6]:
            if code == 0:
                continue
            discharge_bit = code & 0x1
            duration_bits = (code >> 14) & 0x3
            half_hour_bit = (code >> 17) & 0x1
            hour_bits = code >> 24
            end_h = (hour_bits + duration_bits + 1) % 24
            start_min = 30 if half_hour_bit else 0
            slots.append({
                "start": f"{hour_bits:02d}:{start_min:02d}",
                "einde": f"{end_h:02d}:{start_min:02d}",
                "duur_uur": duration_bits + 1,
                "modus": "ontladen" if discharge_bit else "laden",
            })
        if slots:
            schema[day_nl] = slots

    return json.dumps({
        "schema": schema,
        "max_laadvermogen_W": raw.get("Pin", 5000),
        "max_ontlaadvermogen_W": raw.get("Pout", 5000),
    }, ensure_ascii=False, indent=2)


# ── Samenvatting tool ────────────────────────────────────────────────────────
@mcp.tool()
async def get_solar_summary() -> str:
    """
    Geeft een beknopt overzicht van het huidige systeem: zonne-energie,
    netuitwisseling en (indien aanwezig) accustatus.
    Handig als snelle dagelijkse check.
    """
    # Omvormerinfo ophalen
    info_raw = await _get("getdev.cgi?device=2")
    inverters = info_raw.get("inv", [])
    if not inverters:
        return "Geen omvormer gevonden."

    inv = inverters[0]
    sn = inv.get("isn", "")

    # Data ophalen
    inv_data = await _get(f"getdevdata.cgi?device=2&sn={sn}")
    meter_data = await _get("getdevdata.cgi?device=3")

    zonne_W = inv_data.get("pac", 0) or 0
    net_W = meter_data.get("pac", 0) or 0
    net_richting = "inkoop" if net_W > 0 else "teruglevering"

    samenvatting = {
        "omvormer": inv.get("model", sn),
        "zonnepanelen_vermogen_W": zonne_W,
        "energie_vandaag_kWh": _scale(inv_data.get("etd"), 0.1),
        "energie_totaal_kWh": _scale(inv_data.get("eto"), 0.1),
        "net_W": abs(net_W),
        "net_richting": net_richting,
        "temperatuur_omvormer_C": _scale(inv_data.get("tmp"), 0.1),
    }

    # Probeer accudata (werkt alleen als er een accu is)
    try:
        bat_data = await _get(f"getdevdata.cgi?device=4&sn={sn}")
        soc = bat_data.get("soc")
        if soc is not None:
            bat_W = bat_data.get("pb", 0) or 0
            samenvatting["accu_laadtoestand_pct"] = soc
            samenvatting["accu_vermogen_W"] = bat_W
            samenvatting["accu_richting"] = "ontladen" if bat_W < 0 else "laden" if bat_W > 0 else "stilstand"
    except Exception:
        pass

    return json.dumps(samenvatting, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    mcp.run()
