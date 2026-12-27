# ZoneMinder for Home Assistant

> [!WARNING]
> **This is a pre-release for testing.** Expect bugs and breaking changes, and don't rely
> on it for security or alerts yet.
>
> Most development is on [zm-api](https://github.com/SteveGilvarry/zm-api) (API v3), which
> needs ZoneMinder 1.39, the development series. ZoneMinder's built-in API v2 also works,
> with fewer features.
>
> ZoneMinder 1.38 is the current stable release. 1.36 is likely to become unsupported soon
> as the project works toward 1.40.

A Home Assistant integration for [ZoneMinder](https://zoneminder.com/): live cameras,
recordings you can browse and play, real-time motion, monitor controls and PTZ, all set
up from the UI.

[![HACS Custom][hacs-badge]][hacs]
[![Validate][validate-badge]][validate-workflow]
[![Tests][test-badge]][test-workflow]
[![License: Apache 2.0][license-badge]][license]

![The ZoneMinder card: four cameras, each with a 24-hour strip of recordings and motion underneath, and a preview of a motion event under the pointer](docs/images/card.jpg)

## What you get

- **Live cameras.** One camera entity per monitor, with WebRTC straight from ZoneMinder
  where API v3 offers it and HLS as the fallback. It works in every standard card, and
  no ZoneMinder token ever reaches the browser.
- **A camera card, installed for you.** Live view with a 24-hour strip under each
  camera showing when it recorded and when it saw motion. Click the strip to play from
  that moment. Add `type: custom:zoneminder-card` to a dashboard; there is no resource
  to register.
- **Phone notifications with a picture and the clip.** A bundled blueprint sends the
  picture when motion starts and adds a "Play clip" button when the recording ends.
  Each link opens that one event and nothing else.
- **Events with or without MQTT.** MQTT gets them to you in under a second. Without
  it, the integration checks every 5 seconds, so motion sensors, event entities and
  notifications still work.
- **Recordings in the media browser.** Every event shows up under Media > ZoneMinder,
  organised by camera and day, with thumbnails. Play them in the browser or cast them.
- **Motion that means motion.** Continuous recording doesn't register as motion.
- **Home and Away.** A run state select switches every camera at once, for
  presence-based arming. Save the current setup as a run state from Home Assistant.
- **Real monitor controls.** ZoneMinder 1.37 split the old Function dropdown into
  Capturing, Analysing and Recording, so you get one `select` for each.
- **NVR-level sensors.** Storage used, events today, capture rate, capture bandwidth,
  camera connection state, daemon health and version, on a ZoneMinder server device that
  the cameras hang off.
- **PTZ.** Pan, tilt, zoom, focus, home and stored presets, from the card or the
  `zoneminder.ptz` action.

<img src="docs/images/device.png" width="620" alt="A camera's device page: Analysing, Capturing and Recording selects, a Trigger alarm button, and the camera's recent events">

## Requirements

- Home Assistant 2025.3 or newer
- ZoneMinder with either [ZoneMinder API v3](https://github.com/SteveGilvarry/zm-api)
  (recommended) or its built-in API v2 (ZoneMinder 1.36+). API v3 needs ZoneMinder
  1.39, the development series, because it runs on 1.39's database. On the stable 1.38
  release, or legacy 1.36, use API v2.
- An internal Home Assistant URL set under Settings > System > Network, so live video can
  be proxied
- Optional: an MQTT broker, for events in under a second

Home Assistant installs [aiozoneminder](https://github.com/ZoneMinder/aiozoneminder),
the client library this integration uses, automatically.

## Installation

### HACS

1. HACS > Integrations > three-dot menu > Custom repositories
2. Add `https://github.com/SteveGilvarry/zm-homeassistant` with category **Integration**
3. Install **ZoneMinder**, then restart Home Assistant

### Manual

```bash
cd /config
git clone https://github.com/SteveGilvarry/zm-homeassistant
cp -r zm-homeassistant/custom_components/zoneminder custom_components/zoneminder
```

Then restart Home Assistant.

### Adding the integration

**Settings > Devices & Services > Add Integration > ZoneMinder**, then fill in:

- **API**: ZoneMinder API v3, or API v2 (built into ZoneMinder)
- **Server URL**: `http://192.168.1.10:8080` for API v3, or `http://192.168.1.10/zm`
  for API v2
- **Username and password**
- **Use MQTT for real-time events**

<img src="docs/images/setup.png" width="440" alt="The Connect to ZoneMinder dialog, with a choice of ZoneMinder API v3 or API v2 and a server URL field">

## Choosing an API

|                | API v3 (default)                       | API v2 (built in)                   |
| -------------- | -------------------------------------- | ----------------------------------- |
| Talks to       | [ZoneMinder API v3](https://github.com/SteveGilvarry/zm-api) at `/api/v3` | ZoneMinder's CakePHP API at `/zm/api` |
| Auth           | JWT bearer, refreshed automatically; always needs a ZoneMinder user | Query-parameter token, or none when ZoneMinder's authentication is off |
| Default port   | 8080                                   | your ZoneMinder web port            |
| ZoneMinder     | 1.39 (development)                     | 1.36, 1.38 and 1.39                 |
| Live video     | WebRTC (WHEP), RTSP or HLS             | go2rtc RTSP, or MJPEG               |
| Recordings     | Yes: media browser, card, notifications | Not yet                            |
| Run states     | Switch and save                        | Switch                              |
| Server sensors | Storage, daemons, capture stats        | Version, daemons, capture stats     |

API v3 gives you low-latency live video, recordings and storage figures that the built-in
API doesn't expose. Pick API v2 if you run a stock install and want to stay that way.

## Real-time events

Events reach Home Assistant two ways, and you only need one:

- **Polling, always on.** The integration asks ZoneMinder for its newest events every
  5 seconds and fires the same start and end notices MQTT would. Nothing to set up.
- **MQTT, optional and faster.** Under a second instead of up to 5.

When both are running, each event fires once: whichever source hears about it second is
ignored. Events that already existed when Home Assistant started are treated as history,
so a restart never sets off a notification.

To use MQTT, turn it on in ZoneMinder under **Options > MQTT**:

```
ZM_MQTT_HOSTNAME:  your-broker
ZM_MQTT_PORT:      1883
```

Then enable MQTT on each monitor, under its **MQTT** tab. This last step is easy to
miss, and without it ZoneMinder never publishes anything.

The topic prefix is read from ZoneMinder's own `ZM_MQTT_TOPIC_PREFIX` setting, so you
don't have to match its capitalisation by hand. Override it in the integration's options
if your broker is set up differently.

Object labels from zmeventnotification come through either way: over MQTT, or from the
`detected:` line it writes into the event notes.

## Motion, and why continuous recording is not motion

ZoneMinder opens an event whenever it records, whether or not anything moved. If a
monitor is set to record continuously, there is always an event in progress. Motion
sensors key on events with alarmed frames instead, and ignore MQTT notifications from
monitors that are not analysing.

If a motion sensor never turns on, check that the monitor's **Analysing** select is set
to `Always`. A monitor that only captures and records cannot detect anything.

## Live video

On API v3, each camera picks the best route the server offers:

1. **WebRTC, straight from ZoneMinder.** When the server has WHEP
   (`/api/v3/live/{monitor}/webrtc/whep`), Home Assistant passes the browser's offer to
   ZoneMinder and the video goes from ZoneMinder to the browser with nothing
   re-packaging it. HLS stays on offer, so a browser that can't reach ZoneMinder over
   WebRTC (away from home, with no TURN server) falls back to it. Running ZoneMinder in
   Docker? Set `streaming.webrtc.nat_ips` in API v3's config so it advertises an address browsers
   can reach.
2. **RTSP.** When API v3's RTSP server is on, cameras hand Home Assistant a signed,
   view-only RTSP link. Home Assistant's bundled go2rtc turns that into WebRTC.
3. **HLS through Home Assistant.** Always available. API v3 needs a bearer token on the
   playlist and every segment, which ffmpeg can't send, so the integration proxies the
   stream at `/api/zoneminder/...`. The proxy only serves media paths and is guarded by a
   secret that changes on every restart. This is why an internal URL must be set.

### go2rtc, on API v2

Set `ZM_GO2RTC_PATH` in ZoneMinder's options. The integration reads the stream list from
go2rtc and matches monitors to it, rather than guessing that stream names match monitor
ids, and it checks whether go2rtc's RTSP server is actually running before handing Home
Assistant an `rtsp://` URL.

### MJPEG, on API v2 without go2rtc

Without go2rtc, cameras show ZoneMinder's own MJPEG stream, relayed through Home
Assistant so the ZoneMinder token never reaches the browser. MJPEG is heavy at full
resolution, so the integration's options can shrink it (**Live view size**, as a
percentage) and cap its frame rate, which helps when watching away from home.

## Recordings

Recordings appear under **Media > ZoneMinder**, by server, camera and day. Playback goes
through the same proxy, so no ZoneMinder credentials reach the browser.

## Home and Away (run states)

A ZoneMinder run state is a saved set of modes for every camera: "Away" might analyse
and record on motion everywhere, "Home" might only record the street. The ZoneMinder
server device gets a **Run state** select once there is more than the built-in
`default` to choose from. Switching it changes every camera at once, which is what
presence-based arming automations want.

To create one, set the cameras up the way you want, then call
`zoneminder.save_run_state` with a name. That needs API v3; on API v2, save run states in
ZoneMinder's web interface.

## Moving from the core integration or ha-zoneminder

This integration uses the same `zoneminder` domain, so it replaces either one.

**From the core integration's YAML**, restart Home Assistant once with your existing
YAML in place. Each server is imported, along with the settings from its platform
blocks:

| Old YAML                                    | Becomes                                          |
| ------------------------------------------- | ------------------------------------------------ |
| `zoneminder:` host, path, ssl, path_zms, login | The server's connection, on API v2            |
| `sensor:` `monitored_conditions`            | **Event counts** option: past hour, day, week, month, all time |
| `sensor:` `include_archived`                | **Count archived events** option, off unless it was set |
| `switch:` `command_on`, `command_off`       | A per-camera switch between those two modes      |
| `scan_interval` on any platform             | The polling interval option                      |
| `camera:`, `binary_sensor:`                 | Nothing to carry over                            |
| `entity_namespace`                          | Not supported, so ignored with a warning in the log |

Once the import works, Home Assistant asks you to remove the YAML. If ZoneMinder can't
be reached at that start, it says so instead and tries again at the next restart.
`zoneminder.set_run_state` still accepts core's `id` (the YAML host), so automations that
call it keep working. Switch to API v3 later with **Reconfigure**.

**Most entity ids change, and only cameras keep theirs.** Automations, scripts and
dashboards that use an old id stop working without an error, and history starts again
under the new id. Search for the old ids and replace them:

| Core integration                | This integration                             |
| ------------------------------- | -------------------------------------------- |
| `camera.<camera>`               | The same                                     |
| `sensor.<camera>_status`        | `sensor.<camera>_mode`                       |
| `sensor.<camera>_events`        | `sensor.<camera>_total_events`               |
| `sensor.<camera>_events_last_hour`, `_day`, `_week`, `_month` | `sensor.<camera>_events_past_hour`, `_day`, `_week`, `_month` |
| `switch.<camera>_state`         | `switch.<camera>_<command_on>`, such as `switch.driveway_modect` |
| `binary_sensor.<host>`          | `binary_sensor.zoneminder_<url>_running`     |
| `sensor.run_state`              | `select.zoneminder_<url>_run_state`, if there is more than one run state |

`<url>` is the server's address with everything but letters and digits turned into
underscores, such as `http_192_168_1_10_zm`. Core's ids can't be carried over like
ha-zoneminder's, because Home Assistant never registered them.

ZoneMinder's event counts are rolling: "past day" is the last 24 hours, not since
midnight. They include archived events unless **Count archived events** is off; setups
moved from the core integration or ha-zoneminder keep the choice they had there.

**From nabbi/ha-zoneminder**, swap the HACS repository and restart. Its config entries are
converted in place, and its entities keep their entity ids and history. Its `ptz`
calls with `direction` and its `ptz_preset` action work unchanged. Its force alarm switch has
no direct equivalent: use the **Trigger alarm** and **Cancel alarm** buttons instead.

## Card

The integration installs a Lovelace card. Add it to any dashboard:

```yaml
type: custom:zoneminder-card
```

That shows every ZoneMinder camera. Each one shows live, with a strip underneath
covering the last 24 hours: blue where it recorded, amber where it saw motion. Hover
for a frame from that moment and click to play from there. Clips play on into the next
one, at 1×, 4× or 16×. Cameras ZoneMinder rotates are shown upright.

| Option     | Default                | What it does                                         |
| ---------- | ---------------------- | ---------------------------------------------------- |
| `entities` | all ZoneMinder cameras | Cameras to show, as entity ids or `{entity, name}`   |
| `columns`  | fits the width         | Fixed number of columns                              |
| `hours`    | 24                     | How far back the strip goes, 1 to 168                |
| `ptz`      | true                   | Show the pan and tilt pad on cameras that support it |

Tab to a strip to use the keyboard: Left and Right move a minute (ten with Shift), Home
and End jump to the start and to now, Enter plays, and Escape goes back to live.

If an older setup lists `/local/zoneminder-card.js` as a dashboard resource, remove it.
The card won't load twice, but that copy will go stale.

The card's source is in [`card/`](card/README.md).

## Actions

| Action                         | What it does                                            |
| ------------------------------ | ------------------------------------------------------- |
| `zoneminder.trigger_event`     | Forces a monitor into alarm, starting a recording       |
| `zoneminder.cancel_event`      | Clears a forced alarm                                   |
| `zoneminder.ptz`               | Pan, tilt, zoom, focus, home or go to a preset          |
| `zoneminder.ptz_preset`        | Goes to a numbered preset, or home with preset 0        |
| `zoneminder.set_monitor_state` | Changes capturing, analysing, recording or decoding, or sets an old mode such as Modect |
| `zoneminder.save_run_state`    | Saves every camera's current modes as a named run state |
| `zoneminder.set_run_state`     | Switches run state; also `start`, `stop` and `restart`   |

The server device also has a **Restart** button. **Start** and **Stop** buttons are
there too but disabled, because stopping ZoneMinder stops every camera recording. All
three need a ZoneMinder user with System edit rights.

## Notifications

Import `blueprints/automation/zoneminder/motion_notification.yaml`, or copy it into
`config/blueprints/automation/zoneminder/`. Pick the cameras and your phone's notify
action. When a camera sees motion you get a notification with a picture, and when the
recording finishes the same notification gains a "Play clip" button.

Each camera's event entity carries `thumbnail_url` and `clip_url` for its latest event,
so your own automations can use them too. Each link opens that one event and nothing
else, needs no login (phones fetch attachments without one), and keeps working after
Home Assistant restarts. The event entity fires `motion` (or `recording` on cameras
without analysis) when an event opens and `ended` when it closes.

## Troubleshooting

Download diagnostics from the integration's page first. Passwords, tokens and the
credentials embedded in camera RTSP URLs are stripped out, so it is safe to attach to an
issue.

| Symptom                        | Likely cause                                                     |
| ------------------------------ | ---------------------------------------------------------------- |
| Motion never turns on          | The monitor's Analysing is `None`                                |
| Motion takes a few seconds     | Normal without MQTT; set MQTT up for under a second              |
| WebRTC doesn't connect         | ZoneMinder advertises an address the browser can't reach; set `nat_ips` |
| Cameras show but do not play   | No internal URL set under Settings > System > Network            |
| Recordings in Media won't play | API v2, which doesn't serve them                                 |
| Device links go nowhere        | Set the ZoneMinder web address in the integration's options      |
| API v3 says "Invalid username or password" on a server without logins | ZoneMinder's authentication (`ZM_OPT_USE_AUTH`) is off. API v3 always needs a user: turn it on (Options > System; on by default only for new installs from ZoneMinder 1.39.41) and create one, or pick API v2 and type any username and password |

## Development

```bash
python3 -m venv venv && source venv/bin/activate
pip install -r requirements_test.txt av PyTurboJPEG ha-ffmpeg
pytest
ruff check custom_components/zoneminder tests
```

### Checking the newest Home Assistant

`pytest` runs on the Home Assistant release its test kit was built for, which can be
months old. `scripts/smoke_ha.py` starts the official container instead, sets the
integration up through its form and checks the cameras. It needs Docker and `aiohttp`,
and CI runs it on the stable release every week and on every pull request:

```bash
python scripts/smoke_ha.py --image homeassistant/home-assistant:stable
```

### Live tests

`tests/live` runs the integration against a real ZoneMinder server instead of
mocks, once per API you point it at. It is skipped unless a server is set:

```bash
export ZM_LIVE_V3_URL=http://zm.local       # zm-api (API v3), and/or
export ZM_LIVE_V2_URL=http://zm.local/zm    # the built-in API v2
export ZM_LIVE_USER=admin ZM_LIVE_PASSWORD=secret
pytest tests/live
```

Optional: `ZM_LIVE_MONITOR` (id or name of the monitor to use),
`ZM_LIVE_RESTRICTED_USER`/`ZM_LIVE_RESTRICTED_PASSWORD` (a user without System
access), `ZM_LIVE_TIMEZONE` (the server's, default UTC). By default the tests
only read. `ZM_LIVE_WRITE=1` adds the ones that change modes, trigger an
alarm, send PTZ stop and switch run states; each puts back what it changed,
but use a server you can test on. What each test checks is in
`tests/live/test_live.py`.

See [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) for the local ZoneMinder and MQTT setup,
and [CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request. Contributions
need a signed [Contributor License Agreement](CLA.md).

## License

Apache-2.0. See [LICENSE](LICENSE).

[hacs]: https://github.com/hacs/integration
[hacs-badge]: https://img.shields.io/badge/HACS-Custom-41BDF5.svg
[validate-workflow]: https://github.com/SteveGilvarry/zm-homeassistant/actions/workflows/validate.yaml
[validate-badge]: https://github.com/SteveGilvarry/zm-homeassistant/actions/workflows/validate.yaml/badge.svg
[test-workflow]: https://github.com/SteveGilvarry/zm-homeassistant/actions/workflows/test.yaml
[test-badge]: https://github.com/SteveGilvarry/zm-homeassistant/actions/workflows/test.yaml/badge.svg
[license]: LICENSE
[license-badge]: https://img.shields.io/badge/License-Apache%202.0-blue.svg
