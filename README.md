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
SmartThings now limits third-party API use. Set up Home Assistant's own SmartThings integration (2026.12 or later) and this integration uses its token and live status, which keeps its own API calls to about 1,500 a month.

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

