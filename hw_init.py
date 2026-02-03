#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Network Appliance Hardware Initialization Framework - Main Entry Point

부팅 시 실행되는 메인 스크립트
- 모델 설정 로딩
- 네트워크 디바이스 초기화
- LAN bypass 초기화
- IRQ affinity 설정
- RPS 설정
- 상태 export
"""

import os
import sys
import argparse
import logging

from utils import setup_logger, set_execution_context, ExecutionContext, write_json
from config_loader import load_config
from features.netdev import init_netdev, get_netdev_status
from features.bypass import init_bypass, get_bypass_status
from features.irq import init_irq_affinity, get_irq_status
from features.rps import init_rps, get_rps_status
from features.hwmon import init_hwmon, get_hwmon_status


def read_product_model() -> str:
    """
    /proc/product_name에서 제품 모델명 읽기

    Returns:
        모델명 또는 빈 문자열
    """
    product_name_path = '/proc/product_name'

    try:
        with open(product_name_path, 'r') as f:
            model = f.read().strip()
        return model
    except FileNotFoundError:
        logging.warning(f"{product_name_path} not found")
        return ''
    except Exception as e:
        logging.error(f"Failed to read {product_name_path}: {e}")
        return ''


def init_hardware(config: dict, logger: logging.Logger) -> bool:
    """
    하드웨어 초기화 수행

    Args:
        config: 설정 딕셔너리
        logger: 로거

    Returns:
        성공 여부
    """
    model_name = config.get('model', {}).get('name', 'Unknown')
    logger.info(f"Starting hardware initialization for {model_name}")

    success = True

    # 1. netdev 초기화
    logger.info("=== Initializing Network Devices ===")
    if not init_netdev(config):
        logger.error("Network device initialization failed")
        success = False
    else:
        logger.info("Network device initialization completed")

    # 2. bypass 초기화
    logger.info("=== Initializing LAN Bypass ===")
    if not init_bypass(config):
        logger.error("LAN bypass initialization failed")
        success = False
    else:
        logger.info("LAN bypass initialization completed")

    # 3. IRQ affinity 설정
    logger.info("=== Configuring IRQ Affinity ===")
    if not init_irq_affinity(config):
        logger.error("IRQ affinity configuration failed")
        success = False
    else:
        logger.info("IRQ affinity configuration completed")

    # 4. RPS 설정
    logger.info("=== Configuring RPS ===")
    if not init_rps(config):
        logger.error("RPS configuration failed")
        success = False
    else:
        logger.info("RPS configuration completed")

    # 5. hwmon 초기화
    logger.info("=== Initializing Hardware Monitoring ===")
    if not init_hwmon(config):
        logger.error("Hardware monitoring initialization failed")
        success = False
    else:
        logger.info("Hardware monitoring initialization completed")

    if success:
        logger.info(f"Hardware initialization completed successfully for {model_name}")
    else:
        logger.error(f"Hardware initialization completed with errors for {model_name}")

    return success


def export_status(config: dict, logger: logging.Logger) -> bool:
    """
    하드웨어 상태 export

    Args:
        config: 설정 딕셔너리
        logger: 로거

    Returns:
        성공 여부
    """
    export_config = config.get('export', {})
    if not export_config.get('enable', False):
        logger.info("Status export is disabled")
        return True

    output_path = export_config.get('output_path', '/var/run/hw-status.json')

    logger.info(f"Exporting hardware status to {output_path}")

    try:
        # 전체 상태 수집
        status = {
            'model': config.get('model', {}).get('name', 'Unknown'),
            'vendor': config.get('model', {}).get('vendor', 'Unknown'),
            'timestamp': None  # hwmon_daemon에서 설정
        }

        # netdev 상태
        netdev_status = get_netdev_status(config)
        if netdev_status:
            status['netdev'] = netdev_status

        # hwmon 상태
        hwmon_status = get_hwmon_status(config)
        if hwmon_status:
            status['hwmon'] = hwmon_status

        # bypass 상태
        bypass_status = get_bypass_status(config)
        if bypass_status:
            status['bypass'] = bypass_status

        # IRQ 상태
        irq_status = get_irq_status(config)
        if irq_status:
            status['irq'] = irq_status

        # RPS 상태
        rps_status = get_rps_status(config)
        if rps_status:
            status['rps'] = rps_status

        # JSON 파일로 저장
        write_json(output_path, status)

        logger.info(f"Status exported successfully to {output_path}")
        return True

    except Exception as e:
        logger.error(f"Failed to export status: {e}")
        import traceback
        traceback.print_exc()
        return False


def main():
    """메인 함수"""
    parser = argparse.ArgumentParser(
        description='Network Appliance Hardware Initialization Framework'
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
        '--dry-run',
        action='store_true',
        help='Dry-run mode (no actual changes)'
    )
    parser.add_argument(
        '--mock-sysfs',
        help='Mock sysfs directory for testing'
    )
    parser.add_argument(
        '--log-file',
        help='Log file path'
    )
    parser.add_argument(
        '--log-level',
        choices=['DEBUG', 'INFO', 'WARNING', 'ERROR'],
        default='INFO',
        help='Log level (default: INFO)'
    )
    parser.add_argument(
        'command',
        nargs='?',
        choices=['init', 'export', 'status'],
        default='init',
        help='Command to execute (default: init)'
    )

    args = parser.parse_args()

    # 로그 레벨 설정
    log_level = getattr(logging, args.log_level)

    # 로거 설정
    logger = setup_logger('hw_init', log_file=args.log_file, level=log_level)

    logger.info("=" * 60)
    logger.info("Network Appliance Hardware Initialization Framework")
    logger.info("=" * 60)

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
        model_name = read_product_model()
        if not model_name:
            logger.error("No model specified and /proc/product_name not available")
            logger.error("Please specify --model option")
            return 1

    logger.info(f"Target model: {model_name}")

    try:
        # 설정 로딩
        logger.info(f"Loading configuration for {model_name}")
        config = load_config(model_name, config_dir=args.config_dir)

        # 명령 실행
        if args.command == 'init':
            # 하드웨어 초기화
            success = init_hardware(config, logger)
            return 0 if success else 1

        elif args.command == 'export':
            # 상태 export
            success = export_status(config, logger)
            return 0 if success else 1

        elif args.command == 'status':
            # 상태 조회만
            logger.info("Querying hardware status")

            print("\n=== Network Devices ===")
            netdev_status = get_netdev_status(config)
            for interface, info in netdev_status.get('interfaces', {}).items():
                print(f"{interface}: {info.get('operstate', 'unknown')}")

            print("\n=== Hardware Monitoring ===")
            hwmon_status = get_hwmon_status(config)

            if 'psu' in hwmon_status:
                print("\nPSU:")
                for psu in hwmon_status['psu']:
                    print(f"  PSU{psu['id']}: {psu.get('status', 'unknown')}")

            if 'fan' in hwmon_status:
                print("\nFAN:")
                for fan in hwmon_status['fan']:
                    print(f"  FAN{fan['id']}: {fan.get('rpm', 0)} RPM")

            if 'thermal' in hwmon_status:
                thermal = hwmon_status['thermal']
                if 'cpu' in thermal:
                    print(f"\nCPU: max={thermal['cpu']['max']}°C, avg={thermal['cpu']['avg']}°C")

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
