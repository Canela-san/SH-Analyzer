v1.5.0 is the one with the studio: the Figures area was rebuilt, and now a paper, a slide, a poster or a banner is put together with the mouse, on the page itself:

- **the page moves with your hand:** drag a text, a shape or, on the free page, a graph, and it moves right away, at ~3 ms per frame on a sheet with 30 objects. The handles stretch and rotate, and releasing is one Ctrl+Z step;
- **fourteen types of object:** text, equation, line, arrow, polyline, rectangle, ellipse, polygon, brace, callout, reference number, image, legend and QR code, with shadow, gradient, rounded corners and transparency;
- **the insert panel:** the views, the shapes, the templates and the images on the left, with a search. Drag onto the page, or click and draw on it. The tools also have letters: T text, S arrow, R rectangle...;
- **one click, the right edits:** click a curve, an axis, the legend, a text or an image, and a bar next to it shows only what changes that: the color of the curve, the fill under it, the log scale, the order of the legend;
- **aligning without a ruler:** the guides show up when an edge or the middle lines up with another object, and when the gaps become equal. With several selected, the bar aligns, distributes and matches them. The guides also work when dragging a drawing in the Analysis;
- **a page of any size:** in mm, cm, inches or pixels, with sheets from A4 to A0, a 90 × 120 cm banner, the background color or image, the margins and the bleed for the print shop;
- **the layers:** a list to change the order, hide, lock and name each item, with groups and copy and paste between figures;
- **the new figure ready to publish:** + brings three cycles of the mains and the Welch spectrum, with the titles and the units;
- **the screen same as the file:** the drawing on the page and the PDF, the SVG or the PNG come from the same place, and a test compares the two;
- **old projects still open:** the notes and the arrows of a figure become objects, always in front of the graphs. Only a project that uses the free page or the new objects moves to a format that v1.4.9 does not open;
- **the spectrum without light streaks:** with "Values" on, the band under the curve no longer gets lighter where the mouse passes. And copying a banner no longer stops the screen.

v1.4.9 is the one with the graphs: the magnet that finds the zeros and peaks of the wave, the appearance of each trace and eight new loading screens:

- **the magnet (F3):** the cursors and the drawings snap to the zeros and peaks of the fundamental, not to the crossings of the switching ripple. One cycle measured this way on the example is off by less than 1 mHz: by eye, it was off by 0.34 Hz. The footer chooses what it catches (the angles of the wave, the samples, the spectrum peaks, the ends and centers of the other drawings...), and Ctrl inverts it during a gesture;
- **the angle steps (F10):** lines and arrows stop every 15 degrees, or at the step you want, with the angle next to the mouse; and rectangles, ellipses, texts and markers now rotate;
- **C1 and C2 over N cycles:** the small arrow of the cursors puts them 1, 2, 5, 10 or 12 whole mains cycles apart, and the Measurements give the frequency with its uncertainty and the phase between the traces;
- **the appearance of each trace:** the width, the dashes, the opacity, the markers, the steps, the stems, the area down to zero, the envelope, another color above a limit, the outline and the name at the end of the curve. The figures, the publication packages and the PGFPlots output look the same as the screen;
- **the bar on the curve:** a click on a trace opens, next to it, what is used the most: the color, the width, the line style, the drawing and the opacity;
- **more colors:** three palettes (one of them color-blind safe), the recent ones, the code and an eyedropper;
- **the whole capture without the false modulation:** from afar, a constant sine seemed to rise and fall. Now a light band behind the trace shows the minimum and the maximum of the whole cycle;
- **the right color on scaled screens:** at 150 % and 200 %, the traces in the Analysis came out at half their color, and the sample points were too small;
- **smoother on a 4K screen:** dragging the whole capture, with two traces at 200 %, went from 20 to under 16 ms per frame;
- **eleven loading screens:** Phasors, Waterfall, Relief, PWM, Three-phase, Phosphor, Harmonics and Circuit traces join the three from before. In the Settings, each thumbnail moves under the mouse, and Random draws only among the ticked ones.

v1.4.8 is the one with the fixes: the numbers that came out wrong, the loading screen, the caches from one version to the next and laptop screens:

