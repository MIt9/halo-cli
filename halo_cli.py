"""CLI for the Mercusys Halo mesh over the app's own protocol (TMP over SSH :20001).

Every command from opcodes.txt is available by name. Names ending in _get are reads;
everything else changes the router and asks for confirmation.
Login is the Mercusys account (email + password), typed locally.
`login` saves it to ~/.config/halo-cli.json (plain text), `logout` deletes it.
"""
import argparse
import base64
import getpass
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile

import paramiko
from pydeco import DecoError, DecoTransport
from pydeco.opcodes import READ, WRITE

VERSION = "0.2.2"  # must match the release tag, CI checks it
ROOT = pathlib.Path(__file__).parent
HOST = os.environ.get("HALO_HOST", "192.168.68.1")
INSTALLER = "https://raw.githubusercontent.com/MIt9/halo-cli/main/install.sh"
CREDENTIALS = pathlib.Path.home() / ".config" / "halo-cli.json"
SECRET = ("password", "psk", "token", "secret", "key")
SHORTCUTS = {
    "devices": "device_list_get",
    "clients": "client_list_get",
    "wifi": "wireless_get",
    "internet": "internet_get",
    "reservations": "ip_reservation_list_get",
    "beamforming": "beamforming_get",
    "bandwidth": "bandwidth_get",
}


# First match wins, so the narrow groups come before the broad ones.
GROUPS = [
    ("Parental controls", r"parent|owner|family|bed_?time|insight|time_limit|website|app_block"),
    ("Security", r"avira|homeshield|security|antivirus|protect|firewall|access_control|block|isolation|doh|dot_"),
    ("VPN", r"vpn|wireguard|openvpn|pptp"),
    ("Firmware, reboot, system", r"fw_|firmware|reboot|reset|led|time|log|upgrade|backup|restore|system"),
    ("Wi-Fi", r"wireless|wifi|wlan|beamform|11r|band|mlo|wps|guest|channel|ssid|optimiz"),
    ("Mesh units", r"device|mesh|topology|nickname|location|signal|qs_|onboard"),
    ("Connected clients, QoS", r"client|qos|speed|traffic|dpi"),
    ("Network settings", r"ip|wan|lan|dhcp|dns|port|nat|upnp|route|internet|vlan|iptv|mac_|sip|bridge|operation_mode|network"),
    ("Smart home (IoT)", r"iot|scene|task|space|camera|sensor|matter|automation"),
    ("USB, storage, cellular", r"usb|sim|sms|lte|3g|5g|storage|disk"),
    ("Account, messages", r"account|manager|message|notif|token|bind|policy|permission|report|cloud"),
]
VERBS = {"get": "Show", "set": "Change", "add": "Add", "remove": "Remove", "delete": "Delete",
         "modify": "Edit", "start": "Start", "stop": "Stop", "scan": "Scan", "update": "Update"}
DOCS = {op.code: op.description for op in READ.values()}
DOCS.update({op["opcode"]: op["doc"] for op in WRITE.values()})


# pydeco's text is wrong or Deco-specific for these.
OVERRIDES = {
    "device_list_get": "Mesh units",
    "wireless_get": "Wi-Fi settings per band: SSID, channel, guest network",
    "wireless_set": "Change Wi-Fi settings (main and guest network)",
    "speedtest_start": "Start an internet speed test",
    "speedtest_server_list_get": "Speed test servers",
}
# The router sends these fields base64-encoded.
NAME_KEYS = ("name", "ssid", "custom_nickname", "owner_name")


def decode_names(value, key=""):
    if isinstance(value, dict):
        return {k: decode_names(v, k) for k, v in value.items()}
    if isinstance(value, list):
        return [decode_names(v, key) for v in value]
    if key in NAME_KEYS and isinstance(value, str):
        try:
            text = base64.b64decode(value, validate=True).decode()
        except ValueError:  # not base64 or not text
            return value
        return text if text.isprintable() else value
    return value


def group_of(name):
    for title, pattern in GROUPS:
        if re.search(pattern, name):
            return title
    return "Other"


def describe(name, number):
    if name in OVERRIDES:
        return OVERRIDES[name]
    if number in DOCS:
        return DOCS[number]
    words = name.removeprefix("mer_").split("_")
    verb = VERBS.get(words[-1])
    if verb:
        words = words[:-1]
    text = " ".join([verb] + words if verb else words)
    text = text[:1].upper() + text[1:]
    return text + (" (Mercusys variant)" if name.startswith("mer_") else "")


def format_line(name, number):
    return f"  {'read ' if is_read(name) else 'WRITE'}  {name:<48} {describe(name, number)}"


