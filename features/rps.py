#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Network Appliance Hardware Initialization Framework - RPS

RPS (Receive Packet Steering) 설정
- 소프트웨어 기반 패킷 분산
- IPsec VPN 트래픽 부하 분산
- RxQ별 CPU 마스크 설정
"""

import os
import logging
import glob
from typing import Dict, List, Optional, Any

from utils import sysfs_read, sysfs_write


logger = logging.getLogger(__name__)


def get_interface_rx_queues(interface: str) -> List[str]:
    """
    네트워크 인터페이스의 RX 큐 리스트 조회

    Args:
        interface: 네트워크 인터페이스 이름 (예: "eth111")

    Returns:
        RX 큐 이름 리스트 (예: ["rx-0", "rx-1", "rx-2", "rx-3"])
    """
    queues_path = f"/sys/class/net/{interface}/queues"

    if not os.path.exists(queues_path):
        logger.warning(f"Queues directory not found for {interface}")
        return []

    try:
        # rx-* 디렉토리 찾기
        pattern = os.path.join(queues_path, "rx-*")
        rx_dirs = glob.glob(pattern)

        queues = []
        for rx_dir in sorted(rx_dirs):
            queue_name = os.path.basename(rx_dir)
            queues.append(queue_name)

        logger.debug(f"Found RX queues for {interface}: {queues}")
        return queues

    except Exception as e:
        logger.error(f"Failed to get RX queues for {interface}: {e}")
        return []


def get_rps_cpus(interface: str, queue: str) -> Optional[str]:
    """
    특정 RX 큐의 현재 RPS CPU 마스크 조회

    Args:
        interface: 네트워크 인터페이스 이름
        queue: RX 큐 이름 (예: "rx-0")

    Returns:
        CPU 마스크 문자열 (예: "0xff") 또는 None
    """
    rps_cpus_path = f"/sys/class/net/{interface}/queues/{queue}/rps_cpus"
    cpus = sysfs_read(rps_cpus_path)

    if cpus:
        # 쉼표 제거
        cpus = cpus.replace(',', '')
        logger.debug(f"{interface}/{queue} rps_cpus: {cpus}")

    return cpus


def set_rps_cpus(interface: str, queue: str, cpu_mask: str) -> bool:
    """
    특정 RX 큐의 RPS CPU 마스크 설정

    Args:
        interface: 네트워크 인터페이스 이름
        queue: RX 큐 이름 (예: "rx-0")
        cpu_mask: CPU 마스크 문자열 (예: "0xff" 또는 "ff")

    Returns:
        성공 여부
    """
    rps_cpus_path = f"/sys/class/net/{interface}/queues/{queue}/rps_cpus"

    # 0x 접두사 제거
    if cpu_mask.startswith('0x') or cpu_mask.startswith('0X'):
        cpu_mask = cpu_mask[2:]

    success = sysfs_write(rps_cpus_path, cpu_mask)
    if success:
        logger.info(f"Set {interface}/{queue} rps_cpus to {cpu_mask}")
    else:
        logger.error(f"Failed to set {interface}/{queue} rps_cpus to {cpu_mask}")

    return success


def configure_interface_rps(interface: str, cpu_mask: str) -> bool:
    """
    인터페이스의 모든 RX 큐에 RPS 설정 적용

    Args:
        interface: 네트워크 인터페이스 이름
        cpu_mask: CPU 마스크 문자열

    Returns:
        성공 여부
    """
    logger.info(f"Configuring RPS for {interface} with mask {cpu_mask}")

    # RX 큐 조회
    queues = get_interface_rx_queues(interface)
    if not queues:
        logger.warning(f"No RX queues found for {interface}, skipping")
        return False

    # 모든 큐에 동일한 CPU 마스크 설정
    success = True
    for queue in queues:
        if not set_rps_cpus(interface, queue, cpu_mask):
            success = False

    return success


def init_rps(config: Dict[str, Any]) -> bool:
    """
    RPS 초기화 (전체 설정 적용)

    Args:
        config: 전체 설정 딕셔너리

    Returns:
        성공 여부
    """
    if not config.get('rps', {}).get('enable', False):
        logger.info("RPS is disabled in config")
        return True

    rps_config = config['rps']
    default_cpus = rps_config.get('default_cpus', '0xff')
    overrides = rps_config.get('overrides', {})

    logger.info(f"Initializing RPS (default mask: {default_cpus})")

    # netdev 설정에서 모든 인터페이스 조회
    netdev_config = config.get('netdev', {})
    if not netdev_config.get('enable', False):
        logger.warning("Netdev is disabled, cannot configure RPS")
        return False

    interfaces = []

    # On-board 인터페이스
    for nic in netdev_config.get('on_board', []):
        if 'name' in nic:
            interfaces.append(nic['name'])

    # PCIe 카드 인터페이스
    for card in netdev_config.get('pcie_cards', []):
        if 'names' in card:
            interfaces.extend(card['names'])

    logger.info(f"Configuring RPS for interfaces: {interfaces}")

    success = True
    for interface in interfaces:
        # Override가 있으면 사용, 없으면 default 사용
        if interface in overrides:
            cpu_mask = overrides[interface].get('cpus', default_cpus)
        else:
            cpu_mask = default_cpus

        if not configure_interface_rps(interface, cpu_mask):
            success = False

    return success


def get_rps_status(config: Dict[str, Any]) -> Dict[str, Any]:
    """
    현재 RPS 상태 조회

    Args:
        config: 전체 설정 딕셔너리

    Returns:
        RPS 상태 딕셔너리 (export용)
    """
    status = {}

    if not config.get('rps', {}).get('enable', False):
        return status

    # netdev 설정에서 모든 인터페이스 조회
    netdev_config = config.get('netdev', {})
    if not netdev_config.get('enable', False):
        return status

    interfaces = []

    # On-board 인터페이스
    for nic in netdev_config.get('on_board', []):
        if 'name' in nic:
            interfaces.append(nic['name'])

    # PCIe 카드 인터페이스
    for card in netdev_config.get('pcie_cards', []):
        if 'names' in card:
            interfaces.extend(card['names'])

    # 각 인터페이스의 RPS 상태 조회
    for interface in interfaces:
        queues = get_interface_rx_queues(interface)
        if not queues:
            continue

        queue_status = {}
        for queue in queues:
            cpus = get_rps_cpus(interface, queue)
            if cpus:
                queue_status[queue] = f"0x{cpus}"

        if queue_status:
            status[interface] = {'queues': queue_status}

    return status


if __name__ == '__main__':
    # 간단한 테스트
    import sys
    from utils import setup_logger, set_execution_context, ExecutionContext

    logger = setup_logger(__name__, level=logging.DEBUG)

    print("=== RPS Test ===")

    # Dry-run 모드 설정
    context = ExecutionContext(dry_run=True)
    set_execution_context(context)

    # 테스트용 인터페이스
    if len(sys.argv) > 1:
        interface = sys.argv[1]
        print(f"\nTesting interface: {interface}")

        # RX 큐 조회
        queues = get_interface_rx_queues(interface)
        print(f"RX queues: {queues}")

        # 현재 RPS 설정 조회
        for queue in queues:
            cpus = get_rps_cpus(interface, queue)
            print(f"{queue} rps_cpus: {cpus}")

        # RPS 설정 테스트 (dry-run)
        print("\n[Testing RPS setting (dry-run)]")
        test_mask = "0x0f"
        configure_interface_rps(interface, test_mask)

    else:
        print("\nUsage: python rps.py <interface>")
        print("Example: python rps.py eth111")

    print("\n=== Test Complete ===")
