#!/usr/bin/env python3

import os
import sys
import argparse
import shutil
import traceback
from multiprocessing import Pool, cpu_count
from datetime import datetime

from dicomanonymizer import anonymize, initialize_actions


DONE_MARKER = ".anon_done"
# 内置的 DICOM Confidentiality Profile 默认规则（约 600 条标签）
DEFAULT_ACTIONS = initialize_actions()


def process_case(args):
    case, input_root, output_root = args

    in_path = os.path.join(input_root, case)
    out_path = os.path.join(output_root, case)
    tmp_path = out_path + ".tmp"
    marker = os.path.join(out_path, DONE_MARKER)

    if not os.path.isdir(in_path):
        return None

    # 已完成（有 marker）才算真正跳过
    if os.path.exists(marker):
        return f"SKIP {case}"

    # 上次崩溃留下的残留：清掉重来
    if os.path.exists(out_path):
        shutil.rmtree(out_path, ignore_errors=True)
    if os.path.exists(tmp_path):
        shutil.rmtree(tmp_path, ignore_errors=True)

    try:
        # 库要求 output 目录已存在，否则会 sys.exit() 而不是抛异常
        os.makedirs(tmp_path, exist_ok=True)
        anonymize(in_path, tmp_path, DEFAULT_ACTIONS, delete_private_tags=True)
        os.rename(tmp_path, out_path)
        # 写完成标记
        with open(marker, "w") as f:
            f.write(datetime.now().isoformat())
        return f"DONE {case}"
    except Exception as e:
        # 失败时清掉半成品，避免 PHI 残留
        shutil.rmtree(tmp_path, ignore_errors=True)
        shutil.rmtree(out_path, ignore_errors=True)
        return f"ERROR {case}: {type(e).__name__}: {e}\n{traceback.format_exc()}"


def main():
    parser = argparse.ArgumentParser(
        description="Batch DICOM anonymization CLI"
    )

    parser.add_argument("input", help="Input root folder")
    parser.add_argument("output", help="Output root folder")

    parser.add_argument(
        "-w", "--workers",
        type=int,
        default=max(1, cpu_count() - 1),
        help="Number of parallel workers"
    )

    parser.add_argument(
        "--log",
        type=str,
        default=None,
        help="Log file path"
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="只列出待处理的 case，不实际执行匿名化"
    )

    args = parser.parse_args()

    input_root = args.input
    output_root = args.output
    workers = max(1, min(args.workers, cpu_count() * 2))

    if not os.path.isdir(input_root):
        print(f"ERROR: input directory not found: {input_root}", file=sys.stderr)
        sys.exit(1)

    cases = sorted(
        c for c in os.listdir(input_root)
        if os.path.isdir(os.path.join(input_root, c)) and not c.startswith(".")
    )

    total = len(cases)
    if total == 0:
        print(f"No case directories found in {input_root}")
        sys.exit(0)

    print(f"Total cases: {total}")
    print(f"Workers: {workers}")

    if args.dry_run:
        for c in cases:
            marker = os.path.join(output_root, c, DONE_MARKER)
            state = "SKIP" if os.path.exists(marker) else "TODO"
            print(f"{state} {c}")
        return

    os.makedirs(output_root, exist_ok=True)

    log_fp = None
    if args.log:
        log_fp = open(args.log, "a")
        try:
            os.chmod(args.log, 0o600)
        except OSError:
            pass

    processed = 0
    try:
        with Pool(workers) as p:
            for r in p.imap_unordered(
                process_case,
                [(c, input_root, output_root) for c in cases]
            ):
                processed += 1
                if not r:
                    continue

                # stdout 只打印第一行，避免 traceback 刷屏
                first_line = r.splitlines()[0]
                print(f"[{processed}/{total}] {first_line}")

                if log_fp:
                    log_fp.write(f"{datetime.now().isoformat()} {r}\n")
                    log_fp.flush()
    except KeyboardInterrupt:
        print("\nInterrupted by user. Partial outputs were cleaned up.", file=sys.stderr)
        sys.exit(130)
    finally:
        if log_fp:
            log_fp.close()

    print("All done.")


if __name__ == "__main__":
    main()
