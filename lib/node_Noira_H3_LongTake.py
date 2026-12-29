"""NoiraDEVIL - one long take for MiniMax H3.

Keep Latent   stores a finished clip exactly as the model made it.
Long Take     starts the next clip from the end of the one before, without going through a video file, and holds
              contrast, colour and fine detail at the level of the first clip, so the picture does not burn
              a little more with every part. The idea of clamping the statistics to the first clip comes from the
              research notes of ComfyUI-H3-Continuity-Studio (MIT); this is a small implementation of its own. Leaving out the last
              17 frames of the clip before, which come out a little weaker, and the soft handover of the sound are ideas
              of Roycho and NikoDemon80 (ComfyUI-H3-Motion-Context).
"""
import math
import os
import re

import torch
import torch.nn.functional as F
from safetensors.torch import load_file, save_file

import comfy.nested_tensor
import folder_paths


def place(name):
    d = os.path.join(folder_paths.get_output_directory(), "studio_latents")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, re.sub(r"[^A-Za-z0-9_-]", "_", name) + ".safetensors")


def high(z):
    b, c, t, h, w = z.shape
    y = z.transpose(1, 2).reshape(b * t, c, h, w)
    y = y - F.avg_pool2d(F.pad(y, (1, 1, 1, 1), mode="replicate"), 3, 1)
    return y.reshape(b, t, c, h, w).transpose(1, 2)


def stats(z):
    m = z.mean(dim=(2, 3, 4), keepdim=True)
    return m, z.std(dim=(2, 3, 4), unbiased=False, keepdim=True), high(z).pow(2).mean(dim=(2, 3, 4), keepdim=True).sqrt()


def phases(t, start=0):
    """H3 packs 17 frames into 5 steps: the first holds one frame, the others four. They have different statistics."""
    return [k for k in range(t) if (start + k) % 5 == 0], [k for k in range(t) if (start + k) % 5]


def steady(z, first, tail, held, w):
    """Pull the new part (after the held steps) back to the first clip. Only ever lowers contrast and detail, never raises them."""
    out = z.clone()
    for p, idx in enumerate(phases(z.shape[2])):
        idx = [k for k in idx if k >= held]
        if not idx:
            continue
        fm, fs, fh = first[p]
        cur = z[:, :, idx]
        m, s, _ = stats(cur)
        c = cur - m
        c = c * torch.minimum(fs / s.clamp_min(1e-5), torch.ones_like(s))
        hi = high(c)
        rms = hi.pow(2).mean(dim=(2, 3, 4), keepdim=True).sqrt().clamp_min(1e-5)
        c = c - hi * (1 - torch.minimum(fh / rms, torch.ones_like(rms)))
        k = (torch.tensor(idx, device=z.device, dtype=z.dtype).view(1, 1, -1, 1, 1) - held + 1) / 8
        k = 0.5 * (1 - torch.cos(math.pi * k.clamp(0, 1)))
        want = tail[p] + k * (fm - tail[p])  # from the light at the join to the light of the first clip
        out[:, :, idx] = cur + w * (c + want - cur)
    return out


class NoiraH3KeepLatent:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"samples": ("LATENT",), "name": ("STRING", {"default": "take_1"})}}
    RETURN_TYPES, FUNCTION, OUTPUT_NODE, CATEGORY = ("LATENT",), "keep", True, "NoiraDEVIL/H3 Long Take"

    def keep(self, samples, name):
        v, a = samples["samples"].unbind()[:2]
        save_file({"video": v.detach().float().cpu().contiguous(), "audio": a.detach().float().cpu().contiguous()}, place(name))
        return (samples,)


class NoiraH3StoredLatent:
    """A clip that Keep Latent has stored."""
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"name": ("STRING", {"default": "take_1"})}}
    RETURN_TYPES, FUNCTION, CATEGORY = ("LATENT",), "go", "NoiraDEVIL/H3 Long Take"

    @classmethod
    def IS_CHANGED(cls, name):
        return str(os.path.getmtime(place(name))) if os.path.isfile(place(name)) else "none"

    def go(self, name):
        d = load_file(place(name))
        return ({"samples": comfy.nested_tensor.NestedTensor((d["video"], d["audio"]))},)


