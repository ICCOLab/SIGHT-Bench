<h1 align="center">SIGHT-Bench</h1>
<p align="center"><strong>Diagnosing Reference-Frame Consistency and Global Spatial Reasoning in Multimodal Models</strong></p>

<p align="center">
  Xinhao Xu<sup>1*</sup>, Juntong Feng<sup>2*</sup>, Hongyu Zhao<sup>1*</sup>, Qingan Liu<sup>2*</sup>,<br>
  Xuefeng Pang<sup>4</sup>, Daxin Li<sup>1</sup>, Shuai Zhang<sup>1</sup>, Yu Bao<sup>1</sup>, Kai Liu<sup>1</sup>,<br>
  Maoguo Gong<sup>1</sup>, Huchuan Lu<sup>2</sup>, Shuai Hao<sup>1†</sup>, Haiwen Diao<sup>3</sup>
</p>
<p align="center">
  <sup>1</sup>Inner Mongolia Normal University · <sup>2</sup>Dalian University of Technology<br>
  <sup>3</sup>Nanyang Technological University · <sup>4</sup>China Tower Corporation Limited<br>
  <sup>*</sup>Equal contribution · <sup>†</sup>Correspondence: <a href="mailto:hs@imnu.edu.cn">hs@imnu.edu.cn</a>
</p>

<p align="center">
  <a href="https://arxiv.org/abs/2612.24114"><img alt="arXiv 2612.24114" src="https://img.shields.io/badge/arXiv-2612.24114-B31B1B"></a>
  <a href="https://github.com/ICCOLab/SIGHT-Bench"><img alt="GitHub Code" src="https://img.shields.io/badge/GitHub-Code-24292F?logo=github"></a>
  <a href="https://huggingface.co/datasets/ICCO-Lab/SIGHT-Bench"><img alt="Hugging Face Dataset" src="https://img.shields.io/badge/Hugging_Face-Dataset-FFD21E?logo=huggingface"></a>
</p>

## Introduction

**Can multimodal models reason about space from high above the ground?** From an elevated viewpoint, can they tell which building is closer, which way a vehicle is moving, and whether two roads actually connect?

SIGHT-Bench evaluates these spatial reasoning abilities with **1,000 four-choice questions** drawn from **2,688 images** captured by **400 elevated outdoor cameras**. Each camera can turn while its center stays fixed. The benchmark covers five dimensions and twelve subtasks.

![Five spatial reasoning tasks across camera orientations and time](assets/figures/overview.png)

## Why SIGHT-Bench?

- **One camera center, multiple views.** Changes in viewing direction let us test whether models can relate different views without moving the camera to a new location.
- **Different frames of reference.** Some questions ask where an object appears relative to the camera. Others ask which way it moves in the world or whether two locations connect directly.
- **Results by subtask.** Across 37 models and five human participants, overall scores hide substantial differences. One model scored 98.5% on World-Frame Motion and 20.9% on Relative Position.

<p align="center"><img src="assets/figures/taxonomy.png" width="530" alt="SIGHT-Bench dimensions, subtasks and spatial cues"></p>

## Example

**Viewpoint Analysis · Camera Rotation** (index 0)

| Image 1 | Image 2 |
| --- | --- |
| ![Image 1, the first viewpoint](assets/figures/image0000_1.png) | ![Image 2, the second viewpoint](assets/figures/image0000_2.png) |

**Question:** Comparing Image 1 with Image 2, which camera rotation best explains the change in viewpoint?

- A. The camera pans to the left.
- B. The camera pans to the right.
- C. The camera tilts upward.
- D. The camera tilts downward.

<details>
<summary>Show answer</summary>

**B.** The camera pans to the right.

</details>

## 🏆 SIGHT-Bench Leaderboard

