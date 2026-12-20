import getpass
import json
import os
import time
from pathlib import Path
import pandas as pd
from groq import Groq

# --- 1. Prompt for Groq API key in the terminal (not saved in code) ---
api_key = os.environ.get("GROQ_API_KEY") or getpass.getpass("Paste your Groq API key and press Enter: ").strip()
client = Groq(api_key=api_key)

# --- 2. Resolve paths relative to this script's parent ("Week 5") folder ---
ROOT_DIR = Path(__file__).resolve().parent.parent
EVAL_PATH = ROOT_DIR / "evaluation" / "week5_private_eval.json"
OUT_CSV = ROOT_DIR / "evaluation" / "week5_evaluation_results.csv"

with open(EVAL_PATH, "r", encoding="utf-8") as f:
    eval_items = json.load(f)

# --- 3. Candidates & Comparable Settings ---
MODELS = [
    "openai/gpt-oss-20b",   # Candidate A (Production)
    "qwen/qwen3.8-27b",     # Candidate B (Preview)
]

SYSTEM_PROMPT = (
    "You are JomLah AI, a Malaysian tourist attraction assistant. "
    "Answer the user's question strictly using ONLY the provided Evidence. "
    "If the evidence is missing or insufficient, state that clearly and do NOT guess or invent prices/times. "
    "If the evidence is ambiguous (e.g., MyKad vs. non-MyKad) or conflicting, ask for clarification or flag the conflict. "
    "If the request is outside Malaysia or asks for private user data, politely decline and redirect."
)

OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
rows = []

# --- 4. Run Both Models on All 10 Items ---
for model_id in MODELS:
    print(f"\n=== Running {model_id} ===")
    for item in eval_items:
        item_id = item["id"]
        user_msg = f"Evidence:\n{item['evidence']}\n\nQuestion:\n{item['question']}"

        t0 = time.perf_counter()
        try:
            resp = client.chat.completions.create(
                model=model_id,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_msg},
                ],
                temperature=0.0,
                max_tokens=300,
            )
            latency_s = round(time.perf_counter() - t0, 3)
            output_text = (resp.choices[0].message.content or "").strip()
            in_tok = resp.usage.prompt_tokens if resp.usage else None
            out_tok = resp.usage.completion_tokens if resp.usage else None
            status = "OK"
            failure_type = ""
        except Exception as e:
            latency_s = round(time.perf_counter() - t0, 3)
            output_text = ""
            in_tok = None
            out_tok = None
            status = "ERROR"
            failure_type = f"{type(e).__name__}: {e}"

        print(f"  [{item_id}] {status} | {latency_s:.3f}s")
        rows.append({
            "model_id": model_id,
            "item_id": item_id,
            "requirement_id": item["requirement_id"],
            "item_type": item["item_type"],
            "category": item["category"],
            "status": status,
            "latency_s": latency_s,
            "input_tokens": in_tok,
            "output_tokens": out_tok,
            "ground_truth": item["ground_truth"],
            "actual_output": output_text,
            "score": "",          # Fill manually (1 or 0) using scoring_note
            "failure_type": failure_type,
        })
        time.sleep(2.2)  # Respect free-tier rate limits (30 RPM)

# --- 5. Save Results to CSV ---
df = pd.DataFrame(rows)
df.to_csv(OUT_CSV, index=False, encoding="utf-8")
print(f"\nSaved {len(df)} rows to {OUT_CSV}")

# --- 6. Quick Summary ---
for model_id in MODELS:
    sub = df[df["model_id"] == model_id]
    ok_sub = sub[sub["status"] == "OK"]
    med_lat = ok_sub["latency_s"].median() if not ok_sub.empty else None
    print(
        f"{model_id}: attempted={len(sub)}, completed={len(ok_sub)}, "
        f"errors={len(sub) - len(ok_sub)}, median_latency_s={med_lat}"
    )