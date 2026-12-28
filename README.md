# Neon VR Recorder

Preview Neon gaze's signal overlaid on a real-time VR video stream. You can correct the
gaze position via an offset correction routine and export the scene video & calibration
data for playback in Neon Player.

## Install

Run the following commands from the repository root:

```sh
git clone https://github.com/pupil-labs/neon-vr-recorder.git
cd neon-vr-recorder
python -m pip install -r requirements.txt
```

## Connect the headset

Power on the VR headset, enable Developer Mode (e.g., see
[here](https://developers.meta.com/vr/documentation/native/android/mobile-device-setup/#enable-developer-mode)
for Meta's Quest 3 headset), connect it to your VR PC via USB, and authorize USB debugging.
Make sure to keep the headset awake.

If you plan on using a wired connection, you can now proceed to the "Record" section
below.

Otherwise, for **wireless streaming**, proceed with the following commands, replacing
`HEADSET_IP` in the last command with the headset's Wi-Fi address from the second
command (i.e., the `adb shell ip addr` command).

```sh
adb tcpip 5555
adb shell ip addr show wlan0
adb connect HEADSET_IP:5555
```

Once ADB connects, you can unplug the USB cable, if not needed.

## Record

Open the Neon Companion app and connect the Companion device to the same network as the
PC. The recorder program discovers Neon automatically and can be started as:

```sh
python record.py --record
```

The `--record` flag instructs `record.py` to start and stop recording in the Companion
app automatically. Omit it to control recordings manually. When finished, press
**Ctrl+C** in the terminal to stop the recorder and write the timing information to
`data/info.json`.

If discovery fails or you want to select a specific device, replace `COMPANION_IP` with
the IP address of your Companion device. The default port is 8080. Use `--port` with the
`--ip` argument to specify a different port.

```sh
python record.py --ip COMPANION_IP --record
```

## Applying a gaze offset correction

This repository already includes a saved correction and might already be sufficient for
your purposes.

If you wish to change it, first, instruct the wearer to look at a fixed target in the
headset. When the gaze marker is visible in the live preview on the PC, press **O** to
start offset correction mode. The correction window will freeze the frame while
recording continues. The gray circle marks the current gaze estimate, including any
saved correction. The red circle starts at this position.

| Window       | Key                           | Action                                                    |
|--------------|-------------------------------|-----------------------------------------------------------|
| Live preview | **O**                         | Open the correction window                                |
| Live preview | **R**                         | Reset the offset to zero and save immediately             |
| Correction   | **W** / **A** / **S** / **D** | Move the red circle up, left, down, or right by one pixel |
| Correction   | **Enter**                     | Apply the correction and save it                          |
| Correction   | **Esc**                       | Discard the adjustment                                    |

Move the red circle onto the target and press **Enter**. The recorder saves the
correction in `export/gaze_remap_calibration.bin` and loads it on the next launch. The
**Enter** and **R** keys overwrite this file, so if you expect to change it regularly,
keep a copy with each recording.

Press **R** before preparing a new setup, if you want to start over.

## Export for Neon Player

First, make a backup of the original recording, if necessary, because the exported scene
files have the same names as files in the recording folder.

Then, with the headset connected over USB, run `export.py` before starting another
recording.

```sh
python export.py
```

Copy the following files from the `export/` folder into a working copy of the
corresponding Neon recording folder.

- `Neon Scene Camera v1 ps1.mp4`
- `Neon Scene Camera v1 ps1.time`
- `gaze_remap_calibration.bin`

Then, you can load the Neon VR recording into Neon Player. Currently, you need to use
this [fork/branch of Neon
Player](https://github.com/JurajVincur/neon-player/tree/neon-vr-recorder-offset). These
changes will eventually be integrated into mainline Neon Player. It uses the
`gaze_remap_calibration.bin` file, which stores the headset transform, camera matrix,
horizontal & vertical offsets as fractions of frame width and height, and the remap
distance in meters.

The default remap distance is **1.5 m**. To change it, edit `self.remap_distance` in
`Headset.__init__` in [devices.py](devices.py). Set it to `0.0` for rotation-only
correction. If you have changed the remap distance, then restart neon-vr-recorder and
re-apply the correction with **Enter** to write the new distance for Neon Player.
