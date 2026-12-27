# SH-Analyzer guide (the graphical interface)

This is the guide to the interface: what each panel and each view does, and how to read the numbers. The "?" of each
panel and each view opens its section here, inside the application, and F1 opens the one of the view in front. The
command-line tools (`ler_adc`, `adc_tool`, `medir_captura`, `compactar_amostras`) are in `docs/user-guide.md`: the
interface uses the same computations, and the numbers come out the same.

Each section starts with `## Title {#identifier}`; the identifier is what the "?" buttons ask for.

## Getting started {#primeiros-passos}

The first time, the **Getting started** card goes from nothing to the first measurement, on an example capture:

1. **Open the example capture.** It is generated on the spot, in the cache folder (`exemplos/`), by the simulated
   board: 2.6 s of the project bench at 400 kS/s, with the current of a nonlinear load on channel 0 and the outlet
   voltage on channel 1, with the supraharmonics of a photovoltaic inverter (16 kHz), LED drivers (~40 kHz) and a
   power-line communication (72 kHz).
2. **Plot the voltage.** Channel 1 goes to a time view.
3. **Measure with the cursors.** C turns on cursors C1 and C2; the **Measurements** table (at the bottom) shows the
   instants, the Δt, and the RMS, the mean and the extremes of each trace between them.
4. **Open the spectrum** (Ctrl+E) of the view, and look for the supraharmonics.
5. **Try the acquisition** with the simulated board, in the **Acquisition** area.

Each step checks itself off when done, also with a capture of yours instead of the example. The list sits at the foot
of the project panel, beside the graph and never over it, and collapses by itself on the first click in a graph: the
**Getting started · 2 of 4** pill stays in the status bar and opens it again. Once closed, it comes back from the
palette (Ctrl+K, "Getting started") or from the button here.

## The window {#janela}

With no project open, the center of the window is the **start screen**: open a capture, start a project (its file
first), the example and the **recent projects**, each one a card with the drawing of its first time view, which a click
opens. The drawing is kept in the cache folder when the project is saved.

The top bar has the three areas (**Analysis**, **Figures** and **Acquisition**), the search (the command palette,
Ctrl+K: every action of the application is there, with its shortcut), the board chip, undo and redo, the theme and the
settings. In Analysis, the **Project** panel is on the left (Ctrl+B), the **Inspector** on the right (Ctrl+I) and the
bottom panel (Ctrl+J) has the **Measurements**, the **Tasks**, the **Warnings**, the **Annotations** and the
**Console**. The views are in the center, in
tabs or in a grid (the layouts button); the **Analyses** menu in the corner of the tabs opens the analyses of the view
in front.

Long computations run in the background: the **Tasks** tab shows the progress and cancels; the window never freezes.
Ctrl+/ lists all the keyboard and mouse shortcuts.

**The messages** show up at the bottom, in the middle, and go away by themselves; with the pointer over them, they wait.
Several of them stack, the newest at the bottom. Some have a button: **Undo**, **Open the folder** of the saved file or, in an
error, **See the guide**, which opens the section that explains it. An error says what happened and what to do.

**Pinned or floating panels.** The pin in the title of each panel (the Project, the Inspector, the bottom one and the
Notebook) releases it: it leaves the side of the graph and floats **on top**, with a shadow, and the graph takes the
whole space. The pin menu chooses between staying open until closed and **collapsing when clicking outside** (the
panel that shows up only when needed), and the side of the window. The inner edge changes the size, dragging the title
takes the panel to another side, double-clicking the title pins it again and Esc closes the floating one. Each panel
remembers how it was left; "Back to the default layout" (in the layouts button and in the palette) undoes everything.

**Focus mode** (F11, in the Show menu) hides the bar, the status bar and the panels, and the graph takes the whole
screen; F11 or Esc go back. **Window layouts** store under a name the panels, the floating ones and the view grid
("Save the window layout…", in the layouts button): the "Window layouts" submenu and the palette bring them back.

**Tabs and the second monitor.** The view tabs change order by dragging (one undo step). Dragged out of the bar (or
through "Open the view in its own window", in the tab menu), the view goes to a separate window, for the other
monitor; the tab keeps a "Bring back", and closing the window brings the view back. The floating panel has its
opacity in the pin menu (85 to 100 %) and becomes more transparent while the mouse is on the graph.

**The undo history:** holding the undo button (or right-clicking it, or Ctrl+Alt+Z) shows the steps; clicking one of
them undoes or redoes several at once. The palette (Ctrl+K) also finds the views, the traces, the annotations and the
notebook pages, and Enter takes you to them.

## Opening captures and packages {#abrir}

Ctrl+O opens captures (`ler_adc`'s `.bin`, and `adc_tool`'s `.csv` and `.h5`), projects (`.shproj`) and `compactar`
packages (`.zpaq.tar`); you can also drag the files into the window, and the project menu has the recent captures.
On opening, the interface checks the CRC of the samples (the v9 header stores that of all of them): the result shows
up in the Inspector and in the bottom bar. A capture without a header asks for the rate and the channels.

**Packages** are extracted to the package cache in a task (each piece and each file checked by the manifest's
SHA-256) and their captures go into the project; opening the same package again uses what was already extracted. The
limit and the "Clear" of this cache are in Settings → Cache. The saved project remembers which package each capture
came from: if the cache is cleared, they are extracted again, on their own, when the project opens.

**Outside data** (Ctrl+Shift+I, "Import outside data…" in the project menu, or dragging the file): an oscilloscope
record (`.csv`, `.txt`, `.m`, `.mat`), any CSV, a WAV or a COMTRADE (the `.cfg` with the `.dat`).
From the source code, also a Parquet and a LabVIEW TDMS, with the library of each one (`uv sync --extra parquet --extra tdms`);
the installers do not carry them. For a CSV, the
assistant shows the first lines with the separator and the decimal it found; "Choose the columns" lets you check the
value columns (click the title) and the time one, or give the rate. Each channel gets its quantity (voltage or
current) and its scale (the ratio of a probe, the full scale of a WAV). The imported capture stays next to the file
(`name.importado.h5`) and works like any other: spectrum, bands, quality, figures. The values are stored in 16 bits,
with the peak at 80 % of full scale (the error stays ~96 dB below the peak).

## Generate a signal {#gerar-sinal}

"Generate a signal…" (in the project menu and in the palette) creates a mains with **known values**, to check an analysis
method or to teach. Start from a ready template and change what you want; the waveform and the spectrum beside it follow:

- **Harmonics**: the order, the percentage of the fundamental and the phase.
- **Tones**: the frequency and the RMS value. "Sweeps to" moves the frequency in a straight line to another one at the end of
  the signal; the AM columns modulate the amplitude.
- **Noise**: the white noise and the noise bands, each with its RMS value. The same seed always gives the same noise.
- **Events**: dips, swells (above 100 %), interruptions (0 %) and oscillatory transients.
- **Converter**: passes the signal through the board's ADS8688, with the datasheet noise, saturation at the end of the range
  and 16 bits.

The signal is saved in `sinteticos/`, in the data folder, and opens like any capture. The whole recipe stays in the file. In
Python, the same generator is in `supraharmonicos.sinteticos`.

## Teaching mode {#didatico}

Three demonstrations for a class on the spectrum, each with a signal from the generator and the views already arranged:
the time view on top, the spectrum below and the inspector with the options the lesson changes. The signals are generated
once (in the cache folder) and open in the project like any capture, marked "synthetic". They are also in the palette
(Ctrl+K, "Demonstration").

**The window and leakage.** A 20,037.5 Hz tone over 0.2 s: the FFT bins are 5 Hz wide, and the tone falls halfway between
two of them. With the rectangular window, the energy leaks across the whole spectrum: the skirt of the peak is only 52 dB
below it 1 kHz away, and 74 dB below 10 kHz away. Switch the **Window** in the inspector to Hann: the skirt drops to the
noise floor, about 120 dB below the peak, and the peak gets wider. The peak value changes too: halfway between two bins, the rectangular window
shows the tone 3.9 dB below its real value, Hann 1.4 dB, and flat-top gets it right. No window is best at everything: each
one trades the width of the peak, the height of the skirt and the amplitude error. [Open in SH-Analyzer](sh-analyzer:demonstracao/vazamento)

