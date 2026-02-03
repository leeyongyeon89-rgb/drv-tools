#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Network Appliance Hardware Initialization Framework - Network Device Management

네트워크 디바이스 초기화
- PCIe topology 기반 네트워크 인터페이스 이름 재지정
- autoprobe 제어를 통한 수동 드라이버 바인딩
- 물리적 포트 위치와 논리적 인터페이스 이름 매핑
"""

import os
import time
import logging
import glob
import json
from typing import Dict, List, Optional, Any, Tuple

from utils import sysfs_read, sysfs_write, run_command, parse_bdf, read_json


logger = logging.getLogger(__name__)


# ===== Card Database and Auto-Detection =====

def load_card_database(db_path: str = None) -> Dict[str, Any]:
    """
    카드 데이터베이스 로딩

    Args:
        db_path: 데이터베이스 파일 경로 (기본: config/card_database.json)

    Returns:
        카드 데이터베이스 딕셔너리
    """
    if db_path is None:
        # 기본 경로
        script_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        db_path = os.path.join(script_dir, 'config', 'card_database.json')

    try:
        database = read_json(db_path)
        logger.info(f"Loaded card database: {db_path} ({len(database.get('cards', []))} cards)")
        return database
    except Exception as e:
        logger.error(f"Failed to load card database: {e}")
        return {'cards': [], 'driver_modules': {}}


def get_pci_device_ids(bdf: str) -> Optional[Dict[str, str]]:
    """
    PCIe 디바이스의 vendor/device/subsystem ID 조회

    Args:
        bdf: BDF 주소

    Returns:
        {'vendor': 'xxxx', 'device': 'xxxx', 'subsystem_vendor': 'xxxx', 'subsystem_device': 'xxxx'}
    """
    device_path = f"/sys/bus/pci/devices/{bdf}"

    if not os.path.exists(device_path):
        return None

    ids = {}

    # Vendor ID
    vendor = sysfs_read(os.path.join(device_path, 'vendor'))
    if vendor:
        ids['vendor'] = vendor.replace('0x', '')

    # Device ID
    device = sysfs_read(os.path.join(device_path, 'device'))
    if device:
        ids['device'] = device.replace('0x', '')

    # Subsystem Vendor ID
    subsystem_vendor = sysfs_read(os.path.join(device_path, 'subsystem_vendor'))
    if subsystem_vendor:
        ids['subsystem_vendor'] = subsystem_vendor.replace('0x', '')

    # Subsystem Device ID
    subsystem_device = sysfs_read(os.path.join(device_path, 'subsystem_device'))
    if subsystem_device:
        ids['subsystem_device'] = subsystem_device.replace('0x', '')

    if 'vendor' in ids and 'device' in ids:
        logger.debug(f"PCI IDs for {bdf}: {ids}")
        return ids

    return None


def detect_card_from_database(ids: Dict[str, str], database: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """
    PCI ID로 카드 데이터베이스에서 카드 정보 검색

    Args:
        ids: PCI IDs (vendor, device, subsystem_vendor, subsystem_device)
        database: 카드 데이터베이스

    Returns:
        카드 정보 딕셔너리 또는 None
    """
    cards = database.get('cards', [])

    vendor_id = ids.get('vendor', '').lower()
    device_id = ids.get('device', '').lower()
    subsystem_vendor = ids.get('subsystem_vendor', '').lower()
    subsystem_device = ids.get('subsystem_device', '').lower()

    for card in cards:
        # Vendor/Device ID 매칭
        if (card['vendor_id'].lower() == vendor_id and
            card['device_id'].lower() == device_id):

            # Subsystem ID 체크 (* = wildcard)
            if card.get('subsystem_vendor', '*') != '*':
                if card['subsystem_vendor'].lower() != subsystem_vendor:
                    continue

            if card.get('subsystem_device', '*') != '*':
                if card['subsystem_device'].lower() != subsystem_device:
                    continue

            logger.info(f"Detected card: {card['name']} ({card['description']})")
            return card

    logger.warning(f"Unknown card: vendor={vendor_id}, device={device_id}")
    return None


def scan_and_detect_cards(config: Dict[str, Any], database: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    PCIe 슬롯 스캔 및 카드 자동 감지

    Args:
        config: 설정 딕셔너리
        database: 카드 데이터베이스

    Returns:
        감지된 카드 정보 리스트
    """
    detected_cards = []

    hardware_config = config.get('hardware', {})
    pcie_config = hardware_config.get('pcie', {})
    slots = pcie_config.get('slots', [])

    logger.info(f"Scanning {len(slots)} PCIe slots for network cards...")

    for slot_info in slots:
        bridge_bdf = slot_info['bdf']
        slot_name = slot_info['slot']
        layer = slot_info['layer']
        position = slot_info['position']

        logger.info(f"Scanning slot {slot_name} (bridge: {bridge_bdf})")

        # 브리지 아래의 디바이스 스캔
        devices = scan_pcie_devices_under_bridge(bridge_bdf)

        if not devices:
            logger.info(f"  Slot {slot_name} is empty")
            continue

        # 각 디바이스의 카드 타입 감지
        card_devices = []
        for bdf in devices:
            ids = get_pci_device_ids(bdf)
            if not ids:
                continue

            card_info = detect_card_from_database(ids, database)
            if card_info:
                card_devices.append({
                    'bdf': bdf,
                    'card_info': card_info
                })

        if card_devices:
            # 같은 슬롯의 디바이스들은 하나의 카드로 묶음
            detected_cards.append({
                'slot': slot_name,
                'layer': layer,
                'position': position,
                'bridge_bdf': bridge_bdf,
                'devices': card_devices,
                'card_name': card_devices[0]['card_info']['name'],
                'driver': card_devices[0]['card_info']['driver'],
                'ports': len(card_devices),
                'speed': card_devices[0]['card_info']['speed'],
                'media': card_devices[0]['card_info']['media']
            })

            logger.info(f"  Detected: {card_devices[0]['card_info']['name']} "
                       f"({len(card_devices)} port(s), {card_devices[0]['card_info']['speed']})")

    return detected_cards


