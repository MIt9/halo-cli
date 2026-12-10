"""CLI for the Mercusys Halo mesh over the app's own protocol (TMP over SSH :20001).

Every command from opcodes.txt is available by name. Names ending in _get are reads;
everything else changes the router and asks for confirmation.
Login is the Mercusys account (email + password), typed locally.
`login` saves it to ~/.config/halo-cli.json (plain text), `logout` deletes it.
"""
import argparse
import getpass
import json
import os
import pathlib
import sys
import tempfile

from pydeco import DecoError, DecoTransport

ROOT = pathlib.Path(__file__).parent
HOST = os.environ.get("HALO_HOST", "192.168.68.1")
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
    "reboot-schedule": "reboot_schedule_get",
}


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


def connect():
    if CREDENTIALS.exists():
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


def run(name, number, params, show_secrets):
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
    print(json.dumps(answer if show_secrets else redact(answer), indent=2, ensure_ascii=False))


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
    print(f"ok, {len(commands)} commands")


def main():
    parser = argparse.ArgumentParser(
        prog="halo-cli",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="shortcuts: " + ", ".join(SHORTCUTS)
        + "\nexamples:\n  halo-cli list reboot\n  halo-cli dump\n  halo-cli clients"
        + "\n  halo-cli beamforming_set '{\"enable\": true}'",
    )
    parser.add_argument("command", help="login | logout | list | dump | selftest | shortcut | command name")
    parser.add_argument("argument", nargs="?", help="JSON params, or filter text for list")
    parser.add_argument("--secrets", action="store_true", help="show passwords in output")
    args = parser.parse_args()
    commands = load_commands()

    if args.command == "login":
        save_credentials(CREDENTIALS, *ask_credentials())
        print(f"saved {CREDENTIALS}")
        return
    if args.command == "logout":
        CREDENTIALS.unlink(missing_ok=True)
        print(f"deleted {CREDENTIALS}")
        return
    if args.command == "selftest":
        return selftest(commands)
    if args.command == "list":
        for name in sorted(commands):
            if (args.argument or "").lower() in name:
                print(f"0x{commands[name]:04x}  {'read ' if is_read(name) else 'WRITE'}  {name}")
        return
    if args.command == "dump":
        return dump(commands)

    name = SHORTCUTS.get(args.command, args.command)
    if name not in commands:
        sys.exit(f"unknown command {name!r}, try: halo-cli list {name.split('_')[0]}")
    try:
        params = json.loads(args.argument) if args.argument else None
    except json.JSONDecodeError as error:
        sys.exit(f"params are not valid JSON: {error}")
    run(name, commands[name], params, args.secrets)


if __name__ == "__main__":
    main()