**Aliasing.** The same 13 kHz tone, sampled at 400 kS/s and at 20 kS/s, in the same view. The slow samples land on the
fast wave, and still they draw a 7 kHz wave: at 20 kS/s the Nyquist frequency is 10 kHz, and a tone above it folds back
to 20 − 13 = 7 kHz. In the spectrum (with the log frequency axis), the peak of the slow capture is at 7 kHz. Nothing in the
samples says the wave was at 13 kHz: only a filter before the converter prevents the mistake. On the board, at 400 kS/s,
the same happens above 200 kHz (see [the aliasing assistant](#aliasing)). [Open in SH-Analyzer](sh-analyzer:demonstracao/aliasing)

**Resolution and time.** Two tones at 20,000 and 20,030 Hz, in a 200 Hz Welch: a single peak. Lower the resolution of the
spectrum: at 10 Hz both show up, with a 6 dB dip between them, and at 5 Hz the dip passes 70 dB. The price is time: each
segment lasts 1/resolution (0.1 s at 10 Hz), and the 2 s signal gives 39 segments to average, against 799 at 200 Hz. With
fewer averages, the spectrum gets noisier, and the confidence interval in the footer widens. Telling apart two tones 30 Hz
apart takes segments much longer than 1/30 s. [Open in SH-Analyzer](sh-analyzer:demonstracao/resolucao)

## The project {#projeto}

The **Project** panel lists the sources (the open captures, with their channels) and the views. Drag a channel onto a
view, or double-click it, to plot it. The project (`.shproj`) stores the sources, the views, the traces with their
transformations, the annotations, the figures and the layout; Ctrl+S saves, and an automatic save recovers the work
after a crash. A capture that moved is searched for by its size and CRC. One that was not found stays **missing** (in
red), with its traces kept: right-clicking it, "Locate the capture…", points to the file (the CRC of the samples
checks that it is the same one), and the traces come back.

## The inspector {#inspetor}

The **Inspector** shows what is selected: for a capture, the whole header (the board, the command, the ranges, the
gains, the integrity); for a trace, the name, the color, the unit, the gain, the offset, the time shift and the
**processing chain** (the transformations, see below). The fields accept prefixes ("2.5k", "1.2 mV").

## The bar of each view {#barra-da-vista}

Every view has the same bar at the top: **on the left, its choices** (the method, the scale, the stretch, the trace),
which move down to a second line when the window is narrow; **on the right, the tools**, always in the same order and
on the same line, icon only (the name shows in the tooltip). If you prefer the name beside the icon, turn on **Names
beside the icons** with a right-click on the bar, in the layout menu (next to the tabs) or in Settings → Appearance;
without room, the names go and the icon stays. The small arrow of a button with a menu (the grid) sits beside the
icon:

| Tool | Key | What it does |
|------|-----|--------------|
| Show (the eye ▾) | — | The less used options (in the spectrum: the log frequency, the harmonics, the difference, the CENELEC bands and the probe band). The button says how many are off their default (the number beside the eye). |
| Zoom back | Backspace | The previous zoom. |
| Fit | F | The whole data on screen. |
| Box zoom | Z | The next drag draws the box; Esc disarms. |
| Grid | G | The reading grid: off (on opening); the first G turns on the horizontal lines (the major and the minor ones, dashed); the second, the vertical ones too (on the log frequency, the minor ones are 2 to 9 in each decade); the third turns it off. The small arrow beside it chooses the state. It goes into the project, and the figure made from the view inherits it. |
| Values | V | The number under the mouse on each curve (in the time view, the minimum and the maximum of the column; up close, the sample), on the image and on the bars. |
| Cursors | C | Cursors C1 and C2. In the time view, the small arrow next to it puts them 1, 2, 5, 10 or 12 mains cycles apart, or as many as you want ([Measuring cycles](#tempo)). |
| Annotate | A | The annotation bar. |
| Edit the data | E | In the time view: selects a section and keeps only it ([Crop](#recortar)). |

**Typed limits:** double-clicking the numbers of an axis, in any graph, opens two fields at its ends (on the x, the
start on the left and the end on the right; on the y, the end at the top and the start at the bottom), with the current
limits in the unit the axis shows. Type and press Enter (Tab moves between them; Esc cancels). A bare number is in the
axis unit (on an axis in kHz, "0.1" is 100 Hz); with the unit, what was written holds ("100 Hz", "2k"). Back
(Backspace) undoes it.

**The arrow keys move the graph** in any view, on both axes (← and → the x, ↑ and ↓ the Y), like dragging with the
middle button (for notebooks): 5 % of the range (Ctrl: 10 %; Shift: 50 %). **+ and −** zoom the x in and out at the center (Alt + and Alt −: only the Y). They move the box the
mouse passed over last. With a cursor or an annotation chosen, the arrows move it; Esc releases it, and they move the
graph again.

**The linked crosshair:** with the mouse on a band of the time view, a thin line marks the same instant on the other
bands and on the views that follow its time (the bands, the spectrogram, the quality, the events).

**The project keeps what each view shows:** the x, the Y of each band of the time view, the Y of the spectrum, the
cursors and the reading grid come back as they were.

**A problem?** "Report a problem…" (in the command palette, Ctrl+K) writes to a `.zip` the application log, the state
of the open graphs and the versions; the captures, the projects and the notebook stay out. The message that shows up has
**Open an issue**: the GitHub page with the version and the system already filled in, where you say what you were doing and
drag the `.zip`. Nothing is sent by itself. If a graph draws wrong, Ctrl+Shift+F5 redraws it.

## The time view {#tempo}

The waveform of each trace, drawn from the capture pyramid (navigation is immediate, even on hour-long captures: the
drawing shows the minimum and the maximum of each pixel, without losing a peak). From afar, when each pixel covers only part
of a mains cycle, a light band behind the trace shows the minimum and the maximum of the whole cycle: without it, a sine of
constant amplitude would seem to rise and fall. The mouse wheel zooms (over an axis,
only on it; with Shift, it moves in time), dragging pans, Z does the box zoom, F fits everything and Backspace goes
back to the previous zoom; Alt and dragging a trace shifts it in time. Traces can have their own scales, separate or
overlaid bands and axes linked between views.

**The cursors** (C) mark C1 and C2: the Measurements show the instants, the Δt, the 1/Δt and, for each trace, the values
between them. The arrows move the cursors (Shift: ten steps); Esc releases the cursor, and the arrows move the graph
again. The analyses linked to this view use the whole capture, the visible window or the stretch between the cursors
(the "Capture / Window / Cursors" selector of each one).

**Measuring cycles:** the small arrow next to the cursors button has "C1 and C2 over 1 cycle", "2", "5", "10" and "12 cycles"
(10 cycles at 50 Hz and 12 at 60 Hz are the 200 ms window of the standards), and **Another number of cycles…**. C1 goes to a
rising zero of the fundamental, and C2 to the same zero that many cycles later. The Measurements show the resulting frequency,
with its uncertainty, and the **phase** of every other trace relative to the first one (negative: lagging). The more cycles,
the smaller the uncertainty of the frequency.

## The appearance of the traces {#aparencia}

Each trace has its own color, width and drawing. They stay in the project, and the figures, the publication packages and the
PGFPlots output look the same as the screen.

**A click on the curve** opens a small bar next to it: the color, the width, the line style, the drawing and the opacity. Its
last button leads to the inspector, where everything is. Zooming, Esc and a click elsewhere close it. If you do not want it,
turn off **Bar next to what was clicked** in Settings → Appearance.

**In the inspector**, with the trace selected:

- **Color:** the ones from the theme (which change with light and dark) and, in **Other colors**, three palettes (one of them
  color-blind safe), the recent ones, the code (`#1e88e5`) and the **eyedropper**, which picks the color of a point in the window;
- **Width** (1 to 8 px), **line style** (solid, dashed, dotted, dash-dot, long dash or a custom pattern) and **opacity**. The
  dashes move with the signal when the graph moves;
- **Drawing:** the line, the steps (the value of each sample held until the next), points only, the line with points, the
  stems, the area down to zero and the envelope;
- **Marker** of the samples: the shape, the size and the space between them;
- **Another color above a limit:** whatever exceeds the value changes color (and, if you want, also below the same negative value);
- **Outline**, which tells overlapping traces apart; **the name at the end of the curve**; and the **order** (behind or in front
  of the others);
- **Back to the plain trace** undoes all of this, except the color.

With several traces selected, the change applies to all of them. Each change is one undo step. While the graph moves, a trace
that is heavy to paint appears thin, and the full drawing comes back when it stops.

## The magnet and the angles {#ima}

The **magnet** snaps the cursors and the drawings to the points of the wave that matter: the zeros and the peaks. **Magnet**
(F3) turns it on and off, and its switch is in the footer of the window, next to the one for **Angle steps** (F10). When it is
on, the mark and the name of a nearby point appear ("zero of the fundamental ↑"), and the cursor goes there.

- **The zero and the peak are those of the fundamental**, not of the raw signal: the switching ripple crosses zero many times
  per cycle, and the fundamental, twice. One cycle measured this way on the example is off by less than 1 mHz. A right click on
  the switch (or its small arrow) chooses another reference: a harmonic, the signal filtered up to a frequency or the signal as
  it is;
- **the other points** of the time view: the angles of the wave (every 30 degrees, or another step), the signal peaks, the
  samples, the crossing of two traces or of a level, and the start and end of events. In the spectrum: the peaks, the multiples
  of the fundamental and the center of the 200 Hz bands;
- **the points of the drawings:** the ends, corners and midpoints, the centers and quadrants, the intersections, the
  perpendicular and the tangent, and the nearest point;
- **the radius** says from how many pixels it pulls.

**During a gesture,** Ctrl inverts the magnet (releases it if it is on; turns it on if not), and Tab goes to the next point
nearby. Alt and the arrows take the active cursor to the point beside it. When the view has no zeros (fewer than 3 cycles, too
long a span, a signal without the mains), the switch shows a warning, and its sheet says why.

**The angle steps:** lines and arrows stop at multiples of 15 degrees, and the angle appears next to the mouse. The step is
chosen on the switch (the mouse wheel over it also changes it), and the angle can count from the previous line. Shift locks to
the horizontal and the vertical. The angle is the one on screen: a line at 30° changes slope when the zoom changes. Rectangles,
ellipses, texts and markers **rotate** by the top handle, in the same steps, or through **Rotation**, on the right click.

## Annotations: the graph as a notebook {#anotacoes}

The graph takes annotations like a notebook sheet: texts, arrows, lines, rectangles, ellipses, regions, Δt (or Δf)
dimensions, levels (a horizontal line: a threshold), markers and freehand drawings. They belong to the view: they stay
in the project, follow the zoom and the pan and go into the figure.

**The annotation bar** opens from the view's pen button (or the **A** key), and closes the same way. Closed, the graph
behaves as always: no one scribbles by accident. Open, each tool has its key:

| Tool | Key | How to use it |
| --- | --- | --- |
| Select | V | clicking selects (Shift: adds to the selection), dragging moves |
| Text | T | clicking opens the field right there; Enter saves, Shift+Enter breaks the line, Esc gives up |
| Arrow | S | drag from the target to where the text goes |
| Line, rectangle, ellipse | L, R, O | drag from one corner to the other (Shift: horizontal, the square, the circle) |
| Region, dimension | G, D | drag from one x to the other |
| Level, marker | H, M | one click |
| Pen, highlighter | P, K | draw freehand; with a graphics tablet, the pressure thins and thickens the line |
| Eraser | E | erases the drawings it touches (the pen's eraser tip also erases) |

A chosen annotation shows its **handles**: the ends of the arrow (the target too), of the line and of the dimension,
the edges of the region, the corners and sides of the rectangle, the ellipse and the drawing (which stretch; Shift
keeps the proportion) and the corner of the text, which changes the font size. Double-clicking changes the text.
**The style** is on the bar and on the right-click menu: the color (the theme's or any other), its fill and
transparency, the thickness, the stroke (dashed, dotted...), the opacity, the font (the size, bold, italic and boxed
text), the arrow head and the marker shape. With annotations chosen, it changes the chosen ones; it always stays for
the next ones. Ctrl+D duplicates, Ctrl+] and Ctrl+[ change the order, Del removes, the keyboard arrows move one pixel
(Shift: ten) and the padlock locks the annotation (it does not move or change with the mouse). Each change is one
undo step.

Right-clicking the graph also puts each type there and, near an annotation, changes its style; and it takes to the
notebook a reference to the point, to the stretch between the cursors, to the visible window or to the annotation.

**On the points of the wave:** the magnet button, on the annotation bar, is the same as the one in the footer (F3). With it, the
arrow tip, the marker and the corners snap to the zeros, the peaks and the other drawings ([The magnet and the angles](#ima)).
When you drag a drawing, the **guides** show up when its edge or middle lines up with another one, and when the gaps between
three become equal; Ctrl releases it from them.

**The annotation list** (the **Annotations** tab of the bottom panel) shows those of the view in front, by group,
with the type, the text and where they are. Clicking takes the graph to the annotation; the box shows or hides it
(a hidden one does not go into the figure); "Put in group…" gathers the chosen ones into a layer, which shows and
hides together; "Lock all" and "Show all" apply to the whole view.

**The measurement annotation:** right-clicking the graph, "Measure the stretch" (between the cursors, if on), chooses
the trace and the measurement: the RMS, the RMS without DC, the peak to peak, the peak, the mean, the f₁ or the THD.
The number comes from the samples of the stretch, with the trace's chain, and is redone when it changes (the filter,
the probe). **Stamps** store a style with a name (the stamps button, on the annotation bar, and the annotation menu)
and apply it to the chosen ones in one click. **Copy and paste:** Ctrl+C and Ctrl+V on the graph (or the menu) take
the chosen annotations to another view or another project, as text (their JSON).

## The notebook {#caderno}

A notepad always at hand: **Ctrl+Shift+N** (or the notebook button, at the top of the window) opens it on the right
side, in any area, and collapses it. It opens **on top of** the graph, without pushing it; the pin fixes it to the
side, like the other panels. The pages are Markdown files in the `caderno` folder of the data folder (the same ones
any editor opens); saving is automatic.

The editor understands Markdown as you write: `#` makes a heading (`##` a subheading), `**bold**`, `*italic*`,
`~~strikethrough~~`, `` `code` ``, the lists (`-` and `1.`), the tasks (`- [ ]`, and the done one, `- [x]`), the
quotes (`>`), the code blocks (```` ``` ````), the tables and the links. Lists continue on Enter (an empty item ends
them) and Tab changes the level. In a **table**, Tab aligns the columns and goes to the next cell (from the last one,
it opens a new row), Shift+Tab goes back and Enter adds a row below; on an empty last row, it ends the table. The bar
and the shortcuts add each markup: Ctrl+B, Ctrl+I, Ctrl+K (the link), Ctrl+Shift+X (strikethrough), Ctrl+1, 2 and 3
(the headings) and Ctrl+Shift+L (the task). "View" shows the formatted page, with the math drawn: `$\Delta f$` inside
the text and `$$P = V I \cos\varphi$$` on its own, as in the figures (outside code; `\$` is the dollar sign). A pasted
image (Ctrl+V) is kept in the notebook, and "View image" adds the one of the graph in front.

**References to the graphs** are links to a point or a stretch of a view: right-clicking the graph ("Reference this
point in the notebook", "...the stretch between the cursors", "...the visible window"), the button on the annotation
bar or the notebook's "Reference to the view". Clicking the reference (in the editor, Ctrl+click) takes the view
there, with the same zoom, and highlights the point or the stretch for a moment; a reference from another project
asks whether it should be opened. The view's Inspector says on how many pages it is cited, with a link to each one.

**Project notes:** with the project saved to a file, its page stays next to the `.shproj` (and goes with it), pinned
at the top of the notebook list and in the palette. **Export the page** (the notebook's export button) writes the PDF
or the HTML, with the images inside, the formulas drawn and the references as text.

## The measurements {#medidas}

The **Measurements** tab shows the numbers of the view in front: in the time view, those of the cursors; in the
frequency ones, those of their cursors. With the time view in front, the top line has the visible window (or the
cursors) and, on the right, the **scale per division**, like an oscilloscope's: what one grid division (the space
between the main lines) is worth in time and in the Y of each band ("1 s/div · 100 V/div · 2 A/div"). Ctrl+C copies the table to a spreadsheet with the decimal separator from the
settings.

## The uncertainty of the numbers {#incerteza}

With the **±** button of the Measurements on (the default), each number comes with its **expanded uncertainty**:
"2.0010 ± 0.0014 V" means the true value lies in that interval in about 95 % of the cases (k = 2). The ± appears in the time
measurements, in the levels at the spectrum cursors and in the RMS of the IEC bands. **Hover over a number** to see where it
comes from: the converter's gain and offset, the probe, the window, the noise, from the largest share to the smallest.

- **"probe not included"**, in the top line: the probe profile does not say how wrong the probe can be, and the ± covers only
  the converter and the calculation. The probe is almost always the largest share: record its uncertainty in the profile
  (`--incerteza-estimada-pct`, in the profile generator).
- **A number without ±**: the data is imported, the capture does not record the range, or a step in the chain changes the
  quantity (a derivative, an expression). The tooltip says which.
- **In dB**, the ± is the larger side of the interval, which is not symmetric. A tone between two bins has a larger error: the
  level of the neighboring bin tells how much the window lost. In noise mode, the Welch confidence interval applies.
- **In the spreadsheet** (Ctrl+C) go the standard uncertainties, in the `u(...)` columns, with `k` and what the budget lacks.

The calculations, the converter limits and the checks are in the [uncertainty document](https://github.com/Canela-san/SH-Analyzer/blob/main/docs/uncertainty.md) (in Portuguese).

## Transformations and the expression {#transformacoes}

The **chain** of a trace (in the Inspector) applies, in order, the steps: the gain and the offset, the filters
(low-pass, high-pass, band-pass and band-stop, zero-phase Butterworth), DC removal, the probe correction (the
profile), the derivative, the integral (with the cutoff that prevents drift), the moving RMS, the envelope (Hilbert),
the instantaneous frequency and the **expression**. The preview is computed on the visible stretch; the whole capture
is transformed in the background and kept in the cache.

**The expression** computes sample by sample with the trace (`a`) and the capture channels (`c0` to `c15`): `a - c1`,
`a * c1` (the instantaneous power), `sqrt(c0^2 + c1^2)`. The four operations, power (`^`), `pi`, `e` and the functions
`abs`, `sqrt`, `exp`, `log`, `log10`, `sin`, `cos`, `tan`, `atan`, `sign`, `min`, `max`, `atan2` and `hypot` are
allowed. The expression is read by a parser of its own (never `eval`), and an error says what and where.

## The spectrum {#espectro}

The spectrum of each trace of the linked view. **The FFT** uses the whole stretch (with the chosen window, or
synchronized with the fundamental per IEC 61000-4-7: 10/12 cycles, rectangular); **Welch** averages segments (the
chosen resolution and overlap) and gives the **95 % confidence interval** of each bin (from the degrees of freedom of
the window and the overlap: with more segments, the interval narrows). The **tone** mode gives the peak amplitude of a
tone; the **noise** mode, the spectral density (unit²/Hz).

The peaks (above the floor) can be marked. **The image warning**: the only anti-aliasing in the chain is the ADS8688
2nd-order low-pass (~15 kHz); above ~0.24 of the rate (96 kHz at 400 kS/s), an input at fs − f reaches the spectrum
less than 20 dB below a real one at f, and a peak there may be an image. The **aliasing assistant** separates them.

The **harmonics** of f₁ are off on opening: turn them on in **Show** (the eye), together with the log frequency, the
Difference and the CENELEC bands (the same options are in the Inspector). Turned on there, the view goes to the 50th
harmonic (Back undoes it): the dashed lines in the accent color, with each one's order at the top, and a dot at each
harmonic's level. They need the synchronized FFT (f₁); without the fundamental in the stretch (in Welch, for
example), a notice says why nothing shows.

**Comparing captures:** put the same channel of two captures in the time view (before and after turning a load on,
two days) and turn on the **Difference** (in Show): the other traces become their level minus that of the first, in dB,
bin by bin (on each one's grid); the first one is the zero, and the axis label says relative to whom. **CENELEC** marks
bands A (3 to 95 kHz), B (95 to 125 kHz), C (125 to 140 kHz) and D (140 to 148.5 kHz) of power-line communication
(EN 50065-1).

**The probe band:** with the probe correction, the profile's valid band is shaded in the trace color; **Probe band**
(in Show) hides it, to see the edges without the shading. The spectrum starts at the first bin above 0 Hz: the
computation removes the mean before the FFT, and 0 Hz does not measure the DC.

### Which method to use

| Method | When to use it | What it costs |
| --- | --- | --- |
| **FFT** | harmonics and steady tones; it is the default | the whole stretch in memory (up to 16 M samples) |
| **Welch** | noise and wide supraharmonics, with a long stretch to average | the cheapest: it reads in pieces |
| **Multitaper** | noise in a **short** stretch, where Welch would have few segments | 7 FFTs per segment, and each tone becomes a plateau of ±4 bins |
| **Zoom** | the frequency and level of a tone, or the shape of a narrow emission | ~4 s for 16 M samples |

**Multitaper** sees the same segment through several orthogonal windows (the Slepian ones) and averages them, with weights
that leave out the windows into which the mains leaks. The line below the chart tells the width of the plateau and the
confidence interval; **NW**, in the Inspector, trades variance for width. **Zoom** computes only the band that was visible
when you chose it, on a much finer grid than that of the FFT; the button with the band, next to it, redoes it with the one
visible now. It does not separate more than the FFT of the same stretch: it only stops losing level when the tone falls
between two bins. The **marked peaks** lose no level in any method: the shape of the window says where the tone fell, and the
mark shows its level and frequency.

The **coherence and the transfer function H₁** between two channels are in the [transfer](#transferencia) view.

## Measure the tones {#tons}

"Measure the tones…" (in the analyses menu and in the palette) gives the frequency, the RMS and the phase of each tone in the
band visible in the spectrum, over its same stretch, with the uncertainty. Change the band, the trace or the cursors, and the
table follows.

| Method | When to use it | What it costs |
| --- | --- | --- |
| **Interpolated DFT** | the default: tones more than ~4/T apart (T is the duration of the stretch) | one FFT |
| **Goertzel** | you already know the frequencies and only want the level and the phase there | one pass per frequency |
| **ESPRIT** | two tones **closer** than the FFT can separate, with little noise | less than 1 s in a narrow band |
| **MUSIC** | the same, to check ESPRIT by another route | less than 1 s in a narrow band |

For close tones, use a narrow band (a few hundred Hz) and, if you know it, say **How many** there are. "Automatic" counts
those above the noise. The phase is that at the start of the stretch, in the sine reference. The ± of the frequency includes
the board clock (±50 ppm, 1 Hz at 20 kHz), which is usually much larger than that of the noise.

## The IEC bands {#bandas}

The 200 Hz bands from 2 to 150 kHz (IEC 61000-4-7, annex B) over time, on a map linked to time, and the table with the
P95, the RMS, the maximum and the minimum of each band. "Synchronize" uses the 10/12-cycle windows of the fundamental
(IEC 61000-4-30) instead of the fixed 200 ms.

**The limit:** choose a curve in the selector next to "Synchronize" and the table gains the limit and the **margin**
of each band (the limit minus the chosen statistic, in dB; negative, the band exceeded it, and the row turns red), the
profile shows the statistic per band with the limit dashed and an x on those that exceed it, and the information says
how many exceeded and the worst margin. **The program does not ship the values of the standards** (IEC 61000-2-2,
IEC 61000-2-12, CISPR, EN 50065-1 are paid publications): in "Edit the curves…", type the points from your copy, or
paste from a spreadsheet (frequency and level per line; "9k" means 9000), choose the quantity (voltage in dBµV,
current in dBµA) and give in the **source** the standard, the edition and the table. Between the points, a straight
line in log f; two points at the same frequency make a step (the lower one applies); outside the curve, no margin. The
curves stay in the user's data folder (`limites/`), and the project keeps a copy of the chosen one, to open the same
on another machine.

## The spectrogram {#espectrograma}

The spectrum over time (the Welch of each column), linked to the time view: the supraharmonics that appear and
disappear, the frequencies that move with the load. The colors run from the highest level **in view** down, over the
chosen dynamic range: zooming in on an emission leaves the mains out, and what had the background color shows up.

### Follow the ridge

The switching frequency of an inverter or a charger moves with the load. Zoom in on the band of the emission and turn on
**Show ▾ → Follow the ridge**: its path shows up over the map, and the information line gives the range it covered, the
RMS, and how much of the stretch it is above the noise.

- **The band** is where the emission is searched. Drag the dashed edges on the map, or type the values.
- **The width** is that of the emission: about 4 bins for a tone, 1 to 3 kHz for a switching frequency modulated by the
  mains. The frequency is the center of gravity of what lies in it, and the RMS is the sum, with the floor subtracted.
- **Only what moves** subtracts the level each frequency has almost all the time. Use it when a stronger fixed line
  holds the path; an emission that stays still goes away with it.
- **Make it a source…** saves the frequency and the RMS over time as a capture. The frequency goes into the time view, at
  the same instant as the signal, and everything a trace can do applies: cursors, measurements, figures, export.
- The **cursors** (C) read the frequency and the RMS of the ridge at each one.

The path is the strongest one without impossible jumps (Viterbi dynamic programming): across a gap in the emission it
runs straight between the two sides, and the line is left out there. Where the band only has noise, the information line
says so. When the emission is a wide cloud, with no clear line on the map, the path is only the center of the strongest
part: check it by changing the resolution, and use what does not change with it. A tone sweeping 30 kHz in 2 s is followed with less than 60 Hz of error in 200 Hz bins; a wide emission, with
less than 250 Hz.

## The harmonics {#harmonicos}

The harmonics of the fundamental (the synchronized FFT of IEC 61000-4-7): for each order, the amplitude, the
percentage of the fundamental and the phase, and the THD; the cursors read the order. The standard uses 200 ms (12 cycles
at 60 Hz). With fewer than 5 cycles in the stretch, the fundamental frequency can be off by nearly 2 %, and the harmonics go
with it: the view says so, and showing more time in the graph is enough.

## XY and power {#xy}

One trace against another (the V × I loop, the hysteresis of a core): the curve, or the density when the stretch has
many samples. The XY opens with the voltage on the horizontal axis and the current on the vertical one; choosing in one
selector the trace that is in the other swaps the two. With one voltage and one current, on either axis, the table gives
**the power per IEEE 1459**: P, S, the PF, the fundamental active, reactive and apparent (P₁, Q₁, S₁), cos φ₁, φ₁, the
non-fundamental apparent Sₙ and the THD of the voltage and of the current, in whole cycles of the fundamental. Two
currents or two voltages have no power, and the table says so. Without the probe's gain the current is in volts at the
pin and the power comes out in V²: set the gain in [Correct the capture's data](#corrigir). Both traces stay at the same
instant (each one's shift applies) and need the same rate.

## The histogram and the statistics {#histograma}

The distribution of the trace values (the columns in linear or logarithmic count, and the cumulative curve) and the
table: the mean, the RMS, the standard deviation, the skewness, the kurtosis, the 1, 5, 50, 95 and 99 percentiles, the
minimum, the maximum and the crest factor. Without a chain, the count is that of the ADC codes (exact), with the
saturated samples and the range usage.

## The events {#eventos}

The list of the trace events, on a graph with one row per type (linked to time) and in a table; **clicking a row
shows the event in the time view**. The types:

* **dips, swells and interruptions** (the trace is a voltage): the RMS of one cycle, refreshed every half cycle,
  against the reference (the given one, or the median of the stretch): below 90 %, 5 % and above 110 %, with 2 %
  hysteresis at the end (IEC 61000-4-30);
* **supraharmonic peaks**: the 200 ms windows in which the RMS from 2 to 9 kHz or from 9 to 150 kHz exceeds 10 times
  the median (windows with a voltage step stay out: the step spreads the fundamental over the spectrum);
* **saturation** (samples at the ADC full scale), **discontinuities** (a jump that does not follow the waveform) and
  **the `ler_adc` log** (overwritten buffers and late samples).

## Power quality {#qualidade}

The indices in windows of 10 cycles (50 Hz) or 12 (60 Hz), synchronized with the fundamental (IEC 61000-4-30): the
frequency, the RMS, the THD (up to the 40th), the K factor (up to the 50th), the crest and form factors, and the RMS
from 2 to 9 kHz and from 9 to 150 kHz. The graph shows one index over time and the 150/180-cycle aggregates (~3 s); the
table has the minimum, the mean, the P95, the P99 and the maximum of all of them. **Mark the events** does the
standard's flagging: windows with a dip, a swell or an interruption (the half-cycle RMS outside 90 to 110 % of the
median) leave the statistics and the aggregates (the hollow circles on the graph). On a current trace, turn the
flagging off. "Copy the windows" takes all the indices of each window to the spreadsheet.

## Transfer {#transferencia}

The H₁ = Pxy/Pxx transfer function from the view's trace (the input) to another (the output), by Welch: the gain
(dB) and the phase with **the 95 % confidence interval** (the band: the Bendat and Piersol confidence circle, with the
noise at the output), and the **coherence** γ² (close to 1: the output comes from the input; close to 0: noise or
nonlinearity). A fine resolution gives fewer averages and a wider interval. The cursors read |H|, the phase and γ² at
two frequencies.

## Bench metrics {#metricas}

The `medir_captura` computations on a trace, to characterize the chain with a known signal: the tone (frequency and
amplitude), the THD, the SINAD, the SNR, the ENOB (corrected for the full scale), the SFDR, the noise (in LSB), the
noise density, the sampling jitter, the phase jump between segments (a lost sample shows up as ~1) and the saturation;
the harmonics in dBc (those folded by Nyquist, hollow). Measure the channel without a chain: with one, the numbers
describe the trace, not the ADC. At the mains, the grid frequency wanders and the phase varies more than one lost sample
would: the jump card stays at "—", and the table says how large a jump would have to be to show.

## The aliasing assistant {#aliasing}

Separates the real peaks from the images with **two to four captures of the same signal at different rates** (e.g.
400, 390.625 and 320 kS/s): a real component stays in the same place in all of them; an image moves, and the
positions tell where it came from. Choose the open sources and the channel; the table gives, for each component, the
input, where it appears in each capture and the diagnosis (real, image, ambiguous: one more rate decides). The samples
are those at the ADC pin.

## The Instrument {#instrumento}

The traces of the view overlaid at the trigger of one of them, as on an oscilloscope: 10 time divisions and 8 value
divisions, the time per division (automatic: two cycles) and the scale per division and offset of each trace
(automatic: the 1-2-5 series). The trigger has the edge, the level and the hysteresis (the noise on top of the level
does not trigger again). **Reject HF** looks for the trigger in the trace passed through a 1 kHz low-pass, forward and
back (no delay): the mains triggers once per cycle even with a burst of supraharmonics on top, which would cross the
level many times; the traces on screen do not change (to trigger on a signal above ~1 kHz, leave it off). **The
persistence** paints each trace stronger where more samples passed; the **average cycle** comes on top, and the table
gives its RMS, peak to peak and mean, and the frequency and the deviation of the trigger period. The RMS and the mean are
over **whole cycles**, even when the screen cuts one in half; with less than one cycle on screen they are the window's,
and the cell says "(window)". The frequency comes from the line through every trigger: a ripple on top of the crossing
does not change it.

## Probe profiles {#perfis}

The probe profiles (the gain and the phase of the probe, the frontend and the ADC, end to end) with the Bode plot of
each one, and which profile each channel uses. The probe correction goes into a trace's chain.

## Aligning two traces {#alinhar}

"Align…" (in the Inspector or in the Analyses menu) measures the delay of a trace relative to another of the same
view, by cross-correlation or by the zero crossings, in the stretch between the cursors or in the visible window, and
applies the time shift that aligns them (in one undo step).

## Crop the capture {#recortar}

One hour at 400 kS/s takes 2.9 GB; ten seconds of it, 8 MB. **Edit the data** (the button in the time view's bar, the
**E** key, a right click on the plot or the palette) keeps on the screen only the section that matters:

1. **Select in the plot:** drag from one side to the other, or pull the two edges. What will leave looks faded, in every
   lane. With the cursors on, the selection starts between them. The mouse wheel still zooms, and the middle button still
   pans.
2. **Set the two sides**, if you want: the fields take seconds (`1 800.3`), `300 ms`, `30 min`, the elapsed time
   (`00:30:00`) and the time of the board clock (`14:32:05.5`). Next to them, the duration, the times and the size of what
   stays.
3. **Crop** (or Enter): the plot slides to the section, and the rest is gone. **Ctrl+Z** brings it back, in the window from
   before. Esc closes the editing without cropping.

The original file is not touched: the section goes to a new capture next to it (`rede 1800-1810 s.bin`), which enters the
project already drawn, with the transformations of the traces ready.

- **In a view with several captures,** all of them are cropped to the same section, in a single undo step.
- **Choose the channels, the rate and the file…** (in the menu next to the buttons) opens the dialog: the capture, the
  section from the cursors, the window or all of it, the channels that stay, the rate, the before and after, the file name
  and the trash.
- **Lossless:** the ADC codes are copied as they are, and the new file is read back and checked before it enters the
  project. The inspector says which capture it came from, the section, the channels and the rate.
- **Reducing the rate** keeps one sample out of so many, after an anti-aliasing filter: what went beyond the new half of
  the rate is removed (100 dB down), instead of folding back to a frequency where it does not exist. The spectrum is valid
  up to 80 % of that half, and the dialog says up to how many Hz before writing. From 200 kS/s to 20 kS/s, for example, it
  goes up to 8 kHz.
- **The project follows:** the traces, the views, the cursors, the annotations and the figure panels move to the new
  time, which starts at 0 s. The summary takes the warning color when an annotation is outside the section, and its tooltip
  lists them; Undo brings them back. In a view with traces from other captures, the view's time stays, and the cropped
  trace moves to where it was.
- **Remove** does the opposite of Crop: the section leaves, and what comes before and after become two captures, each at
  its own time. In the view, what left shows as a gap. The two ends are never joined: the splice would break the phase and
  invent supraharmonics.
- **Splitting the capture** at the two edges of the section is in the menu next to it; at a single point, in the plot's
  right click (**Split the capture here**).
- **Crop the marked regions** (in the same menu) writes one file for each region in the view's annotations, and the new
  captures enter the project next to the current one, which does not change.
- **The original** stays where it is. "Move the original to the trash" is a separate option, unchecked, and is not
  offered for a capture that another source of the project uses, for one from a package or for the sample.

## Bad sections {#trechos-ruins}

A connector that came loose or a saturation in the middle of a long capture spoils the mean, the spectrum and the
statistics of the rest. Instead of throwing the capture away, select the section with **Edit the data** and choose **Mark
the stretch as bad** in the menu next to the buttons. The plot shows it hatched, the samples do not change, and the
calculations start skipping it:

- **The RMS, the mean, the peaks, the histogram and the statistics** use only the other samples. f₁, which needs a
  continuous signal, comes from the largest good part.
- **Welch** leaves out of the average the segments that touch the section; **the spectrogram** and **the IEC bands** leave a
  gap, and the statistics of the bands do not count those windows.
- **Power quality** leaves the 10/12-cycle windows that touch the section without a value, and **the events** do not list
  what is inside it.
- **The synchronized FFT, the harmonics, the power, the transfer function and the metrics** are of a single segment: they
  use the largest part without the section, and the view says so.

The line at the bottom of each view and the measurements table say "without the stretch marked as bad" when it is in the
region. The mark belongs to the capture: it holds for every channel and view, stays in the project, follows the crop and is
undone with Ctrl+Z. To remove it, right-click on it. On a trace with a filter, mark with some slack: the filter spreads
the defect to the sides.

## Correct the capture's data {#corrigir}

A capture made with a blank title, the wrong probe or no gain is fixed with **Fix…** in the inspector, a right click in
the tree or the palette. The dialog shows the title, the description and, for each channel, the quantity, the probe and
the gain (the units per volt; empty, the values stay in volts). The correction goes to a copy next to the capture
(`rede corrected.bin`), which takes its place in the project with the same traces. The samples are the same, the original
does not change, and the copy's inspector tells the previous values.

## Figures {#figuras}

Without a figure, the page tells the next step and the properties stay greyed out until it exists: with no graph in
the project, **Go to Analysis** (plot a channel) or **Blank page** (for an image); with them, **New figure**, with the
graph open in Analysis.

The **Figures** area builds figures for publication: "Make a figure from the view" takes the view in front to a figure
(the panels can be frozen or linked to the view again); the pages give the column width of IEEE or Elsevier, and the
style templates keep yours; the figure is exported as PDF, SVG, EPS, PGF (LaTeX with the document fonts),
**pgfplots** (the code and the data in tables, editable in LaTeX), PNG or TIFF, or copied. The **reproducible
package** (`.zip`) keeps the figure, the data and the program that redraws it, and a notebook (`analise.ipynb`) to
continue in Jupyter: the figure, its points and, with `supraharmonicos.api` and the captures, the signals of each trace
with the same recipe (the filter, the probe and the DC; the other steps exist only in the interface, and the cell
warns). "Export the view data…" writes the numbers as CSV, HDF5, WAV (64-bit floating point, in the units; raw, the
codes as 16-bit PCM) or binary COMTRADE 1999 (the `.cfg` with the `.dat`), to open in another power-quality or audio
program. With the optional libraries (from the source code), also as **Parquet** (pandas, polars and DuckDB) and **TDMS** (LabVIEW
and DIAdem); without them, the two are not in the list. **Capture** writes the traces into a new capture, which enters the project as a source: the **derived source**,
to measure, compare or export the already filtered or corrected signal as if it were a capture (of any size; it starts
at 0 s, and the instant of the section stays in the provenance next to it).

**The original data goes out**, as the capture recorded it, unless you ask for something else in the dialog:

- **Apply the transformations of the traces** writes each trace after its chain (the filter, the probe, the integral…).
- **Filter only in this export** applies a filter to the traces that go out with no transformation, without changing the
  view.

Both start unchecked on every export, and the dialog lists what each trace gets. The file name gains "filtrado"
(filtered), and the metadata says that the original data is not in it. The filter starts before the section, so the ends
of the file are those of the whole capture filtered, with no transient.

**A new figure is ready to publish.** **+** makes the figure of the time view open in Analysis with three cycles of the
mains, its spectrum, the titles and the units. If the project has no spectrum yet, it is opened in Analysis, with Welch's
method. Without the mains in the signal (a test tone, a short stretch), the time panel shows what the view shows. The
**Make a figure from the view** button, in Analysis, takes only that view, with its zoom.

**The screen.** On the left are the things to put on the page and the list of layers; in the center, the page, with the
toolbar above it; on the right, the properties of what is selected: the page, a panel or an object. The page opens at the
size that fits the screen; the magnifier button shows it at real size (the true millimeters, to check the lettering), and
the choice is remembered. **Export** is at the top right, and its arrow has the export options, copy, export all and the
package.

**The insert panel** has five tabs, each with a search: **Figures** (the project's), **Views** (Analysis's), **Shapes**
(texts, lines, arrows, shapes, callouts, reference number, legend, QR code and image), **Templates** (the ready-made pages,
your templates and the recipes) and **Images** (the recently used ones). Drag onto the page, or click and draw on it;
double-click puts it in the middle. An image file can be dropped straight onto the page, and **Ctrl+V** pastes a copied
image.

**The toolbar** creates with the mouse, and each tool has a letter: **V** select, **T** text, **S** arrow, **L** line,
**B** polyline (click each point, and double-click to finish), **R** rectangle, **O** ellipse, **C** callout and **N**
reference number (drag from what it points at to where it goes).

**One click, the right edits.** Click a curve, an axis, its numbers, the legend, a text, a shape, an image or the page
background: its edits show up in a bar next to it, and the properties on the right show the rest. For a curve, for
example, the bar has the color, the width, the dashes, the fill under it and the name in the legend. **Esc** closes the
bar, and **Bar next to what was clicked**, in Settings → Appearance, turns it off.

**Moving and arranging the objects:**

- **drag** to move; the **handles** change the size, and the one above, away from the box, rotates. **Shift** moves in a
  straight line or keeps the proportions; **Alt** takes a copy or, on a handle, stretches from the center;
- **the guides** show up when an edge or the middle lines up with another object, with the margins or with the middle of
  the page, and when the gaps become equal. The magnet and the angle in the footer work here too, and **Ctrl** during the
  gesture inverts the magnet;
- **Shift and click** add to the selection, and a rectangle dragged on the background selects what it covers. With several
  selected, the bar aligns, distributes and matches them;
- **the arrow keys** move 1 mm (10 mm with Shift, 0.1 mm with Ctrl);
- **Ctrl+C**, **Ctrl+X**, **Ctrl+V** and **Ctrl+D** copy, cut, paste and duplicate, also from one figure to another;
  **Ctrl+G** groups (**Ctrl+Shift+G** ungroups), **Ctrl+L** locks, and **Ctrl+]** and **Ctrl+[** change the order (with
  Shift, all the way to the front or to the back);
- **double-clicking** a text edits it right there: **Ctrl+Enter** or a click outside saves, and Esc gives up.

**The layers**, at the bottom left, list the panels and the objects, the front one first. Drag to change the order, use the
eye to hide and the padlock to lock; double-click changes the name.

**All view types** become panels: besides time and spectrum, the spectrogram (with the color bar), the bands, the
harmonics and the histogram (as bars), the quality, the events, XY, transfer, the metrics, the Instrument and the probe
profiles. The figure shows what the view shows, in the figure style and with the light theme colors. Frozen, a panel
of these types warns instead of drawing.

**The style of the whole figure:** the trace **palette** (Okabe–Ito, safe for color blindness; the application's;
shades of gray with dashes, for black and white; viridis), the minor ticks and, panel by panel, the x and y scale (the
spectrum in log on both), the format of the y numbers (scientific, engineering, fixed decimals) and the harmonic order
on a second x above the spectrum (50 or 60 Hz). A trace's style in the panel still wins over the palette.

**Editing the graphs with the mouse, on the page itself:**

- **hovering** over an element outlines it; **clicking** chooses it and opens its field. The elements are the curves, the
  axes, the label (a), the axis names, the legend and each of its entries, the annotations, the inset, the grid
  divisions and the bottom edge of the page;
- **dragging** the legend releases it anywhere; the label and the axis names move (in pt); the annotation moves whole
  (a locked one does not); the inset moves, and changes size from the bottom right corner; dragging the data changes
  the panel limits, and **Ctrl and the wheel** zoom them; **double-clicking the data** returns them to the view's; the
  divisions between the panels change the heights and widths; the bottom edge changes the figure height. Each drag is
  one undo step;
- **the magnifier:** **Ctrl and dragging** a rectangle on the data puts the panel inset with that stretch and the
  connector lines (an inset that was already there gives way to it, in the same corner);
- **the guides** show up when the element touches the edge or the middle of an axis, of the inset or of the page, and
  it snaps; **Alt** releases it;
- **the keyboard:** the arrows move the chosen one 0.5 pt (with Shift, 5 pt); Tab and Shift+Tab go from one element to
  another; Esc releases it; **Ctrl+D** duplicates the chosen panel and **Delete** removes it (with an element chosen,
  hides it); **Ctrl+Shift+C** copies the panel style (the legend, the scales, the numbers, the texts, the trace style)
  and **Ctrl+Shift+V** pastes it onto another;
- **double-clicking** (or Enter, or F2) a text edits it right there: the label, an axis name, an annotation text or a
  trace name in the legend. With `$`, the math preview shows below; Enter saves, Esc gives up.

**The recipes**, in the **Templates** tab: **Time and spectrum** (the same figure as **+**) and **All views** (the ones open
in Analysis, up to six, in one or two columns).

**Right-clicking** a curve name in the legend changes its color, thickness, dashes and marker right there.
**Right-clicking** an element of the page has its style, hide, "As in the view" (back to automatic) and "Go to the
view" (Analysis, at the panel's stretch). **Dragging a view** from the project tree or from the **Views** tab onto an empty cell makes a panel; onto a panel, it replaces its view. **Shift and dragging** a panel swaps
it with another, and from the corner it stretches it over the neighboring cells. The **ruler** in mm (with the
journal's column marked) is at the top and on the left, and **Ctrl and the wheel** outside the data zoom the page (25
to 300 %).

**The grid and the panels:** the weights of the rows and columns, the gap between the panels (in the page properties) and
the cell left empty on purpose, dashed on the page (only on screen). **The image panel** ("Image…", in the panel properties)
puts a photo of the bench or the circuit diagram next to the graphs, in its own proportion (the reproducible package
does not carry it yet). The figure list shows each one's thumbnail and changes order by dragging.

**Texts and the legend:** the panel title (in the middle, next to the label), the size and bold of a single text (the
title, the label, the axis names), the columns, the frame and the background of the legend, the order of the entries
(dragging in the list) and the hidden ones, and the figure's **single legend**, at the bottom and outside the panels.
**"Apply the style to all figures"** carries the style in one step, and the **figure templates** (the grid, the style,
the page and the texts, with a name) are in the **Templates** tab. **"Real LaTeX in the text"**, in Style, typesets the
whole text with the installed LaTeX (with its commands, in Times or Helvetica); without LaTeX, the figure comes out as
before, and the check warns.

**The free page.** On the sheets from A4 to A0 and on the banner, the panels start free: each one goes anywhere, is resized
by its handles and lines up with the objects. On the column pages, the panels follow the grid, and **Free from the grid**,
in the panel properties, releases them (**Free layout**, in the page properties, does the same and brings it back). On a
free panel, dragging moves it; **double-click enters its data**, to pan and zoom, and Esc leaves.

**A page of any size.** In the page properties: the width and the height in mm, cm, inches or pixels, the button that turns
the sheet, the background color or image, the **margins** (guide lines, which are not printed) and the **bleed**: how far
the background runs past the edge, for the print shop to trim. It only goes into the file with **With the bleed** checked
when exporting.

**The check** below the page points out what the journal rejects or the reader cannot see: lettering smaller than the
profile minimum (for IEEE, 8 pt), a line thinner than 0.5 pt, the raster part below 300 dpi, two colors that get mixed
up in grayscale (in the profiles that go to paper) or in color blindness, one text on top of another and an axis
without a unit. **Fix** solves what can be fixed (one undo step); **Show** chooses the panel of the warning.

The preview only rebuilds the page when needed: changing the color of a trace, the legend or a dragged text replaces
only what changed. In a continuous adjustment (spinning a number, dragging), it comes out first at half resolution,
right away, and then in full.

**Vector output in one gesture:** **Ctrl+E** (or the page bar's "Export") writes the figure to its last file, without
the dialog (the first time asks where); **Ctrl+Shift+E** opens the export options. The **Drag** handle, on the page bar,
carries the file (as PDF, or in the chosen vector format) to the file manager, Inkscape, LibreOffice or the browser.
Copying puts the PNG, the SVG and the PDF. **"Keep exported"**, in the export options, links the figure to a file (the PDF
the paper's LaTeX includes): it is written again at every change of the figure or of the linked view, and the link goes
with the project.

**Export profiles** (IEEE, Elsevier, FAPESP report, slide, or "by the page template") give the formats and the dpi of
each destination; several formats come out at once (the PDF and the PNG together), with the name from the pattern
(`{figura}`, `{data}`, `{hora}`, `{formato}`, `{dpi}`, `{projeto}`, `{n}`). **"Export all"** writes the project
figures to a folder, each by its profile, with a single notice at the end.

**pgfplots** writes a `.tex` with one `axis` per panel, at the same place and size, and each curve in a CSV table in
the `<name>-dados` folder, next to it: in the document, `\usepackage{pgfplots}` and `\input{figura.tex}`. The numbers
and the lettering are the document's. Copied, the figure carries the data inside the `.tex`.


## The capture report {#relatorio}

"Capture report…" (Ctrl+Shift+R, also in the project menu) writes a page with the visible traces of the open time
view (or of the one the open view follows), each over the whole stretch and with its chain:

- for each capture, the header (the same as the inspector's), the integrity of the samples and the warnings;
- for each trace, the quality indices (the statistics of the 10/12-cycle windows, without the flagged ones), the 12
  IEC bands with the highest P95, the events and two figures (the bands by frequency; the RMS and the THD over time);
- the provenance: the channel, the capture and the chain of each trace, the application version and the date.

As `.html`, the figures go inside the page (a single file, which opens in the browser and prints); as `.pdf`, it comes
out in A4. The computations run in a task, like those of the views, and the numbers follow the decimal separator from
the settings.

## Batch analysis {#lote}

"Batch analysis…" (in the project menu and in the palette) computes the same indices on each capture of a folder (with
the subfolders: sessions of several days), one row per capture and channel, on the channel without transformations
(the physical value with the capture gain): the mean frequency and RMS, the THD and the RMS from 2 to 9 kHz and from 9
to 150 kHz (the P95 of the IEC 61000-4-30 windows, without the flagged ones), the largest IEC band (the P95), the
events, the flagged windows and the integrity (the CRC). "The first 60 s" or "10 min" of each capture make a long batch
run fast. The graph shows the **trend** of the chosen column over time (the start recorded in the header), one trace
per channel; "Export CSV…" writes the table, and double-clicking a row opens the capture in the project. A `.h5` with
the `.bin` of the same name next to it stays out (it is its export).

### The campaign

The same computation joins the IEC bands of all the captures in **clock intervals** (10 min, or the one you choose before
computing): each interval keeps the RMS of the windows that fall in it, from any capture. The tabs next to the trend show,
per channel:

- **Percentiles per band**: the CP95 is the level the band does not exceed in 95 % of the intervals (also the CP99, the
  CP50 and the maximum).
- **Duration curve**: the part of the time the level is reached, in the chosen band or in the root sum of squares of all.
- **Hour × band**: the CP95 of each hour of the day (local time), to see what turns on at night.

The **coverage** says how much of each interval has data: a 1-min capture every 10 covers 10 %. With the minimum coverage,
the intervals below it stay out. "Export CSV…" writes the numbers of the open tab.

IEC 61000-4-30 aggregates over 150/180 cycles (about 3 s) and over 10 min. Here the intervals are seconds counted on the
clock, and the windows are 200 ms; for an assessment against the standard, check there the interval, the percentile and the
length of the campaign.

## Batch recipes and scripts {#scripts}

Three ways give the same number as the screen, outside it:

- **"Save the analyses as a Python script…"** (in the project menu) writes a `.py` that opens the same captures, applies the
  same transformations and redoes the analysis of each open view, over the same stretch. The start of the file lists the
  steps of the project. It only uses the `supraharmonicos` package: it runs without the window, on a server or on another
  computer.
- **The batch recipe** runs the analyses you choose on many captures: a text file says which, and `adc_tool.py lote` writes a
  CSV summary. See the section "O lote por uma receita" of `docs/user-guide.md` (in Portuguese).
- **The console**, below.

## The Python console {#console}

The **Console** tab of the bottom panel (Ctrl+Shift+K) runs Python with the project at hand. The names are in Portuguese, like
the engine's:

| Name | What it is |
|---|---|
| `projeto` | the captures (`projeto.capturas`) and the views (`projeto.vistas`, `projeto.vista("Espectro")`) |
| `vista_ativa` | the view in front: its type (`tipo`), parameters (`parametros`) and traces (`tracos`) |
| `api` | the engine, `supraharmonicos.api` |
| `np` | NumPy |

```python
vista_ativa.analisar()  # the computation of the view, with its measurements
x = vista_ativa.tracos[0].entrada()  # the signal of the trace, over the stretch of the view
np.percentile(np.abs(x.sinal), 99.9)
api.analisar("espectro", x, resolucao_hz=20)  # another analysis of the same stretch
```

**Enter** runs a whole command; in a block (`for`, `def`) it opens the next line, and an empty line ends it. **Shift+Enter**
always opens a line, **Tab** completes the name, the **↑** and **↓** arrows bring the previous commands back, and **Ctrl+C**
stops what is running. A long computation does not freeze the window.

What the console sees is a picture: changing `projeto` there does not change the project. The names are refreshed at each
command, and yours stay.

## Extensions {#extensoes}

An extension is an analysis written in Python, by you or by someone else. It shows up in the **Analyses** menu, under
"Extensions", with a field for each parameter, and also works in the console, in the saved script and in the batch.

**They come turned off.** An extension is a program that runs with your permissions: it can read, change and delete your
files. Turn them on (in Settings → Extensions) only if you wrote the ones in the folder, or if you trust whoever wrote them.

To write one: in Settings → Extensions, "Create the example" writes a small file to the extensions folder. Change it and click
"Reload".

```python
import numpy as np
from supraharmonicos.api import analise


@analise(nome="Peak over RMS", parametros={"percentil": 99.9})
def peak_over_rms(entrada, percentil):
    x = np.asarray(entrada.sinal)  # the stretch, in the unit of the trace
    rms = np.sqrt(np.mean(x**2))
    return {
        "peak_over_rms": np.percentile(np.abs(x), percentil) / rms,  # a number: a measurement
        "rms": (rms, entrada.unidade),  # with its unit
        "time_s": np.arange(0, len(x), 100) / entrada.taxa_hz,  # the vectors: the graph
        "magnitude": np.abs(x[::100]),  # (the first column is the x)
    }
```

- `entrada` (the input) has the signal (`sinal`), the sampling rate (`taxa_hz`), the unit (`unidade`), the sample of the
  capture where the stretch starts (`inicio`), the probe profile (`perfil`) and the header (`cabecalho`).
- With `entradas=2`, the analysis compares two traces: the other one comes in `entrada.segundo`.
- The type of each parameter's default chooses the field: a number, a text, or on and off.
- An error of the extension shows up in the view, and the application goes on.

A package installed in the same Python can also bring extensions, with the `sh_analyzer.extensoes` entry point group. In the
application from the installers, only the files of the folder count.

## Publishing the data {#publicar}

"Prepare for publication…" (in the project menu and in the palette) builds a folder ready for a data repository, such as
Zenodo, which is free. You fill in the title, the description, the authors (with the ORCID, if any), the license and the
funding; **nothing is uploaded**. In the folder:

| File | What it is |
| --- | --- |
| `dados/*.h5` | each capture of the project in HDF5, with the raw samples and the calibration, checked against the board CRC |
| `analise.shproj` | the project, which reopens here with the captures of the folder (photos of the figures go in `imagens/`) |
| `proveniencia.json` | the origin of each capture and the chain of each trace, spelled out |
| `ro-crate-metadata.json`, `datacite.json` | the metadata for machines, in the RO-Crate 1.1 and DataCite 4 formats |
| `README.md`, `CITATION.cff` | the description, the table of captures, how to read them in Python and how to cite |
| `SHA256SUMS.txt` | the sum of each file |

The paths on this computer do not go into the folder. **The capture header goes whole** (the title, the description, the
board and the command line): check it before uploading. If the repository lets you reserve the DOI first, put it in the
form, and it goes into the citation and the metadata.

## Acquisition {#aquisicao}

The **Acquisition** area talks to the board (over USB, over the local network or through the simulator): the
**Overview** (the board, the system and its health), **Capture** (the channels, the quantities, the probes, the
ranges, the rate and the duration; the progress and the live signal), the **Routines**, the **Files** (the board's
captures, brought to the computer), the **Terminal**, **Diagnostics** and **Maintenance** (the firmware, the system,
the rescue). The simulated board lets you try everything without the real board.

**The block.** The capture arrives block by block: the block is the PRU buffer, and nothing shows up (neither the live
view nor the file) before the first one. With **Automatic**, the default, each block takes ~0.25 s at any rate (5,000
samples at 20 kS/s, 100,000 at 400 kS/s) and, with a duration, the blocks add up to exactly the duration. **Custom**
asks for the samples in each block (from 1,024 to 1,048,576, all channels together) and starts from the size Automatic
would give; a larger block only delays the first one, and one that takes more than 5 s to fill gets a warning. The text
below gives the size and the time of each block. **Check first** measures 1 s, at any rate. A board with firmware
older than v1.1.5 asks for the update (in Maintenance).

On the board, `./ler_adc resumo ARQUIVO.bin` shows the signal of each channel of a capture (the minimum, the maximum,
the mean, the RMS, the peak to peak, the saturated samples and the frequency) without the PRU and without `sudo`;
`coletar.sh` uses it to check each capture.

**One capture at a time.** The board runs one capture at a time: if another one is already running (from a terminal,
from `coletar.sh` or from another computer), the new one waits **in the queue**, without touching the PRU, and starts
when the other one ends. The bar says "In the queue", and the output shows whose capture is on the board (the
process, the file and the time it started). **Stop** takes the capture out of the queue without recording anything.

**During a capture**, the board chip, in the top bar, "breathes": from any area you can see that the board is busy.

**The bar beside each live graph** is how much of the ADC range the last block used: green, orange above 90 % and red when
the signal reaches the end of the range. Red means the signal was **clipped**: stop and choose a larger range for the
channel. The thin line is the highest value since the start, and the tooltip gives both numbers. The bar has the **peak
hold** of instruments: it rises at once and falls over 0.3 s, so that a short peak can be seen. In Settings → Appearance you
can turn it off (the bar shows each block as it came); with reduced motion, it does not fall gradually either. It is only
the bar: no measured number goes through it.

## The keyboard and the screen reader {#acessibilidade}

**Tab follows the order in which the window reads.** In Analysis: the top bar, the project, the view tabs, the view, the bottom
panel, the inspector and the status bar. From the end it goes back to the start, and Shift+Tab walks the other way. In a group of
single-choice buttons (Analysis, Figures, Acquisition), Tab stops only once, and the arrow keys choose.

- **In a graph** with the focus: the arrows move, + and − zoom in and out, and Esc drops the chosen cursor or annotation.
- **Ctrl+K** opens the palette: any command by name, without the mouse.
- **F1** opens this guide at the section of what is on the screen.

**With a screen reader** (Orca on Linux, NVDA on Windows, both free), every control has a name: icon-only buttons say what they
do, fields say their label ("Probe of channel 1"), and the views, their graph and their table say the name of the view. What the
graph draws is not read. Its numbers are in the tables (the **Measurements** and the one of each analysis), which can be read cell
by cell and copied with Ctrl+C.

**What has been checked.** At every change of the program, a test goes through all the areas, views, board sections and dialogs,
and asks the system for the name of each control where Tab stops, the same one the reader receives. Listening with Orca and with
NVDA, by a person, **has not been done yet**. If something is read wrong, report the control and what the reader said.

## Settings {#configuracoes}

Each page groups the options in cards, with the explanation of each one beside it; the page scrolls when it does not
fit. The theme, the **loading screen** (the animation while the application loads, at startup: eleven designs, in a grid of
thumbnails that move under the mouse, **Random**, which draws among the ones ticked in the grid, or **None**; **View** shows the
chosen one at the right size; the window appears ready), the **accent color** (that of the selection, the focus and the main buttons), the **contrast** (high: the
pure background, the text and the borders strongly marked), the **density** (compact puts more rows in the tree and in
the tables), the interface **scale** (90 to 150 %, also through Ctrl+= and Ctrl+−; applies on reopening; on Windows, over the size the
interface has on Linux on the same screen, or over the Windows scale with **Follow the Windows scale**), the
**language** (Portuguese or English; "the system's" uses Portuguese on a system in Portuguese and English on the
others; applies on reopening), the **shortcuts** (changing one of them warns about a conflict), the number format (the
decimal separator), the SI prefixes on the axes, **OpenGL in the graphs** (the graphics card draws: helps with many live
traces; turn it off if the graph flickers), the folders (the data, the probes and the cache), **reopen the last
project** when opening the application and the **cache**: the pyramids, the transformed traces and the extracted
packages, each with its limit (going over it deletes the least used; what is open stays) and "Clear".

**Back to default:** an option that is not at its default gets, beside it, the button that resets only that one. In
**Reset**:

- **Factory settings** (**Restore…**): every option goes back to its default, and the window and the panels to the
  factory layout; the application reopens. The projects and the captures stay, and so do the recents, your units, the
  saved figure styles and templates, the layouts and the known boards;
- **The application's data on this computer** (**Delete everything…**), to uninstall without leaving anything behind
  or to reinstall from scratch: deletes the whole configuration, the cache, the log, the automatic recovery, the saved
  limit curves, the board's SSH key (the first connection afterwards asks for its password again) and the board
  passwords in the system keyring. The confirmation shows each item with its size. The projects, the captures and the
  chosen folders stay (from a chosen cache folder, only what the application created in it goes); the application
  closes right after.

Both are also in the command palette (Ctrl+K).

**Updates:** on opening (at most once a day), the application asks GitHub for the latest published version. Only that
goes in the query, nothing of yours ([privacy](https://github.com/Canela-san/SH-Analyzer/blob/main/docs/privacy.md#privacy)).
With a new version, a notice in the top corner shows the version and **What's new** and offers:

- **on Windows and in the AppImage**, **Update now**: downloads the new version, checks the SHA-256 sum published with
  it, closes the application (offering to save the project) and opens it again already updated. The new AppImage takes the
  place of the old one, under the same file name, and the menu shortcut still works;
- **on Linux installed through apt**, nothing to do here: the new version arrives through the system's Software
  Updater (or `sudo apt upgrade`);
- **installed from the Microsoft Store**, nothing to do here: the store updates it;
- **in the `.tar.gz` folder and on macOS** (and in an AppImage kept in a folder you cannot write to), **Download**,
  which opens the version's page.

Once the notice is closed, a **yellow button with the new version** stays in the top bar, next to the notebook, until
it is installed (also on the next openings); clicking it shows the notice again. **Skip this version** removes it.

**Updated while it is open** (by apt, for example), the application notices when you return to the window, and the yellow
button becomes **Reopen**: it closes (offering to save the project) and opens the new version on the same project. Reopen it
soon: what the open window had not loaded yet stayed in the old program. The cache of the previous versions is rebuilt, and
leaves the disk on the first opening.

**On macOS, the first time:** the application is not notarized by Apple (that needs Apple's paid account), and macOS
refuses the first double-click. From macOS 15 on, open **System Settings → Privacy & Security** and click **Open
Anyway** (near the end of the page); on earlier ones, right-click SH-Analyzer in Applications and choose **Open**. It
is only once: afterwards, it opens normally.

**Checking a downloaded installer:** without the paid Windows and Apple signatures, the proof that the file came from
the repository is a different one. Each release has the `SHA256SUMS` (the checksum of each file) and the SBOM
(`.cdx.json`, the list of libraries and versions inside the package), and GitHub keeps a provenance attestation for
each file: who built it (the installers workflow), from which commit. In the folder of the downloaded file:

```bash
sha256sum -c SHA256SUMS --ignore-missing                              # the checksum matches ("OK")
gh attestation verify sh-analyzer-1.1.5-windows-x64.exe --repo Canela-san/SH-Analyzer   # the attestation matches
```

`gh` is the [GitHub command line](https://cli.github.com/). On Windows, without `sha256sum`, PowerShell computes the
checksum: `Get-FileHash sh-analyzer-1.1.5-windows-x64.exe`, and the result must be its line in `SHA256SUMS`.

**Skip this version** no longer warns about it. The check can be turned off in Settings → Updates, where there is also
**Check now**.

**About:** the version, the credits (created by Gabriel Canela, [@Canela-san](https://github.com/Canela-san) on
GitHub), the [repository](https://github.com/Canela-san/SH-Analyzer), the license (PolyForm Noncommercial 1.0.0: free
for research, teaching and personal use), the release notes and two copy buttons: the software **citation** (for the
bibliography) and the **system information** (the versions of the application, Python, Qt and the libraries), to paste
in a problem report. It also opens by clicking the version, in the corner of the status bar, and from the palette
("About SH-Analyzer").

**When a graph draws wrong** (a trace that disappears on a zoom, a drawing that changes where the mouse passes):

1. **before closing the view**, press **Ctrl+Alt+Shift+G** ("Record the state of the graphs", also in the palette).
   It writes a `graficos-….txt` file to the log folder (the notice says where) with the geometry of each open graph and
   the last zoom changes, without the data;
2. then, **Ctrl+Shift+F5** ("Redraw the graphs") rebuilds and repaints all of them. If it fixes it, say so in the
   report;
3. send the file with the report (what you did before, if you remember).

**When a graph stutters:** **Ctrl+Alt+Shift+Q** ("Show the frame time") shows, in the corner of the window, how long each
frame takes while you drag and zoom. Below 16 ms is smooth on a 60 Hz screen. With it on, Ctrl+Alt+Shift+G records these
numbers too.