class NoiraH3LongTake:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"model": ("MODEL",), "latent": ("LATENT",), "before": ("STRING", {"default": "take_1"}), "first": ("STRING", {"default": "take_1"}),
                             "held_steps": ("INT", {"default": 12, "min": 2, "max": 42, "tooltip": "12 steps = 39 frames"}),
                             "strength": ("FLOAT", {"default": 0.7, "min": 0.0, "max": 1.0, "step": 0.05})},
                "optional": {"drop_steps": ("INT", {"default": 0, "min": 0, "max": 10, "step": 5, "tooltip": "5 = the last 17 frames of the clip before are left out and made again. Cut them from the finished clip before."}),
                             "sound_release": ("INT", {"default": 0, "min": 0, "max": 24, "tooltip": "How softly the old sound hands over to the new one. Needs drop_steps."}),
                             "end_on": ("STRING", {"default": "", "tooltip": "The part ends on the same held second as the end of this stored clip, so that the next part can start from it again. Nothing is passed on from part to part, so nothing can wear out."}),
                             "fresh_sound": ("BOOLEAN", {"default": False, "tooltip": "Starts every part from the quiet opening of the first clip instead of the end of the last one, so the sound cannot get louder and duller from part to part. Nobody may speak in the first second of the first clip or at the joins."})}}
    RETURN_TYPES, FUNCTION, CATEGORY = ("MODEL", "LATENT"), "go", "NoiraDEVIL/H3 Long Take"

    @classmethod
    def IS_CHANGED(cls, before, first, **k):
        return "|".join(str(os.path.getmtime(place(n))) if os.path.isfile(place(n)) else "none" for n in (before, first))

    def go(self, model, latent, before, first, held_steps, strength, drop_steps=0, sound_release=0, fresh_sound=False, end_on=""):
        v, a = [x.clone() for x in latent["samples"].unbind()[:2]]
        old, start = load_file(place(before)), load_file(place(first))
        root, quiet = start["video"], start["audio"]
        ov, oa, n = old["video"], old["audio"], held_steps
        if ov.shape[1] != v.shape[1] or ov.shape[3:] != v.shape[3:]:
            raise ValueError("The clip before has another picture size: %s and %s" % (tuple(ov.shape), tuple(v.shape)))
        if (ov.shape[2] - n - drop_steps) % 5:
            raise ValueError("The held part must begin on a whole 17-frame block (use 12, 22 or 32 steps)")
        frames = sum((1, 4, 4, 4, 4)[i % 5] for i in range(n))
        ticks = round(frames * 5 / 3)
        end = ov.shape[2] - drop_steps
        ov, late = ov[:, :, :end], oa
        if drop_steps:  # the sound under the dropped frames goes too; a little of it is used for the handover
            total = sum((1, 4, 4, 4, 4)[i % 5] for i in range(end))
            oa = oa[..., :round(total * 5 / 3)]
        v[:, :, :n], a[..., :ticks] = ov[:, :, -n:].to(v), oa[..., -ticks:].to(a)
        mv, ma = torch.ones_like(v), torch.ones_like(a)
        mv[:, :, :n], ma[..., :ticks] = 0, 0
        if fresh_sound:
            a[..., :ticks] = quiet[..., :ticks].to(a)
        r = 0 if fresh_sound else min(sound_release, late.shape[-1] - oa.shape[-1])
        if r > 0:
            a[..., ticks:ticks + r] = late[..., oa.shape[-1]:oa.shape[-1] + r].to(a)
            ma[..., ticks:ticks + r] = (torch.arange(r).to(ma) + 1) / (r + 1)
        if end_on:
            goal = load_file(place(end_on))["video"]
            goal = goal[:, :, :goal.shape[2] - 5][:, :, -n:]
            if (v.shape[2] - n) % 5:
                raise ValueError("The end must begin on a whole 17-frame block")
            v[:, :, -n:], mv[:, :, -n:] = goal.to(v), 0
            a[..., -ticks:], ma[..., -ticks:] = quiet[..., :ticks].to(a), 0
        out = dict(latent, samples=comfy.nested_tensor.NestedTensor((v, a)), noise_mask=comfy.nested_tensor.NestedTensor((mv, ma)))
        out["geiru_held_latents"] = list(range(n))  # Geiru Context Suite, if it is there, asks which steps are held
        if strength <= 0:
            return (model, out)
        shape, cut = v.shape, math.prod(v.shape[1:])
        base = [stats(root[:, :, i]) for i in phases(root.shape[2])]
        light = [ov[:, :, -n:][:, :, i].mean(dim=(2, 3, 4), keepdim=True) for i in phases(n)]

        def after(args):
            d = args["denoised"]
            if d.ndim != 3 or d.shape[-1] < cut:
                return d
            z = d[:, :, :cut].reshape(d.shape[0], *shape[1:]).float()
            sigma = float(args["sigma"].flatten()[0])
            z = steady(z, [[q.to(z) for q in s] for s in base], [q.to(z) for q in light], n, strength * (1.0 if sigma > 0.7 else 0.5))
            return torch.cat([z.reshape(d.shape[0], 1, -1).to(d), d[:, :, cut:]], dim=-1)

        m = model.clone()
        m.set_model_sampler_post_cfg_function(after)
        return (m, out)


