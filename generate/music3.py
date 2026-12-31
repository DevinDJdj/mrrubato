import mido
import os
from collections import Counter


def generate_midi_stats(midi_filepath):
    """
    Reads a MIDI file and prints various statistical information about its content.
    Also generates graphs with the statistics.
    """
    if not os.path.exists(midi_filepath):
        print(f"Error: File not found at {midi_filepath}")
        return

    print(f"--- Analyzing MIDI File: {midi_filepath} ---")

    try:
        mid = mido.MidiFile(midi_filepath)

        # General statistics
        num_tracks = len(mid.tracks)
        num_messages = sum(len(track) for track in mid.tracks)

        print(f"\n[General Info]")
        print(f"  MIDI File Status: {mid.ticks_per_beat} Ticks per Beat")
        print(f"  Number of Tracks: {num_tracks}")
        print(f"  Total Number of Messages (Events): {num_messages}")

        # Detailed statistics
        print(f"\n[Message Distribution]")
        message_types = [msg.type for track in mid.tracks for msg in track]
        type_counts = Counter(message_types)

        for msg_type, count in type_counts.items():
            print(f"  - {msg_type.upper()}: {count} messages")

        # Optional: Analyze note events (if available)
        notes_on = []
        notes_off = []

        for track in mid.tracks:
            for msg in track:
                # Only consider standard note on/off events for simplicity
                if msg.type == 'note_on' and msg.velocity > 0:
                    notes_on.append(msg)
                elif msg.type == 'note_off':
                    notes_off.append(msg)

        num_notes_on = len(notes_on)
        num_notes_off = len(notes_off)

        print(f"\n[Note Statistics]")
        print(f"  Total Note On Events: {num_notes_on}")
        print(f"  Total Note Off Events: {num_notes_off}")

        # Basic check for balanced notes (Note On == Note Off is generally expected for short clips)
        if num_notes_on != num_notes_off:
            print("  Warning: Note On count does not match Note Off count. Potential unreleased notes or complex structure.")

        # Generate statistics graph
        try:
            generate_stats_graph(type_counts, notes_on, notes_off, midi_filepath, mid)
        except Exception as e:
            print(f"\nWarning: Could not generate graph - {e}")


    except FileNotFoundError:
        print(f"Error: MIDI file was not found at {midi_filepath}.")
    except Exception as e:
        print(f"An error occurred during processing: {e}")


