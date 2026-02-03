#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Network Appliance Hardware Initialization Framework - LAN Bypass

LAN bypass 기능 제어
- 하드웨어 bypass 기능 제어
- ODM 업체별 다른 구현 지원 (Lanner, Nexcom, Advantech)
- Fail-open/Fail-close 모드 관리
- Heartbeat 및 상태 모니터링
"""

import os
import logging
from typing import Dict, List, Optional, Any

from utils import sysfs_read, sysfs_write


logger = logging.getLogger(__name__)


# ===== Bypass 플러그인 인터페이스 =====

class BypassPlugin:
    """Bypass 제어 플러그인 기본 클래스"""

    def __init__(self, device_config: Dict[str, Any]):
        self.device_config = device_config
        self.interface = device_config['interface']
        self.sysfs_path = device_config.get('sysfs_path', '')

    def enable(self) -> bool:
        """Bypass 활성화"""
        raise NotImplementedError

    def disable(self) -> bool:
        """Bypass 비활성화"""
        raise NotImplementedError

    def set_mode(self, mode: str) -> bool:
        """Bypass 모드 설정 (fail-open, fail-close)"""
        raise NotImplementedError

    def set_heartbeat(self, interval_ms: int) -> bool:
        """Heartbeat 간격 설정 (밀리초)"""
        raise NotImplementedError

    def get_status(self) -> Dict[str, Any]:
        """Bypass 상태 조회"""
        raise NotImplementedError


# ===== Lanner 구현 =====

class LannerBypass(BypassPlugin):
    """Lanner 제조사 Bypass 구현"""

    def enable(self) -> bool:
        """Bypass 활성화"""
        enable_path = os.path.join(self.sysfs_path, 'bypass_enable')
        success = sysfs_write(enable_path, '1')

        if success:
            logger.info(f"Lanner bypass enabled for {self.interface}")
        else:
            logger.error(f"Failed to enable Lanner bypass for {self.interface}")

        return success

    def disable(self) -> bool:
        """Bypass 비활성화"""
        enable_path = os.path.join(self.sysfs_path, 'bypass_enable')
        success = sysfs_write(enable_path, '0')

        if success:
            logger.info(f"Lanner bypass disabled for {self.interface}")
        else:
            logger.error(f"Failed to disable Lanner bypass for {self.interface}")

        return success

    def set_mode(self, mode: str) -> bool:
        """
        Bypass 모드 설정

        Args:
            mode: "fail-open" 또는 "fail-close"
        """
        mode_path = os.path.join(self.sysfs_path, 'bypass_mode')

        # Lanner: 0=fail-close, 1=fail-open
        value = '1' if mode == 'fail-open' else '0'

        success = sysfs_write(mode_path, value)

        if success:
            logger.info(f"Lanner bypass mode set to {mode} for {self.interface}")
        else:
            logger.error(f"Failed to set Lanner bypass mode for {self.interface}")

        return success

    def set_heartbeat(self, interval_ms: int) -> bool:
        """Heartbeat 간격 설정"""
        heartbeat_path = os.path.join(self.sysfs_path, 'bypass_heartbeat')
        success = sysfs_write(heartbeat_path, str(interval_ms))

        if success:
            logger.info(f"Lanner bypass heartbeat set to {interval_ms}ms for {self.interface}")
        else:
            logger.error(f"Failed to set Lanner bypass heartbeat for {self.interface}")

        return success

    def get_status(self) -> Dict[str, Any]:
        """Bypass 상태 조회"""
        status = {
            'enabled': False,
            'mode': 'unknown',
            'heartbeat': 0,
            'status': 'unknown'
        }

        # Bypass 활성화 여부
        enable_path = os.path.join(self.sysfs_path, 'bypass_enable')
        enabled = sysfs_read(enable_path, default='0')
        status['enabled'] = (enabled == '1')

        # Bypass 모드
        mode_path = os.path.join(self.sysfs_path, 'bypass_mode')
        mode_value = sysfs_read(mode_path, default='0')
        status['mode'] = 'fail-open' if mode_value == '1' else 'fail-close'

        # Heartbeat 간격
        heartbeat_path = os.path.join(self.sysfs_path, 'bypass_heartbeat')
        heartbeat = sysfs_read(heartbeat_path, default='0')
        try:
            status['heartbeat'] = int(heartbeat)
        except ValueError:
            status['heartbeat'] = 0

        # Bypass 상태
        status_path = os.path.join(self.sysfs_path, 'bypass_status')
        bypass_status = sysfs_read(status_path, default='unknown')
        status['status'] = bypass_status

        return status


# ===== Nexcom 구현 =====

class NexcomBypass(BypassPlugin):
    """Nexcom 제조사 Bypass 구현"""

    def enable(self) -> bool:
        """Bypass 활성화"""
        # Nexcom은 control 파일에 "enable" 문자열 쓰기
        control_path = os.path.join(self.sysfs_path, 'control')
        success = sysfs_write(control_path, 'enable')

        if success:
            logger.info(f"Nexcom bypass enabled for {self.interface}")
        else:
            logger.error(f"Failed to enable Nexcom bypass for {self.interface}")

        return success

    def disable(self) -> bool:
        """Bypass 비활성화"""
        control_path = os.path.join(self.sysfs_path, 'control')
        success = sysfs_write(control_path, 'disable')

        if success:
            logger.info(f"Nexcom bypass disabled for {self.interface}")
        else:
            logger.error(f"Failed to disable Nexcom bypass for {self.interface}")

        return success

    def set_mode(self, mode: str) -> bool:
        """Bypass 모드 설정"""
        mode_path = os.path.join(self.sysfs_path, 'mode')
        success = sysfs_write(mode_path, mode)

        if success:
            logger.info(f"Nexcom bypass mode set to {mode} for {self.interface}")
        else:
            logger.error(f"Failed to set Nexcom bypass mode for {self.interface}")

        return success

    def set_heartbeat(self, interval_ms: int) -> bool:
        """Heartbeat 간격 설정"""
        heartbeat_path = os.path.join(self.sysfs_path, 'heartbeat_interval')
        success = sysfs_write(heartbeat_path, str(interval_ms))

        if success:
            logger.info(f"Nexcom bypass heartbeat set to {interval_ms}ms for {self.interface}")
        else:
            logger.error(f"Failed to set Nexcom bypass heartbeat for {self.interface}")

        return success

    def get_status(self) -> Dict[str, Any]:
        """Bypass 상태 조회"""
        status = {
            'enabled': False,
            'mode': 'unknown',
            'heartbeat': 0,
            'status': 'unknown'
        }

        # Bypass 상태 (Nexcom은 state 파일)
        state_path = os.path.join(self.sysfs_path, 'state')
        state = sysfs_read(state_path, default='disabled')
        status['enabled'] = (state == 'enabled')

        # Bypass 모드
        mode_path = os.path.join(self.sysfs_path, 'mode')
        mode = sysfs_read(mode_path, default='fail-close')
        status['mode'] = mode

        # Heartbeat 간격
        heartbeat_path = os.path.join(self.sysfs_path, 'heartbeat_interval')
        heartbeat = sysfs_read(heartbeat_path, default='0')
        try:
            status['heartbeat'] = int(heartbeat)
        except ValueError:
            status['heartbeat'] = 0

        # Bypass 동작 상태
        status_path = os.path.join(self.sysfs_path, 'bypass_active')
        bypass_active = sysfs_read(status_path, default='0')
        status['status'] = 'active' if bypass_active == '1' else 'normal'

        return status


# ===== Advantech 구현 =====

class AdvantechBypass(BypassPlugin):
    """Advantech 제조사 Bypass 구현"""

    def enable(self) -> bool:
        """Bypass 활성화"""
        # Advantech는 bypass_ctrl 파일에 1 쓰기
        ctrl_path = os.path.join(self.sysfs_path, 'bypass_ctrl')
        success = sysfs_write(ctrl_path, '1')

        if success:
            logger.info(f"Advantech bypass enabled for {self.interface}")
        else:
            logger.error(f"Failed to enable Advantech bypass for {self.interface}")

        return success

    def disable(self) -> bool:
        """Bypass 비활성화"""
        ctrl_path = os.path.join(self.sysfs_path, 'bypass_ctrl')
        success = sysfs_write(ctrl_path, '0')

        if success:
            logger.info(f"Advantech bypass disabled for {self.interface}")
        else:
            logger.error(f"Failed to disable Advantech bypass for {self.interface}")

        return success

    def set_mode(self, mode: str) -> bool:
        """Bypass 모드 설정"""
        # Advantech: bypass_policy 파일
        policy_path = os.path.join(self.sysfs_path, 'bypass_policy')

        # 0=fail-close, 1=fail-open
        value = '1' if mode == 'fail-open' else '0'

        success = sysfs_write(policy_path, value)

        if success:
            logger.info(f"Advantech bypass mode set to {mode} for {self.interface}")
        else:
            logger.error(f"Failed to set Advantech bypass mode for {self.interface}")

        return success

    def set_heartbeat(self, interval_ms: int) -> bool:
        """Heartbeat 간격 설정"""
        # Advantech: wdt_interval (watchdog timer interval)
        wdt_path = os.path.join(self.sysfs_path, 'wdt_interval')
        success = sysfs_write(wdt_path, str(interval_ms))

        if success:
            logger.info(f"Advantech bypass heartbeat set to {interval_ms}ms for {self.interface}")
        else:
            logger.error(f"Failed to set Advantech bypass heartbeat for {self.interface}")

        return success

    def get_status(self) -> Dict[str, Any]:
        """Bypass 상태 조회"""
        status = {
            'enabled': False,
            'mode': 'unknown',
            'heartbeat': 0,
            'status': 'unknown'
        }

        # Bypass 활성화 여부
        ctrl_path = os.path.join(self.sysfs_path, 'bypass_ctrl')
        ctrl = sysfs_read(ctrl_path, default='0')
        status['enabled'] = (ctrl == '1')

        # Bypass 모드
        policy_path = os.path.join(self.sysfs_path, 'bypass_policy')
        policy = sysfs_read(policy_path, default='0')
        status['mode'] = 'fail-open' if policy == '1' else 'fail-close'

        # Heartbeat 간격
        wdt_path = os.path.join(self.sysfs_path, 'wdt_interval')
        wdt = sysfs_read(wdt_path, default='0')
        try:
            status['heartbeat'] = int(wdt)
        except ValueError:
            status['heartbeat'] = 0

        # Bypass 동작 상태
        state_path = os.path.join(self.sysfs_path, 'bypass_state')
        state = sysfs_read(state_path, default='normal')
        status['status'] = state

        return status


# ===== 플러그인 팩토리 =====

BYPASS_PLUGINS = {
    'lanner': LannerBypass,
    'nexcom': NexcomBypass,
    'advantech': AdvantechBypass,
}


def create_bypass_plugin(vendor: str, device_config: Dict[str, Any]) -> Optional[BypassPlugin]:
    """
    Bypass 플러그인 생성

    Args:
        vendor: 제조사 이름 (lanner, nexcom, advantech)
        device_config: 디바이스 설정

    Returns:
        BypassPlugin 인스턴스 또는 None
    """
    vendor_lower = vendor.lower()

    if vendor_lower not in BYPASS_PLUGINS:
        logger.error(f"Unknown bypass vendor: {vendor}")
        return None

    plugin_class = BYPASS_PLUGINS[vendor_lower]
    return plugin_class(device_config)


# ===== 초기화 및 상태 조회 =====

def init_bypass(config: Dict[str, Any]) -> bool:
    """
    Bypass 초기화 (전체 설정 적용)

    Args:
        config: 전체 설정 딕셔너리

    Returns:
        성공 여부
    """
    if not config.get('bypass', {}).get('enable', False):
        logger.info("Bypass is disabled in config")
        return True

    bypass_config = config['bypass']
    vendor = bypass_config.get('vendor_impl', 'lanner')
    devices = bypass_config.get('devices', [])

    logger.info(f"Initializing bypass (vendor: {vendor})")

    success = True
    for device_config in devices:
        interface = device_config['interface']
        logger.info(f"Configuring bypass for {interface}")

        # 플러그인 생성
        plugin = create_bypass_plugin(vendor, device_config)
        if not plugin:
            logger.error(f"Failed to create bypass plugin for {interface}")
            success = False
            continue

        # Bypass 활성화
        if not plugin.enable():
            success = False
            continue

        # 모드 설정
        mode = device_config.get('mode', 'fail-open')
        if not plugin.set_mode(mode):
            success = False

        # Heartbeat 설정
        heartbeat_interval = device_config.get('heartbeat_interval', 1000)
        if not plugin.set_heartbeat(heartbeat_interval):
            success = False

    return success


def get_bypass_status(config: Dict[str, Any]) -> Dict[str, Any]:
    """
    현재 Bypass 상태 조회

    Args:
        config: 전체 설정 딕셔너리

    Returns:
        Bypass 상태 딕셔너리 (export용)
    """
    status = {}

    if not config.get('bypass', {}).get('enable', False):
        return status

    bypass_config = config['bypass']
    vendor = bypass_config.get('vendor_impl', 'lanner')
    devices = bypass_config.get('devices', [])

    for device_config in devices:
        interface = device_config['interface']

        # 플러그인 생성
        plugin = create_bypass_plugin(vendor, device_config)
        if not plugin:
            continue

        # 상태 조회
        status[interface] = plugin.get_status()

    return status


if __name__ == '__main__':
    # 간단한 테스트
    import sys
    from utils import setup_logger, set_execution_context, ExecutionContext

    logger = setup_logger(__name__, level=logging.DEBUG)

    print("=== Bypass Test ===")

    # Dry-run 모드 설정
    context = ExecutionContext(dry_run=True)
    set_execution_context(context)

    # 테스트용 설정
    test_config = {
        'bypass': {
            'enable': True,
            'vendor_impl': 'lanner',
            'devices': [
                {
                    'slot': '1-1',
                    'interface': 'eth111',
                    'sysfs_path': '/sys/class/net/eth111/device/bypass',
                    'mode': 'fail-open',
                    'heartbeat_interval': 1000
                }
            ]
        }
    }

    print("\n[Testing Lanner bypass (dry-run)]")
    init_bypass(test_config)

    print("\n[Testing bypass status query]")
    status = get_bypass_status(test_config)
    print(f"Status: {status}")

    print("\n=== Test Complete ===")
