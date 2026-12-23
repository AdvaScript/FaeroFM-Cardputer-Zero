<div align="center">
  <img src="docs/faero.png" width="340" alt="FaeroFM">
  <h1>FaeroFM for Cardputer Zero</h1>
  <p><strong>Old hits. Good memories. 320 × 170 pixels.</strong></p>
  <p>
    <a href="https://github.com/AdvaScript/FaeroFM-Cardputer-Zero/releases/latest/download/faerofm_1.3.0_arm64.deb"><strong>Download for arm64</strong></a> &nbsp; · &nbsp;
    <a href="https://raw.githubusercontent.com/AdvaScript/FaeroFM-Cardputer-Zero/main/docs/hardware.mp4">Watch the 32-second demo with sound</a> &nbsp; · &nbsp;
    <a href="docs/guide.uk.md">Українська</a> &nbsp; · &nbsp;
    <a href="docs/guide.ru.md">Русский</a>
  </p>
  <a href="https://raw.githubusercontent.com/AdvaScript/FaeroFM-Cardputer-Zero/main/docs/hardware.mp4"><img src="docs/demo.gif" width="560" alt="Launching FaeroFM and browsing its menus on a physical M5Stack Cardputer Zero"></a>
  <p><sub>Filmed on a real M5Stack Cardputer Zero. The preview is silent.</sub></p>
</div>

Press <kbd>Space</kbd> to tune in to [FaeroFM](https://fm.faero.top). Missed the name of the last song? Press <kbd>H</kbd>. Want to hear it again? Find it in the catalog and send a request to the station.

This unofficial player runs directly on the Linux Cardputer Zero. It uses the built-in keyboard, speaker and display. No browser or desktop session required.

## On air and on the nightstand

| Live radio | NAOD · Not Always On Display |
|:--:|:--:|
| ![Player with Lady Gaga's Paparazzi and album art](screenshots/player.png) | ![Dimmed clock with album art and battery](screenshots/naod.png) |
| Cover art, track ratings and volume | Clock, artist and battery at a glance |
| **Recently played** | **Search the catalog** |
| ![Recent tracks](screenshots/history.png) | ![Search results for Moby](screenshots/list.png) |
| **Weekly chart** | **Request queue** |
| ![Top songs this week](screenshots/top.png) | ![Songs waiting to play](screenshots/queue.png) |

Leave the player on its main screen while charging. After a minute, NAOD dims the backlight and moves the artwork slightly each minute. Press any key to wake it. In **Settings → NAOD**, choose the delay, brightness and visible details, or let it run on battery too.

<details>
<summary><strong>Explore the menus, language picker and settings</strong></summary>

| English · Українська · Русский | Main menu |
|:--:|:--:|
| ![Language selection](screenshots/language.png) | ![Menu](screenshots/menu.png) |
| ![Player in Ukrainian](screenshots/uk.png) | ![Search input](screenshots/search.png) |
| ![Player settings](screenshots/settings.png) | ![NAOD preferences](screenshots/standby.png) |
| ![About FaeroFM](screenshots/about.png) | [Browse the native 320 × 170 screenshots](screenshots) |

These frames were rendered on the Zero using the installed app and live station data. The video above shows the physical device in use.
</details>

## Install

Use a **Cardputer Zero running Debian arm64 and APPLaunch**. The original ESP32 Cardputer and Cardputer ADV cannot run this package. Tested on Debian 13 with APPLaunch 0.6.111.

Download the [Debian package](https://github.com/AdvaScript/FaeroFM-Cardputer-Zero/releases/download/v1.3.0/faerofm_1.3.0_arm64.deb), copy it to the Zero and run this command in the same directory on the device.

```sh
sudo apt install ./faerofm_1.3.0_arm64.deb
```

Connect to Wi-Fi, open **FaeroFM** in APPLaunch and choose a language with <kbd>F</kbd> / <kbd>X</kbd> and <kbd>Enter</kbd>. Your choice is saved. Playback stays off until you press Space.

## Keep your hands on the keyboard

| Key | Action |
|---|---|
| <kbd>Space</kbd> | Start or stop the live stream on the player screen |
| <kbd>Z</kbd> / <kbd>C</kbd> | Turn the radio down or up |
| <kbd>V</kbd> | Open system volume. Enter applies it to all apps, Esc cancels |
| <kbd>H</kbd> / <kbd>Q</kbd> | Show recent songs or the request queue |
| <kbd>S</kbd> | Search by title or artist. Tab cycles English, Ukrainian and Russian input |
| <kbd>M</kbd> | Open the menu for the chart, ratings, settings and help |
| <kbd>F</kbd> / <kbd>X</kbd> | Move up or down |
| <kbd>Enter</kbd> | Select an item or confirm a request or rating |
| <kbd>Esc</kbd> | Go back. On the player screen, close the app and stop audio |

> **Hearing very little?** Check the system level at the top of the screen. At 10%, the mixer can attenuate audio by 60 dB. Raise the volume gradually. When you reach the system limit, pressing C opens a confirmation dialog.

## Network and availability

The client reads [FaeroFM's API](https://fm.faero.top/apidocs) for track details, artwork, history and charts. Audio comes from [potok.faero.top](https://potok.faero.top/). Requests and ratings go to the station after confirmation.

At launch and every 15 minutes, the client contacts [Cloudflare Trace](https://www.cloudflare.com/cdn-cgi/trace) to determine the country of the public IP. It does not save the IP address. A failed check pauses access until a successful retry. VPN routing can affect the result.

The developer restricts access in **BY, BF, BI, CU, ER, IR, KP, ML, NE, NI, RU and SD**, based on [the vote on UN resolution ES-11/10](https://digitallibrary.un.org/record/4103179). This policy belongs to the client.

Preferences live in `~/.config/faerofm/settings.json`. There is no background service. To uninstall, run `sudo apt remove faerofm`.

## Build and test

Build on Linux with `dpkg-deb`. The package contains Python source and targets the Zero's arm64 image.

```sh
git clone https://github.com/AdvaScript/FaeroFM-Cardputer-Zero.git
cd FaeroFM-Cardputer-Zero
./build.sh
```

For checks, install Python 3.11+, Pillow 10+, NumPy, curl and mpg123. Run `python3 test.py` followed by `python3 features.py` for the interface, then `python3 probe.py` for a live MP3 decode into memory. The checks require network access and never open the speaker. The device runtime also uses evdev, RGB565 framebuffer output and PulseAudio-compatible audio.

## Commercial use and source code

**Commercial use is permitted under the [GNU AGPL v3.0 only](LICENSE).** You may sell copies, but you may not distribute this covered code or a modified version under proprietary terms that deny recipients their AGPL rights.

If you distribute a modified version, license the covered work under the AGPL. When distributing binaries, provide the Corresponding Source to recipients using a method permitted by section 6. If you modify the program and your version supports remote interaction over a network, prominently offer those users free access to its Corresponding Source under section 13.

This summary adds no restrictions to the license.

## Credits

**[AdvaScriptCC](https://github.com/AdvaScript)** built the Cardputer Zero client with help from **Codex**. **[madebydimas](https://github.com/MadebyDimas/FaeroFM)** created the station and web player. The [iOS 6 client](https://github.com/tweedlexdev/FaeroFM-iOS6) was another reference for bringing the station to small screens.

[AGPL-3.0-only](LICENSE) · [Artwork, font and media credits](LICENSING.md) · [Report an issue](https://github.com/AdvaScript/FaeroFM-Cardputer-Zero/issues)
