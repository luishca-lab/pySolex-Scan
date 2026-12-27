# pySolex-Scan
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25459979.svg)](https://doi.org/10.5281/zenodo.25459979)

**English** · [Português](README.pt-BR.md)

<img src="pySolex_Scan.png" width="128" alt="pySolex-Scan icon">

Automatic scanning for the **Sol'Ex** spectroheliograph, as a script for **SharpCap** (IronPython), designed for
mounts with **fixed speeds**, such as **OnStep**.

The program window is available in **English, Portuguese, French and Italian** (language selector in the window).

There are two versions:

| File | For whom |
|---|---|
| `pySolex_Scan.py` (v1.5.0) | You capture with **SharpCap Pro**: the script controls the camera **and** the mount |
| `pySolex_Scan_standalone.py` (v1.4.1) | You capture with **another program** (FireCapture, ASICap, SharpCap without scripting…): it controls only the **mount** (ASCOM) and checks the recorded SER files |

## What it does (SharpCap version)

| Function | Description |
|---|---|
| **1) Plan** | Measures the real frame rate and, the first time, crosses the Sun once in each direction to **measure the real speed of the mount**. It then chooses the right command for each direction and sets the SharpCap frame-rate limit |
| **2) Scan RA+ / RA−** | Leaves the disc without recording, records the whole disc and **stops by itself** when the Sun has left the slit. **RA+ = with** the Sun's apparent motion, **RA− = against** it |
| **Sequence** | N automatic scans: **alternating** direction, **always with** or **always against** the apparent motion (in the one-direction modes the mount goes back without recording) |
| **Center in the frame (Dec)** | Optional: before Plan, Scan or Start, moves the mount in Dec until the solar band is in the middle of the image |
| **Arrows** | Center the Sun (N/S/E/W) at a configurable speed |
| **STOP** | Stops the mount and the recording |

The start and the end of the disc are found from the **live image brightness**, not from a calculated time, so the
whole Sun is recorded even if the real mount speed differs from the commanded one.

Solar ephemerides (apparent diameter, declination, P angle and B0) are calculated internally (Meeus).

## Requirements
- SharpCap 4.x **Pro** (scripting)
- Mount connected to SharpCap (ASCOM)
- Monochrome camera supported by SharpCap

Tested with one setup: OnStep mount (through ASCOM Device Hub) and QHY183M camera. Reports from other mounts and
cameras are very welcome: please open an [issue](https://github.com/luishca-lab/pySolex-Scan/issues).

## Installation
1. Download `pySolex_Scan.py` (the icon is embedded; `pySolex_Scan.ico` is optional, for shortcuts).
2. In SharpCap: **Scripting → Run Script…** and select the file.
3. Click the **pySolex-Scan** button that appears in the SharpCap toolbar.
   To load it every time: **File → SharpCap Settings → Startup Scripts**.

## Quick start (SharpCap version)

> **Safety:** the program moves the telescope. Stay next to the mount, close to the **STOP** button, the first time.
> Never look at the Sun through the telescope or an unfiltered guide scope.

1. Focus and align the Sol'Ex first (for example with [pySolex-Foccus](https://github.com/luishca-lab/pySolex-Foccus)),
   then close the other script.
2. Set the ROI on the spectrum with the line in the center, and turn tracking on.
3. Check the telescope focal length and the other values in the window.
4. **Center the Sun on the slit** with the arrows. To center it along the slit automatically, check
   **Center in the frame (Dec) at start**.
5. Click **1) Plan** and wait 1 to 2 minutes: the mount crosses the Sun in both directions without recording.
6. Click **2) Scan RA+** (or RA−). The mount first leaves the disc, so it is normal that it starts by moving the
   opposite way. Then it records.
7. For several scans, choose the sequence mode and the number of scans, and click **Start**.
8. Process the SER files with JSol'Ex or INTI.

**Tips**
- After changing the exposure or the ROI, click **Plan** again (it takes about 3 s).
- Below about 40 frames/s, use a shorter exposure and a higher gain.
- Record to a folder **outside** cloud services (OneDrive etc.), which can cause gaps in the recording.
- Thick clouds during a scan can be mistaken for the edge of the Sun.

### Centering in the frame with Dec
The program finds the two ends of the solar band in the live image and moves Dec until the band is centered (within
about 1.5 % of the image width). It learns the direction of the Dec axis: if the band goes the wrong way, it reverses.
At least **one end** of the band must be visible. In a sequence, the centering is done only once, at the beginning.
This function is new in v1.5.0 and is off by default.

