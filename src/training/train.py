import json
import shutil

from unsloth import FastLanguageModel
from unsloth.chat_templates import train_on_responses_only
from datasets import Dataset
from trl import SFTConfig, SFTTrainer

from settings import MODEL_FILE
from training.settings import (BASE_MODEL, DATA_FILE, EPOCHS, GGUF_QUANT, LEARNING_RATE, LORA_RANK, MAX_TOKENS,
                               OUT_FOLDER)


def main():
    model, tokenizer = FastLanguageModel.from_pretrained(model_name=BASE_MODEL, max_seq_length=MAX_TOKENS,
                                                         load_in_4bit=False, load_in_16bit=True, full_finetuning=False)
    text_tokenizer = tokenizer
    if hasattr(tokenizer, "tokenizer"):
        text_tokenizer = tokenizer.tokenizer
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

    examples = []
    with DATA_FILE.open(encoding="utf-8") as file:
        for line in file:
            chat = json.loads(line)["messages"]
            question = chat[:-1]
            right_answer = chat[-1]["content"]
            prompt = text_tokenizer.apply_chat_template(question, tokenize=False, add_generation_prompt=True,
                                                        enable_thinking=False)
            text = prompt + right_answer + "<|im_end|>"
            if len(text_tokenizer(text)["input_ids"]) <= MAX_TOKENS:
                examples.append({"text": text})
    print(f"{len(examples)} examples", flush=True)

    trainer = SFTTrainer(
        model=model,
        tokenizer=tokenizer,
        train_dataset=Dataset.from_list(examples),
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
            save_strategy="no",
            seed=3407,
            output_dir=str(OUT_FOLDER),
            report_to="none",
            dataset_num_proc=1,
        ),
    )
    trainer = train_on_responses_only(trainer, instruction_part="<|im_start|>user\n",
                                      response_part="<|im_start|>assistant\n")
    trainer.train()

    model.save_pretrained(str(OUT_FOLDER / "lora"))
    tokenizer.save_pretrained(str(OUT_FOLDER / "lora"))
    model.save_pretrained_gguf(str(OUT_FOLDER / "gguf"), tokenizer, quantization_method=GGUF_QUANT)

    newest = None
    for file in OUT_FOLDER.rglob("*.gguf"):
        if "mmproj" in file.name:
            continue
        if newest is None or file.stat().st_mtime > newest.stat().st_mtime:
            newest = file
    if newest is None:
        raise SystemExit(f"no .gguf file in {OUT_FOLDER}")
    shutil.copy(newest, MODEL_FILE)
    print(f"new model -> {MODEL_FILE}")
