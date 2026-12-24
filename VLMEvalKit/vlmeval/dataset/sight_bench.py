import ast
import json
import os
import os.path as osp
import re
import warnings
from collections import Counter
from numbers import Integral

import pandas as pd
from PIL import Image

from vlmeval.smp import d2df, dump, get_intermediate_file_path, load
from .image_base import ImageBaseDataset


def _text(value):
    if value is None or pd.isna(value):
        return ""
    return str(value).strip()


def _extract_option(pred):
    """Extract an option from a single letter, a boxed answer or an answer line."""
    s = _text(pred)
    if not s:
        return ""

    # Ignore reasoning only if all think tags are paired.
    opens = list(re.finditer(r"<think>", s, flags=re.I))
    closes = list(re.finditer(r"</think>", s, flags=re.I))
    if opens or closes:
        if len(opens) != len(closes):
            return ""
        cursor = 0
        for opening, closing in zip(opens, closes):
            if opening.start() < cursor or closing.start() < opening.end():
                return ""
            cursor = closing.end()
        s = s[cursor:].strip()

    s = s.replace("**", "")
    if "<|begin_of_box|>" in s or "<|end_of_box|>" in s:
        m = re.fullmatch(
            r"\s*<\|begin_of_box\|>\s*([A-D])\s*<\|end_of_box\|>\s*",
            s, flags=re.I,
        )
        return m.group(1).upper() if m else ""
    m = re.fullmatch(r"\s*\(?([A-Z])\)?[.。]?\s*", s, re.I)
    if m:
        answer = m.group(1).upper()
        return answer if answer in "ABCD" else ""

    boxed = re.findall(r"\\boxed\{\s*([A-Z])\s*\}", s, flags=re.I)
    if boxed:
        answer = boxed[-1].upper()
        return answer if answer in "ABCD" else ""

    explicit = re.findall(
        r"^\s*(?:(?:the\s+)?(?:final\s+|correct\s+)?answer|答案)"
        r"\s*(?:is\s*|是\s*|[:：]\s*)+(?:option\s+)?"
        r"\(?([A-Z])\)?[.。]?\s*$", s, flags=re.I | re.M,
    )
    if explicit:
        answer = explicit[-1].upper()
        return answer if answer in "ABCD" else ""
    return ""


