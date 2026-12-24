import ast
import json
import os
import os.path as osp
import re
from numbers import Integral

import pandas as pd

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
    in_think = False
    end = 0
    for tag in re.finditer(r"</?think>", s, re.I):
        closing = tag[0].startswith("</")
        if closing != in_think:
            return ""
        in_think = not closing
        end = tag.end()
    if in_think:
        return ""

    s = s[end:].strip().replace("**", "")
    if "<|begin_of_box|>" in s or "<|end_of_box|>" in s:
        m = re.fullmatch(
            r"\s*<\|begin_of_box\|>\s*([A-D])\s*<\|end_of_box\|>\s*",
            s, flags=re.I,
        )
        return m.group(1).upper() if m else ""
    matches = re.findall(r"\A\s*\(?([A-Z])\)?[.。]?\s*\Z", s, re.I)
    if not matches:
        matches = re.findall(r"\\boxed\{\s*([A-Z])\s*\}", s, re.I)
    if not matches:
        matches = re.findall(
            r"^\s*(?:(?:the\s+)?(?:final\s+|correct\s+)?answer|答案)"
            r"\s*(?:is\s*|是\s*|[:：]\s*)+(?:option\s+)?"
            r"\(?([A-Z])\)?[.。]?\s*$", s, re.I | re.M,
        )
    answer = matches[-1].upper() if matches else ""
    return answer if answer in ("A", "B", "C", "D") else ""


class SIGHTBenchDataset(ImageBaseDataset):
    """SIGHT-Bench multiple-choice questions with interleaved images."""

    TYPE = "MCQ"
    MODALITY = "IMAGE"
    DATASET_URL = {"SIGHT_Bench": None}
    DATASET_MD5 = {"SIGHT_Bench": None}
    OPTIONS = "ABCD"

    @classmethod
    def supported_datasets(cls):
        return list(cls.DATASET_URL)

    @staticmethod
    def parse_images(value):
        """Read a single path or an ordered list of paths."""
        if hasattr(value, "tolist"):
            value = value.tolist()
        if isinstance(value, str):
            value = value.strip()
            if value.lower() in ("", "nan", "none", "null"):
                return []
            if value.startswith(("[", "(", '"', "'")):
                try:
                    value = json.loads(value)
                except ValueError:
                    value = ast.literal_eval(value)
        if isinstance(value, str):
            return [value.strip()] if value.strip() else []
        if not isinstance(value, (list, tuple)):
            if value is None or (pd.api.types.is_scalar(value) and pd.isna(value)):
                return []
            raise ValueError(f"Invalid image field: {value!r}")
        if any(not isinstance(path, str) or not path.strip() for path in value):
            raise ValueError(f"Invalid image list: {value!r}")
        return [path.strip() for path in value]

    def _image_groups(self, row):
        # The aggregate image_path column may list options before the question.
        groups = {"question": self.parse_images(row["question_image_path"])}
        for opt in self.OPTIONS:
            paths = self.parse_images(row[f"{opt}_image"])
            label = _text(row[opt])
            if not paths and (not label or re.fullmatch(r"Image option [A-D]", label, re.I)):
                raise ValueError(f"Missing option image: {opt}")
            groups[opt] = paths
        return groups

    def load_data(self, dataset):
        if dataset not in self.DATASET_URL:
            raise ValueError(f"Unsupported dataset: {dataset}")
        path = os.environ.get("SIGHT_BENCH_TSV")
        if not path:
            raise ValueError("Set SIGHT_BENCH_TSV to the path of SIGHT-Bench.tsv")
        self.si_tsv_path = osp.abspath(osp.expanduser(path))
        data = pd.read_csv(self.si_tsv_path, sep="\t", dtype=str, keep_default_na=False, encoding="utf-8-sig")

        required = {"index", "question", "question_image_path", "answer", *self.OPTIONS}
        required.update(f"{opt}_image" for opt in self.OPTIONS)
        missing = required - set(data.columns)
        if missing:
            raise ValueError(f"Missing TSV columns: {sorted(missing)}")
        if data.empty or not data["index"].str.fullmatch(r"\d+").all():
            raise ValueError("Expected non-negative question IDs")
        data["index"] = data["index"].astype(int)
        if not data["index"].is_unique:
            raise ValueError("Duplicate index in TSV")
        data["answer"] = data["answer"].str.strip().str.upper()
        if not data["answer"].isin(list(self.OPTIONS)).all():
            raise ValueError("Expected answers in A, B, C or D")

        ordered = []
        for _, row in data.iterrows():
            if not _text(row["question"]):
                raise ValueError(f"Empty question at index {row['index']}")
            groups = self._image_groups(row)
            paths = [path for group in groups.values() for path in group]
            if not paths:
                raise ValueError(f"No images at index {row['index']}")
            ordered.append(json.dumps(paths, ensure_ascii=False))
        data["image_path"] = ordered
        return data

    def _resolve_image(self, path):
        path = osp.abspath(osp.join(osp.dirname(self.si_tsv_path), osp.expanduser(path)))
        if not osp.isfile(path):
            raise FileNotFoundError(path)
        return path

    def dump_image(self, line):
        row = self.data.iloc[int(line)] if isinstance(line, Integral) else line
        return [self._resolve_image(p) for paths in self._image_groups(row).values() for p in paths]

    def build_prompt(self, line):
        row = self.data.iloc[int(line)] if isinstance(line, Integral) else line
        messages = []

        def text(value):
            messages.append({"type": "text", "value": value})

        text("Answer the multiple-choice question using the provided images and text.\n"
             "Each image belongs to the question or option named immediately before it.\n")
        number = 0
        for owner, paths in self._image_groups(row).items():
            if owner != "question":
                text(f"{owner}. {_text(row[owner])}\n")
            for i, path in enumerate(paths, 1):
                number += 1
                label = f"Question Image {i}" if owner == "question" else f"Option {owner}, image {i}"
                text(f"{label} (attached image #{number}):\n")
                messages.append({"type": "image", "value": self._resolve_image(path)})
            if owner == "question":
                text(f"\nQuestion: {_text(row['question'])}\n\nOptions:\n")
        text("\nAnswer with ONLY one letter: A, B, C, or D.")
        return messages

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
