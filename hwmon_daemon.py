#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Network Appliance Hardware Initialization Framework - Hardware Monitoring Daemon

하드웨어 모니터링 데몬
- 주기적으로 hwmon 정보 수집 (기본 5초)
- /var/run/hw-status.json 업데이트
- 로그 파일 기록
- 데몬으로 동작
"""

import os
import sys
import time
import signal
import argparse
import logging
from datetime import datetime
from typing import Optional

from utils import setup_logger, set_execution_context, ExecutionContext, write_json
from config_loader import load_config
from features.netdev import get_netdev_status
from features.bypass import get_bypass_status
from features.irq import get_irq_status
from features.rps import get_rps_status
from features.hwmon import get_hwmon_status


# 전역 변수
running = True
logger: Optional[logging.Logger] = None


def signal_handler(signum, frame):
    """시그널 핸들러"""
    global running
    global logger

    sig_name = signal.Signals(signum).name
    if logger:
        logger.info(f"Received signal {sig_name}, shutting down...")
    running = False


def collect_status(config: dict) -> dict:
    """
    전체 하드웨어 상태 수집

    Args:
        config: 설정 딕셔너리

    Returns:
        상태 딕셔너리
    """
    status = {
        'model': config.get('model', {}).get('name', 'Unknown'),
        'vendor': config.get('model', {}).get('vendor', 'Unknown'),
        'timestamp': datetime.now().isoformat()
    }

    try:
        # netdev 상태
        netdev_status = get_netdev_status(config)
        if netdev_status:
            status['netdev'] = netdev_status
    except Exception as e:
        if logger:
            logger.error(f"Failed to collect netdev status: {e}")

    try:
        # hwmon 상태
        hwmon_status = get_hwmon_status(config)
        if hwmon_status:
            status['hwmon'] = hwmon_status
    except Exception as e:
        if logger:
            logger.error(f"Failed to collect hwmon status: {e}")

    try:
        # bypass 상태
        bypass_status = get_bypass_status(config)
        if bypass_status:
            status['bypass'] = bypass_status
    except Exception as e:
        if logger:
            logger.error(f"Failed to collect bypass status: {e}")

    try:
        # IRQ 상태
        irq_status = get_irq_status(config)
        if irq_status:
            status['irq'] = irq_status
    except Exception as e:
        if logger:
            logger.error(f"Failed to collect IRQ status: {e}")

    try:
        # RPS 상태
        rps_status = get_rps_status(config)
        if rps_status:
            status['rps'] = rps_status
    except Exception as e:
        if logger:
            logger.error(f"Failed to collect RPS status: {e}")

    return status


def run_daemon(config: dict, output_path: str, interval: int):
    """
    데몬 메인 루프

    Args:
        config: 설정 딕셔너리
        output_path: 출력 파일 경로
        interval: 업데이트 간격 (초)
    """
    global running
    global logger

    model_name = config.get('model', {}).get('name', 'Unknown')
    logger.info(f"Starting hwmon daemon for {model_name}")
    logger.info(f"Output: {output_path}, Interval: {interval}s")

    iteration = 0

    while running:
        try:
            iteration += 1

            # 상태 수집
            status = collect_status(config)

            # JSON 파일로 저장
            write_json(output_path, status)

            if iteration % 10 == 0:  # 10회마다 로그
                logger.info(f"Status updated (iteration: {iteration})")

            # 다음 업데이트까지 대기
            time.sleep(interval)

        except KeyboardInterrupt:
            logger.info("Received keyboard interrupt, shutting down...")
            break
        except Exception as e:
            logger.error(f"Error in daemon loop: {e}")
            import traceback
            traceback.print_exc()
            time.sleep(interval)

    logger.info("Hwmon daemon stopped")


def daemonize():
    """
    프로세스를 데몬화

    Note:
        간단한 데몬화 구현 (fork 2회)
    """
    # 첫 번째 fork
    try:
        pid = os.fork()
        if pid > 0:
            # 부모 프로세스 종료
            sys.exit(0)
    except OSError as e:
        sys.stderr.write(f"Fork #1 failed: {e}\n")
        sys.exit(1)

    # 세션 리더가 됨
    os.setsid()

    # 두 번째 fork
    try:
        pid = os.fork()
        if pid > 0:
            # 첫 번째 자식 프로세스 종료
            sys.exit(0)
    except OSError as e:
        sys.stderr.write(f"Fork #2 failed: {e}\n")
        sys.exit(1)

    # 작업 디렉토리 변경
    os.chdir('/')

    # umask 설정
    os.umask(0)

    # 표준 파일 디스크립터 리다이렉트
    sys.stdout.flush()
    sys.stderr.flush()

    # /dev/null로 리다이렉트
    devnull = open(os.devnull, 'r')
    devnull_out = open(os.devnull, 'a+')

    os.dup2(devnull.fileno(), sys.stdin.fileno())
    os.dup2(devnull_out.fileno(), sys.stdout.fileno())
    os.dup2(devnull_out.fileno(), sys.stderr.fileno())


def main():
    """메인 함수"""
    global logger

    parser = argparse.ArgumentParser(
        description='Network Appliance Hardware Monitoring Daemon'
    )
    parser.add_argument(
        '--model', '-m',
        help='Model name or config path (e.g., vendor_a/x1000)'
    )
    parser.add_argument(
        '--config-dir',
        help='Config directory (default: ./config/models)'
    )
    parser.add_argument(
        '--output', '-o',
        help='Output file path (default: from config or /var/run/hw-status.json)'
    )
    parser.add_argument(
        '--interval', '-i',
        type=int,
        help='Update interval in seconds (default: from config or 5)'
    )
    parser.add_argument(
        '--log-file',
        default='logs/hwmon.log',
        help='Log file path (default: logs/hwmon.log)'
    )
    parser.add_argument(
        '--log-level',
        choices=['DEBUG', 'INFO', 'WARNING', 'ERROR'],
        default='INFO',
        help='Log level (default: INFO)'
    )
    parser.add_argument(
        '--foreground', '-f',
        action='store_true',
        help='Run in foreground (do not daemonize)'
    )
    parser.add_argument(
        '--dry-run',
        action='store_true',
        help='Dry-run mode (no actual changes)'
    )
    parser.add_argument(
        '--mock-sysfs',
        help='Mock sysfs directory for testing'
    )

    args = parser.parse_args()

    # 로그 레벨 설정
    log_level = getattr(logging, args.log_level)

    # 데몬화 (foreground 옵션이 없으면)
    if not args.foreground and not args.dry_run:
        daemonize()

    # 로거 설정
    logger = setup_logger('hwmon_daemon', log_file=args.log_file, level=log_level)

    logger.info("=" * 60)
    logger.info("Hardware Monitoring Daemon Starting")
    logger.info("=" * 60)

    # 시그널 핸들러 등록
    signal.signal(signal.SIGTERM, signal_handler)
    signal.signal(signal.SIGINT, signal_handler)

    # 실행 컨텍스트 설정
    context = ExecutionContext(
        dry_run=args.dry_run,
        mock_sysfs_root=args.mock_sysfs
    )
    set_execution_context(context)

    # 모델명 결정
    model_name = args.model
    if not model_name:
        # /proc/product_name에서 읽기
        try:
            with open('/proc/product_name', 'r') as f:
                model_name = f.read().strip()
        except:
            pass

        if not model_name:
            logger.error("No model specified and /proc/product_name not available")
            logger.error("Please specify --model option")
            return 1

    logger.info(f"Target model: {model_name}")

    try:
        # 설정 로딩
        logger.info(f"Loading configuration for {model_name}")
        config = load_config(model_name, config_dir=args.config_dir)

        # export 설정
        export_config = config.get('export', {})

        # 출력 파일 경로
        output_path = args.output
        if not output_path:
            output_path = export_config.get('output_path', '/var/run/hw-status.json')

        # 업데이트 간격
        interval = args.interval
        if not interval:
            interval = export_config.get('update_interval', 5)

        # 데몬 실행
        run_daemon(config, output_path, interval)

        return 0

    except FileNotFoundError as e:
        logger.error(f"Configuration file not found: {e}")
        return 1
    except Exception as e:
        logger.error(f"Unexpected error: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == '__main__':
    sys.exit(main())
