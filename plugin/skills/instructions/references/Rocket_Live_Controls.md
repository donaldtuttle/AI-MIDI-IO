# Waldorf Rocket MIDI corrections

Use these assignments in place of the older Rocket example in the preserved instrument lexicon.
The source is the [Waldorf Rocket manual, MIDI Controller Numbers, page 34](https://cf3.zzounds.com/media/rocket_manual-f99b1223d1112e89b358ed4a7e24dfe5.pdf#page=34).
The [manufacturer's product archive](https://waldorfmusic.com/legacy-rocket/) also hosts the manual.

## Controls enabled in Live

Each value runs from 0 through 127. The two columns describe different maps on the same instrument.
Select the map from the actual sound dump. Do not try both sets of numbers on hardware.

| Parameter | Standard CC | Alternate CC |
| --- | ---: | ---: |
| Filter cutoff | 74 | 69 |
| Filter resonance | 71 | 70 |
| Filter envelope amount | 73 | 73 |
| Envelope decay | 75 | 102 |
| LFO speed | 76 | 16 |
| LFO depth | 77 | 50 |

The two CCs for LFO speed and depth were labeled as arpeggiator controls in the older notes.
On the standard map, CC 80 controls the separate vibrato LFO. CC 19 through 22 in those notes belong
to the Circuit oscillator example. Do not route them as Rocket oscillator controls.

## Other Rocket panel assignments

These entries are for reference. Live blocks them at the output.

| Parameter | Standard CC | Alternate CC |
| --- | ---: | ---: |
| Oscillator wave | 70 | 33 |
| Oscillator tune | 79 | 29 |
| Oscillator shape | 31 | 31 |
| Key tracking | 83 | 72 |
| LFO shape | 78 | 15 |
| Vibrato modulation LFO | 80 | 18 |
| LFO target | 18 | 80 |
| Sustain switch | 103 | 103 |
| Release switch | 72 | 106 |
| Glide | 5 | 5 |
| Arpeggiator tempo | 14 | 14 |
| Arpeggiator range | 12 | 12 |
| Arpeggiator direction | 13 | 13 |

Panel switch positions have discrete values. Check the manual before extending the allowed set.
Holding Launch for about a second sends current settings as MIDI CCs. Filter type, Boost,
headphone volume and the Launch button itself are absent from that dump. Live retains only
the six values in its first table. The filter type, LFO destination and playing mode can all
affect what a change sounds like.

## Routing corrections

- The MX-1 keeps clock and transport. On the MX-1, INT selects the internal master.
  Preserve existing working connections. [Roland sync guide](https://support.roland.com/hc/en-us/articles/204590069-MX-1-Sync-Settings)
- The original Circuit remains the controller. Novation lists channels 1 and 2 for its synth
  parts and 10 for all four drum parts. Check the actual configuration before assuming any
  assignment. The older example distributing drums over channels 10–14 would need extra routing.
  [Circuit external MIDI guide](https://support.novationmusic.com/hc/en-gb/articles/206857899-Using-Circuit-to-sequence-external-MIDI-instruments)
- A TR-8 and a TR-08 need distinct tables. CC 21 is bass drum attack on the
  [TR-8](https://cdn.roland.com/assets/media/pdf/TR-8_MI.pdf) and bass drum tone on the
  [TR-08](https://static.roland.com/assets/media/pdf/TR-08_MIDI_Imple_Chart_eng01_W.pdf).
- Do not assume the old Model D filter CC 74 or resonance CC 71 assignments work.
  Behringer documents a CUT CV input for cutoff. See the [Model D manual](https://mediadl.musictribe.com/media/PLM/data/docs/P0CQJ/M_BE_0718-AAC_MODEL-D_EN.pdf).
- The Rocket alone is addressed in this release. The existing instrument examples document ideas
  for routing. They do not verify a particular unit, firmware, host driver or cable layout.
