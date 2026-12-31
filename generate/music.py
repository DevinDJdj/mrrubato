#!/usr/bin/env python3
"""
music.py - Generate visual images from MIDI files

Takes a MIDI file as input and outputs an image representing that music.
Uses matplotlib to create visualizations of the musical content.
"""

import argparse
import os
from pathlib import Path

DEFAULT_TEMPO = 500000

NOTE_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")


def _midi_note_name(pitch: int) -> str:
    """Return the scientific pitch name for a MIDI note number."""
    return f"{NOTE_NAMES[pitch % 12]}{pitch // 12 - 1}"


def parse_midi_file(midi_path: str) -> dict:
    """Parse a MIDI file and extract musical information."""
    import mido

    midi = mido.MidiFile(midi_path)
    ticks_per_beat = midi.ticks_per_beat
    tempo = DEFAULT_TEMPO

    notes = []
    tempo_changes = [(0.0, tempo)]
    time_signatures = []
    program_by_channel = {}
    active_notes = {}

    ticks = 0
    seconds = 0.0

    for msg in mido.merge_tracks(midi.tracks):
        ticks += msg.time
        seconds += mido.tick2second(msg.time, ticks_per_beat, tempo)

        if msg.type == "set_tempo":
            tempo = msg.tempo
            tempo_changes.append((seconds, tempo))
        elif msg.type == "time_signature":
            time_signatures.append(
                (seconds, msg.numerator, msg.denominator)
            )
        elif msg.type == "program_change":
            program_by_channel[msg.channel] = msg.program
        elif msg.type == "note_on" and msg.velocity > 0:
            key = (msg.channel, msg.note)
            active_notes.setdefault(key, []).append(
                (
                    seconds,
                    msg.velocity,
                    msg.channel,
                    program_by_channel.get(msg.channel, 0),
                )
            )
        elif msg.type == "note_off" or (
            msg.type == "note_on" and msg.velocity == 0
        ):
            key = (msg.channel, msg.note)
            pending = active_notes.get(key)
            if pending:
                start, velocity, channel, program = pending.pop(0)
                end = max(seconds, start)
                notes.append(
                    {
                        "pitch": msg.note,
                        "start": start,
                        "end": end,
                        "duration": end - start,
                        "velocity": velocity,
                        "channel": channel,
                        "program": program,
                    }
                )

    for (channel, pitch), pending in active_notes.items():
        for start, velocity, note_channel, program in pending:
            end = max(seconds, start)
            notes.append(
                {
                    "pitch": pitch,
                    "start": start,
                    "end": end,
                    "duration": end - start,
                    "velocity": velocity,
                    "channel": note_channel,
                    "program": program,
                }
            )

    notes.sort(key=lambda note: (note["start"], note["pitch"]))
    duration = max(seconds, midi.length)
    pitches = [note["pitch"] for note in notes]

    return {
        "path": str(midi_path),
        "duration": duration,
        "ticks_per_beat": ticks_per_beat,
        "tempo_changes": tempo_changes,
        "time_signatures": time_signatures,
        "tracks": len(midi.tracks),
        "notes": notes,
        "note_count": len(notes),
        "pitch_min": min(pitches) if pitches else None,
        "pitch_max": max(pitches) if pitches else None,
    }


def generate_music_visualization(midi_path: str, output_image_path: str = None) -> str:
    """Generate an image visualization of a MIDI file.
    
    Args:
        midi_path: Path to the input MIDI file
        output_image_path: Optional path for output image. If not provided,
                           uses default naming convention
    
    Returns:
        Path to the generated image file
    """
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.collections import PolyCollection

    midi_path = str(midi_path)
    if not os.path.isfile(midi_path):
        raise FileNotFoundError(f"MIDI file not found: {midi_path}")

    if output_image_path is None:
        output_image_path = str(Path(midi_path).with_suffix(".png"))
    output_image_path = str(output_image_path)
    output_dir = os.path.dirname(os.path.abspath(output_image_path))
    os.makedirs(output_dir, exist_ok=True)

    data = parse_midi_file(midi_path)
    notes = data["notes"]
    duration = max(data["duration"], 0.001)

    fig, (roll_ax, velocity_ax) = plt.subplots(
        2,
        1,
        figsize=(14, 8),
        sharex=True,
        gridspec_kw={"height_ratios": [3, 1]},
    )

    if notes:
        polygons = []
        velocities = []
        for note in notes:
            start = note["start"]
            end = max(note["end"], start + 0.01)
            low = note["pitch"] - 0.4
            high = note["pitch"] + 0.4
            polygons.append(
                [(start, low), (end, low), (end, high), (start, high)]
            )
            velocities.append(note["velocity"])

        collection = PolyCollection(
            polygons,
            array=velocities,
            cmap="viridis",
            edgecolors="none",
            linewidths=0,
        )
        roll_ax.add_collection(collection)

        starts = [note["start"] for note in notes]
        velocity_values = [note["velocity"] for note in notes]
        pitches = [note["pitch"] for note in notes]
        scatter = velocity_ax.scatter(
            starts,
            velocity_values,
            c=pitches,
            cmap="plasma",
            s=8,
            alpha=0.7,
        )
        fig.colorbar(
            scatter, ax=velocity_ax, label="Pitch", pad=0.01, fraction=0.04
        )
        fig.colorbar(
            collection, ax=roll_ax, label="Velocity", pad=0.01, fraction=0.04
        )
    else:
        roll_ax.text(
            0.5,
            0.5,
            "No notes found in MIDI file",
            ha="center",
            va="center",
            transform=roll_ax.transAxes,
        )
        velocity_ax.text(
            0.5,
            0.5,
            "No velocity data",
            ha="center",
            va="center",
            transform=velocity_ax.transAxes,
        )

    pitch_min = data["pitch_min"] if data["pitch_min"] is not None else 0
    pitch_max = data["pitch_max"] if data["pitch_max"] is not None else 127
    roll_ax.set_ylim(pitch_min - 1, pitch_max + 1)

    tick_pitches = [
        pitch
        for pitch in range(pitch_min - pitch_min % 12, pitch_max + 1, 12)
    ]
    roll_ax.set_yticks(tick_pitches)
    roll_ax.set_yticklabels([_midi_note_name(pitch) for pitch in tick_pitches])

    roll_ax.set_xlim(0, duration)
    roll_ax.set_ylabel("Note")
    roll_ax.set_title("Piano roll")
    roll_ax.grid(True, axis="x", alpha=0.25)

    velocity_ax.set_xlim(0, duration)
    velocity_ax.set_xlabel("Time (seconds)")
    velocity_ax.set_ylabel("Velocity")
    velocity_ax.set_ylim(0, 128)
    velocity_ax.grid(True, axis="x", alpha=0.25)

    fig.suptitle(
        f"{os.path.basename(midi_path)} - {data['note_count']} notes, "
        f"{duration:.1f}s"
    )
    fig.tight_layout()
    fig.savefig(output_image_path, dpi=150, bbox_inches="tight")
    plt.close(fig)

    return output_image_path


def main():
    """Main entry point for the music visualization tool."""
    parser = argparse.ArgumentParser(
        description="Generate visual images from MIDI files"
    )
    parser.add_argument(
        "midi_file",
        type=str,
        help="Path to the input MIDI file"
    )
    parser.add_argument(
        "-o", "--output",
        type=str,
        default=None,
        help="Output image path (optional, defaults to <input>.png)"
    )
    
    args = parser.parse_args()

    output_path = generate_music_visualization(args.midi_file, args.output)
    print(f"Wrote visualization to {output_path}")


if __name__ == "__main__":
    main()
