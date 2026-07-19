# -*- coding: utf-8 -*-
"""
_orchestrate_remaining.py — 政策全量流水线收尾自动编排（一次性运行脚本，非流水线正式组成部分）

后台持续监控 table2_ai_draft.csv / table3_ai_draft.csv 是否已覆盖全部 120 份政策，
覆盖后自动拉起对应的辅助AI复核步骤；两个复核都完成后自动导出 Excel + 跑质控报告。

- 表2 链路（step2 完成 → step5）与表3 链路（step3 完成 → step6）在两个线程中并行监控，
  互不阻塞（表3 主编码耗时远长于表2，不应让表2链路空等）。
- 两条链路都完成后，由主线程统一触发 step4 导出 + qc_report。

运行：python _orchestrate_remaining.py   （建议后台运行，本脚本会持续到导出完成为止）
"""
import os
import sys
import time
import threading
import subprocess
import collections

import common

TOTAL = 120
POLL_SEC = 60

T2_CSV = os.path.join(common.V1_DIR, 'table2_ai_draft.csv')
T3_CSV = os.path.join(common.V1_DIR, 'table3_ai_draft.csv')

done_flags = {'t2_chain': False, 't3_chain': False}


def unique_ids(csv_path):
    if not os.path.exists(csv_path):
        return 0
    rows = common.read_csv_rows(csv_path)
    return len(collections.Counter(r['policy_id'] for r in rows))


def wait_until_complete(csv_path, label):
    while True:
        n = unique_ids(csv_path)
        print(f'[{label}] 当前进度 {n}/{TOTAL}', flush=True)
        if n >= TOTAL:
            print(f'[{label}] 已完成', flush=True)
            return
        time.sleep(POLL_SEC)


def run(step_name, *args):
    print(f'\n=== 启动 {step_name} ===', flush=True)
    cmd = [sys.executable, '-u', step_name] + list(args)
    result = subprocess.run(cmd, cwd=common.THIS_DIR)
    if result.returncode != 0:
        print(f'!!! {step_name} 退出码非0：{result.returncode}', flush=True)
    else:
        print(f'=== {step_name} 完成 ===', flush=True)
    return result.returncode


def t2_chain():
    wait_until_complete(T2_CSV, '表2主AI编码')
    run('step5_secondary_review.py')
    done_flags['t2_chain'] = True


def t3_chain():
    wait_until_complete(T3_CSV, '表3主AI编码')
    run('step6_secondary_review_table3.py')
    done_flags['t3_chain'] = True


def main():
    print('政策流水线收尾编排启动（表2/表3 链路并行监控）', flush=True)

    th2 = threading.Thread(target=t2_chain, daemon=False)
    th3 = threading.Thread(target=t3_chain, daemon=False)
    th2.start()
    th3.start()
    th2.join()
    th3.join()

    print('\n表2/表3 主编码 + 两个辅助AI复核均已完成，开始导出 Excel', flush=True)
    run('step4_export_to_excel.py')
    run('qc_report.py')

    print('\n✓ 政策全量流水线全部完成', flush=True)


if __name__ == '__main__':
    main()
