v1.0.1 fixes an error that could show up when closing the window in the middle of an automatic export (the "Keep exported" of Figures).

v1.0 is the complete version of SH-Analyzer: figures editable with the mouse, panels side by side or floating, and the look the way you like it.

- **Figures, right on the page:**
  - choose, drag, stretch and type in place on any element (the legend, the axis names, the label, the annotations, the inset), with guides, the ruler in mm and zoom;
  - every view type becomes a panel; so does the image (a photo of the bench, a diagram); the grid with weights, gap and empty cells;
  - free layout (the pasteboard): panels anywhere on the page, with Shift and the mouse;
  - the whole style: palettes for color blindness and for gray, log scales, the panel title, free texts with arrows, the legend (columns, frame, order), figure templates and "apply to all";
  - the check before exporting flags small lettering, thin lines, low raster, colors that get mixed up, overlapping texts and axes without a unit, with "Fix";
  - real LaTeX in the text, when it is installed.
- **Vector output in one gesture:** Ctrl+E without a dialog, dragging the page out of the application, copying as PDF, "keep exported", "export all" and the journal profiles (IEEE, Elsevier, FAPESP, slide); and **pgfplots**, with the code and the data in tables editable in LaTeX.
- **The window:**
  - panels side by side or floating, with the pin, the opacity and tabs that become windows;
  - focus mode, saved layouts, the undo history, rebindable shortcuts and the interface scale;
  - the search (Ctrl+K) finds the views, the traces, the annotations and the notebook pages;
  - the accent color, high contrast, instant theme switching and the option to reopen the last project.
- **Annotations:** the list of all of them, the target that snaps to the data, the measurement (RMS, peak to peak, frequency) and saved styles; copy and paste between views.
- **The notebook:** formulas, export to PDF and HTML, the project page, tables that align on their own (Tab moves between cells) and "cited on N pages" in the Inspector.
- **Acquisition:** the summary of each channel computed on the board, much faster (`ler_adc resumo`), and optional OpenGL in the graphs.

v1.0 projects use format 9: v0.9.1 does not open them (it asks to update the application).

From v1.0 on, SH-Analyzer is distributed under the **PolyForm Noncommercial 1.0.0**: free for research, teaching and personal use; commercial use needs a license from the author. Earlier versions remain under MIT.