def generate_stats_graph(type_counts, notes_on, notes_off, midi_path, mid):
    """
    Creates a 2x2 graph with statistics from MIDI analysis.
    
    Panel 1 (top-left): Horizontal bar chart - Message type distribution  
    Panel 2 (top-right): Pie chart - Proportions of each message type
    
    Panel 3 (bottom-left): Grouped bar chart - Number of note on/off events per track
    Panel 4 (bottom-right): Timeline histogram - Distribution of note_on events over time
    """
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.ticker import MaxNLocator

    # Determine output directory and file path - use 'output' relative to script dir
    out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'output')
    if not os.path.exists(out_dir):
        os.makedirs(out_dir, exist_ok=True)
    base_name = os.path.splitext(os.path.basename(midi_path))[0] + '_stats.png'
    graph_file = os.path.join(out_dir, f'{base_name}')

    fig, axes = plt.subplots(2, 2, figsize=(14, 10))
    fig.suptitle(f'MIDI Statistics - {midi_path}', fontsize=16, fontweight='bold')

    # --- Panel 1: Message Type Distribution (Horizontal Bar Chart) ---
    ax1 = axes[0, 0]
    msg_types = list(type_counts.keys())
    msg_counts = list(type_counts.values())
    colors = ['tab:blue', 'tab:orange', 'tab:green', 'tab:red'] * (len(msg_types)//4 + 1)
    bars = ax1.barh(msg_types, msg_counts, color=colors)
    ax1.set_xlabel('Number of Messages')
    ax1.set_title('Message Type Distribution')
    ax1.xaxis.set_major_locator(MaxNLocator(integer=True))
    for bar, count in zip(bars, msg_counts):
        if count > 0:
            ax1.text(bar.get_width() + 1, bar.get_y() + bar.get_height()/2,
                     str(count), va='center', fontsize=9)

    # --- Panel 2: Message Proportions (Pie Chart) ---
    ax2 = axes[0, 1]
    non_zero_types = {k: v for k, v in type_counts.items() if v > 0}
    if non_zero_types:
        sorted_types = sorted(non_zero_types.items(), key=lambda x: -x[1])
        pie_labels = [f'{t}\n({v})' for t, v in sorted_types]
        pie_sizes = [v for _, v in sorted_types]
        ax2.pie(pie_sizes, labels=pie_labels, autopct='%1.1f%%', startangle=90,
                colors=[colors[i % len(colors)] for i in range(len(sorted_types))])

    # --- Panel 3: Track Distribution (Grouped Bar Chart) ---
    ax3 = axes[1, 0]
    track_note_on_counts = []
    track_note_off_counts = []
    for track in mid.tracks:
        note_on_count = sum(1 for msg in track if msg.type == 'note_on' and msg.velocity > 0)
        note_off_count = sum(1 for msg in track if msg.type == 'note_off')
        track_note_on_counts.append(note_on_count)
        track_note_off_counts.append(note_off_count)

    # If only one track, just show total counts
    if len(mid.tracks) <= 2:
        ax3.bar(['Total Notes On', 'Total Notes Off'], [len(notes_on), len(notes_off)],
                color=['#e74c3c', '#95a5a6'])
        ax3.set_title('Note Events (On vs Off)')
    else:
        x = range(len(mid.tracks))
        width = 0.35
        ax3.bar([p - width/2 for p in x], track_note_on_counts, width,
                label='Notes On', color='#e74c3c')
        ax3.bar([p + width/2 for p in x], track_note_off_counts, width,
                label='Notes Off', color='#95a5a6')
        ax3.set_xlabel('Tracks')
        ax3.set_ylabel('Count')
        ax3.set_title(f'Note Events Per Track ({len(mid.tracks)} tracks)')
        ax3.set_xticks(list(x))
        ax3.set_xticklabels([f'T{k}' for k in x])
        ax3.legend()

    # --- Panel 4: Timeline Distribution ---
    ax4 = axes[1, 1]
    ticks_per_beat = mid.ticks_per_beat
    if notes_on and len(notes_on) > 1 and ticks_per_beat:
        try:
            beats_on = [msg.time / ticks_per_beat for msg in notes_on]
            max_beat = max(beats_on)
            num_bins = min(50, int(max_beat / 2) + 1) if max_beat > 0 else 16
            ax4.hist(beats_on, bins=num_bins, color='#3498db', alpha=0.7)
            ax4.set_xlabel('Beat Position (ticks/ticks_per_beat)')
            ax4.set_ylabel('Frequency')
            ax4.set_title('Note On Timeline Distribution')
        except Exception:
            pass

    plt.tight_layout()
    fig.savefig(graph_file, dpi=150, bbox_inches='tight')
    plt.close(fig)
    print(f"\nGraph saved to: {os.path.normpath(graph_file)}")


if __name__ == "__main__":
    # Example Usage: Replace 'path/to/your/file.mid' with an actual MIDI file path
    
    import sys
    if len(sys.argv) > 1:
        midi_file = sys.argv[1]
        generate_midi_stats(midi_file)
    else:
        print("\nUsage: python music3.py <path/to/midi_file>")
        # If no argument is provided, demonstration usage using a known MIDI file
        test_midi_path = "output/testing_fibonacci.midi"
        if os.path.exists(test_midi_path):
            print(f"\n--- Running Demo using {test_midi_path} ---")
            generate_midi_stats(test_midi_path)
