#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Network Appliance Hardware Initialization Framework - Hardware Monitoring

하드웨어 모니터링
- PSU (Power Supply Unit): 온도, 전압, 전류, 전력 모니터링
- FAN: 속도(RPM), 상태 모니터링
- Thermal: CPU, System, NIC 온도 모니터링
- 센서 데이터 수집 및 임계값 관리
"""

import os
import logging
import glob
from typing import Dict, List, Optional, Any

from utils import sysfs_read


logger = logging.getLogger(__name__)


def find_hwmon_devices_by_name(name_pattern: str) -> List[str]:
    """
    이름 패턴으로 hwmon 디바이스 검색

    Args:
        name_pattern: 이름 패턴 (예: "dps-", "coretemp")

    Returns:
        hwmon 디렉토리 경로 리스트
    """
    devices = []

    # /sys/class/hwmon/hwmon* 디렉토리 스캔
    hwmon_dirs = glob.glob('/sys/class/hwmon/hwmon*')

    for hwmon_dir in hwmon_dirs:
        # name 파일 읽기
        name_path = os.path.join(hwmon_dir, 'name')
        if not os.path.exists(name_path):
            # device/name도 확인
            name_path = os.path.join(hwmon_dir, 'device', 'name')

        name = sysfs_read(name_path)
        if name and name_pattern in name:
            devices.append(hwmon_dir)
            logger.debug(f"Found hwmon device: {hwmon_dir} (name: {name})")

    return devices


def read_sensor_value(hwmon_dir: str, sensor_type: str, sensor_num: int = 1) -> Optional[float]:
    """
    센서 값 읽기

    Args:
        hwmon_dir: hwmon 디렉토리 경로
        sensor_type: 센서 타입 (temp, in, curr, power, fan)
        sensor_num: 센서 번호 (기본 1)

    Returns:
        센서 값 (스케일 적용 후) 또는 None

    Note:
        - temp: 밀리도(1/1000도) -> 도
        - in: 밀리볼트(mV) -> 볼트(V)
        - curr: 밀리암페어(mA) -> 암페어(A)
        - power: 마이크로와트(uW) -> 와트(W)
        - fan: RPM (그대로)
    """
    # 센서 파일명: <type><num>_input
    sensor_file = f"{sensor_type}{sensor_num}_input"
    sensor_path = os.path.join(hwmon_dir, sensor_file)

    # device 디렉토리도 확인
    if not os.path.exists(sensor_path):
        sensor_path = os.path.join(hwmon_dir, 'device', sensor_file)

    value_str = sysfs_read(sensor_path)
    if not value_str:
        return None

    try:
        value = int(value_str)
    except ValueError:
        logger.warning(f"Invalid sensor value: {value_str}")
        return None

    # 스케일 적용
    if sensor_type == 'temp':
        # 밀리도 -> 도
        return value / 1000.0
    elif sensor_type == 'in':
        # 밀리볼트 -> 볼트
        return value / 1000.0
    elif sensor_type == 'curr':
        # 밀리암페어 -> 암페어
        return value / 1000.0
    elif sensor_type == 'power':
        # 마이크로와트 -> 와트
        return value / 1000000.0
    elif sensor_type == 'fan':
        # RPM (그대로)
        return float(value)
    else:
        return float(value)


def get_psu_status(config: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    PSU 상태 조회

    Args:
        config: 전체 설정 딕셔너리

    Returns:
        PSU 상태 리스트
    """
    psu_list = []

    hwmon_config = config.get('hwmon', {})
    if not hwmon_config.get('enable', False):
        return psu_list

    sensors_config = hwmon_config.get('sensors', {})
    psu_config = sensors_config.get('psu', {})

    if not psu_config:
        return psu_list

    # PSU 개수
    psu_count = psu_config.get('count', 0)
    name_match = psu_config.get('name_match', '')
    monitors = psu_config.get('monitors', [])

    # hwmon 디바이스 검색
    hwmon_devices = find_hwmon_devices_by_name(name_match)

    for idx in range(psu_count):
        psu_info = {
            'id': idx,
            'name': f'PSU{idx}',
            'present': False,
            'status': 'unknown'
        }

        # 해당 PSU의 hwmon 디바이스 찾기
        if idx < len(hwmon_devices):
            hwmon_dir = hwmon_devices[idx]
            psu_info['present'] = True

            # 온도
            if 'temp' in monitors:
                temp = read_sensor_value(hwmon_dir, 'temp', 1)
                if temp is not None:
                    psu_info['temperature'] = round(temp, 1)

            # 전압
            if 'voltage' in monitors:
                voltage = read_sensor_value(hwmon_dir, 'in', 1)
                if voltage is not None:
                    psu_info['voltage'] = round(voltage, 1)

            # 전류
            if 'current' in monitors:
                current = read_sensor_value(hwmon_dir, 'curr', 1)
                if current is not None:
                    psu_info['current'] = round(current, 1)

            # 전력
            if 'power' in monitors:
                power = read_sensor_value(hwmon_dir, 'power', 1)
                if power is not None:
                    psu_info['power'] = round(power, 2)

            # 상태 판단 (임계값 체크)
            thresholds = psu_config.get('thresholds', {})
            status = 'ok'

            if 'temperature' in psu_info:
                temp = psu_info['temperature']
                if 'temp_critical' in thresholds and temp >= thresholds['temp_critical']:
                    status = 'critical'
                elif 'temp_warning' in thresholds and temp >= thresholds['temp_warning']:
                    status = 'warning'

            psu_info['status'] = status

        psu_list.append(psu_info)

    return psu_list


