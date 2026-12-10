# SmartThings OAuth2 Integration for Home Assistant

## Overview
This Home Assistant integration enables seamless authentication with SmartThings using OAuth2. It allows for automatic token refresh, ensuring uninterrupted API access.

## ☕ Support

If you found this project helpful, you can [buy me a coffee](https://coff.ee/niruse)!

## Sample image
<img width="463" alt="SmartThings Sensor in Home Assistant, with the token attributes" src="images/sample.png" />

## Features
- Secure OAuth2 authentication for SmartThings.
- Automatic refresh of access tokens.
- Home Assistant sensor to monitor authentication status.
- Easy configuration via Home Assistant UI.
- **Works without Home Assistant's own SmartThings integration (new in 1.8.0 / 1.9.0).** For a Samsung washer, dryer and fridge it serves the entities the official integration gave, under the same entity ids and with the same states, so dashboards and automations built on the official integration keep working after it is removed. See [Stand-alone mode](#stand-alone-mode-180--190).
- **Automatic setup (new in 1.6.0).** No SmartThings CLI, URL or curl: either use Home Assistant's own SmartThings integration (nothing to enter), or paste a SmartThings token and sign in once. See [Setup](#setup-automatic).
- **Works with Home Assistant's own SmartThings integration (new in 1.4.0).** When it is set up, this integration borrows its token and its live, pushed device status, so it makes almost no API calls of its own. Its own OAuth login keeps running in the background as a fallback.
- **Every device, every setting (1.4.0).** All devices in the account are discovered. Each vendor setting that SmartThings can change and the official integration doesn't already offer becomes a `select` or `number` entity, on the same device as the official entities.
- **Samsung washer, dryer and fridge extras:** program selects, remaining time, progress, delay end, dryer sheets, fridge alerts, Cool Select+ mode, and a `smartthings_oauth2.send_command` action for any command.
- **New-device alert (1.5.0).** Every 30 minutes (one API call) it checks for devices added in SmartThings. A new one shows a notification, fires the `smartthings_oauth2_new_device` event, and both integrations reload so its entities appear.
- **Exclude list (1.5.0).** Leave devices out by picking them, or by words in their names.
- **Offline devices are kept (1.5.0).** A device that is off (a washer at the wall switch, for example) keeps its last status and is never treated as new when it comes back.

## Installation
1. Download or clone this repository:
   ```sh
   git clone https://github.com/niruse/smartthings_oauth2_expanded.git
   ```
2. Copy the `smartthings_oauth2` folder to `config/custom_components/`.
3. Restart Home Assistant.

## Setup (automatic)
**Settings** > **Devices & Services** > **Add Integration** > **SmartThings OAuth2**, then pick one:

### A. Use Home Assistant's SmartThings integration (recommended, nothing to enter)
Shown when Home Assistant's own [SmartThings integration](https://www.home-assistant.io/integrations/smartthings) is set up. Click it and you're done: this integration uses that integration's token and live status.

### B. Automatic login
For when you want this integration to have its own login.
1. Open the [SmartThings tokens page](https://account.smartthings.com/tokens), sign in and generate a token. Tick all the **Devices**, **Locations** and **Apps** scopes.
2. Paste it in the form. Home Assistant uses it once to create your own SmartThings OAuth app, then forgets it.
3. A SmartThings sign-in window opens. Sign in and allow access.

That's it. The app, the client ID and secret, and the refresh token are all handled for you. The sign-in returns through [My Home Assistant](https://my.home-assistant.io/) or your Home Assistant's own address, so Home Assistant must know that address (**Settings** > **System** > **Network**).

### C. Manual (the old way)
Only needed if A and B don't work for you. Enter the **OAuth Client ID**, **OAuth Client Secret** and **Refresh Token** you get from the steps below.

<details>
<summary>Manual steps: SmartThings CLI, authorization code, curl</summary>

#### Step 1: Create a SmartThings OAuth Application
1. Install the **SmartThings CLI**:
   - macOS: `brew install smartthingscommunity/smartthings/smartthings`
   - Windows: download `smartthings.msi` from the [latest release](https://github.com/SmartThingsCommunity/smartthings-cli/releases) and run it. If a "Windows protected your PC" warning appears, click "More info" and then "Run anyway".
   - Linux and other systems: download the zipped binary from the latest release, extract it, and put it on your path.
2. Create a new OAuth app:
   ```sh
   smartthings apps:create
   ```
   - Set the redirect URI to: `https://httpbin.org/get`
   - Save the **OAuth Client ID** and **OAuth Client Secret**.

#### Step 2: Generate an Authorization Code
Open this URL in your browser, log in, and authorize the app to get an authorization code:
```url
https://api.smartthings.com/oauth/authorize?client_id=<your_client_id>&response_type=code&redirect_uri=https://httpbin.org/get&scope=r:devices:*+w:devices:*+x:devices:*
```

#### Step 3: Generate Access and Refresh Tokens
```sh
curl --location 'https://api.smartthings.com/oauth/token' \
--header 'Content-Type: application/x-www-form-urlencoded' \
--data-urlencode 'grant_type=authorization_code' \
--data-urlencode 'client_id=<your_client_id>' \
--data-urlencode 'client_secret=<your_client_secret>' \
--data-urlencode 'redirect_uri=https://httpbin.org/get' \
--data-urlencode 'code=<your_auth_code>'
```
Use the `refresh_token` from the response in the form.
</details>

The integration refreshes its tokens by itself from then on.

## Usage
- The integration will automatically refresh the SmartThings access token.
- `sensor.smartthings_sensor` holds the current access token. Its `סטאטוס הרשמה` attribute says `Registered` or `Error` (with `last_error`), `source` says whether the token comes from the `smartthings integration` or the `own login`, and `expires_at` says when its own token runs out.

### Exclude list
**Settings** > **Devices & Services** > **SmartThings OAuth2** > **Configure**:
- **Devices (name · MAC):** tick the devices to leave out. The MAC helps tell look-alike devices apart. It comes from SmartThings when the device reports one; otherwise from a network tracker (UniFi, a router integration...) whose name matches the device's, or `MAC ?` when no single tracker matches.
- **Words:** comma-separated. Any device whose name contains one is left out, including devices added later.

An excluded device gets no entities from this integration and no new-device alert. Saving reloads the integration.

### New-device alert on your phone
```yaml
automation:
  - alias: "SmartThings: new device alert"
    triggers:
      - trigger: event
        event_type: smartthings_oauth2_new_device
    actions:
      - action: notify.mobile_app_your_phone
        data:
          title: "SmartThings: new device"
          message: "{{ trigger.event.data.label }} ({{ trigger.event.data.manufacturer }}) was added."
```
The event data has `device_id`, `label`, `name`, `manufacturer`, `type` and `capabilities`. The first start only records the devices already there, so nothing alerts then.

### Send any command
```yaml
action: smartthings_oauth2.send_command
data:
  device: dryer          # washer, dryer, a device label, or its SmartThings deviceId
  capability: custom.dryerWrinklePrevent
  command: setDryerWrinklePrevent
  arguments: ["off"]
```
Samsung refuses commands while remote control (Smart Control) is off on the machine.

### SmartThings API changes (December 2026)
SmartThings now limits third-party API use, and its live event stream (SSE), which Home Assistant's own SmartThings integration is built on, needs a SmartThings API plan that includes it. Without such a plan the official integration (Home Assistant 2026.12 or later) stops with "SmartThings subscription required".

There are two ways to run this integration:

- **With the official integration** (you have a plan): this integration uses its token and its live status, and makes about 1,500 API calls a month of its own.
- **Stand-alone** (no plan): this integration reads the status itself with its own login. See below.

### Stand-alone mode (1.8.0 / 1.9.0)
When the official integration is not set up, this integration reads every device over the REST API with its own OAuth login and, for a Samsung washer, dryer and fridge, creates the entities the official integration had:

| Appliance | Entities |
|---|---|
| Washer, dryer | machine state, job state, completion time, energy, power, energy difference, power energy, energy saved, child lock, remote control, power, run / pause / stop (`select.washer`, `select.dryer`) |
| Washer | spin level, water temperature, rinse cycles, bubble soak |
| Dryer | wrinkle prevent (switch and "active" sensor) |
| Fridge | fridge / freezer / CoolSelect+ doors, fridge and freezer temperature (sensor and setpoint), sabbath mode, power cool, power freeze |

- **Same entity ids and states** as the official integration (`sensor.washer_machine_state` = `run` / `pause` / `stop`, snake_case job states, kWh). If the official integration is still installed, remove it first: with both installed the ids clash and Home Assistant adds `_2` to these.
- **Reading pace.** The fridge is read every minute, and every 20 seconds while a door is open. The washer and dryer are read every minute during a cycle and every 5 minutes when idle. An idle washer or dryer is also asked whether it is online; an offline machine shows as unavailable.
- **Monthly call budget.** API calls are counted per calendar month. Past 90,000 everything drops back to 5 minutes until the next month. SmartThings' own monthly quota for an account without a plan was not verified: if you see HTTP 402 in the log, the quota is lower than that.
- **Login care.** A failed token refresh is tried again 30 minutes later. An expired token is refreshed on the spot. If SmartThings refuses the login itself, Home Assistant shows a notification.
- **Live updates (optional, off).** *Configure → Live updates* opens SmartThings' event stream, as the official integration does. It needs a SmartThings plan that includes SSE and a login that has the `sse` scope (this integration's setup does not ask for that scope yet). Without them the request is refused and the usual reading carries on. This part was written from SmartThings' and Home Assistant's sources and has not been run against a real stream.

**What stand-alone mode does not cover.** Only the washer, dryer and fridge entities above are hand-made. Other device types the official integration supports (lights, switches, climate, TVs, sensors, and so on) get only their vendor settings (see "Every device, every setting"), not the full set of official entities.

## Troubleshooting
- **Automatic login says SmartThings won't create an app:** the token works but SmartThings refuses new apps. Either the token is missing the **Apps** scopes (make a new one with every Apps box ticked), or the account has no active [SmartThings API plan](https://developer.smartthings.com/console/service-integrations/manage-plans). Use option A or C meanwhile.
- **Logs:** **Configure** > **Detailed logs** adds debug lines. Read them with **Settings** > **Devices & Services** > **SmartThings OAuth2** > ⋮ > **Download diagnostics**.
  - The integration's log lives **in memory only**: the last 300 lines, each cut to 500 characters, so it can never fill the disk.
  - Warnings and errors still go to Home Assistant's own log.
  - No tokens or secrets are ever logged, so the download is safe to attach to an issue.

## API Usage
Use the access token to interact with the SmartThings API:
```sh
curl --location 'https://api.smartthings.com/v1/devices' \
--header 'Authorization: Bearer <your_access_token>'
```

## Security
- **Where the tokens live:** the refresh token and access token are kept in Home Assistant's private storage (`.storage/smartthings_oauth2.<entry id>`). It is written atomically and only Home Assistant can read it. The client secret stays in the config entry. Nothing is written to `/config` and nothing secret is logged.
- **What the sensor shows:** its state is the current access token, so REST sensors can use it (see `Samples/`). Its attributes show only the refresh status and when the token expires, and they are not kept in history.
- **Upgrading from 1.0.0:** versions before 1.1.0 kept everything, client secret included, in `/config/smartthings_token.json`. 1.1.0 moves the tokens into storage on first start and deletes that file. Old history may still hold the refresh token in the sensor's attributes. That token stops working after the next refresh, because SmartThings issues a new refresh token every time.
- **History:** to keep even expired access tokens out of history, exclude the sensor from the recorder:
  ```yaml
  recorder:
    exclude:
      entities:
        - sensor.smartthings_sensor
  ```
- **Screenshots:** blur or box out tokens before you post them. A pen line over the text is not enough.

## Support
For issues or feature requests, open a ticket in the [GitHub Issues](https://github.com/niruse/smartthings_oauth2_expanded/issues).

## Acknowledgments
Special thanks to [Shashank Mayya](https://levelup.gitconnected.com/smartthings-api-taming-the-oauth-2-0-beast-5d735ecc6b24) for the original guide that inspired this integration.

