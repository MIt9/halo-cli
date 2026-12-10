# halo-cli

Unofficial command-line client for Mercusys Halo mesh Wi-Fi. It talks to the router on your local network using the same protocol as the Mercusys mobile app (TMP over SSH, port 20001).

> **Status: experimental.** The command table was extracted from the Mercusys app 2.4.931. Login and reads work on a Halo H80X (firmware 1.1.3), where 57 of 200 reads answer. Writes are not verified and can break your network. Not affiliated with Mercusys or TP-Link.

## Install

macOS (Apple Silicon) and Linux (x86_64):

```sh
curl -fsSL https://raw.githubusercontent.com/MIt9/halo-cli/main/install.sh | sh
```

## Use

Sign in with your **Mercusys account** (not the web admin password).

```sh
halo-cli login            # check and save credentials; `halo-cli logout` deletes them
halo-cli check            # does the saved login still work?
halo-cli help             # every command with a description
halo-cli update           # install the latest release
halo-cli version          # installed version
halo-cli dump             # try every read, save the answers to ./halo-dump.json
halo-cli help reboot      # search the 513 commands
halo-cli clients          # also: devices, wifi, internet, reservations
halo-cli beamforming_set '{"enable": true}'    # writes ask for confirmation
```

The router address defaults to `192.168.68.1`; set `HALO_HOST` to change it.

- `login` stores the password **in plain text** in `~/.config/halo-cli.json` (mode 600).
- `halo-dump.json` masks passwords but still contains MAC and IP addresses. Check it before sharing.

## Build from source

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python halo_cli.py selftest
```

Pushing a `v*` tag builds the binaries and publishes a release.

## Credits

The transport is [pydeco](https://github.com/mthsg/pydeco) by mthsg (MIT).
