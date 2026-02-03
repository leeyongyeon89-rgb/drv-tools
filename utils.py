#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Network Appliance Hardware Initialization Framework - Utilities

공통 유틸리티 함수 모음
- sysfs 파일 읽기/쓰기 (dry-run, mock 지원)
- JSON 파일 읽기/쓰기
- subprocess를 통한 명령어 실행
- BDF 파싱, CPU 정보 조회
- 로깅 설정
"""

import os
import sys
import subprocess
import json
import logging
import glob
import re
from pathlib import Path
from typing import Optional, List, Dict, Any, Tuple


class ExecutionContext:
    """
    실행 컨텍스트 관리
    - dry_run: 실제 변경 없이 로깅만
    - mock_mode: mock sysfs 디렉토리 사용
    """

    def __init__(self, dry_run: bool = False, mock_sysfs_root: Optional[str] = None):
        self.dry_run = dry_run
        self.mock_mode = mock_sysfs_root is not None
        self.mock_sysfs_root = mock_sysfs_root
        self.logger = logging.getLogger(__name__)

        if self.dry_run:
            self.logger.info("Execution mode: DRY-RUN (no actual changes)")
        if self.mock_mode:
            self.logger.info("Execution mode: MOCK (using {})".format(mock_sysfs_root))

    def translate_path(self, path: str) -> str:
        """
        Mock 모드에서 /sys 경로를 mock 디렉토리로 변환
        """
        if not self.mock_mode:
            return path

        if path.startswith('/sys/'):
            mock_path = os.path.join(self.mock_sysfs_root, path[5:])  # '/sys/' 제거
            return mock_path

        return path


# 전역 실행 컨텍스트 (기본값)
_context = ExecutionContext()


def set_execution_context(context: ExecutionContext):
    """전역 실행 컨텍스트 설정"""
    global _context
    _context = context


def get_execution_context() -> ExecutionContext:
    """전역 실행 컨텍스트 조회"""
    return _context


def setup_logger(name: str = None, log_file: str = None, level: int = logging.INFO) -> logging.Logger:
    """
    로거 설정

    Args:
        name: 로거 이름 (None이면 root logger)
        log_file: 로그 파일 경로 (None이면 console만)
        level: 로그 레벨

    Returns:
        설정된 Logger 객체
    """
    logger = logging.getLogger(name)
    logger.setLevel(level)

    # 기존 핸들러 제거 (중복 방지)
    logger.handlers.clear()

    # 포매터 설정
    formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )

    # Console 핸들러
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(level)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    # 파일 핸들러 (선택적)
    if log_file:
        # 로그 디렉토리 생성
        log_dir = os.path.dirname(log_file)
        if log_dir and not os.path.exists(log_dir):
            os.makedirs(log_dir, exist_ok=True)

        file_handler = logging.FileHandler(log_file)
        file_handler.setLevel(level)
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)

    return logger


def read_json(file_path: str) -> Dict[str, Any]:
    """
    JSON 파일 읽기

    Args:
        file_path: JSON 파일 경로

    Returns:
        파싱된 JSON 데이터 (dict)

    Raises:
        FileNotFoundError: 파일이 없을 때
        json.JSONDecodeError: JSON 파싱 실패 시
    """
    logger = logging.getLogger(__name__)

    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        logger.debug("JSON file loaded: {}".format(file_path))
        return data
    except FileNotFoundError:
        logger.error("JSON file not found: {}".format(file_path))
        raise
    except json.JSONDecodeError as e:
        logger.error("JSON parse error in {}: {}".format(file_path, e))
        raise


def write_json(file_path: str, data: Dict[str, Any], indent: int = 2):
    """
    JSON 파일 쓰기

    Args:
        file_path: JSON 파일 경로
        data: 쓸 데이터 (dict)
        indent: JSON 들여쓰기 (기본 2)
    """
    logger = logging.getLogger(__name__)
    context = get_execution_context()

    if context.dry_run:
        logger.info("[DRY-RUN] Would write JSON to: {}".format(file_path))
        logger.debug("[DRY-RUN] Data: {}".format(json.dumps(data, indent=indent)))
        return

    try:
        # 디렉토리 생성
        dir_path = os.path.dirname(file_path)
        if dir_path and not os.path.exists(dir_path):
            os.makedirs(dir_path, exist_ok=True)

        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=indent, ensure_ascii=False)
        logger.debug("JSON file written: {}".format(file_path))
    except Exception as e:
        logger.error("Failed to write JSON file {}: {}".format(file_path, e))
        raise


def sysfs_read(path: str, default: Optional[str] = None) -> Optional[str]:
    """
    sysfs 파일 읽기 (mock 모드 지원)

    Args:
        path: sysfs 파일 경로
        default: 파일이 없을 때 반환할 기본값

    Returns:
        파일 내용 (개행 제거) 또는 default
    """
    logger = logging.getLogger(__name__)
    context = get_execution_context()

    # Mock 모드에서는 경로 변환
    actual_path = context.translate_path(path)

    try:
        with open(actual_path, 'r') as f:
            content = f.read().strip()
        logger.debug("sysfs read: {} = {}".format(path, content))
        return content
    except FileNotFoundError:
        if default is not None:
            logger.debug("sysfs read: {} not found, using default={}".format(path, default))
            return default
        logger.warning("sysfs file not found: {}".format(path))
        return None
    except Exception as e:
        logger.error("Failed to read sysfs file {}: {}".format(path, e))
        return default


def sysfs_write(path: str, value: str) -> bool:
    """
    sysfs 파일 쓰기 (dry-run, mock 모드 지원)

    Args:
        path: sysfs 파일 경로
        value: 쓸 값

    Returns:
        성공 여부
    """
    logger = logging.getLogger(__name__)
    context = get_execution_context()

    # Mock 모드에서는 경로 변환
    actual_path = context.translate_path(path)

    if context.dry_run:
        logger.info("[DRY-RUN] Would write to {}: {}".format(path, value))
        return True

    try:
        with open(actual_path, 'w') as f:
            f.write(str(value))
        logger.debug("sysfs write: {} = {}".format(path, value))
        return True
    except FileNotFoundError:
        logger.error("sysfs file not found: {}".format(path))
        return False
    except PermissionError:
        logger.error("Permission denied writing to {}".format(path))
        return False
    except Exception as e:
        logger.error("Failed to write to sysfs file {}: {}".format(path, e))
        return False


def run_command(cmd: List[str], timeout: int = 30, check: bool = False) -> Tuple[int, str, str]:
    """
    subprocess를 통한 명령어 실행 (dry-run 지원)

    Args:
        cmd: 명령어 리스트 (예: ['lspci', '-nn'])
        timeout: 타임아웃 (초)
        check: True이면 실패 시 예외 발생

    Returns:
        (return_code, stdout, stderr) 튜플

    Raises:
        subprocess.CalledProcessError: check=True이고 명령어 실패 시
        subprocess.TimeoutExpired: 타임아웃 발생 시
    """
    logger = logging.getLogger(__name__)
    context = get_execution_context()

    cmd_str = ' '.join(cmd)

    if context.dry_run:
        logger.info("[DRY-RUN] Would run command: {}".format(cmd_str))
        return (0, "", "")

    try:
        logger.debug("Running command: {}".format(cmd_str))
        result = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout,
            check=check
        )

        stdout = result.stdout.decode('utf-8', errors='ignore')
        stderr = result.stderr.decode('utf-8', errors='ignore')

        logger.debug("Command result: rc={}".format(result.returncode))
        if result.returncode != 0:
            logger.warning("Command failed with rc={}: {}".format(result.returncode, cmd_str))
            if stderr:
                logger.warning("stderr: {}".format(stderr))

        return (result.returncode, stdout, stderr)

    except subprocess.TimeoutExpired as e:
        logger.error("Command timeout after {}s: {}".format(timeout, cmd_str))
        raise
    except subprocess.CalledProcessError as e:
        logger.error("Command failed: {}".format(cmd_str))
        raise
    except FileNotFoundError:
        logger.error("Command not found: {}".format(cmd[0]))
        return (127, "", "Command not found: {}".format(cmd[0]))
    except Exception as e:
        logger.error("Unexpected error running command {}: {}".format(cmd_str, e))
        return (1, "", str(e))


def parse_bdf(bdf_str: str) -> Optional[Dict[str, int]]:
    """
    BDF (Bus:Device.Function) 문자열 파싱

    Args:
        bdf_str: BDF 문자열 (예: "0000:01:00.0" 또는 "01:00.0")

    Returns:
        {'domain': int, 'bus': int, 'device': int, 'function': int} 또는 None
    """
    logger = logging.getLogger(__name__)

    # 패턴: [domain:]bus:device.function
    # domain은 선택적 (기본값 0000)
    pattern = r'^(?:([0-9a-fA-F]{4}):)?([0-9a-fA-F]{2}):([0-9a-fA-F]{2})\.([0-7])$'
    match = re.match(pattern, bdf_str)

    if not match:
        logger.warning("Invalid BDF format: {}".format(bdf_str))
        return None

    domain = match.group(1) if match.group(1) else '0000'
    bus = match.group(2)
    device = match.group(3)
    function = match.group(4)

    return {
        'domain': int(domain, 16),
        'bus': int(bus, 16),
        'device': int(device, 16),
        'function': int(function, 16)
    }


def get_cpu_list() -> List[int]:
    """
    시스템의 CPU 코어 번호 리스트 조회

    Returns:
        CPU 코어 번호 리스트 (예: [0, 1, 2, 3, 4, 5, 6, 7])
    """
    logger = logging.getLogger(__name__)
    context = get_execution_context()

    cpu_list = []

    # /sys/devices/system/cpu/cpu* 디렉토리 스캔
    cpu_dir = '/sys/devices/system/cpu'
    actual_dir = context.translate_path(cpu_dir)

    try:
        pattern = os.path.join(actual_dir, 'cpu[0-9]*')
        cpu_dirs = glob.glob(pattern)

        for cpu_dir in sorted(cpu_dirs):
            cpu_name = os.path.basename(cpu_dir)
            match = re.match(r'cpu(\d+)', cpu_name)
            if match:
                cpu_num = int(match.group(1))
                cpu_list.append(cpu_num)

        logger.debug("Found CPUs: {}".format(cpu_list))
        return cpu_list

    except Exception as e:
        logger.error("Failed to get CPU list: {}".format(e))
        # Fallback: /proc/cpuinfo에서 읽기
        try:
            rc, stdout, _ = run_command(['nproc'], timeout=5)
            if rc == 0:
                num_cpus = int(stdout.strip())
                cpu_list = list(range(num_cpus))
                logger.debug("CPU list from nproc: {}".format(cpu_list))
                return cpu_list
        except:
            pass

        return []


def format_cpu_mask(cpu_list: List[int]) -> str:
    """
    CPU 번호 리스트를 비트마스크 문자열로 변환

    Args:
        cpu_list: CPU 번호 리스트 (예: [0, 2, 4, 6])

    Returns:
        16진수 비트마스크 문자열 (예: "0x55")
    """
    mask = 0
    for cpu in cpu_list:
        mask |= (1 << cpu)
    return "0x{:x}".format(mask)


def parse_cpu_mask(mask_str: str) -> List[int]:
    """
    비트마스크 문자열을 CPU 번호 리스트로 변환

    Args:
        mask_str: 16진수 비트마스크 문자열 (예: "0x55" 또는 "55")

    Returns:
        CPU 번호 리스트 (예: [0, 2, 4, 6])
    """
    # 0x 접두사 제거
    if mask_str.startswith('0x') or mask_str.startswith('0X'):
        mask_str = mask_str[2:]

    try:
        mask = int(mask_str, 16)
    except ValueError:
        return []

    cpu_list = []
    cpu = 0
    while mask:
        if mask & 1:
            cpu_list.append(cpu)
        mask >>= 1
        cpu += 1

    return cpu_list


if __name__ == '__main__':
    # 간단한 테스트
    logger = setup_logger(__name__, level=logging.DEBUG)

    print("=== Utils Module Test ===")

    # BDF 파싱 테스트
    print("\n[BDF Parsing Test]")
    bdf_tests = ["0000:01:00.0", "01:00.0", "0000:3b:00.1"]
    for bdf in bdf_tests:
        result = parse_bdf(bdf)
        print("{} -> {}".format(bdf, result))

    # CPU 마스크 테스트
    print("\n[CPU Mask Test]")
    cpu_list = [0, 2, 4, 6]
    mask = format_cpu_mask(cpu_list)
    print("CPUs {} -> {}".format(cpu_list, mask))
    parsed = parse_cpu_mask(mask)
    print("{} -> CPUs {}".format(mask, parsed))

    # CPU 리스트 조회
    print("\n[CPU List Test]")
    cpus = get_cpu_list()
    print("System CPUs: {}".format(cpus))

    print("\n=== Test Complete ===")
