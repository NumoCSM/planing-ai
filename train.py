import json

from unsloth import FastLanguageModel
from unsloth.chat_templates import train_on_responses_only
from datasets import Dataset
from trl import SFTConfig, SFTTrainer

from config import EPOCHS, GGUF_QUANT, LEARNING_RATE, LORA_RANK, MAX_TOKENS, OUT_DIR, PLANS_FILE, STUDENT_MODEL

out_dir = OUT_DIR / STUDENT_MODEL.split("/")[-1].lower()
rows = [json.loads(line) for line in PLANS_FILE.open(encoding="utf-8")]


def render(tok, messages):
    prompt = tok.apply_chat_template(messages[:-1], tokenize=False, add_generation_prompt=True,
                                     enable_thinking=False)
    return prompt, prompt + messages[-1]["content"] + "<|im_end|>"


model, tokenizer = FastLanguageModel.from_pretrained(
    model_name=STUDENT_MODEL,
    max_seq_length=MAX_TOKENS,
    load_in_4bit=False,
    load_in_16bit=True,
    full_finetuning=False,
)
tok = getattr(tokenizer, "tokenizer", tokenizer)
model = FastLanguageModel.get_peft_model(
    model,
    r=LORA_RANK,
    lora_alpha=LORA_RANK,
    lora_dropout=0,
    bias="none",
    target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
    use_gradient_checkpointing="unsloth",
    random_state=3407,
    max_seq_length=MAX_TOKENS,
)

texts = [render(tok, r["messages"])[1] for r in rows]
fits = [t for t in texts if len(tok(t)["input_ids"]) <= MAX_TOKENS]
print(f"{len(fits)} of {len(texts)} examples fit {MAX_TOKENS} tokens")

trainer = SFTTrainer(
    model=model,
    tokenizer=tokenizer,
    train_dataset=Dataset.from_list([{"text": t} for t in fits]),
    args=SFTConfig(
        dataset_text_field="text",
        max_seq_length=MAX_TOKENS,
        per_device_train_batch_size=4,
        gradient_accumulation_steps=2,
        num_train_epochs=EPOCHS,
        learning_rate=LEARNING_RATE,
        warmup_steps=10,
        lr_scheduler_type="linear",
        optim="adamw_8bit",
        logging_steps=50,
        save_steps=500,
        save_total_limit=2,
        seed=3407,
        output_dir=str(out_dir / "checkpoints"),
        report_to="none",
        dataset_num_proc=1,
    ),
)
trainer = train_on_responses_only(trainer, instruction_part="<|im_start|>user\n",
                                  response_part="<|im_start|>assistant\n")
checkpoints = sorted((out_dir / "checkpoints").glob("checkpoint-*"), key=lambda c: int(c.name.split("-")[-1]))
if checkpoints:
    print(f"continuing from {checkpoints[-1].name}; delete {out_dir} to train from scratch")
trainer.train(resume_from_checkpoint=bool(checkpoints) or None)

FastLanguageModel.for_inference(model)
prompt, _ = render(tok, rows[0]["messages"])
ids = tok(prompt, return_tensors="pt").to(model.device)
gen = model.generate(**ids, max_new_tokens=1500, do_sample=False)
print("=== sample answer ===")
print(tok.decode(gen[0][ids["input_ids"].shape[1]:], skip_special_tokens=True))

model.save_pretrained(str(out_dir / "lora"))
tokenizer.save_pretrained(str(out_dir / "lora"))
model.save_pretrained_gguf(str(out_dir / "gguf"), tokenizer, quantization_method=GGUF_QUANT)
print(f"done: {out_dir}")
