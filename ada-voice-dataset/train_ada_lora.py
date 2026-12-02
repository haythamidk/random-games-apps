"""LoRA fine-tune of Qwen2.5-1.5B-Instruct on ADA (Satisfactory) lines (add --quant4 for 4-bit QLoRA on bigger models).

Built for Kaggle "GPU T4 x2" (2 x 16GB, fp16 only, no bf16 / flash-attn).
Run:   accelerate launch --num_processes 2 train_ada_lora.py --data_dir /kaggle/input/<dataset>
Smoke: python train_ada_lora.py --data_dir . --no_fp16 --max_steps 2 --bs 2 --accum 1

Loss is computed ONLY on the assistant (ADA) tokens, never on the system/user prompt.
"""
import argparse, json, math, os, random

import torch
from torch.utils.data import Dataset
from transformers import (AutoModelForCausalLM, AutoTokenizer, DataCollatorForSeq2Seq,
                          Trainer, TrainingArguments, set_seed)
from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training

ap = argparse.ArgumentParser()
ap.add_argument("--model", default="Qwen/Qwen2.5-1.5B-Instruct")
ap.add_argument("--data_dir", required=True)
ap.add_argument("--out", default="/kaggle/working/ada-lora")
ap.add_argument("--epochs", type=float, default=4)
ap.add_argument("--lr", type=float, default=2e-4)
ap.add_argument("--max_len", type=int, default=512)
ap.add_argument("--bs", type=int, default=8)
ap.add_argument("--accum", type=int, default=2)
ap.add_argument("--rank", type=int, default=16)
ap.add_argument("--max_steps", type=int, default=-1)
ap.add_argument("--quant4", action="store_true", help="4-bit QLoRA (only needed for 7B+)")
ap.add_argument("--no_fp16", action="store_true")
ap.add_argument("--seed", type=int, default=7)
args = ap.parse_args()
args.no_4bit = not args.quant4
set_seed(args.seed)

local_rank = int(os.environ.get("LOCAL_RANK", 0))
is_main = local_rank == 0
tok = AutoTokenizer.from_pretrained(args.model)
if tok.pad_token is None:
    tok.pad_token = tok.eos_token


def load(path):
    with open(path) as fh:
        return [json.loads(l)["messages"] for l in fh if l.strip()]


class SFT(Dataset):
    def __init__(self, convs):
        self.items, skipped = [], 0
        for msgs in convs:
            prompt = tok.apply_chat_template(msgs[:-1], tokenize=False, add_generation_prompt=True)
            full = tok.apply_chat_template(msgs, tokenize=False)
            assert full.startswith(prompt), "chat template prefix mismatch, masking would be wrong"
            p_ids = tok(prompt, add_special_tokens=False).input_ids
            f_ids = tok(full, add_special_tokens=False).input_ids
            if f_ids[:len(p_ids)] != p_ids or len(f_ids) > args.max_len:
                skipped += 1
                continue
            labels = [-100] * len(p_ids) + f_ids[len(p_ids):]
            self.items.append({"input_ids": f_ids, "attention_mask": [1] * len(f_ids), "labels": labels})
        if is_main:
            print(f"encoded {len(self.items)} examples, skipped {skipped}")

    def __len__(self):
        return len(self.items)

    def __getitem__(self, i):
        return self.items[i]


train_ds = SFT(load(os.path.join(args.data_dir, "sft_train.jsonl")))
val_ds = SFT(load(os.path.join(args.data_dir, "sft_val.jsonl")))
if is_main:
    ex = train_ds[0]
    trained = tok.decode([t for t in ex["labels"] if t != -100])
    print("--- sample of trained-on tokens (must be only ADA's reply) ---\n", trained)

