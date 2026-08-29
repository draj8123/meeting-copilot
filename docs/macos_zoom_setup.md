# Capturing Both Sides of a Call on macOS

By default the Meeting Copilot records only your physical microphone — your voice, but not the remote participants. This guide shows how to route Zoom, Microsoft Teams, and Google Meet audio through a virtual device so both sides are transcribed together.

---

## How it works

macOS has no built-in way to loop back application audio into a microphone input. **BlackHole** is a free, open-source virtual audio driver that creates a loopback channel. Combined with macOS's **Aggregate Device**, you can merge BlackHole (Zoom's output) with your real microphone into a single stereo input that the copilot reads.

```
Your mic ──────────────────────────────┐
                                        ├── Aggregate Device ──▶ Meeting Copilot
Zoom / Teams audio ── BlackHole ────────┘
                              │
                              └─▶ Multi-Output Device ──▶ Your speakers / headphones
```

---

## Step 1 — Install BlackHole

```bash
brew install blackhole-2ch
```

> If you do not have Homebrew: https://brew.sh

After installation, open **System Settings → Sound** and confirm **BlackHole 2ch** appears in the list of input devices. A restart is not required.

---

## Step 2 — Create the Multi-Output Device (speaker pass-through)

Without this device, routing audio to BlackHole will silence your speakers.

1. Open **Audio MIDI Setup** (`/Applications/Utilities/Audio MIDI Setup.app`).
2. Click **+** at the bottom-left and choose **Create Multi-Output Device**.
3. In the right panel, check both:
   - Your speakers or headphones (e.g. **MacBook Pro Speakers** or **Headphones**)
   - **BlackHole 2ch**
4. Check **Drift Correction** next to BlackHole 2ch.
5. Right-click the new device, choose **Use This Device For Sound Output**.

> You can rename it (e.g. "Meeting Output") by double-clicking the name.

---

## Step 3 — Create the Aggregate Device (microphone + loopback)

1. In Audio MIDI Setup, click **+** again and choose **Create Aggregate Device**.
2. In the right panel, check both:
   - **BlackHole 2ch** — this carries the remote participants' audio
   - Your real microphone (e.g. **Built-in Microphone** or your USB/Bluetooth mic)
3. Check **Drift Correction** next to BlackHole 2ch.
4. Note the device index shown in the **Clock Source** dropdown — you will need it for the copilot.
5. Rename the device **Aggregate Device** (the copilot's `--auto-device` flag looks for this exact name).

---

## Step 4 — Configure Zoom

1. Open Zoom → **Settings** → **Audio**.
2. **Speaker**: set to the **Multi-Output Device** you created in Step 2.
3. **Microphone**: leave this as your real microphone — Zoom still sends your voice to participants normally.

> Zoom's speaker output now flows into BlackHole, which feeds into the Aggregate Device. Your speakers continue working via the Multi-Output Device pass-through.

---

## Step 5 — Configure Microsoft Teams

1. Open Teams → **Settings** → **Devices**.
2. **Speaker**: set to **Multi-Output Device**.
3. **Microphone**: leave as your real microphone.

---

## Step 6 — Configure Google Meet

Google Meet runs in the browser and uses the macOS system default output device.

1. In **System Settings → Sound → Output**, confirm the default is your **Multi-Output Device**.
2. Alternatively, in Chrome/Safari — click the **lock icon** in the address bar → **Site settings** → **Sound** and select **Multi-Output Device**.
3. Your microphone setting in Meet does not need to change.

---

## Step 7 — Launch the Meeting Copilot

### Automatic device selection (recommended)

```bash
python run_copilot.py --auto-device
```

The copilot will scan your devices and select the Aggregate Device automatically. The startup output will confirm:

```
Listening on: [2] Aggregate Device

  ✓  Your microphone
  ✓  Zoom / Teams / Meet participants (both sides captured)
```

### Manual device selection

If you prefer to specify the device explicitly, first run the copilot with no arguments to see the device list:

```bash
python run_copilot.py
```

Find the index of **Aggregate Device** in the table, then:

```bash
python run_copilot.py --device 2
```

(Replace `2` with the actual index from the table.)

---

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| Remote voices not transcribed | BlackHole not selected as Zoom speaker | Set Zoom speaker to Multi-Output Device |
| Speakers silent during call | Multi-Output Device missing real speakers | Add your speakers to the Multi-Output Device |
| `--auto-device` picks wrong device | Aggregate Device not named correctly | Rename to exactly `Aggregate Device` in Audio MIDI Setup |
| Echo heard by remote participants | Aggregate Device used as mic in Zoom | Set Zoom mic to your physical mic, not Aggregate Device |
| Audio sounds choppy | Clock source mismatch | Set Aggregate Device clock source to your physical mic |

---

## Quick-start checklist

- [ ] BlackHole 2ch installed (`brew install blackhole-2ch`)
- [ ] Multi-Output Device created with your speakers + BlackHole 2ch
- [ ] Aggregate Device created with BlackHole 2ch + your microphone
- [ ] Aggregate Device named exactly `Aggregate Device`
- [ ] Zoom / Teams speaker set to Multi-Output Device
- [ ] Copilot launched with `--auto-device` and shows both ✓ lines
