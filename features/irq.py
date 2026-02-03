#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Network Appliance Hardware Initialization Framework - IRQ Affinity

IRQ affinity 설정
- NIC 인터럽트의 CPU 코어 할당
- NUMA awareness 지원
- 성능 최적화를 위한 인터럽트 분산
"""

import os
import logging
import glob
from typing import Dict, List, Optional, Any

from utils import sysfs_read, sysfs_write, format_cpu_mask, parse_cpu_mask, get_cpu_list


logger = logging.getLogger(__name__)


def get_interface_irqs(interface: str) -> List[int]:
    """
    네트워크 인터페이스의 IRQ 번호 리스트 조회

    Args:
        interface: 네트워크 인터페이스 이름 (예: "eth111")

    Returns:
        IRQ 번호 리스트
    """
    irq_list = []

    # 방법 1: /sys/class/net/<ifname>/device/msi_irqs/ 디렉토리
    msi_irqs_path = f"/sys/class/net/{interface}/device/msi_irqs"
    if os.path.exists(msi_irqs_path):
        try:
            irq_files = os.listdir(msi_irqs_path)
            for irq_file in irq_files:
                try:
                    irq_num = int(irq_file)
                    irq_list.append(irq_num)
                except ValueError:
                    continue
            if irq_list:
                logger.debug(f"Found IRQs for {interface} via msi_irqs: {irq_list}")
                return sorted(irq_list)
        except Exception as e:
            logger.warning(f"Failed to read msi_irqs for {interface}: {e}")

    # 방법 2: /proc/interrupts 파싱
    try:
        with open('/proc/interrupts', 'r') as f:
            for line in f:
                # IRQ 번호로 시작하는 라인만 처리
                parts = line.split()
                if not parts or not parts[0].replace(':', '').isdigit():
                    continue

                irq_num = int(parts[0].rstrip(':'))

                # 인터페이스 이름이 라인에 포함되어 있는지 확인
                if interface in line:
                    irq_list.append(irq_num)

        if irq_list:
            logger.debug(f"Found IRQs for {interface} via /proc/interrupts: {irq_list}")
            return sorted(irq_list)

    except Exception as e:
        logger.error(f"Failed to parse /proc/interrupts: {e}")

    if not irq_list:
        logger.warning(f"No IRQs found for interface {interface}")

    return irq_list


def get_irq_affinity(irq: int) -> Optional[str]:
    """
    IRQ의 현재 affinity 조회

    Args:
        irq: IRQ 번호

    Returns:
        CPU 마스크 문자열 (예: "0xff") 또는 None
    """
    affinity_path = f"/proc/irq/{irq}/smp_affinity"
    affinity = sysfs_read(affinity_path)

    if affinity:
        # 쉼표 제거 (큰 마스크의 경우 쉼표로 구분됨)
        affinity = affinity.replace(',', '')
        logger.debug(f"IRQ {irq} affinity: {affinity}")

    return affinity


def set_irq_affinity(irq: int, cpu_mask: str) -> bool:
    """
    IRQ affinity 설정

    Args:
        irq: IRQ 번호
        cpu_mask: CPU 마스크 문자열 (예: "0xff" 또는 "ff")

    Returns:
        성공 여부
    """
    affinity_path = f"/proc/irq/{irq}/smp_affinity"

    # 0x 접두사 제거
    if cpu_mask.startswith('0x') or cpu_mask.startswith('0X'):
        cpu_mask = cpu_mask[2:]

    success = sysfs_write(affinity_path, cpu_mask)
    if success:
        logger.info(f"Set IRQ {irq} affinity to {cpu_mask}")
    else:
        logger.error(f"Failed to set IRQ {irq} affinity to {cpu_mask}")

    return success


def get_numa_node_cpus(numa_node: int) -> List[int]:
    """
    특정 NUMA 노드에 속한 CPU 리스트 조회

    Args:
        numa_node: NUMA 노드 번호

    Returns:
        CPU 번호 리스트
    """
    cpulist_path = f"/sys/devices/system/node/node{numa_node}/cpulist"
    cpulist_str = sysfs_read(cpulist_path)

    if not cpulist_str:
        logger.warning(f"Failed to read CPU list for NUMA node {numa_node}")
        return []

    # cpulist 형식: "0-3,8-11" 또는 "0,2,4,6"
    cpu_list = []
    for part in cpulist_str.split(','):
        if '-' in part:
            # 범위 표현
            start, end = map(int, part.split('-'))
            cpu_list.extend(range(start, end + 1))
        else:
            # 단일 CPU
            cpu_list.append(int(part))

    logger.debug(f"NUMA node {numa_node} CPUs: {cpu_list}")
    return cpu_list


def distribute_irqs_round_robin(irqs: List[int], cpus: List[int]) -> Dict[int, str]:
    """
    IRQ를 CPU에 round-robin 방식으로 분산

    Args:
        irqs: IRQ 번호 리스트
        cpus: 사용할 CPU 번호 리스트

    Returns:
        {irq: cpu_mask} 딕셔너리
    """
    if not cpus:
        logger.error("No CPUs available for IRQ distribution")
        return {}

    affinity_map = {}
    for idx, irq in enumerate(irqs):
        cpu = cpus[idx % len(cpus)]
        cpu_mask = format_cpu_mask([cpu])
        affinity_map[irq] = cpu_mask

    logger.debug(f"IRQ distribution: {affinity_map}")
    return affinity_map


def configure_interface_irq_affinity(interface: str, config: Dict[str, Any]) -> bool:
    """
    인터페이스의 IRQ affinity 설정

    Args:
        interface: 네트워크 인터페이스 이름
        config: IRQ 설정 (mode, cpus, numa_node 등)

    Returns:
        성공 여부
    """
    logger.info(f"Configuring IRQ affinity for {interface}")

    # IRQ 번호 조회
    irqs = get_interface_irqs(interface)
    if not irqs:
        logger.warning(f"No IRQs found for {interface}, skipping")
        return False

    mode = config.get('mode', 'auto')

    if mode == 'manual':
        # 수동 모드: cpus 리스트 사용
        cpus = config.get('cpus', [])
        if not cpus:
            logger.error(f"Manual mode for {interface} but no CPUs specified")
            return False

        affinity_map = distribute_irqs_round_robin(irqs, cpus)

    elif mode == 'auto':
        # 자동 모드: NUMA node 기반 또는 전체 CPU 사용
        numa_node = config.get('numa_node')

        if numa_node is not None:
            cpus = get_numa_node_cpus(numa_node)
            if not cpus:
                logger.warning(f"No CPUs found for NUMA node {numa_node}, using all CPUs")
                cpus = get_cpu_list()
        else:
            cpus = get_cpu_list()

        affinity_map = distribute_irqs_round_robin(irqs, cpus)

    else:
        logger.error(f"Unknown IRQ affinity mode: {mode}")
        return False

    # Affinity 설정 적용
    success = True
    for irq, cpu_mask in affinity_map.items():
        if not set_irq_affinity(irq, cpu_mask):
            success = False

    return success


def init_irq_affinity(config: Dict[str, Any]) -> bool:
    """
    IRQ affinity 초기화 (전체 설정 적용)

    Args:
        config: 전체 설정 딕셔너리

    Returns:
        성공 여부
    """
    if not config.get('irq', {}).get('enable', False):
        logger.info("IRQ affinity is disabled in config")
        return True

    irq_config = config['irq']
    strategy = irq_config.get('strategy', 'round-robin')
    exclude_cores = set(irq_config.get('exclude_cores', []))

    logger.info(f"Initializing IRQ affinity (strategy: {strategy})")

    # 전체 CPU 리스트 조회
    all_cpus = get_cpu_list()
    available_cpus = [cpu for cpu in all_cpus if cpu not in exclude_cores]

    if not available_cpus:
        logger.error("No available CPUs after excluding cores")
        return False

    logger.info(f"Available CPUs for IRQ: {available_cpus} (excluded: {exclude_cores})")

    # 인터페이스별 설정 적용
    affinity_config = irq_config.get('affinity', {})
    success = True

    for interface, iface_config in affinity_config.items():
        if not configure_interface_irq_affinity(interface, iface_config):
            success = False

    return success


def get_irq_status(config: Dict[str, Any]) -> Dict[str, Any]:
    """
    현재 IRQ affinity 상태 조회

    Args:
        config: 전체 설정 딕셔너리

    Returns:
        IRQ 상태 딕셔너리 (export용)
    """
    status = {}

    if not config.get('irq', {}).get('enable', False):
        return status

    irq_config = config['irq']
    affinity_config = irq_config.get('affinity', {})

    for interface in affinity_config.keys():
        irqs = get_interface_irqs(interface)
        if not irqs:
            continue

        affinity_map = {}
        for irq in irqs:
            affinity = get_irq_affinity(irq)
            if affinity:
                affinity_map[str(irq)] = f"0x{affinity}"

        status[interface] = {
            'irqs': irqs,
            'affinity': affinity_map
        }

    return status


if __name__ == '__main__':
    # 간단한 테스트
    import sys
    from utils import setup_logger, set_execution_context, ExecutionContext

    logger = setup_logger(__name__, level=logging.DEBUG)

    print("=== IRQ Affinity Test ===")

    # Dry-run 모드 설정
    context = ExecutionContext(dry_run=True)
    set_execution_context(context)

    # CPU 리스트 조회
    cpus = get_cpu_list()
    print(f"\nSystem CPUs: {cpus}")

    # 테스트용 인터페이스
    if len(sys.argv) > 1:
        interface = sys.argv[1]
        print(f"\nTesting interface: {interface}")

        # IRQ 조회
        irqs = get_interface_irqs(interface)
        print(f"IRQs: {irqs}")

        # 현재 affinity 조회
        for irq in irqs:
            affinity = get_irq_affinity(irq)
            print(f"IRQ {irq} affinity: {affinity}")

        # Affinity 설정 테스트 (dry-run)
        print("\n[Testing affinity setting (dry-run)]")
        test_cpus = [0, 2, 4, 6]
        affinity_map = distribute_irqs_round_robin(irqs, test_cpus)
        for irq, cpu_mask in affinity_map.items():
            set_irq_affinity(irq, cpu_mask)

    else:
        print("\nUsage: python irq.py <interface>")
        print("Example: python irq.py eth111")

    print("\n=== Test Complete ===")
