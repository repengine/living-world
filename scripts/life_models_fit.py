"""Optional local experiment. Only the next choice digit is trained and measured."""

import argparse
import hashlib
import json
import os
import random
import sys
import time
from importlib import import_module
from pathlib import Path

from living_world.infrastructure.paths import model_cache

TRAIN = "b5002537789d6b53fba98a159934a121da0d6307ee3c60e3e4da8fbf497d4732"
HELD = "0f7198bb72c82bd478f19617855b1bacdf7e2835a1c311d37fd68b8e95ca9421"
Row = tuple[str, int]


def samples(path: Path, training: bool) -> list[Row]:
    rows = [json.loads(row) for row in path.read_text().splitlines()]
    canonical = json.dumps(rows, sort_keys=True, separators=(",", ":")).encode()
    if hashlib.sha256(canonical).hexdigest() != (TRAIN if training else HELD):
        raise ValueError("Use only the pinned synthetic corpus")
    return [(row["prompt"], (row["reply"] if training else row)["choice"] - 1) for row in rows]


def main(argv: list[str]) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=model_cache())
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    train = samples(args.data / "train.jsonl", True)
    held = samples(args.data / "held.jsonl", False)
    random.Random(42).shuffle(train)
    path = args.cache / "instruct15"
    os.environ.update(
        HF_HUB_OFFLINE="1",
        HF_HUB_DISABLE_TELEMETRY="1",
        CUDA_VISIBLE_DEVICES="",
        TOKENIZERS_PARALLELISM="false",
    )
    # Dependencies live only in the optional training environment.
    torch = import_module("torch")
    torch.manual_seed(42)
    torch.set_num_threads(12)
    tf = import_module("transformers")
    peft = import_module("peft")
    tokenizer = tf.AutoTokenizer.from_pretrained(path, local_files_only=True, padding_side="left")
    base = tf.AutoModelForCausalLM.from_pretrained(
        path, local_files_only=True, torch_dtype=torch.bfloat16, use_safetensors=True
    )
    config = peft.LoraConfig(
        task_type="CAUSAL_LM",
        r=8,
        lora_alpha=16,
        target_modules=["q_proj", "v_proj"],
        layers_to_transform=[26, 27],
    )
    model = peft.get_peft_model(base, config)
    optimizer = torch.optim.AdamW((p for p in model.parameters() if p.requires_grad), lr=0.0003)
    digits = [tokenizer.encode(str(i), add_special_tokens=False)[0] for i in (1, 2)]
    args.out.mkdir(parents=True, mode=0o700)
    metrics: dict[str, object] = dict(
        training=TRAIN,
        held=HELD,
        parameters=model.get_nb_trainable_parameters()[0],
        torch=torch.__version__,
        transformers=tf.__version__,
        peft=peft.__version__,
    )

    def epoch(name: str, data: list[Row], training: bool) -> list[bool]:
        model.train(training)
        start = time.monotonic()
        correct = []
        for index in range(0, len(data), 8):
            batch = data[index : index + 8]
            prompts = [
                tokenizer.apply_chat_template(
                    [dict(role="user", content=prompt)], tokenize=False, add_generation_prompt=True
                )
                + '{"choice":'
                for prompt, _ in batch
            ]
            encoded = tokenizer(prompts, padding=True, return_tensors="pt")
            answers = torch.tensor([k for _, k in batch])
            with torch.set_grad_enabled(training):
                logits = (
                    model(**encoded, use_cache=False, logits_to_keep=1).logits[:, -1, digits].float()
                )
                correct.extend((logits.argmax(dim=1) == answers).tolist())
                if training:
                    optimizer.zero_grad(set_to_none=True)
                    torch.nn.functional.cross_entropy(logits, answers).backward()
                    optimizer.step()
            if index % 80 == 0:
                print(name, index + len(batch), round(time.monotonic() - start, 2), flush=True)
        metrics[name] = dict(n=len(data), matched=sum(correct), seconds=time.monotonic() - start)
        print(metrics[name], flush=True)
        return correct

    before = epoch("before", held, False)
    epoch("fit", train, True)
    model.save_pretrained(args.out / "adapter", safe_serialization=True)
    after = epoch("after", held, False)
    metrics.update(
        gained=sum(b and not a for a, b in zip(before, after, strict=True)),
        regressed=sum(a and not b for a, b in zip(before, after, strict=True)),
    )
    (args.out / "metrics.json").write_text(json.dumps(metrics, indent=2))
    print(json.dumps(metrics))


if __name__ == "__main__":
    main(sys.argv[1:])