class NoiraH3TailOut:
    """The frames that the next clip will hold, as a short clip of their own, so that the full model can clean them."""
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"name": ("STRING", {"default": "take_1"}), "held_steps": ("INT", {"default": 7, "min": 2, "max": 42}), "drop_steps": ("INT", {"default": 5, "min": 0, "max": 10, "step": 5})}}
    RETURN_TYPES, FUNCTION, CATEGORY = ("LATENT",), "go", "NoiraDEVIL/H3 Long Take"

    @classmethod
    def IS_CHANGED(cls, name, **k):
        return str(os.path.getmtime(place(name))) if os.path.isfile(place(name)) else "none"

    def go(self, name, held_steps, drop_steps):
        d = load_file(place(name))
        end = d["video"].shape[2] - drop_steps
        v = d["video"][:, :, end - held_steps:end]
        frames = sum((1, 4, 4, 4, 4)[i % 5] for i in range(held_steps))
        a = torch.zeros(*d["audio"].shape[:-1], round(frames * 5 / 3))
        return ({"samples": comfy.nested_tensor.NestedTensor((v.contiguous(), a)), "noise_mask": comfy.nested_tensor.NestedTensor((torch.ones_like(v), torch.ones_like(a)))},)


class NoiraH3TailIn:
    """Puts the cleaned frames back and stores the clip under a new name."""
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"samples": ("LATENT",), "name": ("STRING", {"default": "take_1"}), "save_as": ("STRING", {"default": "take_1c"}), "drop_steps": ("INT", {"default": 5, "min": 0, "max": 10, "step": 5})}}
    RETURN_TYPES, FUNCTION, OUTPUT_NODE, CATEGORY = ("LATENT",), "go", True, "NoiraDEVIL/H3 Long Take"

    def go(self, samples, name, save_as, drop_steps):
        d, v = load_file(place(name)), samples["samples"].unbind()[0].detach().float().cpu()
        end = d["video"].shape[2] - drop_steps
        d["video"][:, :, end - v.shape[2]:end] = v
        save_file({k: x.contiguous() for k, x in d.items()}, place(save_as))
        return (samples,)