- **the Instrument with the right frequency:** with switching ripple on top of the signal, it showed 59.945 Hz on a 60.0055 Hz grid. The frequency now comes from all the triggers on screen together, and the RMS and the mean, from whole cycles: before, the RMS changed by up to 6 % with the time scale;
- **power only where there is power:** the XY calculated a "power" even for a current with itself. It now opens with the voltage on one axis and the current on the other, and says why it does not calculate when one of the two is missing;
- **the spectrum peaks at the right level:** a tone between two FFT lines was marked up to 2.7 dB below its value with the rectangular window, and up to 0.3 dB above it with the Hann. The mark now uses the shape of the window and gets the level and the frequency right;
- **the phase jump in the Metrics:** a continuous signal was accused of a jump of 10 samples. The card now shows only what can be measured;
- **few cycles in the harmonics:** with fewer than 5 cycles on screen, the fundamental can be off by nearly 2 %, and the view now says so;
- **the loading screen in its place:** on Pop!_OS, with COSMIC, it appeared with the active window's outline and sometimes off center. It now appears without the outline and at the center of the monitor, also when the program was closed maximized;
- **each version rebuilds its caches:** a filtered trace, the example or a demonstration made by an old version is no longer used by the new one, which deletes the leftovers the first time it opens;
- **updated while open:** if the system replaces the program while it is in use, the yellow button turns into "Reopen" and goes back to the same project. Before, the first figure after the swap gave an error;
- **the figure at the click:** the sheet appears right away, at the size of the page, and the first figure is ready in about half a second. Before, the area stayed empty for up to 3.4 s;
- **laptop screens:** at widths from 1,280 to 1,536 pixels, no panel covers another and no text is cut: the tables use the width of the text, and the buttons wrap into two rows;
- **numbers written the same way:** the minus sign, the thousands and the decimal places are the same on every screen.

v1.4.7 completes the manual: every function explained, with a picture of each, and the whole manual to print:

- **the guide (F1) explains every command:** the window's 76 commands are in the guide, each in the section of its function, and a test keeps a new command from going in without an explanation;
- **a picture of each function:** each analysis opens, in the manual, with a picture of its own screen, taken by the application when the site is published, in the light and the dark theme;
- **a tour of the window:** the window section opens with the full picture and numbers on each part, explained right below;
- **the commands and the shortcuts:** one page with all of them, each with its shortcut and a link to its explanation, and the mouse gestures;
- **problems and frequent questions:** what to do when something goes wrong, and how to report a problem;
- **the whole manual to print:** on one page, with a cover and a table of contents, and as a PDF, to read offline;
- **the bottom panel:** the guide said three tabs, and there are five: Measurements, Tasks, Warnings, Annotations and Console;
- **sharp outlines:** the yellow button of the new version, the board's button, the badges and the notices had stronger dots where the round corner meets the side, as if they were in low resolution. The outline is now smooth at any screen scale;
- **the new version through apt:** on Ubuntu, Pop!_OS and Debian, the software updater installed v1.4.6 when v1.4.7 was already out. It now gets the new version as soon as it is released.

v1.4.6 gets a web page and a new manual:

- **the project page,** at https://canela-san.github.io/SH-Analyzer/: the spectrum of the example capture, the application, the bench numbers, how to install on each system and a search box into the manual;
- **the manual, rebuilt (in Portuguese):** ten numbered chapters, with step-by-step installation on each system (updating, uninstalling, checking the download and the most common problems), the first steps as a walkthrough and a glossary that shows the definition when the mouse rests on a term, on any page;
- **the guide's first steps (F1, in Portuguese):** the walkthrough from the example to the first measurement, with what shows on screen at each step. The example capture is 5.2 s long (the guide said 2.6 s).

v1.4.5 brings teaching mode, three ready demonstrations for a class on the spectrum:

- **the window and leakage, aliasing, resolution and time:** each one opens the generator's signals with the views already arranged, and the guide (F1, "Teaching mode") explains what to look at and what to change. They are also in the project menu, under Demonstrations, and in the palette (Ctrl+K);
- **the guide's links:** inside the application, a link to another section of the guide now opens it;
- **what failed silently goes to the log:** the serial console that does not close, the color of a marked point that cannot be read and the macOS Dock icon adjustment, when they fail, are recorded in the log that goes along with "Report a problem".