Accuracy (%) for the configurations in the [paper's main results table](https://arxiv.org/abs/2612.24114). Bold indicates the highest score in each model group, including ties.

GC = Geometric Comparison · SC = Scene Configuration · VA = Viewpoint Analysis · WF = World-Frame Motion · TN = Topological Navigation

| Model / configuration | GC | SC | VA | WF | TN | Overall |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **Human and controls** | | | | | | |
| Human | 98.1 | 81.8 | 91.5 | 95.0 | 82.7 | 90.1 |
| Random | 25.0 | 25.0 | 25.0 | 25.0 | 25.0 | 25.0 |
| Text-only (Qwen3-VL-8B) | 20.9 | 39.2 | 31.5 | 20.5 | 36.6 | 29.4 |
| **Proprietary MLLMs** | | | | | | |
| Claude Opus 5.5 (thinking) | **83.3** | **57.0** | 81.5 | **98.5** | 74.9 | **79.9** |
| GPT-6.1-Sol (thinking) | 76.7 | 51.3 | **87.0** | **98.5** | **77.5** | 79.3 |
| GPT-5.5 (thinking) | 63.3 | 45.6 | 77.0 | 96.5 | 71.8 | 71.8 |
| Gemini-3.1-Pro | 64.7 | 42.4 | 78.0 | **98.5** | 67.0 | 71.1 |
| Qwen3.8-Max | 55.8 | 45.6 | 78.5 | 85.5 | 69.6 | 67.8 |
| **Large Open-Weight Models** | | | | | | |
| Kimi-K3 | 56.7 | 41.8 | **78.0** | **97.5** | **67.4** | **69.2** |
| GLM-5.3-Flash | **60.0** | **44.3** | 73.5 | 73.0 | 62.1 | 63.3 |
| MiMo-V2.6-Flash | 51.2 | 40.5 | 70.0 | 64.0 | 60.8 | 58.0 |
| Qwen3.8-Flash-Next | 48.4 | 42.4 | 75.5 | 45.5 | 63.0 | 55.6 |
| Qwen3-VL-235B-A22B | 56.7 | 41.1 | 69.0 | 24.0 | 65.2 | 52.1 |
| **Medium Open-Weight Models** | | | | | | |
| Gemma-4-31B-it | **51.2** | 42.4 | 55.0 | **58.0** | **67.0** | **55.5** |
| Qwen3.8-27B | 44.2 | **46.8** | 70.5 | 34.5 | 60.4 | 51.6 |
| Qwen3.5-35B-A3B | 48.4 | 43.0 | **74.5** | 24.5 | 60.4 | 50.7 |
| **Small Open-Weight Models** | | | | | | |
| Qwen3.5-9B | **44.7** | 42.4 | **73.0** | 22.5 | **56.4** | **48.2** |
| InternVL3.5-8B | 39.5 | 43.7 | 64.5 | 26.0 | 54.6 | 45.9 |
| MiMo-VL-7B-SFT | 42.3 | 41.1 | 57.5 | 25.0 | 51.1 | 43.7 |
| InternVL3-8B | 35.8 | 42.4 | 58.0 | 20.5 | 50.2 | 41.5 |
| Qwen3-VL-8B | 34.4 | **51.9** | 53.5 | 22.5 | 44.1 | 40.8 |
| NEO-9B-SFT | 36.3 | 48.7 | 28.5 | 23.0 | 47.6 | 36.6 |
| NEO-OV-9B | 30.7 | 44.9 | 23.5 | **32.0** | 41.4 | 34.2 |
| **Spatially enhanced models** | | | | | | |
| SenseNova-SI (Qwen3-VL-8B) | **48.4** | 49.4 | **75.5** | 30.0 | **57.3** | **52.3** |
| VST-7B-SFT | 46.5 | 43.0 | 66.5 | **53.5** | 44.1 | 50.8 |
| SenseNova-SI (InternVL3-8B) | 47.0 | **51.3** | 73.5 | 19.0 | 48.9 | 47.8 |
| Spatial-SSRL-7B | 42.8 | 48.1 | 57.5 | 21.5 | 44.9 | 42.8 |

## Repository structure

```text
SIGHT-Bench/
├── assets/figures/                 # Paper figures and example images
└── VLMEvalKit/
    ├── configs/qwen3-vl-8b.json    # Model and dataset configuration
    ├── register.patch              # Dataset registration
    ├── vlmeval/dataset/sight_bench.py
    └── LICENSE
```

## Data format

Download [SIGHT-Bench](https://huggingface.co/datasets/ICCO-Lab/SIGHT-Bench) separately. Keep the TSV and image directory together.

```text
data/
├── SIGHT-Bench.tsv
└── image-v2/
```

- Each row contains a unique `index`, a `question`, choices `A`–`D`, the correct `answer`, a dimension code (`category`) and a `subtask`.
- Image fields contain a relative path, a JSON list of paths or an empty value. The adapter resolves paths from the TSV directory. No path conversion is needed.
- Present `question_image_path` in order, then pair choices A–D with `A_image`–`D_image`. The aggregate `image_path` field can have a different order. For example, the reference image at `index=60` appears last in that field but first in the prompt.

## Evaluation (VLMEvalKit)

Run the following commands in the same Linux Bash session. Start in the root of this repository.

### 1) Install and register SIGHT-Bench

The [registration patch](VLMEvalKit/register.patch) and [dataset adapter](VLMEvalKit/vlmeval/dataset/sight_bench.py) register `SIGHTBenchDataset` as `SIGHT_Bench` in the pinned [VLMEvalKit](https://github.com/open-compass/VLMEvalKit/tree/2501ad8fabc12bfae48316b7287ee17ac370c51e) checkout.

```bash
SIGHT_CODE="$PWD"
git clone https://github.com/open-compass/VLMEvalKit.git ../VLMEvalKit-SIGHT
cd ../VLMEvalKit-SIGHT
git checkout --detach 2501ad8fabc12bfae48316b7287ee17ac370c51e
git apply --check "$SIGHT_CODE/VLMEvalKit/register.patch"
git apply "$SIGHT_CODE/VLMEvalKit/register.patch"
cp "$SIGHT_CODE/VLMEvalKit/vlmeval/dataset/sight_bench.py" vlmeval/dataset/
python -m pip install -e .
```

### 2) Download and check the dataset

```bash
hf download ICCO-Lab/SIGHT-Bench --repo-type dataset --local-dir "$SIGHT_CODE/../data"
export SIGHT_BENCH_TSV="$SIGHT_CODE/../data/SIGHT-Bench.tsv"
```

If you already have the dataset, skip the download and set `SIGHT_BENCH_TSV` to the absolute path of your local TSV.

```bash
python -m vlmeval.dataset.sight_bench --check-images
python -m vlmeval.dataset.sight_bench --show-index 0
```

- `--check-images` checks image decoding and prompt construction for all 1,000 questions without running a model.
- `--show-index 0` prints the two images in prompt order and the interleaved messages for the example above.

### 3) Run evaluation

The [example configuration](VLMEvalKit/configs/qwen3-vl-8b.json) uses `Qwen/Qwen3-VL-8B-Instruct`. Make sure the weights are cached or accessible from Hugging Face. Keep `use_custom_prompt` set to `false` to preserve the dataset's image and option order.

```bash
python run.py \
  --config "$SIGHT_CODE/VLMEvalKit/configs/qwen3-vl-8b.json" \
  --mode all \
  --work-dir "$SIGHT_CODE/outputs" \
  --verbose
```

- `--config` selects both the model and dataset. Omit `--model` and `--data` when using this file.
- `--mode all` runs inference and scoring. Use `--mode infer` for predictions only.
- `--work-dir` sets the output directory. Each run writes to `<work-dir>/<model>/<run-id>/`.

| Output | Contents |
| --- | --- |
| Prediction workbook (XLSX by default) | Model responses for each question |
| `*_detailed.xlsx` | Extracted option (`pred_option`) and correctness flag (`correct`) for each question |
| `*_score.csv` | Overall accuracy and accuracy for GC, SC, VA, WF and TN, in percent |

## Citation

If you use SIGHT-Bench, please cite our [arXiv preprint](https://arxiv.org/abs/2612.24114).

```bibtex
@misc{xu2026sightbench,
  title         = {{SIGHT-Bench}: Diagnosing Reference-Frame Consistency and Global Spatial Reasoning in Multimodal Models},
  author        = {Xinhao Xu and Juntong Feng and Hongyu Zhao and Qingan Liu and Xuefeng Pang and Daxin Li and Shuai Zhang and Yu Bao and Kai Liu and Maoguo Gong and Huchuan Lu and Shuai Hao and Haiwen Diao},
  year          = {2026},
  eprint        = {2612.24114},
  archivePrefix = {arXiv},
  primaryClass  = {cs.CV},
  url           = {https://arxiv.org/abs/2612.24114}
}
```

## License

**Code License:** The SIGHT-Bench code is released under the Apache License 2.0. See [LICENSE](LICENSE) for details. The SPDX identifier is `Apache-2.0`.

**Dataset License:** Apache License 2.0 applies to the released TSV annotations and images. [Download SIGHT-Bench on Hugging Face](https://huggingface.co/datasets/ICCO-Lab/SIGHT-Bench)

Third-party components remain subject to their respective licenses and copyright notices. The upstream VLMEvalKit license and copyright notices are preserved in [VLMEvalKit/LICENSE](VLMEvalKit/LICENSE).
