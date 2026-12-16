"""SIGHT-Bench dataset and MCQ evaluation adapter for VLMEvalKit.

Set SIGHT_BENCH_TSV to the frozen SIGHT-Bench.tsv. Image paths are resolved
relative to that TSV. Use an interleaved model with its custom prompt disabled.

Inspect the dataset without running a model:
    python -m vlmeval.dataset.sight_bench --tsv /path/to/SIGHT-Bench.tsv --check-images
"""

import ast
from collections import Counter
import json
from numbers import Integral
import os
import os.path as osp
import re
import warnings

import pandas as pd

from PIL import Image

from vlmeval.smp import d2df, dump, get_intermediate_file_path, load
from .image_base import ImageBaseDataset


def _text(value):
    if value is None or pd.isna(value):
        return ""
    return str(value).strip()


def _extract_option(pred):
    """保守提取：单字母、boxed 或明确答案行；不猜解释里的最后一个字母。"""
    s = _text(pred)
    if not s:
        return ""
    # SI_STRICT_THINK_BOUNDARY
    # 有推理标签时，只读取最后一个闭合标签之后的答案。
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
    # SI_GLM_BOX_FORMAT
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
        """始终返回 list[str]；支持路径、JSON/Python 列表、数组和空值。"""
        if hasattr(value, "tolist"):
            value = value.tolist()
        if isinstance(value, (list, tuple)):
            paths = []
            for item in value:
                if not isinstance(item, str) or not item.strip():
                    raise ValueError(f"图片列表必须由非空路径字符串组成：{value!r}")
                paths.append(item.strip())
            return paths
        if value is None or (pd.api.types.is_scalar(value) and pd.isna(value)):
            return []
        if not isinstance(value, str):
            raise ValueError(f"不支持的图片字段类型：{type(value).__name__}")
        s = value.strip()
        if not s or s.lower() in {"nan", "none", "null"}:
            return []
        # 以这些符号开头的字段应为序列或被引号包裹的路径。
        if s[0] in "[({\"'":
            try:
                parsed = json.loads(s)
            except (ValueError, TypeError):
                try:
                    parsed = ast.literal_eval(s)
                except (ValueError, SyntaxError) as exc:
                    raise ValueError(f"无法解析图片路径字段：{s!r}") from exc
            if isinstance(parsed, str):
                return [parsed.strip()] if parsed.strip() else []
            if isinstance(parsed, (list, tuple)) or parsed is None:
                return SIGHTBenchDataset.parse_images(parsed)
            raise ValueError(f"图片字段应是路径或路径列表：{s!r}")
        return [s]

    def load_data(self, dataset):
        if dataset != "SIGHT_Bench":
            raise ValueError(f"不支持的数据集：{dataset}")
        tsv_path = os.environ.get("SIGHT_BENCH_TSV")
        if not tsv_path:
            raise ValueError("Set SIGHT_BENCH_TSV to the frozen SIGHT-Bench.tsv path")
        self.si_tsv_path = osp.abspath(osp.expanduser(tsv_path))
        self._si_verified_images = {}
        # 禁用默认 NA 推断，保留文字选项（例如 NA）和空单元格。
        data = pd.read_csv(
            self.si_tsv_path, sep="\t", dtype=str,
            keep_default_na=False, encoding="utf-8-sig",
        )
        required = {"index", "question", "question_image_path", "answer"}
        required.update(self.OPTIONS)
        required.update(f"{opt}_image" for opt in self.OPTIONS)
        missing = required - set(data.columns)
        if missing:
            raise ValueError(f"TSV 缺少字段：{sorted(missing)}")
        if data.empty:
            raise ValueError("TSV 没有数据")
        if not data["index"].str.fullmatch(r"\d+").all():
            raise ValueError("index 必须为非负整数")
        data["index"] = data["index"].astype(int)
        if data["index"].duplicated().any():
            raise ValueError("TSV 存在重复 index")
        data["answer"] = data["answer"].str.strip().str.upper()
        if not data["answer"].isin(list(self.OPTIONS)).all():
            raise ValueError("answer 必须为 A、B、C 或 D")

        all_paths, content_issues = [], []
        for _, line in data.iterrows():
            idx = line["index"]
            if not _text(line["question"]):
                raise ValueError(f"index={idx}：question 为空")
            try:
                refs = self.get_reference_images(line)
                images = list(refs)
                for opt in self.OPTIONS:
                    option_images = self.parse_images(line[f"{opt}_image"])
                    label = _text(line[opt])
                    if not label and not option_images:
                        raise ValueError(f"选项 {opt} 没有文字或图片")
                    if re.fullmatch(r"Image option [A-D]", label, re.I) and not option_images:
                        raise ValueError(f"选项 {opt} 标记为图片选项但没有图片路径")
                    images.extend(option_images)
                if not images:
                    raise ValueError("没有任何图片")
                # image_path 是聚合字段；只做完整性核对，不能据此猜题干图。
                if "image_path" in data.columns:
                    original = self.parse_images(line["image_path"])
                    if Counter(map(osp.basename, original)) != Counter(map(osp.basename, images)):
                        raise ValueError("image_path 与题干、选项图片的文件名集合不一致")
            except ValueError as exc:
                raise ValueError(f"index={idx}：{exc}") from exc
            # 供父类使用的聚合字段，按题干→A→B→C→D 排序；不写回 TSV。
            all_paths.append(json.dumps(images, ensure_ascii=False))
            text = " ".join(_text(line[k]) for k in ["question", *self.OPTIONS])
            numbers = []
            for match in re.finditer(
                r"(?:Images?|Figures?)\s*(\d+)(?:\s*[-–]\s*(\d+))?", text, re.I
            ):
                numbers.extend(int(v) for v in match.groups() if v)
            if numbers and max(numbers) > len(refs):
                content_issues.append(
                    f"index={idx}：引用 Image/Figure {max(numbers)}，题干只有 {len(refs)} 张图"
                )
            if re.search(r"Pictures A, B, C, and D", line["question"], re.I) and not self.parse_images(line["D_image"]):
                content_issues.append(f"index={idx}：题干提到 Picture D，但 D 是文字选项")
        data["image_path"] = all_paths
        self.si_content_issues = content_issues
        if content_issues:
            warnings.warn("SIGHT_Bench 题目内容需核对：\n" + "\n".join(content_issues), stacklevel=2)
        return data

    def get_reference_images(self, line):
        """严格使用题干图片字段；[] 表示没有题干图，绝不取最后一张兜底。"""
        if "question_image_path" not in line:
            raise ValueError("缺少 question_image_path，无法可靠区分题干图与选项图")
        return self.parse_images(line["question_image_path"])

    def resolve_image(self, path, *, index=None, field="image"):
        """读取精确路径并实际解码图片；不静默遗漏或替换成同名图片。"""
        path = osp.expanduser(str(path).strip())
        # 修订后的 TSV 使用绝对路径。相对路径以 TSV 所在目录为基准。
        if not osp.isabs(path):
            path = osp.join(osp.dirname(self.si_tsv_path), path)
        path = osp.abspath(path)
        context = f"index={index}, {field}, path={path}"
        if not osp.isfile(path):
            raise FileNotFoundError(
                f"图片不存在：{context}\n"
                "请使用按 image_paths.txt 修订的 TSV，或检查图片挂载位置。"
            )
        try:
            stat = os.stat(path)
            signature = (stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns, stat.st_ino)
            if self._si_verified_images.get(path) != signature:
                with Image.open(path) as im:
                    im.load()  # 实际解码，不仅检查文件是否存在。
                    if im.width <= 0 or im.height <= 0:
                        raise ValueError("图片尺寸无效")
                    im.convert("RGB").load()
                self._si_verified_images[path] = signature
        except Exception as exc:
            raise ValueError(f"图片无法解码：{context}；{exc}") from exc
        return path

    @staticmethod
    def check_model_route(model):
        """对已创建的模型调用；不会自行加载模型或修改 VLMEvalKit。"""
        custom = getattr(model, "use_custom_prompt", None)
        if callable(custom) and custom("SIGHT_Bench"):
            raise RuntimeError(
                "当前模型对 SIGHT_Bench 启用了 use_custom_prompt，"
                "VLMEvalKit 会绕过本数据集 build_prompt。"
                "Qwen3VLChat 请设置 use_custom_prompt=False。"
            )
        interleave = getattr(model, "INTERLEAVE", None)
        if interleave is not None and not bool(interleave):
            raise RuntimeError("当前模型适配器 INTERLEAVE=False，不能保证保留多图选项对应关系。")
        if interleave is None:
            warnings.warn("模型未声明 INTERLEAVE；需确认它保留全部图片及图文顺序。", stacklevel=2)
        return {"dataset_prompt": True, "interleave": interleave}

    def image_manifest(self, line):
        """与 build_prompt、dump_image 共用的图片顺序及归属清单。"""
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
        """框架图片接口：返回全部图；仅此接口不包含选项归属文字。"""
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
                # 标签紧贴图片，同时给出全局序号，便于核对模型实际接收顺序。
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
            raise ValueError("评测文件为空或缺少 prediction / answer")
        data["answer"] = data["answer"].map(lambda x: _text(x).upper())
        if not data["answer"].isin(list(self.OPTIONS)).all():
            raise ValueError("评测文件包含无效标准答案")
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


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="SIGHT_Bench 结构和图片预检")
    parser.add_argument("--tsv", help="覆盖 SIGHT_BENCH_TSV")
    parser.add_argument("--check-images", action="store_true")
    parser.add_argument("--show-index", type=int, help="按 TSV 的 index 查看消息，不是行号")
    args = parser.parse_args()
    if args.tsv:
        os.environ["SIGHT_BENCH_TSV"] = args.tsv
    dataset = SIGHTBenchDataset("SIGHT_Bench")
    print(f"读取 {len(dataset.data)} 条记录；题目内容警告 {len(dataset.si_content_issues)} 条")
    if args.check_images:
        failures = []
        for _, row in dataset.data.iterrows():
            try:
                dataset.build_prompt(row)
            except (FileNotFoundError, ValueError) as exc:
                failures.append(str(exc))
        if failures:
            print("\n\n".join(failures[:20]))
            raise SystemExit(f"共有 {len(failures)} 道题图片检查失败；上面最多显示 20 道")
        print(f"所有题目图片解码预检通过，共 {len(dataset._si_verified_images)} 个唯一图片路径；未运行模型推理")
    if args.show_index is not None:
        selected = dataset.data.loc[dataset.data["index"] == args.show_index]
        if selected.empty:
            raise SystemExit(f"index={args.show_index} 不存在")
        row = selected.iloc[0]
        print("图片顺序与归属：")
        print(json.dumps(dataset.image_manifest(row), ensure_ascii=False, indent=2))
        print("提交给模型的交错图文消息（需禁用模型自定义提示词）：")
        print(json.dumps(dataset.build_prompt(row), ensure_ascii=False, indent=2))