def print_commands(commands, text=""):
    text = text.lower()
    found = {}
    for name in sorted(commands):
        title = group_of(name)
        haystack = f"{name} {describe(name, commands[name])} {title}".lower().replace("-", "")
        if text.replace("-", "") in haystack:
            found.setdefault(title, []).append(name)
    for title in [g[0] for g in GROUPS] + ["Other"]:
        if title in found:
            print(f"\n== {title} ({len(found[title])}) ==")
            for name in found[title]:
                print(format_line(name, commands[name]))
    total = sum(map(len, found.values()))
    print(f"\n{total} of {len(commands)} commands" + (f" match {text!r}" if text else ""))


def print_command(name, number):
    print(f"{name}  (0x{number:04x}, {group_of(name)})")
    print(describe(name, number))
    print("Reads only." if is_read(name) else "WRITE: changes the router, asks for confirmation.")
    for spec in WRITE.values():
        if spec["opcode"] == number and name != "speedtest_start":  # pydeco mislabels it
            params = json.dumps(spec["params"], default=lambda kind: kind.__name__)
            print(f"Params (from TP-Link Deco, not verified on Halo): {params}")


def print_help(commands):
    print("""halo-cli: control a Mercusys Halo mesh from the terminal.

START HERE
  halo-cli login              Enter your Mercusys account, check it works, save it
  halo-cli check              Test that the saved login still works
  halo-cli dump               Try every read, save the answers to ./halo-dump.json
  halo-cli logout             Delete the saved login
  halo-cli update             Install the latest version
  halo-cli version            Show the installed version

FIND COMMANDS
  halo-cli help               This page with every command
  halo-cli help wifi          Search by word
  halo-cli help beamforming_set   Details of one command

RUN
  halo-cli <command>                      read
  halo-cli <command> '{"enable": true}'   write, asks for confirmation
  --secrets                               show passwords in output
  --raw                                   keep names base64-encoded, as the router sends them

SHORTCUTS""")
    for short, target in SHORTCUTS.items():
        print(f"  halo-cli {short:<18} {describe(target, commands[target])}")
    print("\nALL COMMANDS (not every router supports every one; `dump` shows what yours answers)")
    print_commands(commands)


def load_commands():
    commands = {}
    for line in (ROOT / "opcodes.txt").read_text().split("\n"):
        if line:
            number, name = line.split()
            name = name.removeprefix("TMP_APPV2_OP_").removeprefix("TMP_OP_").lower()
            commands[name] = int(number) & 0xFFFF  # table is signed Java short
    return commands


def is_read(name):
    return name.endswith("_get")


def redact(value):
    if isinstance(value, dict):
        return {k: "***" if any(s in k.lower() for s in SECRET) else redact(v)
                for k, v in value.items()}
    if isinstance(value, list):
        return [redact(v) for v in value]
    return value


def ask_credentials():
    email = os.environ.get("HALO_EMAIL") or input("Mercusys account email: ").strip()
    return email, getpass.getpass("Mercusys account password: ")


def save_credentials(path, email, password):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)  # so the new file always gets mode 600
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as file:
        json.dump({"email": email, "password": password}, file)


def connect(credentials=None):
    if credentials:
        email, password = credentials
    elif CREDENTIALS.exists():
        saved = json.loads(CREDENTIALS.read_text())
        email, password = saved["email"], saved["password"]
    else:
        email, password = ask_credentials()

    def open_session():
        session = DecoTransport(HOST, email, password)
        session.connect()
        return session

    return open_session


def dump(commands):
    """Try every read once and save what the router answers."""
    open_session = connect()
    session = open_session()
    result, ok = {}, 0
    reads = sorted(n for n in commands if is_read(n))
    try:
        for index, name in enumerate(reads, 1):
            try:
                if session is None:
                    session = open_session()
                result[name] = redact(session.call(commands[name]))
                ok += 1
                print(f"[{index}/{len(reads)}] ok   {name}")
            except Exception as error:  # unsupported reads fail in various ways
                result[name] = {"__error__": str(error) or type(error).__name__}
                print(f"[{index}/{len(reads)}] skip {name}")
                # An application error keeps the session usable; anything else may not.
                if not (isinstance(error, DecoError) and error.code is not None) and session:
                    session.close()
                    session = None
    finally:
        if session:
            session.close()
        out = pathlib.Path("halo-dump.json").resolve()
        out.write_text(json.dumps(result, indent=2, ensure_ascii=False))
        print(f"{ok} of {len(reads)} reads answered, saved {out}")


