# dicom-batch-anonymizer

批量 DICOM 匿名化 CLI 工具，基于 [`dicomanonymizer`](https://pypi.org/project/dicom-anonymizer/) 实现，支持多进程并行处理、断点续跑和日志记录。

## 安装

```bash
pip install dicom-anonymizer
```

## 用法

```bash
python dicom_anon.py <input> <output> [选项]
```

### 参数

| 参数 | 说明 | 默认值 |
|---|---|---|
| `input` | 输入根目录（包含多个 case 子文件夹） | 必填 |
| `output` | 输出根目录 | 必填 |
| `-w, --workers` | 并行进程数（上限为 CPU 核数 × 2） | CPU 核数 - 1 |
| `--log` | 日志文件路径（自动设为 600 权限） | 无 |
| `--dry-run` | 只列出待处理的 case，不执行匿名化 | 关闭 |

### 目录结构假设

输入目录下每个子目录是一个 case（包含 DICOM 文件）：

```
input_root/
├── case_001/
├── case_002/
└── ...
```

输出会在 `output_root/` 下生成同名子目录，保持一致的结构。

## 示例

最简用法：

```bash
python dicom_anon.py ./data/raw_dicoms ./data/anon_dicoms
```

8 进程并行 + 写日志：

```bash
python dicom_anon.py ./data/raw_dicoms ./data/anon_dicoms -w 8 --log run.log
```

预览将要处理的 case（不执行）：

```bash
python dicom_anon.py ./data/raw_dicoms ./data/anon_dicoms --dry-run
```

## 行为说明

- **原子性 & 断点续跑**：每个 case 先写入 `<case>.tmp/`，成功后 rename 到 `<case>/` 并写入 `.anon_done` 标记。**只有带 marker 的目录才被视为完成**，因此中途崩溃留下的残留会在下次运行时自动清理重做，避免 PHI 残留。
- **容错**：单个 case 失败不会中断整体流程，stdout 打印一行摘要 `ERROR <case>: <类型>: <原因>`，日志文件中包含完整 traceback。
- **实时进度**：使用 `imap_unordered`，每完成一个 case 立即输出 `[已完成/总数] <状态> <case>`。
- **日志**：启用 `--log` 后，每条结果以 `<ISO 时间戳> <状态> <case>` 的形式追加，文件权限自动设为 `600`。
- **优雅退出**：`Ctrl+C` 会终止进程池并清理半成品输出。

## ⚠️ 合规与安全提示

- **匿名化结果必须人工审核**。本工具完全依赖 `dicomanonymizer` 的默认规则，**不会处理 burned-in pixel data**（影像里烧录的患者姓名/ID 水印），也不保证覆盖所有机构的合规要求（HIPAA / GDPR / 等保）。请在交付前抽样核对。
- **case 目录名本身可能就是 PHI**（如以患者 ID 命名）。日志和 stdout 都会打印 case 名，请注意日志文件的存储位置和访问权限。
- 输入目录中的非目录文件、`.` 开头的隐藏目录会被自动跳过。

## 输出状态

| 状态 | 含义 |
|---|---|
| `DONE <case>` | 成功匿名化（已写入 `.anon_done` 标记） |
| `SKIP <case>` | 上次已完成，跳过 |
| `ERROR <case>: <类型>: <原因>` | 处理失败，半成品已清理 |