use_fp16 = (not args.no_fp16) and torch.cuda.is_available()
kw = {}
if not args.no_4bit:
    from transformers import BitsAndBytesConfig
    kw["quantization_config"] = BitsAndBytesConfig(
        load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_use_double_quant=True,
        bnb_4bit_compute_dtype=torch.float16)
    kw["device_map"] = {"": local_rank}  # one full 4-bit copy per GPU (DDP)
    kw["torch_dtype"] = torch.float16
else:
    kw["torch_dtype"] = torch.float16 if use_fp16 else torch.float32

model = AutoModelForCausalLM.from_pretrained(args.model, **kw)
model.config.use_cache = False
if not args.no_4bit:
    model = prepare_model_for_kbit_training(model, use_gradient_checkpointing=True,
                                            gradient_checkpointing_kwargs={"use_reentrant": False})
model = get_peft_model(model, LoraConfig(
    r=args.rank, lora_alpha=args.rank * 2, lora_dropout=0.05, bias="none", task_type="CAUSAL_LM",
    target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]))
if is_main:
    model.print_trainable_parameters()

import inspect
world = int(os.environ.get("WORLD_SIZE", 1))
steps_per_epoch = max(1, math.ceil(len(train_ds) / (args.bs * args.accum * world)))
total_steps = args.max_steps if args.max_steps > 0 else int(steps_per_epoch * args.epochs)
ta = dict(
    output_dir=args.out, num_train_epochs=args.epochs, max_steps=args.max_steps,
    per_device_train_batch_size=args.bs, per_device_eval_batch_size=args.bs,
    gradient_accumulation_steps=args.accum, learning_rate=args.lr, lr_scheduler_type="cosine",
    warmup_steps=max(1, int(0.06 * total_steps)), weight_decay=0.0, max_grad_norm=1.0,
    fp16=use_fp16, bf16=False, optim="paged_adamw_8bit" if not args.no_4bit else "adamw_torch",
    gradient_checkpointing=not args.no_4bit, gradient_checkpointing_kwargs={"use_reentrant": False},
    save_strategy="epoch", save_total_limit=2, load_best_model_at_end=True,
    metric_for_best_model="eval_loss", greater_is_better=False, logging_steps=5, report_to="none",
    ddp_find_unused_parameters=False, remove_unused_columns=False, seed=args.seed)
ta["eval_strategy" if "eval_strategy" in inspect.signature(TrainingArguments.__init__).parameters
   else "evaluation_strategy"] = "epoch"
if args.max_steps > 0:  # smoke runs: epoch-end eval/save never happens, so don't ask for best model
    ta.update(load_best_model_at_end=False, save_strategy="no")
    ta["eval_strategy" if "eval_strategy" in ta else "evaluation_strategy"] = "no"
targs = TrainingArguments(**ta)
trainer = Trainer(model=model, args=targs, train_dataset=train_ds, eval_dataset=val_ds,
                  data_collator=DataCollatorForSeq2Seq(tok, padding=True, label_pad_token_id=-100, pad_to_multiple_of=8))
trainer.train()
metrics = trainer.evaluate()
if is_main:
    print("final eval", metrics, "ppl", math.exp(metrics["eval_loss"]))
    trainer.model.save_pretrained(args.out)
    tok.save_pretrained(args.out)
    # quick qualitative check
    model.eval()
    model.config.use_cache = True
    sysmsg = json.loads(open(os.path.join(args.data_dir, "sft_val.jsonl")).readline())["messages"][0]
    for q in ["Game event: Pioneer has killed a bean.", "hi ada", "Game event: Milestone reached - Tier 3"]:
        msgs = [sysmsg, {"role": "user", "content": q}]
        ids = tok.apply_chat_template(msgs, add_generation_prompt=True, return_tensors="pt", return_dict=True)
        ids = {k: v.to(model.device) for k, v in ids.items()}
        with torch.no_grad():
            out = model.generate(**ids, max_new_tokens=80, do_sample=True, temperature=0.8, top_p=0.9)
        print("\n>>", q, "\n", tok.decode(out[0][ids["input_ids"].shape[1]:], skip_special_tokens=True))