class SIGHTBenchDataset(ImageBaseDataset):
    """SIGHT-Bench multiple-choice questions with interleaved images."""

    TYPE = "MCQ"
    MODALITY = "IMAGE"
    DATASET_URL = {"SIGHT_Bench": None}
    DATASET_MD5 = {"SIGHT_Bench": None}
    OPTIONS = "ABCD"

    @classmethod
    def supported_datasets(cls):
        return ["SIGHT_Bench"]

    @staticmethod
    def parse_images(value):
        """Parse a TSV image field without changing image order."""
        if hasattr(value, "tolist"):
            value = value.tolist()
        if isinstance(value, (list, tuple)):
            paths = []
            for item in value:
                if not isinstance(item, str) or not item.strip():
                    raise ValueError(f"Image paths must be nonempty strings: {value!r}")
                paths.append(item.strip())
            return paths
        if value is None or (pd.api.types.is_scalar(value) and pd.isna(value)):
            return []
        if not isinstance(value, str):
            raise ValueError(f"Unsupported image field type: {type(value).__name__}")
        s = value.strip()
        if not s or s.lower() in {"nan", "none", "null"}:
            return []
        if s[0] in "[({\"'":
            try:
                parsed = json.loads(s)
            except (ValueError, TypeError):
                try:
                    parsed = ast.literal_eval(s)
                except (ValueError, SyntaxError) as exc:
                    raise ValueError(f"Cannot parse image paths: {s!r}") from exc
            if isinstance(parsed, str):
                return [parsed.strip()] if parsed.strip() else []
            if isinstance(parsed, (list, tuple)) or parsed is None:
                return SIGHTBenchDataset.parse_images(parsed)
            raise ValueError(f"Expected an image path or a list of paths, got {s!r}")
        return [s]

    def load_data(self, dataset):
        if dataset != "SIGHT_Bench":
            raise ValueError(f"Unsupported dataset: {dataset}")
        tsv_path = os.environ.get("SIGHT_BENCH_TSV")
        if not tsv_path:
            raise ValueError("Set SIGHT_BENCH_TSV to the path of SIGHT-Bench.tsv")
        self.si_tsv_path = osp.abspath(osp.expanduser(tsv_path))
        self._si_verified_images = {}
        # Keep literal options such as "NA".
        data = pd.read_csv(
            self.si_tsv_path, sep="\t", dtype=str,
            keep_default_na=False, encoding="utf-8-sig",
        )
        required = {"index", "question", "question_image_path", "answer"}
        required.update(self.OPTIONS)
        required.update(f"{opt}_image" for opt in self.OPTIONS)
        missing = required - set(data.columns)
        if missing:
            raise ValueError(f"Missing TSV columns: {sorted(missing)}")
        if data.empty:
            raise ValueError("Empty TSV")
        if not data["index"].str.fullmatch(r"\d+").all():
            raise ValueError("Expected non-negative integers in the index column")
        data["index"] = data["index"].astype(int)
        if data["index"].duplicated().any():
            raise ValueError("Duplicate index in TSV")
        data["answer"] = data["answer"].str.strip().str.upper()
        if not data["answer"].isin(list(self.OPTIONS)).all():
            raise ValueError("Expected answers in A, B, C or D")

        all_paths, content_issues = [], []
        for _, line in data.iterrows():
            idx = line["index"]
            if not _text(line["question"]):
                raise ValueError(f"index={idx}: empty question")
            try:
                refs = self.get_reference_images(line)
                images = list(refs)
                for opt in self.OPTIONS:
                    option_images = self.parse_images(line[f"{opt}_image"])
                    label = _text(line[opt])
                    if not label and not option_images:
                        raise ValueError(f"Option {opt} has neither text nor an image")
                    if re.fullmatch(r"Image option [A-D]", label, re.I) and not option_images:
                        raise ValueError(f"Missing image for option {opt}")
                    images.extend(option_images)
                if not images:
                    raise ValueError("No images for this question or its options")
                # image_path may list option images before the question images.
                if "image_path" in data.columns:
                    original = self.parse_images(line["image_path"])
                    if Counter(map(osp.basename, original)) != Counter(map(osp.basename, images)):
                        raise ValueError("image_path does not match the question and option images")
            except ValueError as exc:
                raise ValueError(f"index={idx}: {exc}") from exc
            all_paths.append(json.dumps(images, ensure_ascii=False))

            text = " ".join(_text(line[k]) for k in ["question", *self.OPTIONS])
            numbers = []
            for match in re.finditer(
                r"(?:Images?|Figures?)\s*(\d+)(?:\s*[-–]\s*(\d+))?", text, re.I
            ):
                numbers.extend(int(v) for v in match.groups() if v)
            if numbers and max(numbers) > len(refs):
                content_issues.append(
                    f"index={idx}: question refers to image {max(numbers)} but has {len(refs)} images"
                )
            if re.search(r"Pictures A, B, C, and D", line["question"], re.I) and not self.parse_images(line["D_image"]):
                content_issues.append(f"index={idx}: question refers to Picture D but option D has no image")

        data["image_path"] = all_paths
        self.si_content_issues = content_issues
        if content_issues:
            warnings.warn("SIGHT-Bench image reference issues:\n" + "\n".join(content_issues), stacklevel=2)
        return data

    def get_reference_images(self, line):
        if "question_image_path" not in line:
            raise ValueError("Missing question_image_path column")
        return self.parse_images(line["question_image_path"])

    def resolve_image(self, path, *, index=None, field="image"):
        path = osp.expanduser(str(path).strip())
        if not osp.isabs(path):
            path = osp.join(osp.dirname(self.si_tsv_path), path)
        path = osp.abspath(path)
        context = f"index={index}, {field}, path={path}"
        if not osp.isfile(path):
            raise FileNotFoundError(f"Image not found: {context}")
        try:
            stat = os.stat(path)
            signature = (stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns, stat.st_ino)
            if self._si_verified_images.get(path) != signature:
                with Image.open(path) as im:
                    im.load()
                    if im.width <= 0 or im.height <= 0:
                        raise ValueError("Invalid image dimensions")
                    im.convert("RGB").load()
                self._si_verified_images[path] = signature
        except Exception as exc:
            raise ValueError(f"Failed to decode image: {context} ({exc})") from exc
        return path

    @staticmethod
    def check_model_route(model):
        custom = getattr(model, "use_custom_prompt", None)
        if callable(custom) and custom("SIGHT_Bench"):
            raise RuntimeError("Disable use_custom_prompt for SIGHT-Bench to preserve image order.")
        interleave = getattr(model, "INTERLEAVE", None)
        if interleave is not None and not bool(interleave):
            raise RuntimeError("SIGHT-Bench requires interleaved image and text input.")
        if interleave is None:
            warnings.warn("Model does not specify whether it supports interleaved input.", stacklevel=2)
        return {"dataset_prompt": True, "interleave": interleave}

    def image_manifest(self, line):
        line = self._line(line)
        manifest = []
        for field in ["question_image_path", *(f"{opt}_image" for opt in self.OPTIONS)]:
            owner = "question" if field == "question_image_path" else field[0]
            for number, path in enumerate(self.parse_images(line[field]), 1):
                manifest.append({
                    "image_number": len(manifest) + 1,
                    "owner": owner,
                    "owner_image_number": number,
                    "field": field,
                    "path": self.resolve_image(path, index=line["index"], field=field),
                })
        return manifest

    def _line(self, line):
        return self.data.iloc[int(line)] if isinstance(line, Integral) else line

    def dump_image(self, line):
        return [item["path"] for item in self.image_manifest(line)]

    def build_prompt(self, line):
        line = self._line(line)
        manifest = self.image_manifest(line)
        msgs = []

        def text(value):
            msgs.append({"type": "text", "value": value})

        def emit_images(owner):
            for item in manifest:
                if item["owner"] != owner:
                    continue
                n = item["owner_image_number"]
                label = f"Question Image {n}" if owner == "question" else f"Option {owner}, image {n}"
                text(f"{label} (attached image #{item['image_number']}):\n")
                msgs.append({"type": "image", "value": item["path"]})

        text("Answer the multiple-choice question using the provided images and text.\n"
             "Each image belongs to the question or option named immediately before it.\n")
        emit_images("question")
        text(f"\nQuestion: {_text(line['question'])}\n\nOptions:\n")
        for opt in self.OPTIONS:
            text(f"{opt}. {_text(line[opt])}\n")
            emit_images(opt)
        text("\nAnswer with ONLY one letter: A, B, C, or D.")
        return msgs

    def evaluate(self, eval_file, **judge_kwargs):
        data = load(eval_file).copy()
        if data.empty or not {"prediction", "answer"}.issubset(data.columns):
            raise ValueError("Expected a nonempty results file with prediction and answer columns")
        data["answer"] = data["answer"].map(lambda x: _text(x).upper())
        if not data["answer"].isin(list(self.OPTIONS)).all():
            raise ValueError("Invalid ground-truth answer")
        data["pred_option"] = data["prediction"].map(_extract_option)
        data["correct"] = (data["pred_option"] == data["answer"]).astype(int)

        result = {"Overall": round(data["correct"].mean() * 100, 2)}
        if "category" in data.columns:
            for category, sub in data.groupby("category", dropna=False):
                result[str(category)] = round(sub["correct"].mean() * 100, 2)

        dump(data, get_intermediate_file_path(eval_file, "_detailed", "xlsx"))
        score = d2df(result)
        dump(score, get_intermediate_file_path(eval_file, "_score", "csv"))
        return score