def get_fan_status(config: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    FAN 상태 조회

    Args:
        config: 전체 설정 딕셔너리

    Returns:
        FAN 상태 리스트
    """
    fan_list = []

    hwmon_config = config.get('hwmon', {})
    if not hwmon_config.get('enable', False):
        return fan_list

    sensors_config = hwmon_config.get('sensors', {})
    fan_config = sensors_config.get('fan', {})

    if not fan_config:
        return fan_list

    # FAN 개수
    fan_count = fan_config.get('count', 0)
    name_match = fan_config.get('name_match', '')

    # hwmon 디바이스 검색
    hwmon_devices = find_hwmon_devices_by_name(name_match)

    if not hwmon_devices:
        logger.warning(f"No hwmon devices found for fan (pattern: {name_match})")
        return fan_list

    # 보통 FAN들은 하나의 hwmon 디바이스에 여러 센서로 존재
    hwmon_dir = hwmon_devices[0] if hwmon_devices else None

    if not hwmon_dir:
        return fan_list

    for idx in range(fan_count):
        fan_info = {
            'id': idx,
            'rpm': 0,
            'status': 'unknown'
        }

        # FAN 센서 번호는 1부터 시작
        rpm = read_sensor_value(hwmon_dir, 'fan', idx + 1)
        if rpm is not None:
            fan_info['rpm'] = int(rpm)

            # 상태 판단 (임계값 체크)
            thresholds = fan_config.get('thresholds', {})
            status = 'ok'

            if 'rpm_min' in thresholds and rpm < thresholds['rpm_min']:
                status = 'warning'
            elif rpm == 0:
                status = 'critical'

            fan_info['status'] = status

        fan_list.append(fan_info)

    return fan_list


def get_thermal_status(config: Dict[str, Any]) -> Dict[str, Any]:
    """
    온도 센서 상태 조회

    Args:
        config: 전체 설정 딕셔너리

    Returns:
        온도 상태 딕셔너리
    """
    thermal = {}

    hwmon_config = config.get('hwmon', {})
    if not hwmon_config.get('enable', False):
        return thermal

    sensors_config = hwmon_config.get('sensors', {})

    # CPU 온도
    cpu_config = sensors_config.get('cpu', {})
    if cpu_config:
        name_match = cpu_config.get('name_match', 'coretemp')
        hwmon_devices = find_hwmon_devices_by_name(name_match)

        if hwmon_devices:
            hwmon_dir = hwmon_devices[0]
            cpu_temps = []

            # 여러 코어의 온도 읽기 (temp2_input부터 시작, temp1은 보통 패키지 온도)
            for core_num in range(1, 32):  # 최대 32코어 가정
                temp = read_sensor_value(hwmon_dir, 'temp', core_num + 1)
                if temp is not None:
                    cpu_temps.append(round(temp, 1))
                else:
                    break

            if cpu_temps:
                thermal['cpu'] = {
                    'cores': cpu_temps,
                    'max': round(max(cpu_temps), 1),
                    'avg': round(sum(cpu_temps) / len(cpu_temps), 2)
                }

    # System 온도
    system_config = sensors_config.get('system', {})
    if system_config:
        name_match = system_config.get('name_match', 'it87')
        hwmon_devices = find_hwmon_devices_by_name(name_match)

        if hwmon_devices:
            hwmon_dir = hwmon_devices[0]
            system_temp = read_sensor_value(hwmon_dir, 'temp', 1)
            if system_temp is not None:
                thermal['system'] = round(system_temp, 1)

    # NIC 온도
    nic_config = sensors_config.get('nic', {})
    if nic_config:
        name_match = nic_config.get('name_match', 'i40e')
        hwmon_devices = find_hwmon_devices_by_name(name_match)

        nic_temps = {}
        for hwmon_dir in hwmon_devices:
            # hwmon 디렉토리에서 NIC 이름 추출
            # /sys/class/hwmon/hwmon*/device/net/<ifname>
            net_dir = os.path.join(hwmon_dir, 'device', 'net')
            if os.path.exists(net_dir):
                try:
                    ifnames = os.listdir(net_dir)
                    if ifnames:
                        ifname = ifnames[0]
                        temp = read_sensor_value(hwmon_dir, 'temp', 1)
                        if temp is not None:
                            nic_temps[ifname] = round(temp, 1)
                except:
                    pass

        if nic_temps:
            thermal['nic'] = nic_temps

    return thermal


def init_hwmon(config: Dict[str, Any]) -> bool:
    """
    hwmon 초기화 (센서 탐색)

    Args:
        config: 전체 설정 딕셔너리

    Returns:
        성공 여부
    """
    if not config.get('hwmon', {}).get('enable', False):
        logger.info("Hardware monitoring is disabled in config")
        return True

    logger.info("Initializing hardware monitoring")

    # 센서 탐색 및 확인
    hwmon_config = config.get('hwmon', {})
    sensors_config = hwmon_config.get('sensors', {})

    for sensor_type, sensor_config in sensors_config.items():
        if not sensor_config:
            continue

        name_match = sensor_config.get('name_match', '')
        devices = find_hwmon_devices_by_name(name_match)

        if devices:
            logger.info(f"Found {len(devices)} {sensor_type} sensor(s)")
        else:
            logger.warning(f"No {sensor_type} sensors found (pattern: {name_match})")

    return True


def get_hwmon_status(config: Dict[str, Any]) -> Dict[str, Any]:
    """
    전체 hwmon 상태 조회

    Args:
        config: 전체 설정 딕셔너리

    Returns:
        hwmon 상태 딕셔너리 (export용)
    """
    status = {}

    if not config.get('hwmon', {}).get('enable', False):
        return status

    # PSU
    psu_list = get_psu_status(config)
    if psu_list:
        status['psu'] = psu_list

    # FAN
    fan_list = get_fan_status(config)
    if fan_list:
        status['fan'] = fan_list

    # Thermal
    thermal = get_thermal_status(config)
    if thermal:
        status['thermal'] = thermal

    return status


if __name__ == '__main__':
    # 간단한 테스트
    from utils import setup_logger

    logger = setup_logger(__name__, level=logging.DEBUG)

    print("=== Hardware Monitoring Test ===")

    # 시스템의 모든 hwmon 디바이스 나열
    print("\n[Available hwmon devices]")
    hwmon_dirs = glob.glob('/sys/class/hwmon/hwmon*')
    for hwmon_dir in sorted(hwmon_dirs):
        name_path = os.path.join(hwmon_dir, 'name')
        if not os.path.exists(name_path):
            name_path = os.path.join(hwmon_dir, 'device', 'name')

        name = sysfs_read(name_path, default='unknown')
        print(f"{os.path.basename(hwmon_dir)}: {name}")

    # 테스트용 설정
    test_config = {
        'hwmon': {
            'enable': True,
            'sensors': {
                'cpu': {
                    'type': 'coretemp',
                    'name_match': 'coretemp',
                    'monitors': ['temp']
                }
            }
        }
    }

    print("\n[Testing thermal monitoring]")
    init_hwmon(test_config)
    thermal = get_thermal_status(test_config)
    print(f"Thermal status: {thermal}")

    print("\n=== Test Complete ===")