def run(name, number, params, show_secrets, raw):
    if not is_read(name):
        print(f"WRITE: {name} (0x{number:04x}) changes the router.")
        print("params:", json.dumps(params, ensure_ascii=False))
        if input(f"Type '{name}' to send: ").strip() != name:
            sys.exit("cancelled")
    session = connect()()
    try:
        answer = session.call(number, params)
    finally:
        session.close()
    if not show_secrets:
        answer = redact(answer)
    if not raw:
        answer = decode_names(answer)
    print(json.dumps(answer, indent=2, ensure_ascii=False))


def selftest(commands):
    assert commands["wireless_get"] == 0x4009
    assert commands["mer_wireless_get"] == 0xE02E
    assert is_read("wireless_get") and not is_read("wireless_set")
    assert all(target in commands for target in SHORTCUTS.values())
    assert redact({"a": [{"password": "x", "ssid": "y"}]}) == {"a": [{"password": "***", "ssid": "y"}]}
    with tempfile.TemporaryDirectory() as folder:
        path = pathlib.Path(folder) / "c.json"
        save_credentials(path, "a@b.c", "x")
        save_credentials(path, "a@b.c", "y")
        assert path.stat().st_mode & 0o777 == 0o600
        assert json.loads(path.read_text())["password"] == "y"
    assert "ssh-rsa" in paramiko.Transport._preferred_keys, "router needs ssh-rsa: install paramiko<5"
    assert group_of("beamforming_set") == "Wi-Fi"
    assert describe("foo_bar_get", 0) == "Show foo bar"
    assert decode_names({"a": [{"ssid": "SG9tZQ==", "ip": "SG9tZQ=="}]}) == {"a": [{"ssid": "Home", "ip": "SG9tZQ=="}]}
    assert decode_names({"name": "My PC"}) == {"name": "My PC"}
    assert all(describe(name, number) for name, number in commands.items())
    print(f"ok, {len(commands)} commands")


def update():
    """Re-run the installer, replacing this install with the latest release."""
    if not getattr(sys, "frozen", False):
        sys.exit("Running from source: update with `git pull`.")
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)  # PyInstaller's bundled libs break system curl
    script = subprocess.run(["curl", "-fsSL", INSTALLER], env=env, capture_output=True)
    if script.returncode or subprocess.run(["sh"], input=script.stdout, env=env).returncode:
        sys.exit("Update failed.")


def dispatch(args, commands):
    if args.version or args.command == "version":
        return print(f"halo-cli {VERSION}")
    if args.help or args.command in (None, "help", "list"):
        word = args.argument or ""
        if word in commands:
            return print_command(word, commands[word])
        return print_commands(commands, word) if word else print_help(commands)
    if args.command == "login":
        credentials = ask_credentials()
        connect(credentials)().close()  # raises on a bad login, so nothing wrong gets saved
        save_credentials(CREDENTIALS, *credentials)
        print(f"Login OK. Saved to {CREDENTIALS}")
        return
    if args.command == "check":
        connect()().close()
        print(f"Login OK: connected to {HOST}")
        return
    if args.command == "logout":
        CREDENTIALS.unlink(missing_ok=True)
        print(f"deleted {CREDENTIALS}")
        return
    if args.command == "update":
        return update()
    if args.command == "selftest":
        return selftest(commands)
    if args.command == "dump":
        return dump(commands)

    name = SHORTCUTS.get(args.command, args.command)
    if name not in commands:
        sys.exit(f"unknown command {name!r}, try: halo-cli help {name.split('_')[0]}")
    try:
        params = json.loads(args.argument) if args.argument else None
    except json.JSONDecodeError as error:
        sys.exit(f"params are not valid JSON: {error}")
    run(name, commands[name], params, args.secrets, args.raw)


def main():
    parser = argparse.ArgumentParser(prog="halo-cli", add_help=False)
    parser.add_argument("command", nargs="?")
    parser.add_argument("argument", nargs="?")
    parser.add_argument("-h", "--help", action="store_true")
    parser.add_argument("--secrets", action="store_true")
    parser.add_argument("--raw", action="store_true")
    parser.add_argument("-v", "--version", action="store_true")
    args = parser.parse_args()
    try:
        dispatch(args, load_commands())
    except paramiko.AuthenticationException:
        sys.exit("Login FAILED: the router rejected this email/password.\n"
                 "Use the Mercusys account from the phone app. Do not retry many times.\n"
                 "To replace a saved login: halo-cli login")
    except (OSError, paramiko.SSHException) as error:
        sys.exit(f"Cannot talk to the router at {HOST}:20001: {error}")
    except DecoError as error:
        sys.exit(f"Router error: {error}")


if __name__ == "__main__":
    main()
