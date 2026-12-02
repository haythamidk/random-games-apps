import json, sys, statistics
from transformers import AutoTokenizer
d = sys.argv[1]
rows = [json.loads(l) for f in ("sft_train.jsonl", "sft_val.jsonl") for l in open(f"{d}/{f}")]
raw = open(f"{d}/ada_all_lines.txt").read().split("\n")
raw = [x for x in raw if x]
models = ["Qwen/Qwen2.5-7B-Instruct", "Qwen/Qwen3-8B", "unsloth/Llama-3.1-8B-Instruct", "mistralai/Mistral-7B-Instruct-v0.3", "unsloth/Llama-3.2-3B-Instruct", "microsoft/Phi-3.5-mini-instruct"]
res = {}
for m in models:
    try:
        tok = AutoTokenizer.from_pretrained(m)
    except Exception as e:
        print(m, "FAILED", str(e)[:80]); continue
    ada_only = [len(tok(x["messages"][2]["content"], add_special_tokens=False).input_ids) for x in rows]
    raw_t = sum(len(tok(x, add_special_tokens=False).input_ids) for x in raw)
    full = []
    for x in rows:
        msgs = x["messages"]
        try:
            text = tok.apply_chat_template(msgs, tokenize=False)
        except Exception:
            text = tok.apply_chat_template([y for y in msgs if y["role"] != "system"], tokenize=False)
        full.append(len(tok(text, add_special_tokens=False).input_ids))
    res[m] = dict(raw_text_tokens=raw_t, ada_reply_tokens=sum(ada_only), sft_total_tokens=sum(full),
                  sft_examples=len(rows), mean_len=round(statistics.mean(full), 1), max_len=max(full),
                  p95_len=sorted(full)[int(len(full) * .95)], vocab=tok.vocab_size)
    print(m, res[m], flush=True)
json.dump(res, open(f"{d}/token_counts.json", "w"), indent=1)