## Stand-alone version

<img src="standalone_window.png" width="600" alt="pySolex-Scan stand-alone window">

**Requirements:** Windows, Python 3.8+ (python.org), the [ASCOM Platform](https://ascom-standards.org), the ASCOM
driver of your mount and the `pywin32` package (`pip install pywin32`).

**Run it:** double-click `run_standalone.bat` (or `python pySolex_Scan_standalone.py`).
To build an `.exe` that does not need Python, run `build_exe.bat` (it uses PyInstaller; the program is created in
`dist\pySolex-Scan.exe`).

**How it works:**
1. **Choose… / Connect**: select and connect the mount with the ASCOM chooser.
2. Type the **real frame rate** of the camera (read it in your capture program, with the final ROI), the pixel size and
   the binning.
3. Set the **capture folder** and put the Sun **outside the slit**, on the side from which it will enter.
   **1) Plan**: the program chooses the fixed mount speed and tells you which **frame-rate limit** to set in your
   capture program.
4. **2) Scan**: a beep and the message **START recording** tell you when to start; when the scan ends the mount stops
   and **STOP recording** appears. The **first** scan is longer, because it is used to measure the real mount speed.
   Then click **Plan** again.
5. **Sequence**: as in the SharpCap version, with a pause between scans.
6. After each scan the program finds the newest SER file, writes the observation data in its header and **checks the
   real speed**. Any SER file can also be checked with *Check a SER…*.

This version has no access to the camera image, so its scans end after a **calculated time**, based on the measured
mount speed. It has been tested only with a simulated mount.

Settings and language are stored in `%APPDATA%\pySolex_Scan_standalone.json`. If the ASCOM driver does not accept the
exact speed, the program uses the nearest allowed one and says so in the log.

## Default parameters (editable in the window)
Telescope focal length 500 mm, collimator 80 mm, camera lens 125 mm, fixed speeds 0.25 · 0.5 · 1 · 2 · 4 · 8 ×, return
speed 8 ×, margin of 8 % of the solar diameter at the end of the scan (15 % in the stand-alone version).
The slit width is read from the *Instrument* field ("slit 7 um"); the scan step is up to half the slit width.

## Changelog
**v1.5.0** (SharpCap version)
- New option: center the Sun in the frame with Dec before Plan, Scan or Start.
- README in English.

**v1.4.1** – fixes scans that stopped before the end of the disc
- The real mount speed is now **measured**; the *+1×* option, which was wrong, has been removed.
- Recording ends from the **live brightness**, not after a calculated time (SharpCap version).
- Short camera pauses no longer interrupt the scan.
- Scan step of up to half the slit width (before: always 1 pixel, which required speeds that were too slow).
- Stand-alone version: learns the real speed from the recorded SER files; the speed check, which read 11–15 % too high,
  has been corrected.

**v1.2.1** – first public version. Not recommended: it can record only part of the disc.

## Authors
© 2026 **Prof. Dr. Luis Humberto C. Andrade** and **Sandro Marcio Lima** — Optical and Photothermal Spectroscopy Group
(GEOF), State University of Mato Grosso do Sul (UEMS), Dourados-MS, Brazil.

Developed with the assistance of the artificial intelligence **Claude (Anthropic)**.

MIT License (see `LICENSE`).

## How to cite
Andrade, L. H. C.; Lima, S. M. *pySolex-Scan: automatic scan for the Sol'Ex spectroheliograph* (v1.5.0). Zenodo, 2026.
https://doi.org/10.5281/zenodo.25459979

---
**Français :** pySolex-Scan est un script SharpCap qui automatise les balayages du spectrohéliographe Sol'Ex pour les
montures à vitesses fixes (p. ex. OnStep). Il mesure la vitesse réelle de la monture et enregistre le disque entier.
Interface en français.

**Italiano:** pySolex-Scan è uno script per SharpCap che automatizza le scansioni dello spettroeliografo Sol'Ex per
montature a velocità fisse (es. OnStep). Misura la velocità reale della montatura e registra l'intero disco.
Interfaccia in italiano.

**⬇ Download / Télécharger / Baixar / Scarica:** open [pySolex_Scan.py](https://github.com/luishca-lab/pySolex-Scan/blob/main/pySolex_Scan.py) and click the **Download raw file** icon (down arrow, top right).
