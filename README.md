# Google WiFi — Modern Home Assistant Integration

Modern, HACS-compatible Home Assistant custom integration for **Google WiFi**, **Nest WiFi**, and **Nest WiFi Pro** networks, featuring full UI setup (`ConfigFlow`), automatic `oauth_token` exchange, native Reauth & Reconfigure flows, Options flow, and first-class support for device prioritization (`prioritize_device` / `clear_prioritization`).

## Features

- **UI Setup (Config Flow):** Paste your Google email and either a one-time `oauth_token` cookie (`oauth2_4/...`) — exchanged automatically into a master token during setup — or an existing master token (`aas_et/...`).
- **Re-authentication & Reconfigure UI:** Refresh expired/revoked tokens directly from Home Assistant without deleting the integration.
- **Options Flow:** Configure polling interval (30–600s) and default prioritization duration (1–6 hours).
- **Entities:**
  - **Switches (per device):** `Prioritize` (turns on prioritization for the configured hours; turns off to clear prioritization) and `Pause internet`.
  - **Sensors (per system & AP):** `Prioritized device` (with `station_id` and `prioritization_end_time` attributes), `Connected devices`, `Download rate`, `Upload rate`, and AP `Firmware version`.
  - **Binary Sensors:** WAN connectivity, Access Point status, and Connected device status.
  - **Buttons:** `Clear prioritization`, `Restart network`, `Run speed test`, and per-AP `Restart`.
  - **Lights:** Access Point status LED brightness control.
- **Actions / Services:**
  - `googlewifi.prioritize_device` (`device_id` accepts station ID or friendly name, `duration_hours` 1–6, optional `system_id`)
  - `googlewifi.clear_prioritization` (optional `system_id`)
  - `googlewifi.restart_system`
  - `googlewifi.restart_ap`
  - `googlewifi.run_speed_test`

## Installation (HACS)

1. Open **HACS** in Home Assistant → **Integrations** → menu (`⋮`) → **Custom repositories**.
2. Add `https://github.com/martinrevert/googlewifi-api` with category **Integration**.
3. Search for **Google WiFi**, install it, and restart Home Assistant.
4. Go to **Settings → Devices & Services → Add Integration → Google WiFi**.

## Getting Your Token (Initial Setup)

1. Open [https://accounts.google.com/EmbeddedSetup](https://accounts.google.com/EmbeddedSetup) in a browser and sign in with the Google account that owns/manages your WiFi network.
2. Open Browser Developer Tools (`F12`) → **Application / Storage → Cookies** → copy the **entire** value of the `oauth_token` cookie (it starts with `oauth2_4/`).
3. In Home Assistant's **Google WiFi** setup UI:
   - Enter your **Google Account Email**.
   - Paste the `oauth_token` (`oauth2_4/...`) into **OAuth Token or Master Token** (Home Assistant will automatically exchange it for a reusable master token).
   - Leave **Android ID** blank (auto-generated automatically).

> If you already have a reusable master token (`aas_et/...`), you can paste it directly along with the `android_id` used to mint it.

## Example Automation: Prioritize PS5 When PlayStation Network Is Online

This automation uses the Home Assistant **PlayStation Network** integration to automatically prioritize the `"PS5"` device on Google WiFi for 4 hours whenever your PlayStation account comes online, and clears prioritization when you go offline:

```yaml
alias: Prioritize PS5 when PlayStation is online
description: Prioritize the PS5 on Google WiFi while PlayStation Network status is online
mode: restart
triggers:
  - trigger: state
    entity_id: sensor.your_psn_username_status
    to: "online"
    id: psn_online
  - trigger: state
    entity_id: sensor.your_psn_username_status
    to: "offline"
    for:
      minutes: 5
    id: psn_offline
actions:
  - choose:
      - conditions:
          - condition: trigger
            id: psn_online
        sequence:
          - action: googlewifi.prioritize_device
            data:
              device_id: "PS5"
              duration_hours: 4
      - conditions:
          - condition: trigger
            id: psn_offline
        sequence:
          - action: googlewifi.clear_prioritization
```

> Replace `sensor.your_psn_username_status` with your PlayStation Network status entity ID, and `"PS5"` with the exact friendly name (or station ID) of your console as shown in Google Home / Google WiFi.

## Development & Testing

```bash
pytest
```

## Credits & Acknowledgments

This integration is based on and builds upon the work of:

- **Tim Empringham ([@djtimca](https://github.com/djtimca))** — creator of the original [`googlewifi-api`](https://github.com/djtimca/googlewifi-api) Python library and the original [`hagooglewifi`](https://github.com/djtimca/hagooglewifi) Home Assistant integration.
- **Ruslan Sayfutdinov ([@KapJI](https://github.com/KapJI))** and contributors to [`googlewifi-api`](https://github.com/djtimca/googlewifi-api).
- **Simon Weber ([@simon-weber](https://github.com/simon-weber))** — creator of [`gpsoauth`](https://github.com/simon-weber/gpsoauth) used for Google Play Services OAuth token exchange.

## License

Licensed under the Apache License, Version 2.0. See [LICENCE](LICENCE) and [LICENSE.txt](LICENSE.txt) for details.
