# Installation

## What you need

- **Linux, Windows, or a Mac with Apple silicon.**
- **A graphics card with a Vulkan driver** (a standard way for programs to use a graphics card). A Mac needs nothing extra: Patina uses Metal there. On Linux it also runs without one, only slower (see below).
- **[uv](https://docs.astral.sh/uv/)**, a small tool that sets up Python and everything Patina needs. Patina uses Python 3.13.
- **git**, to download Patina.
- A current web browser for the page (it uses WebGL 2, which every current browser has).

## Install

Install uv first (its website says how). Then open a terminal and run:

```
git clone https://github.com/Kim2091/patina-toolset
cd patina-toolset
uv sync --extra mcp
```

`--extra mcp` adds the part that lets agents without a terminal use Patina ([Working with an AI agent](Working-with-an-AI-Agent.md)).

Try it:

```
uv run patina sheet presets/old_brick_wall.pat -o brick.png
```

This renders one of the included materials. Open `brick.png`: you see the wall lit from the sides, on a ball, repeated, and every map.

Run all `patina` commands from the `patina-toolset` folder, with `uv run` in front.

## Optional: compressed DDS

This matters if you export for RTX Remix. DDS is the texture format games load. Without the extra encoder the DDS files still work, but they are not compressed and take 4 times as much space or more.

**Linux** (needs `curl`, `tar`, `cmake` and a C++ compiler):

```
bash scripts/fetch_toolchain.sh bc7enc
```

It downloads and builds the encoder into the `toolchain` folder. You do this once.

**Windows**: build [bc7enc_rdo](https://github.com/richgel999/bc7enc_rdo) yourself and put `bc7enc.exe` somewhere on your PATH.

**macOS**: not tested. A `bc7enc` on your PATH is used if there is one.

## Optional: lighter meshes

Patina brings finished meshes down to the triangles they need, usually a third to a half fewer. That uses the library [meshoptimizer](https://github.com/zeux/meshoptimizer), which this command fetches and builds once (Linux, needs a C++ compiler):

```
bash scripts/fetch_toolchain.sh meshoptimizer
```

Without it you can still build and export meshes, only with more triangles; `patina check` says so (W424). `--lods` and `remesh` do need it, and so does the normal map in the glTF file of a prop.

## Optional: Blender

Only props with a baked texture layout (`.asset` files that build a mesh) need it, and only on Linux for now. Textures and detailed meshes do not.

```
bash scripts/fetch_toolchain.sh blender
```

See [Models and props](Models-and-Props.md).

## Running without a graphics card

On Linux, Patina can draw on the processor. Install the Mesa software Vulkan driver (called lavapipe):

| Distribution | Package |
|---|---|
| Arch and CachyOS | `vulkan-swrast` |
| Debian and Ubuntu | `mesa-vulkan-drivers` |
| Fedora | `mesa-vulkan-drivers` |

Then add `--device cpu` to a command:

```
uv run patina sheet presets/old_brick_wall.pat -o brick.png --device cpu
```

If Patina finds no graphics card it uses the processor by itself and says so. Use smaller sizes (for example `--size 512`) to keep it quick.

## Updating

```
cd patina-toolset
git pull
uv sync --extra mcp
```

Keep your own work in a folder that git ignores, such as `out/`, or outside the `patina-toolset` folder.

Next: [Quick start](Quick-Start.md). If something fails: [Troubleshooting](Troubleshooting.md).
