# halo-cli

Control your Mercusys Halo mesh Wi-Fi from the terminal: list connected devices, check Wi-Fi and internet settings, reserve IP addresses, and script it all without the phone app.

halo-cli talks to the router on your local network, using the same protocol as the Mercusys mobile app (TMP over SSH, port 20001). It is unofficial and not affiliated with Mercusys or TP-Link.

## Status: experimental

Tested on a Halo H80X with firmware 1.1.3:

- Login works.
- 57 of 200 read commands get an answer.
- One write command is verified: `ip_reservation_list_add`, which reserves an IP address.

**All other write commands are untested and can break your network.**

## Install

On macOS (Apple Silicon) or Linux (x86_64), run:

```sh
curl -fsSL https://raw.githubusercontent.com/MIt9/halo-cli/main/install.sh | sh
```

## Quick start

Sign in with your **Mercusys account**, not the web admin password:

```sh
halo-cli login
```

`login` checks the credentials and saves them **in plain text** to `~/.config/halo-cli.json` (mode 600).

Then list the connected devices:

```sh
halo-cli clients
```

## Read the router

```sh
halo-cli clients          # connected devices
halo-cli devices          # mesh units
halo-cli wifi             # Wi-Fi settings
halo-cli internet         # internet connection
halo-cli reservations     # reserved IP addresses
halo-cli dump             # try every read, save the answers to ./halo-dump.json
```

`halo-dump.json` masks passwords but still contains MAC and IP addresses. Check it before sharing.

## Find other commands

halo-cli knows 513 commands, taken from the Mercusys app 2.4.931. Your router may not support all of them.

```sh
halo-cli help             # every command with a description
halo-cli help reboot      # search by word
```

## Change settings

Pass the new values as JSON. halo-cli asks you to confirm before it sends them.

```sh
halo-cli beamforming_set '{"enable": true}'    # untested on a real router
```

## Options

| Option | Effect |
|---|---|
| `--secrets` | Show passwords, which are masked by default |
| `--raw` | Keep names base64-encoded, as the router sends them |
| `HALO_HOST` (environment variable) | Router address, default `192.168.68.1` |

## Manage halo-cli

```sh
halo-cli check            # does the saved login still work?
halo-cli logout           # delete the saved login
halo-cli update           # install the latest release
halo-cli version          # installed version
```

## Build from source

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python halo_cli.py selftest
```

Pushing a `v*` tag builds the binaries and publishes a release.

## Credits

The transport is [pydeco](https://github.com/mthsg/pydeco) by mthsg (MIT).