def main():
    import argparse

    parser = argparse.ArgumentParser(description="Check SIGHT-Bench data and preview prompts")
    parser.add_argument("--tsv", help="Path to the TSV (overrides SIGHT_BENCH_TSV)")
    parser.add_argument("--check-images", action="store_true")
    parser.add_argument("--show-index", type=int, help="Show the prompt for a question ID")
    args = parser.parse_args()

    if args.tsv:
        os.environ["SIGHT_BENCH_TSV"] = args.tsv
    dataset = SIGHTBenchDataset("SIGHT_Bench")
    print(f"Loaded {len(dataset.data)} questions, {len(dataset.si_content_issues)} image reference issues")

    if args.check_images:
        failures = []
        for _, row in dataset.data.iterrows():
            try:
                dataset.build_prompt(row)
            except (FileNotFoundError, ValueError) as exc:
                failures.append(str(exc))
        if failures:
            print("\n\n".join(failures[:20]))
            raise SystemExit(f"Image checks failed for {len(failures)} questions (first 20 shown)")
        print(f"Verified {len(dataset._si_verified_images)} images")

    if args.show_index is not None:
        selected = dataset.data.loc[dataset.data["index"] == args.show_index]
        if selected.empty:
            raise SystemExit(f"Unknown question index: {args.show_index}")
        row = selected.iloc[0]
        print("Image order:")
        print(json.dumps(dataset.image_manifest(row), ensure_ascii=False, indent=2))
        print("Prompt:")
        print(json.dumps(dataset.build_prompt(row), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
