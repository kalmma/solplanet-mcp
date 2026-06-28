#!/usr/bin/env python3
"""
Solplanet MCP – eerste installatie.

Voer dit éénmalig uit om het IP-adres van je omvormer op te slaan:
  python3 setup_solplanet.py
"""

import json
import sys
import urllib.request
from pathlib import Path

CONFIG_PATH = Path.home() / ".solplanet_mcp.json"


def ask(prompt: str, default: str = "") -> str:
    suffix = f" [{default}]" if default else ""
    try:
        antwoord = input(f"{prompt}{suffix}: ").strip()
    except (EOFError, KeyboardInterrupt):
        print("\nSetup afgebroken.")
        sys.exit(1)
    return antwoord or default


def test_verbinding(host: str, port: int = 8484) -> bool:
    try:
        url = f"http://{host}:{port}/getdev.cgi?device=2"
        req = urllib.request.Request(url, headers={"User-Agent": "SolplanetMCP/1.0"})
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read())
            return "inv" in data
    except Exception as e:
        print(f"  Fout: {e}")
        return False


def main():
    print("=" * 50)
    print("  Solplanet MCP – installatie")
    print("=" * 50)
    print()

    # Bestaande config laden als die er al is
    bestaand_host = ""
    if CONFIG_PATH.exists():
        try:
            bestaand_host = json.loads(CONFIG_PATH.read_text()).get("host", "")
        except Exception:
            pass

    print("Wat is het IP-adres van je Solplanet omvormer?")
    print("(Dit staat in je router onder verbonden apparaten,")
    print(" of in de Solplanet app onder apparaatinformatie.)")
    print()

    while True:
        host = ask("IP-adres omvormer", bestaand_host)
        if not host:
            print("IP-adres is verplicht.")
            continue

        print(f"\nVerbinding testen met {host}:8484 ...", end=" ", flush=True)
        if test_verbinding(host):
            print("✓ Verbinding geslaagd!\n")
            break
        else:
            print("✗ Geen verbinding.")
            print("Controleer of:")
            print("  • Het IP-adres correct is")
            print("  • Je computer op hetzelfde netwerk zit als de omvormer")
            print("  • De omvormer aan staat\n")
            opnieuw = ask("Opnieuw proberen? (j/n)", "j").lower()
            if opnieuw not in ("j", "ja", "y", "yes"):
                print("\nConfig toch opgeslagen (verbinding overgeslagen).")
                break

    # Config opslaan
    config = {"host": host}
    CONFIG_PATH.write_text(json.dumps(config, indent=2))
    print(f"✓ Config opgeslagen in {CONFIG_PATH}\n")

    # Pad naar dit script
    mcp_script = Path(__file__).parent / "solplanet_mcp.py"

    print("=" * 50)
    print("  Volgende stap: Claude Desktop configureren")
    print("=" * 50)
    print()
    print("Voeg dit toe aan je Claude Desktop config")
    print("(~/Library/Application Support/Claude/claude_desktop_config.json):\n")

    claude_config = {
        "mcpServers": {
            "solplanet": {
                "command": "python3",
                "args": [str(mcp_script.resolve())]
            }
        }
    }
    print(json.dumps(claude_config, indent=2))
    print()
    print("Herstart daarna Claude Desktop.")
    print()
    print("Klaar! Je kunt Claude nu vragen naar je omvormer,")
    print("zoals: 'hoeveel zonnepanelen vermogen nu?' of")
    print("'wat is de laadstatus van de accu?'")


if __name__ == "__main__":
    main()
