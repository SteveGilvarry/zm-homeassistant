# ZoneMinder

> [!WARNING]
> **This is a pre-release for testing.** Expect bugs and breaking changes, and don't rely
> on it for security or alerts yet.
>
> New installs currently fail because aiozoneminder isn't available on PyPI
> ([#30](https://github.com/SteveGilvarry/zm-homeassistant/issues/30)).
>
> Most development is on [zm-api](https://github.com/SteveGilvarry/zm-api) (API v3), which
> needs ZoneMinder 1.39, the development series. ZoneMinder's built-in API v2 also works,
> with fewer features.
>
> ZoneMinder 1.38 is the current stable release. 1.36 is likely to become unsupported soon
> as the project works toward 1.40.

Live cameras, browsable recordings, real-time motion and monitor controls for
[ZoneMinder](https://zoneminder.com/), configured entirely from the Home Assistant UI.

## Highlights

- One camera entity per monitor, streamed through Home Assistant so it works in stock
  cards
- Recordings under **Media > ZoneMinder**, by camera and day, with thumbnails
- Sub-second motion over MQTT, that does not fire on continuous recording
- Capturing, analysing and recording selects matching ZoneMinder 1.37+
- Storage, event counts, capture rate and daemon health as sensors
- PTZ with presets, on the monitors that support it
- A motion notification blueprint

Works with the standalone [zm-api](https://github.com/SteveGilvarry/zm-api) server or
ZoneMinder's built-in API.

## After installing

Restart Home Assistant, then add the integration under
**Settings > Devices & Services**. You will need the server URL, a username and a
password. Set an internal Home Assistant URL under **Settings > System > Network** first,
otherwise live video cannot be proxied.

See the [README](https://github.com/SteveGilvarry/zm-homeassistant) for the MQTT and streaming
setup.