v1.4.4 fixes two defects found while reviewing the code, and puts the engine's tests to the test:

- **snap to the data in the spectrum:** with the frequency on a linear scale, the arrow tip and the marker did not go to the nearest peak. Now they do, as on the logarithmic scale;
- **from .csv to .bin:** a blank line in the middle of the range took one sample away from what --inicio and --fim asked for, and the warning said the file ended early. Now blank lines are left out of the count;
- **the engine's tests put to the test:** every night, GitHub deliberately changes a sign or a number in the calculations of the spectrum, the harmonics, the bands, the fundamental, the header and the conversion, and checks that some test catches it. The changes that slipped through got tests.

v1.4.3 opens SH-Analyzer beyond the screen: a Python console with the project at hand, extensions, a batch described in a text file and a manual on the web:

- **the Python console:** a new tab in the bottom panel (Ctrl+Shift+K) runs Python with the captures, the view and its transformations at hand, and shows the figures. A calculation that hangs is stopped without closing the application;
- **save as a script:** in the project menu, "Save the analyses as a Python script…" writes a `.py` that redoes, without the window, the analyses of the open views, with the same numbers;
- **extensions:** an analysis you write appears in the Analyses menu, in the console and in the batch. They come turned off: an extension is a program, and you turn them on in Settings → Extensions, with an example to start from;
- **the batch from a recipe:** a text file says which captures and which analyses, and `adc_tool.py lote` writes the table;
- **the manual on the web:** the guide in Portuguese and English with search, the api reference and five ready recipes, from the first measurement to the paper, at https://canela-san.github.io/SH-Analyzer/manual/;
- **error messages say the next step:** each one tells you what to do, and many have a button that opens the right section of the guide;
- **the notices in the corner:** up to four stacked, with a button for what usually comes next (open the folder, undo);
- **the converter range, live:** while capturing, one bar per channel shows how much of the range the signal takes, before it saturates;
- **the AppImage updates itself:** "Update now", which only Windows had, downloads the new version, checks its sum and replaces the file;
- **the figure's reproducible package:** "Reproducible package…" failed in the installed application, because the program that redraws the figure was left out of the installer. It now goes along;
- **the free text of a figure:** changing the text in the side field did nothing (only a double click on the page worked). Now both do;
- **Parquet and TDMS:** import and export both, for those who run from the source; and the `.bin` format documented field by field, with ready readers for other languages.

v1.4.2 is the science one: every number with its uncertainty, new methods in the spectrum and a campaign of days in one summary:

- **the ± on every number:** the **±** button of the Measurements shows the expanded uncertainty (95 %) of the mean, the RMS, the peak, the frequency, a tone and a band. The tip says where it comes from: the converter, the probe, the window, the noise. The spreadsheet gets the `u` and `k` columns;
- **a more accurate mains frequency:** in a 1 s capture, the measured fundamental was off by up to 7 mHz because of the filter edges. The error is now 0.004 mHz, and the harmonics, the synchronized bands and the power quality are built on it;
- **measuring the tones:** in the spectrum, "Measure the tones" gives the frequency and the RMS of each line, with the uncertainty, by four methods. Two of them (ESPRIT and MUSIC) separate lines closer than the FFT resolution. The spectrum also got the multitaper and the zoom into a range;
- **following the switching frequency:** in Show → Follow the ridge, the spectrogram follows an emission whose frequency changes, draws its path and turns it into a capture of the project, with the frequency and the level over time;
- **a campaign of days:** the batch analysis shows the percentiles of each band (CP50, CP95, CP99), the duration curve and the hour × band map, with the coverage of each interval;
- **generating a signal:** a mains with harmonics, tones, noise bands, dips and transients of known value, to test a method or to teach. The file carries the "synthetic" mark;
- **publishing the data:** "Prepare for publication…" builds the folder for a repository such as Zenodo: the captures in checked HDF5, the project that reopens, the provenance, the citation and the metadata. Nothing is sent;
- **the spectrogram when zoomed:** the colours run from the highest level in view. Before, the 60 Hz mains hid an emission at tens of kHz;
- **the keyboard and the screen reader:** every control has a name for Orca and NVDA, and in Analysis Tab follows the order in which the window reads. Before, the focus jumped between the panels and reached the graph last;
- **imported channels keep the name and the unit from the file**, and new filters fit any rate: on a low-rate source, adding a band-pass failed without a warning.

