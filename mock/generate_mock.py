#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Mock sysfs 데이터 생성 스크립트

실제 하드웨어 없이 테스트하기 위한 mock sysfs 디렉토리 구조 및 더미 데이터 생성
"""

import os
import sys
import argparse
import json

# 상위 디렉토리의 모듈 import
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config_loader import load_config


def create_mock_directory(path: str):
    """디렉토리 생성 (존재하면 무시)"""
    os.makedirs(path, exist_ok=True)


def write_mock_file(path: str, content: str):
    """Mock 파일 생성"""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w') as f:
        f.write(content)


def generate_pcie_devices(mock_root: str, config: dict):
    """PCIe 디바이스 mock 생성"""
    print("Generating PCIe devices...")

    pci_devices_path = os.path.join(mock_root, 'bus', 'pci', 'devices')
    create_mock_directory(pci_devices_path)

    # autoprobe 파일
    autoprobe_path = os.path.join(mock_root, 'bus', 'pci', 'drivers_autoprobe')
    write_mock_file(autoprobe_path, '1\n')

    hardware_config = config.get('hardware', {})
    pcie_config = hardware_config.get('pcie', {})
    bridges = pcie_config.get('bridges', [])

    # 브리지 및 NIC 디바이스 생성
    netdev_config = config.get('netdev', {})
    pcie_cards = netdev_config.get('pcie_cards', [])

    # 슬롯별 브리지 BDF 매핑
    slot_to_bdf = {bridge['slot']: bridge['bdf'] for bridge in bridges}

    device_num = 1
    for card in pcie_cards:
        slot = card['slot']
        driver = card['driver']
        ports = card['ports']
        names = card['names']

        if slot not in slot_to_bdf:
            continue

        bridge_bdf = slot_to_bdf[slot]

        # 브리지 디바이스
        bridge_path = os.path.join(pci_devices_path, bridge_bdf)
        create_mock_directory(bridge_path)
        write_mock_file(os.path.join(bridge_path, 'class'), '0x060400\n')  # PCI bridge

        # NIC 디바이스들 (브리지 아래)
        for port_idx in range(ports):
            # BDF 생성: 브리지 bus + 1
            bus_num = int(bridge_bdf.split(':')[1], 16) + 1
            bdf = f"0000:{bus_num:02x}:00.{port_idx}"

            device_path = os.path.join(pci_devices_path, bdf)
            create_mock_directory(device_path)

            # class: 0x020000 (Ethernet controller)
            write_mock_file(os.path.join(device_path, 'class'), '0x020000\n')

            # net 디렉토리 및 인터페이스
            if port_idx < len(names):
                ifname = names[port_idx]
                net_path = os.path.join(device_path, 'net', ifname)
                create_mock_directory(net_path)

            # driver 심볼릭 링크 시뮬레이션 (파일로 대체)
            write_mock_file(os.path.join(device_path, 'driver_name'), f'{driver}\n')

            print(f"  Created PCIe device: {bdf} ({driver}, {names[port_idx] if port_idx < len(names) else 'N/A'})")


def generate_network_interfaces(mock_root: str, config: dict):
    """네트워크 인터페이스 mock 생성"""
    print("Generating network interfaces...")

    net_class_path = os.path.join(mock_root, 'class', 'net')
    create_mock_directory(net_class_path)

    netdev_config = config.get('netdev', {})

    # On-board 인터페이스
    for nic in netdev_config.get('on_board', []):
        ifname = nic.get('name', '')
        if not ifname:
            continue

        if_path = os.path.join(net_class_path, ifname)
        create_mock_directory(if_path)

        # 기본 속성
        write_mock_file(os.path.join(if_path, 'operstate'), 'up\n')
        write_mock_file(os.path.join(if_path, 'carrier'), '1\n')
        write_mock_file(os.path.join(if_path, 'speed'), '1000\n')
        write_mock_file(os.path.join(if_path, 'duplex'), 'full\n')
        write_mock_file(os.path.join(if_path, 'mtu'), '1500\n')
        write_mock_file(os.path.join(if_path, 'address'), '00:11:22:33:44:55\n')

        # 통계
        stats_path = os.path.join(if_path, 'statistics')
        create_mock_directory(stats_path)
        write_mock_file(os.path.join(stats_path, 'rx_packets'), '123456\n')
        write_mock_file(os.path.join(stats_path, 'tx_packets'), '654321\n')
        write_mock_file(os.path.join(stats_path, 'rx_bytes'), '98765432\n')
        write_mock_file(os.path.join(stats_path, 'tx_bytes'), '87654321\n')
        write_mock_file(os.path.join(stats_path, 'rx_errors'), '0\n')
        write_mock_file(os.path.join(stats_path, 'tx_errors'), '0\n')
        write_mock_file(os.path.join(stats_path, 'rx_dropped'), '0\n')
        write_mock_file(os.path.join(stats_path, 'tx_dropped'), '0\n')

        # RX 큐
        queues_path = os.path.join(if_path, 'queues')
        for rx_idx in range(4):  # 4개 RX 큐 가정
            rx_queue_path = os.path.join(queues_path, f'rx-{rx_idx}')
            create_mock_directory(rx_queue_path)
            write_mock_file(os.path.join(rx_queue_path, 'rps_cpus'), 'ff\n')

        print(f"  Created network interface: {ifname}")

    # PCIe 카드 인터페이스
    for card in netdev_config.get('pcie_cards', []):
        for ifname in card.get('names', []):
            if_path = os.path.join(net_class_path, ifname)
            create_mock_directory(if_path)

            # 기본 속성
            write_mock_file(os.path.join(if_path, 'operstate'), 'up\n')
            write_mock_file(os.path.join(if_path, 'carrier'), '1\n')
            write_mock_file(os.path.join(if_path, 'speed'), '10000\n')
            write_mock_file(os.path.join(if_path, 'duplex'), 'full\n')
            write_mock_file(os.path.join(if_path, 'mtu'), '1500\n')
            write_mock_file(os.path.join(if_path, 'address'), '00:11:22:33:44:66\n')

            # 통계
            stats_path = os.path.join(if_path, 'statistics')
            create_mock_directory(stats_path)
            write_mock_file(os.path.join(stats_path, 'rx_packets'), '1000000\n')
            write_mock_file(os.path.join(stats_path, 'tx_packets'), '2000000\n')
            write_mock_file(os.path.join(stats_path, 'rx_bytes'), '500000000\n')
            write_mock_file(os.path.join(stats_path, 'tx_bytes'), '1000000000\n')
            write_mock_file(os.path.join(stats_path, 'rx_errors'), '0\n')
            write_mock_file(os.path.join(stats_path, 'tx_errors'), '0\n')
            write_mock_file(os.path.join(stats_path, 'rx_dropped'), '0\n')
            write_mock_file(os.path.join(stats_path, 'tx_dropped'), '0\n')

            # RX 큐
            queues_path = os.path.join(if_path, 'queues')
            for rx_idx in range(8):  # 8개 RX 큐 가정
                rx_queue_path = os.path.join(queues_path, f'rx-{rx_idx}')
                create_mock_directory(rx_queue_path)
                write_mock_file(os.path.join(rx_queue_path, 'rps_cpus'), 'ff\n')

            print(f"  Created network interface: {ifname}")


def generate_hwmon_sensors(mock_root: str, config: dict):
    """hwmon 센서 mock 생성"""
    print("Generating hwmon sensors...")

    hwmon_class_path = os.path.join(mock_root, 'class', 'hwmon')
    create_mock_directory(hwmon_class_path)

    hwmon_config = config.get('hwmon', {})
    if not hwmon_config.get('enable', False):
        return

    sensors_config = hwmon_config.get('sensors', {})
    hwmon_idx = 0

    # PSU 센서
    psu_config = sensors_config.get('psu', {})
    if psu_config:
        psu_count = psu_config.get('count', 0)
        name_match = psu_config.get('name_match', 'dps-')

        for psu_id in range(psu_count):
            hwmon_path = os.path.join(hwmon_class_path, f'hwmon{hwmon_idx}')
            create_mock_directory(hwmon_path)

            write_mock_file(os.path.join(hwmon_path, 'name'), f'{name_match}{psu_id}\n')

            # 온도 (밀리도)
            write_mock_file(os.path.join(hwmon_path, 'temp1_input'), '45500\n')  # 45.5°C

            # 전압 (밀리볼트)
            write_mock_file(os.path.join(hwmon_path, 'in1_input'), '12100\n')  # 12.1V

            # 전류 (밀리암페어)
            write_mock_file(os.path.join(hwmon_path, 'curr1_input'), '5200\n')  # 5.2A

            # 전력 (마이크로와트)
            write_mock_file(os.path.join(hwmon_path, 'power1_input'), '62920000\n')  # 62.92W

            print(f"  Created PSU sensor: hwmon{hwmon_idx}")
            hwmon_idx += 1

    # FAN 센서
    fan_config = sensors_config.get('fan', {})
    if fan_config:
        fan_count = fan_config.get('count', 0)
        name_match = fan_config.get('name_match', 'fan')

        hwmon_path = os.path.join(hwmon_class_path, f'hwmon{hwmon_idx}')
        create_mock_directory(hwmon_path)
        write_mock_file(os.path.join(hwmon_path, 'name'), f'{name_match}\n')

        for fan_id in range(fan_count):
            write_mock_file(os.path.join(hwmon_path, f'fan{fan_id + 1}_input'), '3500\n')  # 3500 RPM

        print(f"  Created FAN sensor: hwmon{hwmon_idx} ({fan_count} fans)")
        hwmon_idx += 1

    # CPU 온도 센서
    cpu_config = sensors_config.get('cpu', {})
    if cpu_config:
        name_match = cpu_config.get('name_match', 'coretemp')

        hwmon_path = os.path.join(hwmon_class_path, f'hwmon{hwmon_idx}')
        create_mock_directory(hwmon_path)
        write_mock_file(os.path.join(hwmon_path, 'name'), f'{name_match}\n')

        # CPU 코어 온도 (8코어 가정)
        for core_id in range(8):
            temp = 55000 + (core_id * 500)  # 55~58.5°C
            write_mock_file(os.path.join(hwmon_path, f'temp{core_id + 2}_input'), f'{temp}\n')

        print(f"  Created CPU sensor: hwmon{hwmon_idx}")
        hwmon_idx += 1

    # System 온도 센서
    system_config = sensors_config.get('system', {})
    if system_config:
        name_match = system_config.get('name_match', 'it87')

        hwmon_path = os.path.join(hwmon_class_path, f'hwmon{hwmon_idx}')
        create_mock_directory(hwmon_path)
        write_mock_file(os.path.join(hwmon_path, 'name'), f'{name_match}\n')
        write_mock_file(os.path.join(hwmon_path, 'temp1_input'), '42000\n')  # 42°C

        print(f"  Created System sensor: hwmon{hwmon_idx}")
        hwmon_idx += 1


def generate_cpu_info(mock_root: str, config: dict):
    """CPU 정보 mock 생성"""
    print("Generating CPU info...")

    cpu_path = os.path.join(mock_root, 'devices', 'system', 'cpu')
    create_mock_directory(cpu_path)

    hardware_config = config.get('hardware', {})
    cpu_config = hardware_config.get('cpu', {})
    cores = cpu_config.get('cores', 8)

    for cpu_id in range(cores):
        cpu_dir = os.path.join(cpu_path, f'cpu{cpu_id}')
        create_mock_directory(cpu_dir)
        write_mock_file(os.path.join(cpu_dir, 'online'), '1\n')

    print(f"  Created {cores} CPU cores")


def generate_irq_info(mock_root: str):
    """IRQ 정보 mock 생성"""
    print("Generating IRQ info...")

    # /proc/irq는 mock_root 밖에 있지만, 참고용으로 설명만
    print("  Note: /proc/irq and /proc/interrupts should be mocked separately if needed")


def main():
    parser = argparse.ArgumentParser(
        description='Generate mock sysfs data for testing'
    )
    parser.add_argument(
        '--model', '-m',
        required=True,
        help='Model name or config path (e.g., vendor_a/x1000)'
    )
    parser.add_argument(
        '--output', '-o',
        required=True,
        help='Output directory for mock sysfs'
    )
    parser.add_argument(
        '--config-dir',
        help='Config directory (default: ./config/models)'
    )

    args = parser.parse_args()

    print("=" * 60)
    print("Mock sysfs Data Generator")
    print("=" * 60)

    try:
        # 설정 로딩
        print(f"\nLoading configuration for {args.model}...")
        config = load_config(args.model, config_dir=args.config_dir)

        model_name = config.get('model', {}).get('name', 'Unknown')
        print(f"Model: {model_name}")

        # Mock 디렉토리 생성
        mock_root = args.output
        print(f"\nCreating mock sysfs at: {mock_root}")

        # 각 컴포넌트별 mock 생성
        generate_pcie_devices(mock_root, config)
        generate_network_interfaces(mock_root, config)
        generate_hwmon_sensors(mock_root, config)
        generate_cpu_info(mock_root, config)
        generate_irq_info(mock_root)

        print("\n" + "=" * 60)
        print("Mock sysfs generation completed successfully!")
        print("=" * 60)
        print(f"\nTo use this mock:")
        print(f"  python hw_init.py --model {args.model} --mock-sysfs {mock_root} --dry-run")

        return 0

    except Exception as e:
        print(f"\nError: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == '__main__':
    sys.exit(main())