def generate_interface_names(detected_cards: List[Dict[str, Any]], naming_scheme: str = "ethXYZ") -> List[Dict[str, Any]]:
    """
    감지된 카드에 대해 인터페이스 이름 동적 생성

    Args:
        detected_cards: 감지된 카드 리스트
        naming_scheme: 명명 규칙

    Returns:
        이름이 할당된 카드 리스트
    """
    for card in detected_cards:
        layer = card['layer']
        position = card['position']
        ports = card['ports']

        names = []
        for port_idx in range(ports):
            if naming_scheme == "ethXYZ":
                # ethXYZ: X=layer, Y=position, Z=port (1-based)
                name = f"eth{layer}{position}{port_idx + 1}"
            else:
                # 기본 fallback
                name = f"eth{layer}{position}{port_idx + 1}"

            names.append(name)

        card['names'] = names
        logger.debug(f"Generated names for {card['slot']}: {names}")

    return detected_cards


def set_autoprobe(enable: bool) -> bool:
    """
    PCIe 드라이버 autoprobe 활성화/비활성화

    Args:
        enable: True이면 활성화, False이면 비활성화

    Returns:
        성공 여부
    """
    autoprobe_path = "/sys/bus/pci/drivers_autoprobe"
    value = "1" if enable else "0"

    success = sysfs_write(autoprobe_path, value)
    if success:
        state = "enabled" if enable else "disabled"
        logger.info(f"PCIe autoprobe {state}")
    else:
        logger.error(f"Failed to set autoprobe to {value}")

    return success


