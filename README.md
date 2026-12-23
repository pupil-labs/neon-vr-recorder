# Neon VR Recorder

Preview Neon gaze on the VR headset video, correct the gaze position, and export the scene video and calibration for Neon Player.

## Install

```sh
git clone https://github.com/pupil-labs/neon-vr-recorder.git
cd neon-vr-recorder
python -m pip install -r requirements.txt
```

Run all commands from the repository root.

## Connect the headset

Power on the VR headset, enable Developer Mode, connect it to the PC over USB, and authorize USB debugging. Keep the headset awake.

For **wireless ADB**, start with USB connected. Replace `HEADSET_IP` in the last command with the headset's Wi-Fi address from the second command. Once ADB connects, unplug the USB cable.

```sh
adb tcpip 5555
adb shell ip addr show wlan0
adb connect HEADSET_IP:5555
```

## Record

Open the Neon Companion app and connect the PC and Companion device to the same network. The recorder discovers Neon automatically.

```sh
python record.py --record
```

If discovery fails or you want to select a specific device, replace `COMPANION_IP` with the IP address of the device running Companion. The default port is 8080. Use `--port` with `--ip` to specify a different port.

```sh
python record.py --ip COMPANION_IP --record
```

Use `--record` to start and stop recording in Companion automatically. Omit it to control Companion recording manually. Press **Ctrl+C** in the terminal to stop the recorder and write the timing information to `data/info.json`.

## Correct the gaze offset

Look at a fixed target in the headset. When the gaze marker is visible, press **O** in the live preview. The correction window freezes the frame while recording continues. The gray circle marks the current gaze estimate, including any saved correction. The red circle starts at the same position.

| Window | Key | Action |
| --- | --- | --- |
| Live preview | **O** | Open the correction window |
| Live preview | **R** | Reset the offset to zero and save immediately |
| Correction | **W** / **A** / **S** / **D** | Move the red circle up, left, down, or right by one pixel |
| Correction | **Enter** | Apply the correction and save it |
| Correction | **Esc** | Discard the adjustment |

Move the red circle onto the target and press **Enter**. The recorder saves the correction in `export/gaze_remap_calibration.bin` and loads it on the next launch. **Enter** and **R** overwrite this file, so keep a copy with each recording.

The repository includes a saved correction. Press **R** before calibrating a new setup if you want to start from zero.

## Export for Neon Player

With the headset connected over ADB, run the export before starting another recording.

```sh
python export.py
```

Copy the following files from `export/` into a working copy of the corresponding Neon recording folder. Keep the original recording intact because the scene files have the same names.

- `Neon Scene Camera v1 ps1.mp4`
- `Neon Scene Camera v1 ps1.time`
- `gaze_remap_calibration.bin`

Use a Neon Player build that reads the 224-byte calibration file. It stores the headset transform, camera matrix, horizontal and vertical offsets as fractions of frame width and height, and the remap distance in metres. If your calibration predates the distance field, redo the correction and press **Enter** before copying the file.

The default remap distance is **1.5 m**. To change it, edit `self.remap_distance` in `Headset.__init__` in [devices.py](devices.py). Set it to `0.0` for rotation-only projection. Restart the recorder and apply the correction again with **Enter** to write the new distance for Player.
