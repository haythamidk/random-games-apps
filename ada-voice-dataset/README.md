# ADA voice lines (Satisfactory) - fine-tune dataset

Source: satisfactory.wiki.gg (all 2097 english pages scanned). Wiki text is human transcribed, so it is the ground truth.
Whisper `medium.en` was run on all 75 audio files the wiki hosts, only to verify the text (median word similarity 0.974).

## Files
| file | what |
|---|---|
| `ada_all_lines.txt` | every ADA transmission, 1 per line (647) |
| `ada_every_row.txt` | every single spoken row, deduped (1304) |
| `ada_lines.jsonl` | same with metadata: section, context, audio file, source |
| `sft_train.jsonl` / `sft_val.jsonl` | chat format (system / user "Game event: ..." / assistant), 678 / 35, split by unique text |
| `other_speakers.jsonl` | the `???` (SAM) voice, NOT in the ADA set |
| `audio_verification.csv`, `whisper_transcripts.json` | whisper vs wiki per audio file |
| `token_counts.json` | real tokenizer counts per candidate model |
| `train_ada_lora.py`, `kaggle_ada_finetune.ipynb` | LoRA training for Kaggle 2x T4 |
| `pipeline/` | scripts that built all of this |

## Coverage
- 621 story transmissions (intro, onboarding, milestones, MAM, FICSMAS, shop, player actions, elevADA, strange comms, interruptions, ending)
- 25 extras from other pages (quotes, legacy pre-1.0 pickup lines, emote lines, FICSMAS rewards, trivia) + 1 line only heard in `BlueSlug.ogg` (flagged `needs_review`)
- 66 chat pairs (text replies from the in-game chat table, not voiced)
- Only 75 audio files are public on the wiki. The rest of the lines have text only (the game files themselves were not touched).

## Tokens (all ADA text ~18k words)
Qwen2.5-7B: 23.9k tokens of ADA replies, 84.9k with chat template. Llama-3.1: 99.8k. Longest example 350 tokens.

## Model pick
Qwen2.5-1.5B-Instruct, LoRA r=16 (fp16, no quantization), up to 4 epochs (best val loss kept), lr 2e-4, DDP on 2x T4.
Data is tiny (~24k ADA tokens), so a small model is enough and trains in minutes.
Bigger options: Qwen2.5-3B / 7B (`--model ... --quant4` for 7B), or unsloth/Llama-3.1-8B-Instruct.
Note: the script was smoke tested on CPU only. The 2 GPU (DDP, fp16) run is untested until it runs on Kaggle.