def get_pcie_device_driver(bdf: str) -> Optional[str]:
    """
    PCIe 디바이스의 현재 바인딩된 드라이버 조회

    Args:
        bdf: BDF 주소 (예: "0000:01:00.0")

    Returns:
        드라이버 이름 또는 None
    """
    driver_link = f"/sys/bus/pci/devices/{bdf}/driver"

    if not os.path.exists(driver_link):
        return None

    try:
        driver_path = os.readlink(driver_link)
        driver_name = os.path.basename(driver_path)
        logger.debug(f"Device {bdf} bound to driver: {driver_name}")
        return driver_name
    except Exception as e:
        logger.warning(f"Failed to read driver link for {bdf}: {e}")
        return None


def unbind_driver(bdf: str) -> bool:
    """
    PCIe 디바이스에서 드라이버 바인딩 해제

    Args:
        bdf: BDF 주소 (예: "0000:01:00.0")

    Returns:
        성공 여부
    """
    driver = get_pcie_device_driver(bdf)
    if not driver:
        logger.debug(f"Device {bdf} has no driver, nothing to unbind")
        return True

    unbind_path = f"/sys/bus/pci/drivers/{driver}/unbind"
    success = sysfs_write(unbind_path, bdf)

    if success:
        logger.info(f"Unbound driver {driver} from {bdf}")
    else:
        logger.error(f"Failed to unbind driver {driver} from {bdf}")

    return success


def bind_driver(bdf: str, driver: str) -> bool:
    """
    PCIe 디바이스에 드라이버 바인딩

    Args:
        bdf: BDF 주소 (예: "0000:01:00.0")
        driver: 드라이버 이름 (예: "igb")

    Returns:
        성공 여부
    """
    bind_path = f"/sys/bus/pci/drivers/{driver}/bind"
    success = sysfs_write(bind_path, bdf)

    if success:
        logger.info(f"Bound driver {driver} to {bdf}")
    else:
        logger.error(f"Failed to bind driver {driver} to {bdf}")

    return success


def load_driver_module(driver: str) -> bool:
    """
    커널 드라이버 모듈 로드

    Args:
        driver: 드라이버 이름 (예: "igb")

    Returns:
        성공 여부
    """
    # 이미 로드되어 있는지 확인
    rc, stdout, _ = run_command(['lsmod'], timeout=5)
    if rc == 0 and driver in stdout:
        logger.debug(f"Driver {driver} already loaded")
        return True

    # 모듈 로드
    logger.info(f"Loading driver module: {driver}")
    rc, stdout, stderr = run_command(['modprobe', driver], timeout=30)

    if rc == 0:
        logger.info(f"Driver {driver} loaded successfully")
        return True
    else:
        logger.error(f"Failed to load driver {driver}: {stderr}")
        return False


def get_netdev_from_bdf(bdf: str) -> Optional[str]:
    """
    BDF 주소에서 네트워크 인터페이스 이름 조회

    Args:
        bdf: BDF 주소 (예: "0000:01:00.0")

    Returns:
        인터페이스 이름 (예: "eth0") 또는 None
    """
    net_path = f"/sys/bus/pci/devices/{bdf}/net"

    if not os.path.exists(net_path):
        return None

    try:
        # net 디렉토리 안에 인터페이스 이름 디렉토리가 있음
        entries = os.listdir(net_path)
        if entries:
            ifname = entries[0]
            logger.debug(f"Found interface {ifname} for {bdf}")
            return ifname
    except Exception as e:
        logger.warning(f"Failed to read net directory for {bdf}: {e}")

    return None