v1.4.1 completes the editing of the data in the plot, opens faster and takes less memory and less disk:

- **mark a stretch as bad:** a loose connector or a saturation in the middle of the capture no longer spoils the rest. Select the stretch with "Edit the data" (E) and mark it: it shows hatched, and the RMS, the statistics, the Welch, the spectrogram, the bands, the power quality and the events start skipping it. The samples do not change;
- **more edits, each with its own Undo:** remove a stretch from the middle, split the capture, one file per marked region, keep only some channels and reduce the rate (with a 100 dB filter against aliasing). The original file is never touched;
- **correct the capture's data:** the title, the description, the quantity, the probe and the gain of each channel, in a copy with the same samples and the previous values kept;
- **the start screen:** with no project open, the window shows the recent projects as cards, with the drawing of their first view, and one click opens the project;
- **opens faster and uses less memory:** building the window takes 0.2 s (it was 1.6 s), and four open 10-minute captures take 0.4 GB (it was 2.2 GB). Each step of a drag in the plot paints only once (30 to 45 % faster), and the power quality indices of a long capture come out in less than half the time;
- **a smaller installer:** the `.deb` goes from 114 to 86 MB, and the installed application from 396 to 276 MB, with every function kept;
- **a more polished interface:** the panels slide when they open and collapse, the icons all come from one family (Lucide), and what floats has a soft shadow;
- **the measurements of the right tab:** changing tab or project in the middle of a calculation could leave the previous tab's measurements in the table.

v1.4.0 brings cropping a capture, an export that does not filter without saying so, and long analyses with little memory:

- **crop in the plot:** the new "Edit the data" button (E), in the time view, selects a section: drag in the plot, pull the edges or type the time of each side, in seconds or as the clock time. One click on Crop and the rest is gone; Ctrl+Z brings it back. Behind the scenes, the section goes, lossless, to a new capture, and the original file is not touched. Ten seconds of 1 h at 400 kS/s: 8 MB instead of 2.9 GB, in less than 1 s;
- **export the original data:** "Export the view data…" wrote each trace already filtered, without saying so. Now the original data goes out. Applying the transformations, or a filter only for that export, is an option that starts unchecked and shows what each trace gets, and the file says that the original data is not in it;
- **a derived capture of any size:** the Capture output stopped at 40 million values (100 s at 400 kS/s). One filtered hour now goes out with 135 MB of memory, without waiting for the screen, and the `.h5` files open at once, from the disk;
- **one hour fits in memory:** the Welch, the bands and the synchronized windows of 1 h at 400 kS/s use less than 0.5 GB (before, 11.5 GB only to convert). On a capture of 60 million samples, the Welch is 21 % faster, and the spectrogram, 27 %;
- **every calculation in 64 bits:** the transformed trace on the screen, the `/tensao_v` of the HDF5 and the WAV were rounded to 32 bits when saved. Now they keep every digit of the calculation;
- **the right unit in the export:** the derivative of a voltage went out in V, and now it goes out in V/s;
- **Capture on a 1,280 px screen:** with the bench log open, the Capture button was cut. Now it shows whole.

v1.3.5 tidies things up on the inside: the same application, with the code in smaller parts and more tests. What changes for you:

- **the board's firmware, checked further:** the BeagleBone program was split into 15 parts, each with its own tests, and went through millions of random inputs without failing. It asks for the update, in Acquisition → Maintenance (compiling on the board takes ~35 s);
- **an impossible duration is refused:** `--duracao` with `nan`, `inf` or a huge number was accepted, and the block count came out wrong. The maximum is now one year (8,760 h), on the board and in the application; to record without an end, `--blocos 0` is still there;
- **the board's key installed by itself:** with the password saved in the keyring, a board without the application key (rewritten, for example) said at every connection that the key was not installed, and nothing installed it. Now it is installed at that connection; if you uncheck the option, the notice does not come back;
- **a damaged file no longer hangs the reading:** an old capture with the number of channels corrupted in the header gives a clear error, instead of filling the memory;
- **the three systems checked on every change:** opening the example, seeing the spectrum, exporting the figure, saving and reopening the project now run by themselves on Windows and macOS, besides Linux.

