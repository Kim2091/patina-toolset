# Troubleshooting

First step for any recipe problem: `uv run patina check FILE`. It lists every mistake with a hint.

## Installing and starting

**`patina` is not found.**
Cause: it is installed inside the Patina folder. Fix: go into that folder and use `uv run patina ...`.

**No graphics adapter is found, or a message about `PATINA_DEVICE` matching no adapter.**
Cause: no Vulkan driver, or you asked for a card that is not there. Fix: install your graphics driver. On Linux without a card, install lavapipe ([Installation](Installation.md)) and use `--device cpu`. A Mac has no `cpu` device: leave the option out.

**A warning that no graphics card is visible and it renders on the processor.**
Cause: often a locked-down shell (a sandbox) or a missing driver. It works, only slower.

**A warning about too little free video memory.**
Cause: on NVIDIA cards Patina uses the processor when the card has little free memory. Fix: close the game or other programs using the card.

**"Out of GPU memory budget".**
Cause: the size is too large for what is free. Fix: use the smaller size the message names.

**"size must be a power of two".**
Fix: use 512, 1024, 2048, 4096 and so on.

## The page

**"Patina is not running any more."**
Fix: run `patina gui` again.

**The address does not open, or does not work from another computer.**
Cause: only your own computer can open the page, and only with the whole address including the `key` part. Fix: copy the full address.

**The port in the address changed.**
Cause: port 7870 was busy, so the next free one was taken. That is fine.

**"The picture cannot be shown".**
Cause: the browser has no WebGL 2 or no hardware acceleration. Fix: switch hardware acceleration on or use another browser. Values, versions and notes work anyway.

**"No picture yet".**
Cause: there is no recipe in that folder yet. It shows up as soon as one is saved.

**The picture does not update while a slider moves.**
Cause: on slow machines pictures are skipped during dragging. The last one always comes. A smaller `--size 512` helps.

**A value has no slider.**
Cause: the recipe works it out from something else. Fix: change it in the text.

**"The last change in the file put back what you had set".**
Cause: the agent saved over your value. Press **Set it to ... again**.

**"Compare with original" shows nothing.**
Cause: it works in the **Flat** view only.

**The page shows a mistake and an old picture.**
Cause: the recipe has a mistake. The line is shown; **Show it** jumps there. You can also go back to the last good version.

![A mistake shown with its line](images/gui-mistake.png)
*The page names the line.*

**The agent says it cannot reach the page.**
Cause: its shell runs in a sandbox. Fix: let it run `patina look` outside the sandbox. It still gets a picture, but not your notes.

## Export

**The mod does nothing in the game.**
Cause: no material key, or the wrong one. Fix: export again with the key of the material, on the page or with `--key` ([Exporting](Exporting.md)).

**Bumps look like dents, or lit from the wrong side.**
Cause: normal map direction. Fix: try `--normal dx` instead of `gl`, or the other way.

**DDS files are very large, with a warning about uncompressed DDS.**
Cause: the encoder is missing. Fix: see [Installation](Installation.md).

**A warning that displacement is above 0.2.**
Cause: very deep relief for Remix. Fix: lower "Depth of the relief", or export with `--clamp-displace`.

**No `.sbsar` file, only `.sbs`.**
Cause: Adobe's `sbscooker` is not installed. The `.sbs` opens in Substance Designer.

**The files cannot be written.**
Cause: the folder is read only, not yours, or the disk is full. Fix: choose another folder.

## Props and models

**Blender cannot start, or is the wrong version.**
Cause: props need the exact Blender that Patina fetches. Fix (Linux): `bash scripts/fetch_toolchain.sh blender`. See [Models and props](Models-and-Props.md).

## Still stuck

All messages and codes: [docs/diagnostics.md](../docs/diagnostics.md). To report a bug, send the recipe, the command, what it printed, and your system and graphics card ([CONTRIBUTING.md](../CONTRIBUTING.md)).