def rename_interface(old_name: str, new_name: str) -> bool:
    """
    네트워크 인터페이스 이름 변경

    Args:
        old_name: 현재 이름
        new_name: 새 이름

    Returns:
        성공 여부
    """
    if old_name == new_name:
        logger.debug(f"Interface {old_name} already has correct name")
        return True

    logger.info(f"Renaming interface {old_name} -> {new_name}")

    # ip link set <old> down
    rc, _, stderr = run_command(['ip', 'link', 'set', old_name, 'down'], timeout=10)
    if rc != 0:
        logger.error(f"Failed to set {old_name} down: {stderr}")
        return False

    # ip link set <old> name <new>
    rc, _, stderr = run_command(['ip', 'link', 'set', old_name, 'name', new_name], timeout=10)
    if rc != 0:
        logger.error(f"Failed to rename {old_name} to {new_name}: {stderr}")
        return False

    logger.info(f"Successfully renamed {old_name} to {new_name}")
    return True


def scan_pcie_devices_under_bridge(bridge_bdf: str) -> List[str]:
    """
    PCIe 브리지 아래의 모든 디바이스 BDF 조회

    Args:
        bridge_bdf: 브리지 BDF (예: "0000:00:01.0")

    Returns:
        디바이스 BDF 리스트
    """
    devices = []
    bridge_info = parse_bdf(bridge_bdf)

    if not bridge_info:
        logger.error(f"Invalid bridge BDF: {bridge_bdf}")
        return devices

    # /sys/bus/pci/devices/ 아래의 모든 디바이스 스캔
    pci_devices_path = "/sys/bus/pci/devices"

    try:
        for bdf in os.listdir(pci_devices_path):
            dev_info = parse_bdf(bdf)
            if not dev_info:
                continue

            # 같은 도메인이고, bus가 브리지 bus보다 큰 경우 (하위 버스)
            if (dev_info['domain'] == bridge_info['domain'] and
                dev_info['bus'] > bridge_info['bus']):

                # class 파일을 읽어서 네트워크 컨트롤러인지 확인
                class_path = f"{pci_devices_path}/{bdf}/class"
                device_class = sysfs_read(class_path)

                # 0x020000: Ethernet controller
                if device_class and device_class.startswith('0x0200'):
                    devices.append(bdf)
                    logger.debug(f"Found network device {bdf} under bridge {bridge_bdf}")

    except Exception as e:
        logger.error(f"Failed to scan devices under bridge {bridge_bdf}: {e}")

    return sorted(devices)


def initialize_pcie_card(card_config: Dict[str, Any], bridge_bdf: str) -> bool:
    """
    PCIe 카드 초기화 (드라이버 바인딩 및 인터페이스 rename)

    Args:
        card_config: 카드 설정 (driver, ports, names)
        bridge_bdf: 브리지 BDF

    Returns:
        성공 여부
    """
    driver = card_config['driver']
    expected_ports = card_config['ports']
    port_names = card_config['names']

    logger.info(f"Initializing PCIe card (driver: {driver}, ports: {expected_ports})")

    # 드라이버 모듈 로드
    if not load_driver_module(driver):
        return False

    # 브리지 아래의 디바이스 스캔
    devices = scan_pcie_devices_under_bridge(bridge_bdf)

    if not devices:
        logger.error(f"No devices found under bridge {bridge_bdf}")
        return False

    logger.info(f"Found {len(devices)} device(s) under bridge {bridge_bdf}: {devices}")

    # 각 디바이스에 드라이버 바인딩
    for bdf in devices:
        # 기존 드라이버 unbind
        unbind_driver(bdf)

        # 새 드라이버 bind
        if not bind_driver(bdf, driver):
            logger.error(f"Failed to bind {driver} to {bdf}")
            continue

        # 잠시 대기 (인터페이스 생성 시간)
        time.sleep(0.5)

    # 인터페이스 이름 변경
    success = True
    for idx, bdf in enumerate(devices):
        if idx >= len(port_names):
            logger.warning(f"No name configured for port {idx} of {bdf}")
            continue

        new_name = port_names[idx]

        # 현재 인터페이스 이름 조회
        old_name = get_netdev_from_bdf(bdf)
        if not old_name:
            logger.error(f"Failed to find interface for {bdf}")
            success = False
            continue

        # 이름 변경
        if not rename_interface(old_name, new_name):
            success = False

    return success


