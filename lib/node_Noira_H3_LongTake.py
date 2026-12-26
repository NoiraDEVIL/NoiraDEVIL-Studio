"""NoiraDEVIL - one long take for MiniMax H3.

Keep Latent   stores a finished clip exactly as the model made it.
Long Take     starts the next clip from the end of the one before, without going through a video file, and holds
              contrast, colour and fine detail at the level of the first clip, so the picture does not burn
              a little more with every part. The idea of clamping the statistics to the first clip comes from the
              research notes of ComfyUI-H3-Continuity-Studio (MIT); this is a small implementation of its own.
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


class NoiraH3LongTake:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"model": ("MODEL",), "latent": ("LATENT",), "before": ("STRING", {"default": "take_1"}), "first": ("STRING", {"default": "take_1"}),
                             "held_steps": ("INT", {"default": 12, "min": 2, "max": 42, "tooltip": "12 steps = 39 frames"}),
                             "strength": ("FLOAT", {"default": 0.7, "min": 0.0, "max": 1.0, "step": 0.05})}}
    RETURN_TYPES, FUNCTION, CATEGORY = ("MODEL", "LATENT"), "go", "NoiraDEVIL/H3 Long Take"

    @classmethod
    def IS_CHANGED(cls, before, first, **k):
        return "|".join(str(os.path.getmtime(place(n))) if os.path.isfile(place(n)) else "none" for n in (before, first))

    def go(self, model, latent, before, first, held_steps, strength):
        v, a = [x.clone() for x in latent["samples"].unbind()[:2]]
        old, root = load_file(place(before)), load_file(place(first))["video"]
        ov, oa, n = old["video"], old["audio"], held_steps
        if ov.shape[1] != v.shape[1] or ov.shape[3:] != v.shape[3:]:
            raise ValueError("The clip before has another picture size: %s and %s" % (tuple(ov.shape), tuple(v.shape)))
        if (ov.shape[2] - n) % 5:
            raise ValueError("The held part must begin on a whole 17-frame block (use 12, 22 or 32 steps)")
        frames = sum((1, 4, 4, 4, 4)[i % 5] for i in range(n))
        ticks = round(frames * 5 / 3)
        v[:, :, :n], a[..., :ticks] = ov[:, :, -n:].to(v), oa[..., -ticks:].to(a)
        mv, ma = torch.ones_like(v), torch.ones_like(a)
        mv[:, :, :n], ma[..., :ticks] = 0, 0
        out = dict(latent, samples=comfy.nested_tensor.NestedTensor((v, a)), noise_mask=comfy.nested_tensor.NestedTensor((mv, ma)))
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


NODE_CLASS_MAPPINGS = {"NoiraH3KeepLatent": NoiraH3KeepLatent, "NoiraH3LongTake": NoiraH3LongTake}
NODE_DISPLAY_NAME_MAPPINGS = {"NoiraH3KeepLatent": "NoiraDEVIL H3 Keep Latent", "NoiraH3LongTake": "NoiraDEVIL H3 Long Take"}
