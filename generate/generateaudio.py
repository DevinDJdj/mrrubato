#https://github.com/archinetai/audio-diffusion-pytorch

#try inpainting sample..

import torchaudio
from audio_diffusion_pytorch import DiffusionModel, UNetV0, VDiffusion, VSampler, VInpainter


import torch
import torchaudio
import torch.nn.functional as F

from diffusers import DiffusionPipeline
import soundfile as sf
import librosa
import numpy as np

def load_wav(path: str, target_sr: int = 44100, channels: int = 2, length: int = 2**18) -> torch.Tensor:
    waveform, sr = torchaudio.load(path)  # [C, L]

    # Resample if needed
    if sr != target_sr:
        waveform = torchaudio.functional.resample(waveform, sr, target_sr)

    # Match channel count (mono <-> stereo)
    if waveform.shape[0] > channels:
        waveform = waveform[:channels]
    elif waveform.shape[0] < channels:
        waveform = waveform.repeat(channels, 1)[:channels]

    # Pad or trim to exact target length
    if waveform.shape[1] < length:
        waveform = F.pad(waveform, (0, length - waveform.shape[1]))
    else:
        waveform = waveform[:, :length]

    return waveform.unsqueeze(0)  # [1, C, L]


def do_inpainting(net):
    device = "cuda" if torch.cuda.is_available() else "cpu"
    net = net.to(device)
    # Load your existing wav -> [1, 2, 2**18]
    print("Loading input.wav for inpainting...")
    audio = load_wav("input.wav", target_sr=44100, channels=2, length=2**18).to(device)

    # --- Option A: Training step on your wav ---
    loss = net(audio)
    loss.backward()

    # --- Option B: Inpainting (keep first half of input.wav, regenerate second half) ---
    mask = torch.zeros_like(audio, dtype=torch.bool)
    mask[:, :, :audio.shape[-1] // 2] = True  # True = keep original audio
    inpainter = VInpainter(net.net)
    inpainted = inpainter(
        source=audio,
        mask=mask,
    #    embedding_mask=mask,
        num_steps=10,        # Suggested: 10-100
        num_resamples=2,     # Number of resampling steps
        show_progress=True,
    )

    # Save result back to disk
    print("Inpainting completed, saving output.wav")
    torchaudio.save("output.wav", inpainted.squeeze(0).cpu(), sample_rate=44100)


def load_checkpoint(checkpoint_path: str):
    # 1. Instantiate with the exact layer/channel config matching the checkpoint
    model = DiffusionModel(
        net_t=UNetV0,
        in_channels=2,
        channels=[8, 32, 64, 128, 256, 512, 512, 1024, 1024],
        factors=[1, 4, 4, 4, 2, 2, 2, 2, 2],
        items=[1, 2, 2, 2, 2, 2, 2, 4, 4],
        attentions=[0, 0, 0, 0, 0, 1, 1, 1, 1],
        attention_heads=8,
        attention_features=64,
        diffusion_t=VDiffusion,
        sampler_t=VSampler,
    )

    # 2. Load the weights
    checkpoint = torch.load(checkpoint_path, map_location="cuda")
    print(f"Loading checkpoint from {checkpoint_path}")
    
    # If loading from a PyTorch Lightning .ckpt, strip the "model." prefix if present:
    if "state_dict" in checkpoint:
        state_dict = {
            k.removeprefix("model."): v
            for k, v in checkpoint["state_dict"].items()
        }
    else:
        state_dict = checkpoint

    incompatible = model.load_state_dict(state_dict, strict=False)
    print("Missing keys:", len(incompatible.missing_keys), incompatible.missing_keys[:5])
    print("Unexpected keys:", len(incompatible.unexpected_keys), incompatible.unexpected_keys[:5])

#    model.load_state_dict(state_dict)
#    model.to("cuda").eval()

    return model


def crossfade_concat(chunks, fade_samples=2048):
    if not chunks:
        return np.array([], dtype=np.float32)
    out = chunks[0].copy()
    for nxt in chunks[1:]:
        fade = min(fade_samples, len(out), len(nxt))
        if fade > 0:
            w = np.linspace(0.0, 1.0, fade)
            out[-fade:] = out[-fade:] * (1.0 - w) + nxt[:fade] * w
            out = np.concatenate([out, nxt[fade:]])
        else:
            out = np.concatenate([out, nxt])
    return out

def diffuse():

    pipe = DiffusionPipeline.from_pretrained("../testing/generate/audio/models/my-audio-model-64").to("cuda")
    sr = pipe.mel.get_sample_rate()
    model_sr = pipe.mel.get_sample_rate()  # 24000
    target_sr = 16000                      # Your input/output sample rate

    output = pipe()  # Pure generation from your trained model
    sf.write("pure_trained_sample.wav", output.audios[0, 0], sr)
    # Test A: Mel round-trip ONLY (bypasses the diffusion model completely)
    pipe.mel.load_audio("input.wav")
    img = pipe.mel.audio_slice_to_image(0)
    img.save("test_A_input_spec.png")
    sf.write("test_A_mel_roundtrip.wav", pipe.mel.image_to_audio(img), sr)

    # Test B: Pure diffusion generation (bypasses your input.wav and start_step)
    out = pipe(steps=100)  # Use steps=1000 if trained with DDPM instead of DDIM
    out.images[0].save("test_B_generated_spec.png")
    sf.write("test_B_pure_gen.wav", out.audios[0, 0], sr)

    # Width = number of time frames, hop_length = samples per frame
    chunk_samples = pipe.unet.config.sample_size[1] * pipe.mel.hop_length

    # Overlap amount for crossfading (~0.1s to 0.2s is usually plenty)
    fade_samples = int(sr * 0.15)
    # Make sure fade_samples is smaller than chunk_samples
    fade_samples = min(fade_samples, chunk_samples // 4)
    step_samples = chunk_samples - fade_samples

    # 1. Load 16 kHz input and automatically resample UP to 24 kHz
    audio_24k, _ = librosa.load("input.wav", sr=model_sr, mono=True)

    output_chunks = []
    for start in range(0, len(audio_24k), step_samples):
        chunk = audio_24k[start : start + chunk_samples]
        original_len = len(chunk)
        if original_len < chunk_samples:
            chunk = np.pad(chunk, (0, chunk_samples - original_len))

        # 2. Run diffusion at 24 kHz
        result = pipe(raw_audio=chunk, start_step=800)
        generated = result.audios[0, 0]
        output_chunks.append(generated[:original_len])

        if start + chunk_samples >= len(audio_24k):
            break

    # Stitch chunks together at 24 kHz
    full_output_24k = crossfade_concat(output_chunks, fade_samples=fade_samples)
    full_output_24k = np.clip(full_output_24k, -1.0, 1.0)

    # 3. Resample DOWN back to 16 kHz and save
    full_output_16k = librosa.resample(full_output_24k, orig_sr=model_sr, target_sr=target_sr)
    sf.write("variation_16k.wav", full_output_16k, target_sr)



if (__name__ == "__main__"):
    diffuse()
#    net = load_checkpoint("models/stability_audio_open/model.ckpt")
#    do_inpainting(net)


"""
from audio_diffusion_pytorch import DiffusionModel, UNetV0, VDiffusion, VSampler

model = DiffusionModel(
    # ... same as unconditional model
    use_text_conditioning=True, # U-Net: enables text conditioning (default T5-base)
    use_embedding_cfg=True, # U-Net: enables classifier free guidance
    embedding_max_length=64, # U-Net: text embedding maximum length (default for T5-base)
    embedding_features=768, # U-Net: text mbedding features (default for T5-base)
    cross_attentions=[0, 0, 0, 1, 1, 1, 1, 1, 1], # U-Net: cross-attention enabled/disabled at each layer
)

# Train model with audio waveforms
audio_wave = torch.randn(1, 2, 2**18) # [batch, in_channels, length]
loss = model(
    audio_wave,
    text=['The audio description'], # Text conditioning, one element per batch
    embedding_mask_proba=0.1 # Probability of masking text with learned embedding (Classifier-Free Guidance Mask)
)
loss.backward()

# Turn noise into new audio sample with diffusion
noise = torch.randn(1, 2, 2**18)
sample = model.sample(
    noise,
    text=['The audio description'],
    embedding_scale=5.0, # Higher for more text importance, suggested range: 1-15 (Classifier-Free Guidance Scale)
    num_steps=2 # Higher for better quality, suggested num_steps: 10-100
)
"""