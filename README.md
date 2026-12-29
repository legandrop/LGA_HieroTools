<p>
  <span style="font-size:1.6em;font-weight:700;line-height:1;">LGA HIERO TOOLS</span><br>
  <span style="font-style:italic;line-height:1;">Lega | v4.035</span><br>
</p>
<br clear="left">

**What's new:** [Releases](https://github.com/legandrop/LGA_HieroTools/releases)

These tools were developed for my own post-production pipeline in Hiero / Nuke Studio.
Some of them can be useful right away in other environments; others require adapting naming conventions, track structure, production integration, or internal services.
I am sharing this repository both for the reusable tools and as a reference implementation for panel-driven workflows inside Hiero / Nuke Studio.

## Installation

- Copy the contents of this folder into your `.nuke/Python/Startup` directory.
- Restart Hiero / Nuke Studio.
- Review Pic and the Shift+Click of Viewer | Snapshot open the image in [FrameRev](https://github.com/legandrop/LGA_FrameRev_Release/releases), LGA's annotation app, which is installed separately (version 0.265 or later). Open FrameRev once after installing it, so Hiero Tools can find it. Without FrameRev, those two actions show a message instead.
- The installer also adds one line at the end of the `init.py` of your `.nuke` folder, unless it is already there. Without it, Nuke Studio prints `Can't restore panel 'com.lega.…' because it hasn't been registered.` for every Hiero Tools panel at startup, because it restores the saved workspace before the panels load. If you install by hand, add it yourself; Hiero Tools works the same without it:
  `nuke.pluginAddPath("./Python/Startup/LGA_HieroTools/LGA_NKS_NukeInit")`
- If you are adapting the tools to your own environment, review any pipeline-specific integrations first, especially:
  - Flow Production Tracking / ShotGrid
  - Wasabi / S3 access
  - PipeSync-related paths and data
  - Studio-specific clip naming conventions
  - Track names such as `_comp_`, `_roto_`, `_cleanup_`, `_compRev_`, `EditRef`, `aPlate`, and `BurnIn`
  - Track naming logic documented in [docs/Docu_Logica_Nombres_Tracks.md](LGA_HieroTools/docs/Docu_Logica_Nombres_Tracks.md)

## User Settings

Some Hiero Tools settings are stored outside the repository so user preferences survive updates.

- **Windows:** `%APPDATA%\LGA\HieroTools\`
- **macOS:** `~/Library/Application Support/LGA/HieroTools/`
- **Fallback:** `~/.config/LGA/HieroTools/`

Current persisted settings:

- `CreateV000.ini`: stores the `Create v000` handle value.

## Reusability

- **Broadly reusable:** several tools in `Viewer | TL`, parts of `Edit`, parts of `Review`, and `ClipColor`
- **Reusable with adaptation:** `Projects`, some `Review Status` utilities, and some comparison / reconnect tools
- **Strongly pipeline-specific:** most of `Review Status`, `Shots | S3`, and `Assignee`, plus anything tied to Flow Production Tracking, Wasabi, PipeSync, or studio naming rules

## Panels Overview

"Flow" below stands for the server of each project: Flow Production Tracking for
PipeSync projects, ShotSync for the projects that live there. In Client every
project uses the app that has it, PipeSync Client or ShotSync, and nothing
is written when that is not clear. In a Client project in ShotSync, shots can't be
created from Hiero, and Modify Shot leaves the shot status, the description and the
list of tasks as they are.

### Review Status Panel

Tools for the Flow review cycle: pull current data, inspect shots, create review
snapshots, and push context-valid review/delivery states. The runtime module and
dock id remain `LGA_NKS_Flow_Panel` / `com.lega.FPTPanel`; only the visible title
and private folder changed.

Internal reference: [Review Status Panel](LGA_HieroTools/docs/LGA_NKS_Flow_Rev_Panel_README.md).

- **Pull Status**  
  Click: pull all shots from the timeline.  
  Shift+Click: pull only the selected shot.
  In ShotSync projects it first brings the local data up to date, with Nuke Studio
  still responsive. If that fails, it pulls anyway and tells you how old the data is.
  Clicking a result row jumps to that shot. With **Shot Info** ticked, it also
  shows Shot Info for that shot and task, and the results window keeps the
  focus.
  The results window lists every shot of the pull, changed or not (unchanged
  ones show the same Previous and New Status), so the filter can show, say,
  every shot in Review Dir. It opens against the right edge of the Nuke Studio
  screen, leaving
  the viewer free. The **filter** icon, at the right of the header, opens the
  list of task statuses (the same one as in
  PipeSync, with the statuses of the current context and how many shots are in
  each). Tick the statuses you want to see and press **Apply**; Shift+click a
  status to show only that one. **Only in review** (the default) keeps just
  the per-person reviews (Review Lega, Review Javi, Review Juano, Review
  Charly...), and **Only for me** just your own. The icon turns colored while
  some status is hidden. If the filter leaves nothing to show, a message
  replaces the table. It only filters the list: the pull updates all clips
  either way. The filter, **Shot Info** and **Keep on top** are remembered
  between pulls and sessions.
  Every pull also puts a red marker in the middle of each keyshot of the
  timeline (the shots with the red diamond in PipeSync), rebuilt from scratch
  each time so they follow the shots if the edit moves. Keyshots also show
  that red diamond at the right of their **New Status** cell.
  Each row has a download cell next to **v_NKS**: clicking it downloads the
  latest version of that row's clip from Wasabi S3, the same as **Download
  Clip** in the Shots | S3 panel, without selecting the row or the clip in the
  timeline. When the timeline is behind Flow (**v_NKS** lower than
  **v_Pub**), the **v_NKS** cell and the download cell turn violet.
- **Shot Info**  
  Shows shot information and version comments for the task resolved from the
  active context (Comp, Roto, Cleanup, or another enabled task scope).
  There is only one Shot Info window: opening it again (from this button,
  Shift+T, Prev/Next Rev or a Pull Status row) replaces its content where you
  left it. The first one opens against the left edge of the screen, as tall
  as its content up to a maximum height. It never takes the keyboard focus,
  so your shortcuts keep working in Nuke Studio. **Keep on top** (on by
  default) keeps it above the other windows.
- **Review Pic**  
  Creates a snapshot of the whole viewer without the black area around the
  image, saves it with its frame number, and opens it in
  FrameRev to annotate it. Saving in FrameRev writes the annotation into that
  same picture, which is then sent together with the review notes.
- **Review / delivery state buttons**

  Generated from Flow's context policy rather than a duplicated list. Studio
  and Client expose only their valid review/delivery states, in Flow order.
  Each button's tooltip lists the gestures it accepts.

  Click: sets the task to that state in Flow and colors the clip (selected
  clips, or the one under the playhead). States that ask for a note send it to
  the clip's Flow Version; Rev Dir and Corrections also clear the clip tags.
  Shift+Click (states with a note, one clip): same, but lets you pick which
  Flow Version gets the note.

  **Rev Dir** Ctrl+Alt+Click (Studio only, one clip): writes the **Submission
  Note** for the delivery slate. It opens the usual note dialog with two extra
  selectors, *Submitting For* (WIP, FINAL or any custom value) and *Media
  Color*, preloaded with what the exact Flow Version already has. The text is
  stored in that Version's custom fields instead of a Note, so it is not sent to
  the artists. If the task is already in the delivery queue, it offers to save
  only the note without moving the task back to Review Dir.

### Assignee Panel

Tools for assigning artists to Flow tasks and managing related Wasabi access policies.

- **Get Assignees**  
  Gets the users assigned in Flow for the selected tasks, with comp used by default. If multiple clips are selected, it processes all of them; if only one clip is selected, it uses the playhead.
- **Clear Assignees**  
  Click: removes assignees in Flow for the selected tasks, with comp used by default. If multiple clips are selected, it processes all of them; if only one clip is selected, it uses the playhead.  
  Shift+Click: scans approved / delivery_checked shots in `pipesync.db` and lets you clean their lines from Wasabi policies.
- **Dynamic user buttons**  
  User buttons are generated from PipeSync's `pipesync_stats.db`; there is no local JSON fallback.
  Click: assigns the user in Flow, mirrors the local databases, then grants Wasabi access in Studio after the stats mirror succeeds.
  Shift+Click: runs the same canonical PipeSync grant engine for that user. In Client, the Wasabi step is always skipped.
  Ctrl+Shift+Click: opens a window to manage the shots currently assigned to that user's Wasabi policy.

### Shots | S3 Panel

Production-facing tools split into two visual blocks. The first seven actions
belong to Flow; the final five belong to FileManagerS3/Wasabi S3. The runtime
module is `LGA_NKS_Flow_S3_Panel`; the dock id remains
`com.lega.FlowProdPanel` for layout compatibility.

Internal reference: [Shots | S3 Panel](LGA_HieroTools/docs/LGA_NKS_Flow_S3_Panel_README.md).

- **Create Shot**  
  Creates a shot in Flow based on the selected clip. In Client, external vendor
  suffixes are validated before any write and create the Shot/Task access links;
  `SUP` remains an internal naming suffix without a vendor group or project-access
  grant, remains part of the Flow Shot code, and assigns every enabled task to
  Lega. External vendor suffixes also remain part of the code.
  Comp is the only task enabled by default, CG remains available but disabled,
  and Lega is the only reviewer offered in Client. For SUP shots, every enabled
  task also shows a separate checked `Flow Assignee: Lega` indicator. If the
  required Sequence is missing in Flow, Create Shot asks before creating it;
  cancelling leaves both the Sequence and Shot untouched. Its automatic viewer
  thumbnail temporarily disables the `BurnIn` video track and restores it.
- **Modify Shot**  
  Modifies an existing shot in Flow. One clip at a time.
- **Triple Check**  
  For every shot and task of the active timeline, compares the latest
  published EXR version in Flow, in Wasabi and on the local disk, and lists
  what does not match: versions missing on one side, incomplete or misnamed
  version folders, shots that are not in Flow, and Flow shots of the same
  sequences that are not in the timeline. Rows that need it get a Download or
  Upload button (through FileManagerS3), plus Download all / Upload all.
  Shows the Flow status of each task, can be filtered by status and sorted
  by clicking any column header. Each timeline row has a button that takes
  the timeline to that shot.
- **Thumbnail**

  Click: replaces the shot's thumbnail in Flow with a viewer snapshot, after a
  confirmation window comparing the current and proposed images. The upload
  runs on a background thread. Before reading the viewer, the capture disables
  the `BurnIn` video track, waits for the viewer refresh, then restores it.

  Shift+Click: saves the same zoom-to-fill snapshot, cropped to the sequence
  aspect, to `N:/<project>/Thumbs`, with the same temporary burn-in exclusion.
- **Slate Frame** (Studio only)

  Saves the current viewer frame as the image of the shot's delivery slate, in
  the shot's *Slate Frame* field in Flow. Same capture and comparison window as
  Thumbnail, but a separate image that is chosen once and not overwritten by
  thumbnail updates. Park the viewer on the aPlate frame you want before
  clicking. A capture narrower than 730 px shows a warning.
- **Shot Priority**  
  Toggles shot priority between high and normal. Its green/red gradient keeps
  it in the Flow block while signalling priority.
- **Reveal in Web** — Click opens the preferred context task in Flow (Comp;
  CG fallback in Client); Shift+Click opens the full shot. Shortcut:
  `Ctrl+Shift+F`. Its green/gray gradient closes the Flow block.
- **FileManagerS3**  
  Opens the shot folder in FileManagerS3.
- **Download Shot**  
  Downloads the shot from Wasabi S3.
- **Upload Shot**  
  Uploads the shot to Wasabi S3.
- **Download Clip** — Click downloads the latest available version;
  Shift+Click: downloads the selected version.
- **Download AMF** — Downloads the `_input/Look_Files` folder of the shot under
  the playhead. With two or more clips selected, downloads it for all those
  shots at once.

The former **.Psync** button is intentionally hidden because that handoff is no
longer used. Its script remains in the repository as a documented legacy tool.

### Viewer | TL Panel

Viewer and timeline utilities. Every label declares its scope with `Viewer |`
or `TL |`, so similarly colored controls do not imply an unrelated function.

- **Viewer | Rec.709**
  Changes the viewer LUT to ACES / Rec.709.  
  Shortcut: `Shift+V`.
- **Viewer | Mask 3:2**
  Sets the viewer overlay to 3:2 and cycles mask styles `(None, Half, Full)`, insetting the BurnIn track burn-ins so the side bars do not cover them.
- **Viewer | Frame Number**
  Toggles the frame-number burn-in and positions it in the visible bottom-left
  area of the viewer, creating the frame-only burn-in when needed.
  Shortcut: `Shift+F`.
- **Viewer | Snapshot**
  Click: creates a snapshot of the whole viewer, removes the black area around
  the image on any side, and copies it to the clipboard. Shift+Click opens the
  same capture in FrameRev to annotate it, without saving it anywhere first, and
  also copies it to the clipboard.
- **TL | Refresh**
  Rebuilds the active timeline view when it becomes unstable: it preserves the
  view state, cleans temporary `NukeVFX` tracks, refreshes the sequence and
  restores zoom, scroll and track position. It also replaces accumulated Media
  Spreadsheet tabs with one for the active timeline, then applies the preferred
  column order, widths and visibility and sorts rows by Clip.
- **TL | Top Track**
  Scrolls to the top track in the timeline.  
  Shortcut: `Ctrl+Shift+T`.
- **TL | In/Out EditRef**
  Sets sequence In and Out from the closest clip on the `EditRef` or
  `EditRefClean` track.
  Shortcut: `Ctrl+Shift+U`.
- **TL | Prev Rev [User]**
  Searches for the previous clip with that user's review status and adjusts the view by setting In / Out from EditRef, selecting the clip, and fitting the zoom.
- **TL | Next Rev [User]**
  Searches for the next clip with that user's review status and adjusts the view by setting In / Out from EditRef, selecting the clip, and fitting the zoom.
  For every reviewer, Shift+click jumps to **Review Dir** and opens **Shot Info**.
  Use **Ctrl+Alt+,** for previous and **Ctrl+Alt+.** for next. Add **Shift** to either shortcut to jump to your own review status.
  For Lega, both Prev and Next Rev also open **Shot Info** (Review Status Panel)
  for the new shot after the jump, in the same single Shot Info window.
  For personal review jumps, other reviewers can be enabled in
  `LGA_NKS_ShotInfoOnReview.py`.
  Flow Shot Info distinguishes responsible artists from Viewers who retain
  access to the task; recorded work and version authors remain unchanged.
- **TL | ON Clips / OFF v00**
  Click: enables all timeline clips and disables `v00`/`v000` task clips.
  Shift+Click: applies only to selected clips.
- **TL | ON/OFF _comp_**
  Enables or disables the clip on the `_comp_` track.
  Shortcut: `Shift+D`.
- **TL | ON/OFF _roto_ / _cg_**
  Enables or disables the second task track: `_roto_` in Studio and `_cg_` in
  Client. Shortcut: `Ctrl+Shift+D`.
- **TL | Solo EditRef**
  Turns off every video track except `EditRef` / `EditRefClean` and `BurnIn`,
  to watch the edit reference on its own. When EditRef is already the only
  visible track at the playhead, it turns all video tracks back on. Audio tracks
  and `BurnIn` are never changed. See
  [Docu_Solo_EditRef.md](LGA_HieroTools/docs/Docu_Solo_EditRef.md).
  Shortcut: `Alt+Shift+D`.

### Edit Panel

Timeline editing, shot setup, reconnect, media repair, colorspace, and validation
utilities. Button colors identify those functional groups; they are not status
indicators.

- **Rec709 | Clip**  
  Sets the selected clips' color transform to Rec.709.
- **Default | Clip**  
  Sets the selected clips' color transform to default.
- **Compositing Log | Clip**  
  Sets the selected clips' color transform to `compositing_log`.
- **Fix Colorspaces**  
  Uses the project's PipeSync color-management settings when enabled, on every
  loaded version of each clip; otherwise detects and fixes clips using `rec709`
  or `gamma2.2`. In both cases it also sets every MXF in the active timeline to
  Video Range and display Rec.709 (also run after a Pull Status).
- **Apply AMF**
  Adds or removes the shot's CDL/CLF/.cube effects on selected EXRs, or on EXRs
  under the playhead when fewer than two clips are selected. A .csp LUT in
  Look_Files takes priority and is applied alone (linear, ACEScg). If the .amf comes
  without its .cdl, the CDL is built from the values inside the .amf and a note asks
  you to check it against the EditRef. An .amf with two CDLs loads each one from
  its own .cdl, and if a file the .amf names did not arrive, that step is skipped
  and a `Missing file:` warning names it. Effects you added
  to the clip are kept; the look goes on top of them. Shortcut: `Shift+L`.
- **Import shot**  
  Imports shots into the project: plates and references into the shot bin and onto their tracks.
  Every plate gets a suggested track: the ones named after a track go there, and any other plate
  (crown ball, witness, chart, ref...) goes to the next free plate track. Missing tracks are listed
  as `(new)` and created in the right place when you import, `EditRef` and task tracks such as `_comp_` included.
  Short plates that fit one after another within the aPlate share a single track.
  Items that do not belong in the timeline (SeqRef, the MOV of a plate that is also in EXR) are set to
  `Bin only`: they are imported into the shot bin. In a bulk import, shots with nothing for the
  timeline are skipped with a warning.
  The shot name preserves `SUP` and external vendor codes.
  A published render that starts before the plate (frame 1000 against 1001) carries a slate
  on that frame: it is left out, so frame 1001 of the render lines up with frame 1001 of the plate.
  If a render is longer than the plate (a retimed shot), the shot takes the render's length,
  the EditRef is centered on it, and the preview flags the retime.
  You can also drag one or more shot folders from the file explorer onto the Edit panel:
  a dashed violet frame appears and dropping them opens Import shot with those folders,
  skipping the folder browser.
- **Set Shot Name**
  Sets the shot name based on the file path, preserving `SUP` and PipeSync vendor codes.
- **Create EXR v000**
  Opens the validator that prepares black EXR `v000` sequences for one or more shots/tasks,
  preserving the vendor portion of the shot code.
- **Create NK v000**  
  Builds the shot's Nuke comp script from the project template. A .csp LUT in
  Look_Files takes priority: the look nodes load it and the CDL nodes are
  disabled. See [Docu_CreateNKScript.md](LGA_HieroTools/docs/Docu_CreateNKScript.md).
- **New Video Track**
  Creates a new video track above the selected track.
- **Extend &Edit**  
  Extends the clip out point to the playhead by retiming the clip.  
  Shortcut: `Alt+E`.
- **Trim &In**  
  Trims the clip In point to the playhead.  
  Shortcut: `Alt+[`.
- **Trim &Out**  
  Trims the clip Out point to the playhead.  
  Shortcut: `Alt+]`.
- **Reconnect ▸**
  Opens the compact reconnect menu: `T > N`, `N > T`, and `Win > Mac`.
  The first two swap their corresponding path roots. `Win > Mac` reconnects
  the whole timeline on click and only selected clips on Shift+Click, then
  performs a self-replace to rebuild their media/bin relationships.
- **Reconnect Media**  
  Opens a dialog for manual media reconnection.  
  Shortcut: `Alt+M`.
- **Replace Clip**  
  Replaces the media of the selected clip with a file you choose, even if it has a different name or folder. Pick any frame of a sequence. Frame range and resolution are checked before replacing, and trims, color and bin are kept. See [Docu_Clips_Zombie.md](LGA_HieroTools/docs/Docu_Clips_Zombie.md).
- **Self ReplaceClip**  
  Replaces the selected clip with its own media while preserving trims and
  color, rebuilding a damaged relationship with its bin item.
- **Fix Zombies**  
  Scans every clip in the timeline and repairs the broken ones (no Properties, no metadata, Reconnect Media does nothing) with a self replace. Offline ones are listed so you can fix them with Replace Clip.
- **Check Frames**  
  Checks selected clips for missing or corrupted frames.
- **Shot Player**  
  Opens the timeline in LGA Shot Player with the same cuts, tracks, speeds, transforms and per-clip color (AMF looks included). With 2 or more clips selected it sends only those; otherwise, the whole sequence. `Shift+Click` sends only the selection, even a single clip. Anything that cannot be sent is listed when it opens. Requires Shot Player. See [Docu_SendToShotPlayer.md](LGA_HieroTools/docs/Docu_SendToShotPlayer.md).
- **Convert to DWAA**  
  Converts the EXR sequences of the selected clips to DWAA 45 in place and deletes the originals once each conversion finishes OK, to free disk space. The color space is not touched. Jobs go to the Transcode Queue, which opens by itself, and wait there paused: nothing is moved or converted until you press Play in the queue window (Pause stops before the next one). Sequences that are already DWAA are skipped. Windows only. See [Docu_ConvertToDWAA.md](LGA_HieroTools/docs/Docu_ConvertToDWAA.md).
- **Clear Tag**
  Removes all tags from the selected clips.

### Review Panel

Review and inspection tools for compare workflows, reveals, annotations, and
opening related Nuke scripts.

- **Difference Mode**  
  Toggles Difference mode on the `_comp_` track.
- **Compare Versions**  
  Creates a new `COMPARE` track with a previous version of the selected clip and puts the track into Difference mode. In color-managed projects the previous version gets the same color space as the original track.
- **Compare OFF**  
  Removes the `COMPARE` track and disables Difference mode.
- **Contact Sheet**
  Sends the selected timeline clips to the script currently open in NukeX,
  creates an `LGA_ContactSheet` from their Reads, and connects the Viewer. The
  network request and the NukeX operation run without blocking Nuke Studio.
- **Previous Mark**
  Click: jumps to the previous Shot Mark (see below) and shows its sheet info.
  Shift+Click: jumps to the previous annotation on the selected clip and wraps to the last.
- **Next Mark**
  Click: jumps to the next Shot Mark and shows its sheet info: shot,
  REC TC in and out, duration, status, difficulty (colored from green, very
  easy, to red, very hard), priority (the delivery package, 1 in red to 3), vendor, scene, category, description
  and brief, with the Notes and Budget Alternative columns highlighted on top
  when the shot has them, and the comments left on the shot's row of the sheet
  (Google Sheets or Excel), with their replies. It is a single small window that updates on every jump and does
  not take the keyboard focus; when the brief is long, its body scrolls.
  Keyshots (the Key Shot column of the sheet) get a purple mark and a
  purple "Keyshot" in the window. Drag
  its border to resize it: the size is kept for the next time. While it is open it follows the playhead:
  scrubbing or playing into another Shot Mark shows that shot. The vendor is
  shown in its PipeSync color.
  You can also make changes from it without leaving Nuke Studio: click a
  difficulty or a priority to change it, click Notes or Budget Alternative to edit them (or
  add them from the dashed box), and ask a question about the shot. Changes are
  saved on your computer next to the project, never in the sheet, and are
  marked EDITED with what the sheet says. **Export Changes...** saves every
  pending change to a CSV to review and copy into the sheet; a change closes by
  itself once the sheet has it and Shot Marks runs again.
  Shift+Click: jumps to the next annotation on the selected clip and wraps to the first.
- **Shot Marks**
  Reads a VFX breakdown sheet (`.xlsx` or `.csv`) and adds a range tag for
  each shot to the active timeline, at the sheet's REC TC (or over its clip,
  see One per clip below), named after the shot and with the brief as its note. Instead of a file, you can paste a
  Google Sheets link: the sheet is downloaded with your Google account (you
  sign in once in the browser) and only again when it changes. Jump from shot to shot with
  Previous / Next Mark, which also shows the shot's info, or with
  Viewer > Next Tag / Previous Tag (`Alt+Shift+Right` / `Alt+Shift+Left`,
  with the viewer focused).
  Shift+Click: opens **Find Shot Mark**, a small window that stays on top.
  Type a shot name or any text from the sheet (description, brief, notes, comments, status,
  vendor, scene, category, group, timecode); Find jumps to the shot with that exact
  name or to the first match, and Next (or Enter again) goes on to the next
  match, wrapping to the first. Each jump shows the mark's info window.
  The window has the settings on the left (the sheet, as a Google Sheet or a
  file, with Reload; One per clip / From timecode when the timeline has
  several clips; the shot and timecode columns, with the columns for the
  mark window folded behind a button; the timeline options) and, on the right,
  a dry run of every mark before writing: how many, what changed, omitted
  shots and rows that cannot be placed, with an All / Changes / Problems
  filter. When the timeline is a single reference movie, timecodes are
  matched against the movie's own timecode, and it can also set the
  timeline's start timecode to match it. Running it again replaces only the
  tags it added, after asking, and colors them against the previous run:
  green unchanged, yellow when the brief, description or another sheet field
  changed, orange for new shots, and red, where they were, for shots no
  longer in the sheet or that can't be placed. One Undo reverts the whole run.
  Sheets without timecodes (Windows): if the sheet only has a thumbnail per
  shot, the window shows the first photos of the sheet and **Locate N
  Shots...** finds each one in the timeline movie and
  marks the shot from cut to cut. Safe matches are accepted automatically; the
  doubtful ones are listed first for review, stepping frames on the NKS viewer
  next to the thumbnail, with a strip of every shot between the previous and
  the next row of the sheet: click one to jump there. Confirmed frames are remembered per project. Marks
  placed this way show their thumbnail in the Previous / Next Mark info window.
  Optionally choose the **EDL** of the same cut: it is checked against the
  movie and, when it matches, the shots go exactly from cut to cut of the EDL
  (detecting cuts in the picture misses some between similar shots) and each
  mark shows its camera clip and source timecode.
  Timelines with one clip per shot (a package of edit refs): **One per clip**
  in the Marks section gives each shot the length of its clip, so the sheet
  needs no timecode. A clip belongs to a shot when its name (or its file name)
  starts with the shot, as in `PROJA_010_0100_EditRef`. It is suggested by
  itself when most clips are named after a shot, and the dry run lists the
  shots without a clip and the clips without a row. The **Group** column
  (Grupo) also goes to the mark window, and a sheet with the brief in two
  languages uses the English one.
- **Reveal in Explorer**  
  Opens the selected clips' folders in the default file manager; without a
  selection it opens the first open project's folder.
  Shortcut: `Shift+E`.
- **Reveal NKS Project**  
  Opens the folder of the project that owns the active sequence in the default
  file manager. With no active sequence, it only falls back when one project is open.
- **Reveal NK Script**  
  Opens the selected shot's `Comp/1_projects` folder in the default file manager.
  Shortcut: `Shift+R`.
- **OpenInNukeX**  
  Finds and opens a Comp script for the selected shot in NukeX.
  Shortcut: `Shift+X`.
- **Match Rev Ver**
  Click: matches the version of clips on the `_compRev_` track `(mov or mxf)` to the corresponding EXR version.
  Shift+Click: processes the whole timeline.
- **Compare Rev EdRef**
  Click: compares frame ranges between clips on the `_compRev_` track `(mov or mxf)` and the `EditRef` track.
  Shift+Click: compares the whole timeline.
- **Compare EXR aPlate**
  Click: compares frame ranges between clips on the `_comp_` track `(exr)` and the `aPlate` track.
  Shift+Click: compares the whole timeline.

### Projects Panel

Project browser and sequence switcher built around the studio's project structure and PipeSync storage.

- **Drop project**
  Drag one local HROX project saved in Nuke Studio or Hiero 16.1/17 over the panel to save a Nuke 16.0 copy. The compact dialog shows the original, lets you choose between Increment version (default: a plain version up to the next number, without adding `NKS16`) and Rename (same version, with `NKS16` right before the version number) and shows the resulting name, lets you edit it and browse for another folder, and asks explicitly before discarding incompatible annotations. Existing files and the original are never overwritten. Saving refreshes the project list; the active timeline stays as it was.

- **Drop media**
  Drag one local MP4, MOV, MXF, JPG, PNG or EXR over the panel to import it into the active project's root bin. If the selected video track has a long enough gap at the playhead, it is placed immediately. Otherwise an interactive preview shows every video and audio track on one continuous time axis with each timeline clip's actual color and one unbroken playhead line. Click a video track name to set the destination, then use the Studio/Client-style placement pill, in its own darker capsule beside Cancel and Import, to see the red incoming clip and option-specific displacement before importing; unavailable choices state a concise reason on that same row. The ripple uses the same Import Shot helper: it moves complete non-BurnIn video clips and soft effects to open space, places the media at the returned effective frame, and extends BurnIn. Hiero detects JPG, PNG and EXR sequences from any dropped frame.

- **Project list**  
  Scans projects on disk, shows open projects, and lets you switch sequences without losing viewer state. Each timeline remembers its zoom, horizontal scroll and playhead across sessions and project versions, and opening a project goes back to its last timeline. In projects framed for 3:2, switching to a timeline also turns the 3:2 viewer mask on at half opacity.
  Switching timelines keeps one Media Spreadsheet tab for the active sequence,
  with the preferred columns and rows sorted by Clip.
- **Collapse / expand**
  Clicking the name or the triangle of an open project collapses or expands its sequences without closing it.
- **Project menu**
  Right-click the name of a project: Reveal in Explorer opens its folder in your file manager, and Convert to Nuke 16... opens the same dialog as Drop project for that version, useful when the latest version was saved in Nuke 17.
- **Rename and Duplicate Timeline**
  Right-click a timeline of an open project. Rename Timeline... changes its name whether it is open or not. Duplicate Timeline... makes a full copy in the same bin, effects and annotations included, and leaves the active timeline as it was. Both ask for the name, warn if it is already taken, and can be undone with Ctrl+Z.
- **Delete Timeline**
  Right-click a timeline of an open project and choose Delete Timeline. It asks first and can be undone with Ctrl+Z. If that timeline is open, the panel switches to another one before deleting it; if it is the only open timeline, it asks you to open another first.
- **Save incremental (floppy with +)**  
  Appears when hovering an open project. Saves it as the next version (v012 → v013). If a newer version already exists on disk, it asks before saving as the next free number; it never overwrites a file.
- **Upload to Wasabi (cloud with arrow)**  
  Appears when hovering an open project. Uploads that project file to its mirror on Wasabi through FileManager S3, which shows the progress in its Activity tab. The icon spins while uploading, shows a check when done, and a warning with the reason if it failed (click it to retry). Asks first if the project has unsaved changes. Requires a FileManager S3 version that supports single-file uploads.
- **Close project (×)**  
  Appears when hovering an open project. Asks before discarding unsaved changes, and jumps to another open project if the closed one was active.
- **PipeSync | ShotSync**  
  Shown when this computer has the data of both apps. ShotSync is used by default; click one to stay with it. If ShotSync can't be brought up to date, the panel uses the newer data of the two until it can.
- **Data notice**  
  Shown above the list when the data being used is not up to date: which app it comes from, how old it is, and a button to fix it.
- **Refresh** — Bold circular-arrow icon. Re-scans projects and brings the ShotSync data up to date.
- **Reload Panel** — Solid two-arrow icon. Reloads and re-docks the panel together with its private windows, including the Drop media preview and project conversion dialog.
- **Settings** — Gear icon. Opens the panel configuration.
- **Organize Project** — Folder-with-arrow icon in the right rail. Organizes clips into bins based on their file path; its original Spanish tooltip is preserved.
- **Clean Project** — Trash icon in the right rail. Removes unused clips from the project; its original Spanish tooltip is preserved.
- **Auto-refresh settings**  
  Includes configurable refresh intervals for keeping the project list current.

### ClipColor Panel

Fast local clip-color utility for visually tagging selected clips without
changing any Flow status.

- **Fix Colors** — Corrects plate, EditRef and zero-version colors across all video tracks in the active sequence. One Undo restores the previous colors.
- **v_00**  
  Sets the clip color to the `v_00` color.
- **Plate**  
  Sets the clip color to the Plate color.
- **EditRef**  
  Sets the clip color to the EditRef color.
- **Reference**  
  Sets the clip color to the Reference color.
- **Error**  
  Sets the clip color to the Error color.
- **Violet**  
  Sets the clip color to the Violet color.
- **Magenta**  
  Sets the clip color to the Magenta color.
- **Cyan**  
  Sets the clip color to the Cyan color.
- **Corrections** — Sets the clip color used by the Corrections state in Review Status.
- **Review Lega** — Sets the clip color used by the Review Lega state in Review Status.
- **Review Dir** — Sets the clip color used by the Review Dir state in Review Status.
- **Approved** — Sets the final approval clip color used by Review Status.

Internal reference: [ClipColor Panel](LGA_HieroTools/docs/Docu_ClipColor_Panel.md).

### Remote Navigation (PipeSync)

Not a panel: a small local service that starts with the tools.

- **Show shot in NukeStudio**  
  PipeSync can ask the open Hiero / Nuke Studio to jump to a shot. It finds the shot's clip in the open projects (opening the project first if needed), switches to its sequence, selects the clip, sets In/Out from EditRef, moves the playhead and zooms to fit. Listens only on `127.0.0.1:54327` and accepts a fixed list of commands.

Internal reference: [Remote Nav](LGA_HieroTools/docs/Docu_RemoteNav.md).

### Status Bar Unblock

Not a panel: it starts with the tools and has no controls.

- **Smoother interface on a busy machine**  
  Hiero / Nuke Studio asks the Frame Server whether it is alive once per second from the interface thread, and waits up to a quarter of a second for the answer. On a busy machine the answer comes late and the whole interface stutters once per second. This module answers the status bar immediately and asks the Frame Server from a background thread; the status icon and its restart button keep working as before.

Internal reference: [Fresh install checklist](LGA_HieroTools/docs/Docu_NKS_Recien_Instalado.md), [Slowdowns and leaks](LGA_HieroTools/docs/Docu_Fuga_Handles.md).

## Standalone Tools

- **Project Downgrade** creates a separate copy of a Nuke Studio/Hiero 16.1 or 17 project for 16.0, preserving the timeline, media and shared effects. New annotations require an explicit choice to discard them in the copy. Existing files are never overwritten. See [usage and limitations](LGA_HieroTools/docs/Docu_Project_Downgrade.md).

## Pipeline-Specific Notes

This repository is not a generic plug-and-play product. Many tools assume:

- a specific shot naming scheme
- specific timeline track names
- Flow Production Tracking / ShotGrid connectivity
- Wasabi / S3 policy workflows
- PipeSync-based local database and path conventions
- internal project layouts used in my studio

If you are adapting this pack to your own pipeline, the most reusable approach is usually:

- keep the panel structure
- keep the UI / tooltip organization
- replace the external scripts behind each button
- adapt naming utilities and track filters to your own conventions

## Why Share It

Even when a panel is tightly tied to a studio workflow, it can still be useful as:

- a reference for building custom Qt panels inside Hiero / Nuke Studio
- an example of button-driven production tools
- a template for connecting timeline actions to external scripts
- a starting point for designing a studio-specific review or production toolkit
