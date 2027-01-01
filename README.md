<div align="center">

<img src="ui/logo.png" width="170" alt="NoiraDEVIL Studio logo">

# NoiraDEVIL Studio

**Say what you want. Get pictures, talking clips and short films, made on your own PC.**

No nodes. No subscription. No cloud.

[**Download for Windows**](https://github.com/NoiraDEVIL/NoiraDEVIL-Studio/releases/latest) · [What you can make](#what-you-can-make) · [How it works](#how-it-works) · [Install](#install) · [Support us on YouTube](https://www.youtube.com/@NoiraDEVIL)

<img src="docs/look_sword.jpg" alt="The start screen with Noira and her sword">

</div>

You write one sentence in a chat window. A language model on your own computer thinks up the scene, writes the prompt, picks the camera and the light, and makes the picture or the clip. You never have to open ComfyUI, and you never have to learn how to write prompts.

> *"Make a picture of a tiny knight pushing my teacup."*
>
> *"Make a clip where Noira looks at the rain and says she is not going home."*
>
> *"Plan and make a film in 4 scenes about two sisters and a stolen pendant."*

## What you can make

### Pictures

Photos, paintings, anime. Made with MiniMax H3 Image from one description each.

<table>
<tr><td><img src="docs/pic_robot.jpg" alt="An old robot watering tomatoes in a greenhouse"></td><td><img src="docs/pic_knight.jpg" alt="A tiny knight pushing a teacup"></td></tr>
<tr><td><img src="docs/pic_fox.jpg" alt="A red fox in the snow at night"></td><td><img src="docs/pic_lighthouse.jpg" alt="An oil painting of a lighthouse in a storm"></td></tr>
<tr><td><img src="docs/pic_cat.jpg" alt="A cat astronaut looking at Saturn"></td><td><img src="docs/pic_otter.jpg" alt="An otter samurai in an autumn river"></td></tr>
</table>

### The same character, every time

Add your own invented character from a picture and give them a name and a voice. After that the name is enough. Or ask for a **character sheet**: a person, a monster, a robot or an animal, from the front, from the back and with the face close up, in 16 megapixels. Say "make it more detailed" for a finer version, choose one, and it is used from then on.

This is Noira, as a photo and as anime:

<table>
<tr><td><img src="docs/pic_rooftop.jpg" alt="Noira with her sword on a rooftop"></td><td><img src="docs/pic_noodles.jpg" alt="Anime Noira in a noodle bar"></td></tr>
</table>

### Clips with speech

Clips with voices, sound and camera moves, from 5 to 10 seconds each. Start from words, from a character or from any picture you made.

<table>
<tr><td><img src="docs/clip_stairs.gif" alt="A clip of Noira on the stairs, looking at the rain"></td><td><img src="docs/clip_anime.gif" alt="An anime clip of Noira under a street lamp"></td></tr>
</table>

*The previews here are silent and small. The real clips have sound.*

### Stories of up to 30 seconds with MAGI-2

Choose **MAGI-2** beside the clip buttons and one sentence becomes a whole little story: 5 to 30 seconds in one go, up to 10 shots with hard cuts, speech and sound. Your idea leads, the agent fills in what you left open. It has its own skill for it and writes the prompt the way the makers of the model recommend. Everybody can speak, also a giant that you have just invented. Put a short recording next to a character (`characters/<name>_voice.wav`) and the character speaks with that voice.

It runs on a normal PC thanks to **[mamad8](https://github.com/mamad8c)**, the maker of the [model files for home computers](https://huggingface.co/Mamad8/MAGI-2-experts-1-2-4-bit) and the [ComfyUI nodes](https://github.com/mamad8c/ComfyUI-MAGI2-Mamad). Measured on an RTX 4070 Ti SUPER with 16 GB and 32 GB of RAM:

| Clip | Normal | Quality, with the Refiner to 1920x1088 |
|---|---|---|
| 5 seconds | 1280x720, about 7 minutes | about 10 minutes |
| 10 seconds | 896x512, about 8 minutes | about 19 minutes |
| 20 seconds | 896x512, about 15 minutes | about 36 minutes |
| 30 seconds | 896x512, about 21 minutes | about 52 minutes |

There is also a quick mode in a small size for tries, about 10 minutes for 30 seconds. All clips are made with uni_pc in 8 steps, without a turbo LoRA. The **Refiner** by Sand.ai cleans the faces and enlarges the finished clip. It is a separate part of 8 GB. If you stop it, the clip stays as it was before.

The clips are then made smooth, with 24 frames per second. MAGI-2 is optional, a download of 219 GB under **Settings, Installation**, and it is for **non-commercial use only**.

### Films

Ask for a film and the program first writes a story with a wish, an obstacle and an answer. Then it makes the scenes one after another, lets them continue from each other, and joins them into one video.

Press **One take** and the film becomes one continuous shot in one place, up to one minute, without cuts. 

### Shorts, TikToks and Reels

It invents the joke, films it upright and gives you the title and the caption too.

### Endless clips and GIFs

Switch on **Loop** and the end of the clip flows into its beginning. The program checks the join itself: if the end does not fit, the calmest part goes there and back. Below a finished loop there is a button that makes a GIF under 10 MB, ready for Discord.

This one is 4 seconds long:

<img src="docs/loop_sword.gif" alt="An endless clip of Noira with her sword in a stone hall between two fires">

### Effects without generating

Pick **Effects** in the menu and a new conversation opens with everything it can draw with code: titles, fire, lightning, embers, a turning metal ring, a glossy ball, a crystal, a growing bar chart, end credits and lines of text. Click one, or just write:

> Put blue embers on the latest clip

These are computed, not generated, so the letters are always spelled right and most take well under a minute. The original clip is kept.

![Ten effects](docs/effects.jpg)

### Talk to it

Press **Talk** and say what you want. When you stop speaking, the agent understands it, does it and answers aloud. It speaks while it is still writing, and the words appear together with the voice. Say "Open YouTube" or "Play a rain and piano song on YouTube", and your browser opens it at once. The microphone stays on while you talk to each other, and you can interrupt it at any time. If something is missing, it asks you. It understands 25 European languages, among them English, Bulgarian and Russian.

- **The ND sign on your desktop.** It stands above your other windows and moves when the agent speaks. Drag it where you like. One click opens the studio, two clicks start or stop the conversation.
- **Noira's voice**, if you want it. Without it, the voices of Windows speak.
- **Control of the computer**, if you want it. With Wingmode the agent can open programs, click and type for you. You choose in Settings how often it asks. Press **Esc twice** to stop it. It has its own place in the menu, **Computer**, with examples to start from. With the optional **eyes for the screen** it also sees the picture, for example in a game or a player, and looks a second time before it clicks. It is slow and can make mistakes, so start with simple things.

- **Messages to Discord**, if you want them. Add a channel with its webhook address under Settings, Tools, and tell the agent whom to write to.

All of these are optional and are added with a button in **Settings**. Speech is recognised on your own computer and no recordings are kept.

## Nine interfaces

One menu at the top changes the whole program. Pick the one that fits your mood. **Sword** is the first one you see, at the top of this page. Here are the other eight:

<table>
<tr><td width="50%"><img src="docs/look_game.jpg" alt="The Game look"><br><b>Game</b><br>Like the menu of an action game.</td><td width="50%"><img src="docs/look_manga.jpg" alt="The Manga look"><br><b>Manga</b><br>Panels, a speech bubble and ink.</td></tr>
<tr><td width="50%"><img src="docs/look_cinema.jpg" alt="The Cinema look"><br><b>Cinema</b><br>Dark and quiet, with your films in front.</td><td width="50%"><img src="docs/look_casino.jpg" alt="The Casino look"><br><b>Casino</b><br>Your ideas are dealt as cards.</td></tr>
<tr><td width="50%"><img src="docs/look_tape.jpg" alt="The Tape look"><br><b>Tape</b><br>An old TV with a blue menu.</td><td width="50%"><img src="docs/look_anime.jpg" alt="The Anime look"><br><b>Anime</b><br>Noira under a red moon.</td></tr>
<tr><td width="50%"><img src="docs/look_script.jpg" alt="The Script look"><br><b>Script</b><br>You type on the page, the screen is beside it.</td><td width="50%"><img src="docs/look_classic.jpg" alt="The Classic look"><br><b>Classic</b><br>A simple chat with everything in reach.</td></tr>
</table>

## What is inside

- **A chat that does the work.** It makes, checks and repairs. Send it a picture and it can see it.
- **Ultra fast, Fast or Quality.** Ultra fast makes a clip in 2 steps, to try an idea. Fast uses 4. Quality uses 50.
- **The size of a clip.** From 0.1 megapixels for a quick test to 2 megapixels (1920x1088).
- **Your LoRAs.** Pick one, write its trigger words once, and they go into every prompt by themselves.
- **Your rules.** Tell it things like "always night" or forbid words you are tired of. It works from the next message.
- **Skills the agent opens by itself.** Ask for a fight, a film or a cinematic shot, and it reads the matching skill first: Fights, Story and film, Camera and shots, Continuity, Voice and sound. You can edit them or switch them off. The fight rules build on tests published in [h3-combat-impact](https://github.com/ayase0307/h3-combat-impact) (MIT).
- **Internet search, if you want it.** Off by default. Switch it on under Settings, General, and the agent looks up characters, places and periods on Wikipedia, Wikidata, Fandom and AniList.
- **Your own skills and tools.** Add more skills, or connect MCP servers.
- **Choose your own H3 models.** Put a MiniMax H3 `.safetensors` file into `models/diffusion_models` and pick it under **Settings, Model**, separately for clips and pictures. *Automatic* keeps the default.
- **English, Bulgarian and Russian.**
- **Private.** Chats, pictures and characters stay on your computer.
- **Updates with one button.** If a new version does not start, the old one comes back by itself.

## How it works

```mermaid
flowchart LR
    You["You write one sentence"] --> Chat["Chat model<br>invents the scene"]
    Chat --> Rules["The program<br>your rules, characters, LoRA,<br>official H3 prompt format"]
    Rules --> Comfy["ComfyUI<br>runs hidden in the background"]
    Comfy --> Out["Picture or clip<br>with sound"]
    Out --> Eye["Vision model<br>looks for mistakes"]
    Eye --> Chat
```

1. **You write what you want**, in your own words and your own language.
2. **The chat model decides what happens.** Place, time, action, light, camera and what is said. It does not write the final prompt by hand. It fills in a form.
3. **The program builds the prompt.** It checks the form against your rules, sends it back if something is wrong, adds your characters, their pictures and voices and your LoRA trigger, and writes it all in the official MiniMax H3 format.
4. **ComfyUI makes it.** The program starts it by itself, gives it the finished workflow and shows the progress.
5. **It can look at the result.** Ask it to check a picture or a clip, and a vision model looks for things like extra fingers or a wrong face.

The chat model and the video model do not fit on one 16 GB card together, so the program moves them in and out by itself. That is why it sometimes thinks for a moment between chatting and rendering.

For a film, the plan is saved first: story, characters, places and what is true at the end of each scene. The next scene can start from the last moment of the one before it, and FFmpeg joins them at the end.

### What it uses

| Part | What it does | Download |
|---|---|---|
| [ComfyUI](https://github.com/Comfy-Org/ComfyUI) 0.50.0 | Runs the picture and video models | 2 GB |
| [MiniMax H3](https://huggingface.co/MiniMaxAI) | Clips with speech and sound | 27 GB |
| MiniMax H3 Image | Pictures | 22 GB |
| H3 text encoder | Understands the descriptions | 27 GB |
| [pi-H3](https://huggingface.co/Lakonik/pi-H3) turbo LoRA | Clips in 4 steps instead of 50 (Fast) | 0.6 GB |
| [pi-H3 1.5](https://huggingface.co/Lakonik/pi-H3) 2-step LoRA | Clips in 2 steps (Ultra fast), optional | 0.6 GB |
| [MAGI-2](https://huggingface.co/sand-ai/MAGI-2) by Sand.ai, [files for home computers](https://huggingface.co/Mamad8/MAGI-2-experts-1-2-4-bit) by mamad8 | Clips of up to 30 seconds, optional, non-commercial use only | 199 GB |
| [ComfyUI-MAGI2-Mamad](https://github.com/mamad8c/ComfyUI-MAGI2-Mamad) by mamad8 | Runs MAGI-2 on one home PC, optional | 0.06 GB |
| Text encoder for MAGI-2 by [Alissonerdx](https://huggingface.co/Alissonerdx/MAGI-2-ComfyUI), [latent upscaler](https://huggingface.co/Mamad8/Wan2.2-Latent-Upscaler) by mamad8, Wan 2.2 VAE, EAR_VAE, RIFE 4.26 | Parts that MAGI-2 needs, optional | 20 GB |
| MAGI-2 Refiner by [Sand.ai](https://huggingface.co/sand-ai), packed by [Alissonerdx](https://huggingface.co/Alissonerdx/MAGI-2-ComfyUI), with the one-step LoRA by [gc558](https://huggingface.co/gc558/MAGI-2-preview-F1-Distill-RL-LoRAs) | Clean faces and 1080p in the mode Quality, optional, non-commercial use only | 8 GB |
| [Muse-Glimmer 1.5 30B](https://huggingface.co/unsloth/Muse-Glimmer-1.5-30B-GGUF) | The chat model that does the thinking | 16 GB |
| [Qwen3-VL 8B](https://huggingface.co/Qwen/Qwen3-VL-8B-Instruct-GGUF) | Sees pictures and checks clips | 6 GB |
| [llama.cpp](https://github.com/ggml-org/llama.cpp) | Runs the chat and vision models | 0.8 GB |
| [FFmpeg](https://ffmpeg.org) | Cuts and joins clips | 0.1 GB |
| [Bloodshot](https://github.com/anomalyco/bloodshot) | Draws the titles and effects | included |
| [Geiru Context Suite](https://github.com/roycho87/geiru_context_suite) by Roycho | Keeps faces, light and colour steady in long clips | 0.02 GB |
| [Parakeet TDT 0.6B v3](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3) with [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) | Understands what you say, optional | 0.7 GB |
| [OmniVoice](https://huggingface.co/k2-fsa/OmniVoice) | Noira's voice, optional, non-commercial use only | 3.3 GB |
| [Wingmode](https://github.com/fursonek/wingmode) by fursonek | Lets the agent use the computer, optional | 0.02 GB |
| [Eyes for the screen](https://huggingface.co/unsloth/Muse-Glimmer-1.5-30B-GGUF) | Lets the chat model see your screen, optional | 1.7 GB |
| [NoiraDEVILNodes](https://github.com/NoiraDEVIL/NoiraDEVILNodes) | Our acceleration for Quality mode, optional | separate |

You can switch to another chat model under **Settings, Model**. Any GGUF model that can use tools should work.

The program itself is small: Python without extra packages, a web page for the interface and a window of its own. It listens only on your own computer. It goes online to download the parts above, to ask GitHub for a new version (you can switch that off), to look things up if you switch on Internet search, to ask YouTube for the first result when you tell it to play a song or a video, to send a message to a Discord channel that you added, and for outside tools that you add yourself.

## What you need

| | |
|---|---|
| Windows | 10 or 11, 64-bit |
| Video card | NVIDIA with 16 GB of video memory, driver 580 or newer |
| Memory | 32 GB of RAM |
| Disk | About 130 GB free, an SSD if possible. 230 GB more on a fast NVMe SSD for MAGI-2, if you want it |

AMD and Intel cards do not work yet.

## Install

1. Download `NoiraDEVIL-Studio-….zip` from the [latest release](https://github.com/NoiraDEVIL/NoiraDEVIL-Studio/releases/latest).
2. Right-click it, choose **Extract All**, and use a short path such as `D:\NoiraDEVIL Studio`. Not Program Files and not OneDrive.
3. Open **NoiraDEVIL Studio.exe**. Windows may warn you, because the program is new and has no paid signature: **More info**, then **Run anyway**.
4. Press **Install**. The program checks your PC, tells you what to fix, and then downloads everything it needs.

<img src="docs/install.jpg" alt="The installer: the sword fills up while the models download">

The download is about 100 GB, so it can take a few hours. You can stop and go on later. Everything stays in that one folder. Delete the folder and the program is gone.

**Already have MiniMax H3 models?** The installer looks for them on your disks first and asks if it may use them. They are read where they are, not copied or changed, and your own ComfyUI is left alone. The file names have to match the official Comfy-Org ones; other versions such as GGUF are not recognised.

**Start with Fast.** Quality mode is built around [NoiraDEVILNodes](https://github.com/NoiraDEVIL/NoiraDEVILNodes), our open-source acceleration for MiniMax H3, and the installer does not add it yet.

## Something does not work?

This is the first public version, so something may break on your PC. Open **Settings, Installation**, press **Check everything**, then **Repair**. If that does not help, press **Copy the report** and [open an issue](https://github.com/NoiraDEVIL/NoiraDEVIL-Studio/issues). The report holds no chats and not your Windows user name.

## Support us

The program is free. If you like it, the best way to help is our YouTube channel, where the music videos and films with Noira live:

<div align="center">

### [▶ youtube.com/@NoiraDEVIL](https://www.youtube.com/@NoiraDEVIL)

**Subscribe, watch, leave a comment.** And give this page a star so more people find it.

</div>

Made something you love with the studio? Show us in the comments on the channel.

## Fair play

Characters must be invented and adults. Nudity, sex and minors are blocked. Do not use it to fake real people.

## Build it yourself

The program is plain Python with no packages to install, plus a small window in C#. With Python 3.11 or newer, run `start.pyw`. To build the window, get [Microsoft.Web.WebView2](https://www.nuget.org/packages/Microsoft.Web.WebView2) 1.0.4443.33, unpack it and run `python shell/build.py <that folder>`. `python pack.py` makes the release zip.

## Licence and thanks

The code is under the [GNU GPL 3.0](LICENSE.txt). The ND logo, the signature, Noira and the character art belong to their creators and are not part of that licence.

The winged sister in some of the interface art is a character of **@Skyepilled**.

Special thanks to **[Roycho](https://github.com/roycho87)**: the protection that keeps long clips steady is the Geiru Context Suite (GPL-3.0), downloaded from its own page. The way two parts are handed over also uses ideas from [H3 Motion Context](https://github.com/NikoDemon80/ComfyUI-H3-Motion-Context) by NikoDemon80.

Special thanks to **[mamad8](https://github.com/mamad8c)**: MAGI-2 in this program is possible because of the model files [MAGI-2-experts-1-2-4-bit](https://huggingface.co/Mamad8/MAGI-2-experts-1-2-4-bit), and the nodes [ComfyUI-MAGI2-Mamad](https://github.com/mamad8c/ComfyUI-MAGI2-Mamad). Both are made by mamad8, are downloaded from their own pages and are not part of this program. The enlarger for the small first steps, [Wan2.2-Latent-Upscaler](https://huggingface.co/Mamad8/Wan2.2-Latent-Upscaler), is by mamad8 too. After the download the program changes one file of the nodes on your computer, so that the free memory of the card is read correctly on Windows. The change is ours, not by mamad8, and is listed in the folder of the nodes. Thanks also to **Alissonerdx** for the text encoder and for the Refiner of Sand.ai packed for home computers, and to **gc558** for the LoRA with which the Refiner needs only one step.

MAGI-2 was made by [Sand.ai](https://sand.ai) and comes under the [MAGI Model Community License](https://github.com/mamad8c/ComfyUI-MAGI2-Mamad/blob/main/LICENSE): **non-commercial use only**, and neither the model nor its clips may be used to train other AI models. Copyright © 2026 SANDAI PTE. LIMITED. This program is not an official product of Sand.ai and is not endorsed by it.

Endless clips use [ComfyUI-MiniMaxH3-Loop](https://github.com/pxl-pshr/ComfyUI-MiniMaxH3-Loop) by **pxl-pshr** (GPL-3.0), included with the program.

The skills Continuity, Voice and sound, Story and Fights use ideas from the H3 Director Kit by **King Stanky** (MIT).

Control of the computer is [Wingmode](https://github.com/fursonek/wingmode) by **[fursonek](https://github.com/fursonek)** (Apache-2.0), downloaded from its own page.

Speech is understood by Parakeet of NVIDIA (CC BY 4.0) with sherpa-onnx (Apache-2.0). Noira speaks with OmniVoice of k2-fsa. Its model is CC BY-NC, so her spoken voice is **not for commercial use**, and its sound part comes under the Boson Higgs Audio 2 Community License.

Thanks to everyone behind the projects in [What it uses](#what-it-uses). The programs and models that the installer downloads have their own licences. MiniMax H3 uses the MiniMax H3 Community License: read it before commercial use.

<div align="center">

**NoiraDEVIL**

</div>