class NoiraH3LoopEase:
    """Closes a loop. The step from the last frame to the first one is often a little bigger than the others: what is too much is spread over the
    frames on both sides, by moving each picture along its own movement. When the end is too far from the beginning for that (the camera has moved,
    a light has changed), the calmest part of the clip goes there and back with soft turns instead. The number of frames stays the same."""
    MOST = 5.0  # good loops jump 2 to 4.6 times the usual step, broken ones 6.6 and more

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"images": ("IMAGE",), "optical_flow": ("OPTICAL_FLOW",), "frames": ("INT", {"default": 10, "min": 1, "max": 40})}}
    RETURN_TYPES, FUNCTION, CATEGORY = ("IMAGE",), "go", "NoiraDEVIL/H3 Long Take"

    @staticmethod
    def steps(images):
        """How much the picture changes from every frame to the next one; the last number is the join."""
        n, h, w, _ = images.shape
        size = (max(1, round(344 * h / w)), 344)
        small = torch.cat([F.interpolate(images[i:i + 8].permute(0, 3, 1, 2).float(), size=size, mode="area") for i in range(0, n, 8)])
        return torch.stack([(small[(i + 1) % n] - small[i]).abs().mean() for i in range(n)])

    @classmethod
    def jump(cls, images):
        d = cls.steps(images)
        return float(d[-1] / d[:-1].median().clamp(min=0.0015))  # in a nearly still picture a tiny step is no jump

    @torch.inference_mode()
    def go(self, images, optical_flow, frames):
        import comfy.model_management as mm
        from comfy_extras.void_noise_warp import RaftOpticalFlow
        n, h, w, _ = images.shape
        k = min(frames, n // 4)
        if k < 1:
            return (images,)
        mm.load_model_gpu(optical_flow)
        dev = optical_flow.load_device
        pic = lambda i: images[i % n].permute(2, 0, 1).to(dev, torch.float32)
        raft = lambda a, b: RaftOpticalFlow(optical_flow.model)(pic(a), pic(b)).float()[None]
        y, x = torch.meshgrid(torch.arange(h, device=dev, dtype=torch.float32), torch.arange(w, device=dev, dtype=torch.float32), indexing="ij")

        def move(i, f, much):
            grid = torch.stack(((x - f[0] * much) * 2 / (w - 1) - 1, (y - f[1] * much) * 2 / (h - 1) - 1), -1)[None]
            return F.grid_sample(pic(i)[None], grid, mode="bicubic", padding_mode="border", align_corners=True)[0].clamp(0, 1).permute(1, 2, 0)

        out = self.ease(images, raft, move, k)
        was, now = self.jump(images), self.jump(out)
        if now <= self.MOST:
            print(f"[Noira loop] the join is good: {was:.1f} -> {now:.1f} times the usual step")
            return (out,)
        del out
        out = self.swing(images, raft, move)
        print(f"[Noira loop] the end was too far from the beginning ({now:.1f} times the usual step), so the clip goes there and back: {self.jump(out):.1f}")
        return (out,)

    @staticmethod
    def ease(images, raft, move, k):
        n, h, w, _ = images.shape

        def flow(a, b):
            small = F.interpolate(raft(a, b), scale_factor=0.125, mode="area")  # one smooth movement, rain and sparks do not pull at the picture
            small = F.avg_pool2d(F.pad(small, (1, 1, 1, 1), mode="replicate"), 3, 1)
            return F.interpolate(small, size=(h, w), mode="bicubic", align_corners=False)[0]

        end, start = flow(n - 1, 0) - flow(n - 2, n - 1), flow(0, n - 1) - flow(1, 0)
        out = images.clone()
        for i in range(k):
            t = (k - i) / (k + 1)
            much = 0.5 * t * t * (3 - 2 * t)
            out[n - 1 - i], out[i] = move(n - 1 - i, end, much).to(images), move(i, start, much).to(images)
        return out

    @classmethod
    def swing(cls, images, raft, move):
        n = images.shape[0]
        long = max(2, round(0.4 * n))  # so many steps there and as many back: about the speed of the clip
        d = cls.steps(images)[:-1]
        edge = min(4, (n - 1 - long) // 2)
        first = min(range(edge, n - long - edge), key=lambda a: float(d[a:a + long].sum() + 4 * d[a:a + long].max()))
        at = [first + long * (1 - math.cos(2 * math.pi * k / n)) / 2 for k in range(n)]
        out = torch.empty_like(images)
        for i in range(first, first + long):
            todo = [(k, t - i) for k, t in enumerate(at) if min(int(t), first + long - 1) == i]
            there = back = None
            for k, r in todo:
                if r < 0.04 or r > 0.96:
                    out[k] = images[i + (r > 0.5)]
                    continue
                if there is None:
                    there, back = raft(i, i + 1)[0], raft(i + 1, i)[0]
                out[k] = (move(i, there, r) * (1 - r) + move(i + 1, back, 1 - r) * r).to(images)
        return out


NODE_CLASS_MAPPINGS = {"NoiraH3LoopEase": NoiraH3LoopEase, "NoiraH3KeepLatent": NoiraH3KeepLatent, "NoiraH3StoredLatent": NoiraH3StoredLatent, "NoiraH3LongTake": NoiraH3LongTake, "NoiraH3TailOut": NoiraH3TailOut, "NoiraH3TailIn": NoiraH3TailIn}
NODE_DISPLAY_NAME_MAPPINGS = {"NoiraH3KeepLatent": "NoiraDEVIL H3 Keep Latent", "NoiraH3StoredLatent": "NoiraDEVIL H3 Stored Latent", "NoiraH3LongTake": "NoiraDEVIL H3 Long Take"}