v1.2.0 brings motion to the interface, more room for the plot and the first-use tour:

- **Motion:** switching areas, view tabs and sections slides in ~130 ms, the selector's pill slides to the option, and the dialogs, the palette and the menus fade in. Fit, Back, Zoom and going to an annotation slide in 200 ms; the wheel, the arrows and dragging stay immediate. **Reduced**, in Settings → Appearance → Motion (or the operating system's), turns it all off;
- **the skeleton:** a slow calculation shows the shape of the plot until it finishes, and a ring in the status bar spins while there are tasks;
- **the spectrum without the carpet:** the band between each column's minimum and maximum is drawn at 30 %, with the maximum's outline in full tone, and the floor label moves to the corner;
- **a readable tree:** the channel's role in a chip (V, I, T, with the name in the tooltip), and the project panel at 220 px minimum; the Figures' views with the tree's icons, and the empty lists with the next step;
- **more room for the plot:** with no measurement and no task, the bottom panel starts collapsed to its tabs and opens by itself on the first measurement (the plot gains ~190 px). Opened or collapsed by you, it stays as you left it;
- **one line only:** each view's information fits on one line (the full text in the tooltip), and so does each view's toolbar at 1,280 px. What doesn't fit goes to a **More** menu, and nothing is lost;
- **the guided tour:** five marks on the interface (open, plot, the spectrum, the cursors and export), from the guide (F1), the palette or the getting-started card;
- **the fonts:** Inter, JetBrains Mono and Atkinson Hyperlegible Next, the accessibility option, remain. IBM Plex is gone (1.3 MB less of fonts), and a figure that used it opens with Inter;
- **whole tabs when dragging:** dragging a view tab (or a terminal tab), the neighbour slides with its text together with the icon and the ×; before, the text jumped to its final place;
- **a missing library in sight:** run from source without the board part, the app says at startup, in the Warnings and in a message, that the Acquisition won't connect and how to install what's missing; before, it opened silently;
- **from source, Python 3.13 or newer** (the installers already shipped 3.13).

v1.1.5 makes the capture show up quickly at any rate, keeps one capture at a time on the board and completes the English:

- **The first block in ~0.25 s:** the capture arrives block by block, and the block now follows the rate. In **Automatic**, the default, each block takes ~0.25 s at any rate (at 20 kS/s, the first block showed up after 52 s); **Custom**, in New capture → Block, chooses the samples of each block. It asks for the board firmware update, in Acquisition → Maintenance;
- **a slow card does not lose samples:** the blocks wait in a queue in the board's memory while they are written, and the `ler_adc` summary says how much of the queue was used;
- **a lighter live view:** with the small blocks, a live frame at 400 kS/s takes ~3 ms (it was ~37 ms), and the interface receives at most 10 progress notices per second;
- **one capture at a time:** with another capture already running on the board (from a terminal, from `coletar.sh` or from another computer), the new one waits in the queue and starts when the other one ends; the bar says "In the queue", and the output shows whose capture it is. Before, the two mixed their blocks;
- **English throughout:** the project tree, the spectrum windows, undo, the quantities and the units, and the capture header texts, which still came out in Portuguese;
- **getting started out of the way:** the list sits at the foot of the project panel and collapses at the first click on a plot, into a status bar pill ("Getting started · 2 of 4") that opens it again;
- **switching the theme ~10 % faster;**
- **verifiable installers:** each version brings the list of components (the SBOM), the SHA-256 sums and the provenance attestation of each file, and the guide teaches how to check a downloaded installer.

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

Projects stay in format 9, the one from v1.0; only a project that uses the free page or the new objects moves to format 10, which v1.5.0 and later open.

SH-Analyzer is distributed under the **PolyForm Noncommercial 1.0.0**.