def init_netdev(config: Dict[str, Any]) -> bool:
    """
    네트워크 디바이스 초기화 (전체 설정 적용)
    - auto_detect_cards가 True이면 자동 감지
    - 아니면 manual_cards 설정 사용

    Args:
        config: 전체 설정 딕셔너리

    Returns:
        성공 여부
    """
    if not config.get('netdev', {}).get('enable', False):
        logger.info("Netdev initialization is disabled in config")
        return True

    netdev_config = config['netdev']
    auto_detect = netdev_config.get('auto_detect_cards', False)
    naming_config = netdev_config.get('naming', {})
    naming_scheme = naming_config.get('scheme', 'ethXYZ')

    logger.info(f"Initializing network devices (naming: {naming_scheme}, auto_detect: {auto_detect})")

    # 1. autoprobe 비활성화
    if not set_autoprobe(False):
        logger.error("Failed to disable autoprobe")
        return False

    try:
        pcie_cards = []

        # 2-1. 자동 감지 모드
        if auto_detect:
            logger.info("Auto-detecting PCIe network cards...")

            # 카드 데이터베이스 로딩
            db_path = netdev_config.get('card_database')
            if db_path and not os.path.isabs(db_path):
                # 상대 경로면 config 디렉토리 기준
                script_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
                db_path = os.path.join(script_dir, 'config', db_path)

            database = load_card_database(db_path)

            # 슬롯 스캔 및 카드 감지
            detected_cards = scan_and_detect_cards(config, database)

            if not detected_cards:
                logger.warning("No PCIe network cards detected")
            else:
                logger.info(f"Detected {len(detected_cards)} PCIe card(s)")

                # 인터페이스 이름 생성
                pcie_cards = generate_interface_names(detected_cards, naming_scheme)

        # 2-2. 수동 설정 모드 (호환성 유지)
        else:
            logger.info("Using manual card configuration...")
            manual_cards = netdev_config.get('manual_cards', [])

            if not manual_cards:
                # 구형 설정 형식 지원 (pcie_cards)
                manual_cards = netdev_config.get('pcie_cards', [])

            # 슬롯 정보 가져오기
            hardware_config = config.get('hardware', {})
            pcie_config = hardware_config.get('pcie', {})
            slots = pcie_config.get('slots', [])

            # 슬롯별 브리지 BDF 매핑
            slot_to_info = {s['slot']: s for s in slots}

            # 카드 정보 변환
            for card in manual_cards:
                slot_name = card['slot']
                if slot_name in slot_to_info:
                    slot_info = slot_to_info[slot_name]
                    pcie_cards.append({
                        'slot': slot_name,
                        'bridge_bdf': slot_info['bdf'],
                        'layer': slot_info.get('layer', 1),
                        'position': slot_info.get('position', 1),
                        'driver': card['driver'],
                        'ports': card.get('ports', len(card.get('names', []))),
                        'names': card.get('names', [])
                    })

        # 3. 카드별 초기화
        success = True
        for card in pcie_cards:
            bridge_bdf = card.get('bridge_bdf')
            if not bridge_bdf:
                logger.error(f"No bridge BDF for slot {card['slot']}")
                success = False
                continue

            if not initialize_pcie_card(card, bridge_bdf):
                success = False

        return success

    finally:
        # 4. autoprobe 재활성화
        if not set_autoprobe(True):
            logger.error("Failed to re-enable autoprobe")


