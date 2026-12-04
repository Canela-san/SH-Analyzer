v1.1.4 makes the application look the same on Windows and on Linux, and sharp at any screen scale, and brings back-to-default and data cleanup:

- **The same size on Windows:** on the same screen, the interface has the size it has on Linux (Windows enlarges one step more, 125 % on a 15" laptop, and everything came out 25 % larger). If you prefer the Windows scale, turn on **Follow the Windows scale**, in Settings → Appearance;
- **sharp at any scale:** the icons and the logo are drawn at the screen's scale (125 %, 150 %, 300 %), no longer stretched from a smaller drawing, which blurred;
- **no windows flashing at startup:** on Windows, small windows opened and closed while the loading screen was showing; they no longer do;
- **Figures before the first figure:** the page says the next step, with its button (plot in Analysis, or the new figure once there is a graph), and the properties stay greyed out until the figure exists, instead of looking stuck;
- **back to default:** in Settings, a changed option gets a button beside it that returns it to default; and the new **Reset** page brings the factory settings (every option at once; the projects, the recent files, your units, the styles and the known boards stay);
- **delete the application's data:** also in Reset, to uninstall without leftovers or reinstall from scratch: it deletes the settings, the cache, the log, the automatic recovery, the board's SSH key and its passwords (the projects and the captures stay);
- **the arrow keys on both axes:** ↑ and ↓ move the Y in the time and spectrum views (they did nothing before), and the step was halved: 5 % of the range (Ctrl: 10 %; Shift: 50 %).

v1.1.3 makes the Settings clearer and fixes the spectrum of a filtered signal:

- **The Settings redesigned:** the options in cards, with the explanation of each one beside it, and pages that scroll (nothing is squeezed or cut off anymore, like the Contrast row); a switch instead of the check boxes;
- **the spectrum of a filtered signal:** an isolated point at the first bin after 0 Hz (at 190 mHz in the FFT, at 100 Hz in Welch), ~100 dB above the rest after a band-pass, no longer shows up;
- **the loading screen:** without the outline the system drew around it (the active window's), Spectrum as the default and the Random option, a different style at each startup.
- **the new version always in sight:** besides the notice in the corner, a yellow button with the new version stays in the top bar, next to the notebook, until it is installed; clicking it shows the notice again.

v1.1.2 brings the loading screen and typed axis limits, and fixes the edges of the probe correction:

- **The loading screen:** an animation while the application loads, and the window appears ready, without the seconds when nothing responded. Three styles (Cycle, Spectrum and Lissajous), chosen in Settings → Appearance, next to the theme, with **View** for each one; None goes back to how it was;
- **typed limits:** double-clicking the numbers of any axis opens two fields at its ends, to write where it starts and ends (from 100 Hz to 900 Hz, for example);
- **the probe correction at the edges:** the first and last points of the capture came out with absurd values (1.4 kV on a voltage of 180 V peak), and their neighbors too; now they come out right;
- **the spectrum starts above 0 Hz:** the first point no longer drops to −240 dB;
- **the probe band in the spectrum** can be hidden, in Show (the eye), to see its edges.

v1.1.1 fixes what showed up in v1.1.0:

- **Exporting figures** to SVG, PDF, EPS and PGF in the installed application (only PNG and TIFF worked);
- **the figure properties**, which were cut off in the side panel: everything fits, and nothing scrolls sideways;
- **"Release notes"** on the About page, which opened a page that does not exist;
- a trace's new unit on the axis, even while the capture is still loading, and the report of a capture that left the disk.

v1.1 brings SH-Analyzer in English, installers for macOS and for the other Linux distributions, and cleaner views that work the same way.

- **In English:** the whole interface and the guide, chosen in Settings → Appearance → Language (the system's is the default; it applies on reopening). Without a chosen decimal separator, English uses the point.
- **On more systems:**
  - **macOS** (Apple Silicon and Intel): the `.dmg` to drag into Applications, and a double-click on a `.shproj` opens the project;
  - **Fedora, Arch, openSUSE and the other distributions:** the AppImage, which runs without installing;
  - **Windows:** the installer with a bootloader we compile ourselves, the kind that least triggers antivirus programs.
- **The views, all alike:**
  - the same bar in all of them, icons only (names beside them are an option: right-click the bar);
  - Values, Grid, Fit all, Zoom back and Box zoom in every graph; the arrow keys and + and − move and zoom any of them;
  - the reading grid in two steps (G: the horizontal lines, then the vertical ones), saved in the project and carried to the figure;
  - the scale per division in Measurements, like an oscilloscope's ("1 ms/div · 100 V/div");
  - harmonics that show: turned on in Show, the view goes to the 50th, with each one's order.
- **The graphs:** the trace no longer disappears after a few zooms; a reopened project comes back with the Y of each band; Ctrl+Shift+F5 redraws all of them and Ctrl+Alt+Shift+G records their state, if one draws wrong.
- **Figures:** the magnifier with Ctrl and dragging on the data (the stretch becomes the inset), the double-click that brings the limits back, the recipes (time and spectrum; the open views in a grid), the curve's quick menu in the legend, the page shortcuts and the Bode with error bars.
- **And more:** "Report a problem…" (Ctrl+K) gathers what helps understand an error in a `.zip` (without the captures or the project); the crosshair linked between time and the maps; quality indices 2.2 times faster; the board's ADC profile, ready for the AD7606C.

Projects stay in format 9, the one from v1.0.

SH-Analyzer is distributed under the **PolyForm Noncommercial 1.0.0**.