def get_interface_stats(interface: str) -> Dict[str, int]:
    """
    네트워크 인터페이스 통계 조회

    Args:
        interface: 인터페이스 이름

    Returns:
        통계 딕셔너리
    """
    stats = {}
    stats_path = f"/sys/class/net/{interface}/statistics"

    if not os.path.exists(stats_path):
        return stats

    stat_files = [
        'rx_packets', 'tx_packets',
        'rx_bytes', 'tx_bytes',
        'rx_errors', 'tx_errors',
        'rx_dropped', 'tx_dropped'
    ]

    for stat_file in stat_files:
        value = sysfs_read(os.path.join(stats_path, stat_file), default="0")
        try:
            stats[stat_file] = int(value)
        except ValueError:
            stats[stat_file] = 0

    return stats


def get_netdev_status(config: Dict[str, Any]) -> Dict[str, Any]:
    """
    현재 네트워크 디바이스 상태 조회

    Args:
        config: 전체 설정 딕셔너리

    Returns:
        네트워크 상태 딕셔너리 (export용)
    """
    status = {'interfaces': {}}

    if not config.get('netdev', {}).get('enable', False):
        return status

    netdev_config = config['netdev']
    interfaces = []

    # On-board 인터페이스
    for nic in netdev_config.get('on_board', []):
        if 'name' in nic:
            interfaces.append(nic['name'])

    # PCIe 카드 인터페이스
    for card in netdev_config.get('pcie_cards', []):
        if 'names' in card:
            interfaces.extend(card['names'])

    # 각 인터페이스 상태 조회
    for interface in interfaces:
        if_path = f"/sys/class/net/{interface}"

        if not os.path.exists(if_path):
            status['interfaces'][interface] = {'exists': False}
            continue

        info = {'exists': True}

        # operstate
        operstate = sysfs_read(f"{if_path}/operstate", default="unknown")
        info['operstate'] = operstate

        # carrier (link)
        carrier = sysfs_read(f"{if_path}/carrier", default="0")
        info['link'] = (carrier == "1")

        # speed (링크가 up일 때만)
        if info['link']:
            speed = sysfs_read(f"{if_path}/speed", default="-1")
            try:
                info['speed'] = int(speed)
            except ValueError:
                info['speed'] = -1

            # duplex
            duplex = sysfs_read(f"{if_path}/duplex", default="unknown")
            info['duplex'] = duplex

        # MTU
        mtu = sysfs_read(f"{if_path}/mtu", default="1500")
        try:
            info['mtu'] = int(mtu)
        except ValueError:
            info['mtu'] = 1500

        # MAC address
        mac = sysfs_read(f"{if_path}/address", default="00:00:00:00:00:00")
        info['mac'] = mac

        # Statistics
        info['statistics'] = get_interface_stats(interface)

        status['interfaces'][interface] = info

    return status


if __name__ == '__main__':
    # 간단한 테스트
    import sys
    from utils import setup_logger, set_execution_context, ExecutionContext

    logger = setup_logger(__name__, level=logging.DEBUG)

    print("=== Network Device Test ===")

    # Dry-run 모드 설정
    context = ExecutionContext(dry_run=True)
    set_execution_context(context)

    # 테스트용 인터페이스
    if len(sys.argv) > 1:
        interface = sys.argv[1]
        print(f"\nTesting interface: {interface}")

        # 통계 조회
        stats = get_interface_stats(interface)
        print(f"Statistics: {stats}")

        # 상태 조회 (간단 버전)
        if_path = f"/sys/class/net/{interface}"
        if os.path.exists(if_path):
            operstate = sysfs_read(f"{if_path}/operstate")
            carrier = sysfs_read(f"{if_path}/carrier")
            speed = sysfs_read(f"{if_path}/speed")
            duplex = sysfs_read(f"{if_path}/duplex")
            mac = sysfs_read(f"{if_path}/address")

            print(f"operstate: {operstate}")
            print(f"carrier: {carrier}")
            print(f"speed: {speed}")
            print(f"duplex: {duplex}")
            print(f"mac: {mac}")

    else:
        print("\nUsage: python netdev.py <interface>")
        print("Example: python netdev.py eth0")

    print("\n=== Test Complete ===")
