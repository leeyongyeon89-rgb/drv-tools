#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Network Appliance Hardware Initialization Framework - Config Loader

JSON 설정 파일 로딩 및 병합
- 모델별 설정 파일 로딩
- 상속(inherit_from) 처리
- 오버라이드(base_model) 처리
- Deep merge를 통한 설정 병합
"""

import os
import logging
from typing import Dict, Any, Optional
from copy import deepcopy

from utils import read_json


# 설정 파일 기본 디렉토리
CONFIG_BASE_DIR = os.path.join(os.path.dirname(__file__), 'config', 'models')


def deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    """
    두 딕셔너리를 재귀적으로 병합 (override가 우선)

    Args:
        base: 기본 딕셔너리
        override: 덮어쓸 딕셔너리

    Returns:
        병합된 딕셔너리
    """
    result = deepcopy(base)

    for key, value in override.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            # 둘 다 dict이면 재귀적으로 병합
            result[key] = deep_merge(result[key], value)
        else:
            # 아니면 override 값으로 덮어쓰기
            result[key] = deepcopy(value)

    return result


def load_config_file(config_path: str) -> Dict[str, Any]:
    """
    설정 파일 로드 (상대 경로 또는 절대 경로)

    Args:
        config_path: 설정 파일 경로
                     - 상대 경로: config/models/ 기준
                     - 절대 경로: 그대로 사용

    Returns:
        로드된 설정 딕셔너리

    Raises:
        FileNotFoundError: 설정 파일이 없을 때
    """
    logger = logging.getLogger(__name__)

    # 절대 경로인지 확인
    if os.path.isabs(config_path):
        full_path = config_path
    else:
        # 상대 경로면 CONFIG_BASE_DIR 기준
        # .json 확장자가 없으면 추가
        if not config_path.endswith('.json'):
            config_path += '.json'
        full_path = os.path.join(CONFIG_BASE_DIR, config_path)

    if not os.path.exists(full_path):
        logger.error("Config file not found: {}".format(full_path")
        raise FileNotFoundError(f"Config file not found: {}".format(full_path")

    logger.info("Loading config: {}".format(full_path")
    return read_json(full_path)


def resolve_inheritance(config: Dict[str, Any], visited: Optional[set] = None) -> Dict[str, Any]:
    """
    상속 관계 해석 (inherit_from 처리)

    Args:
        config: 설정 딕셔너리
        visited: 순환 참조 방지를 위한 방문 집합

    Returns:
        상속이 해석된 설정 딕셔너리
    """
    logger = logging.getLogger(__name__)

    if visited is None:
        visited = set()

    # model.inherit_from 확인
    if 'model' not in config or 'inherit_from' not in config['model']:
        return config

    inherit_from = config['model']['inherit_from']

    # 순환 참조 체크
    if inherit_from in visited:
        logger.error("Circular inheritance detected: {}".format(inherit_from")
        raise ValueError(f"Circular inheritance detected: {}".format(inherit_from")

    visited.add(inherit_from)

    logger.info("Inheriting from: {}".format(inherit_from")

    # 부모 설정 로드
    parent_config = load_config_file(inherit_from)

    # 부모 설정도 재귀적으로 상속 해석
    parent_config = resolve_inheritance(parent_config, visited)

    # 부모 설정과 현재 설정 병합 (현재 설정이 우선)
    merged = deep_merge(parent_config, config)

    return merged


def resolve_override(config: Dict[str, Any]) -> Dict[str, Any]:
    """
    오버라이드 관계 해석 (base_model 처리)

    Args:
        config: 설정 딕셔너리

    Returns:
        오버라이드가 적용된 설정 딕셔너리
    """
    logger = logging.getLogger(__name__)

    # model.base_model 확인
    if 'model' not in config or 'base_model' not in config['model']:
        return config

    base_model = config['model']['base_model']

    logger.info("Overriding base model: {}".format(base_model")

    # 기본 모델 로드
    base_config = load_config_file(base_model)

    # 기본 모델의 상속 관계 해석
    base_config = resolve_inheritance(base_config)

    # 기본 모델과 현재 설정 병합 (현재 설정이 우선)
    merged = deep_merge(base_config, config)

    # override_reason이 있으면 로그 출력
    if 'override_reason' in config.get('model', {}".format(}):
        reason = config['model']['override_reason']
        logger.info("Override reason: {}".format(reason")

    return merged


def load_config(model_name: str, config_dir: Optional[str] = None) -> Dict[str, Any]:
    """
    모델 설정 로드 (상속 및 오버라이드 처리 포함)

    Args:
        model_name: 모델명 또는 설정 파일 경로
                    예: "vendor_a/x1000", "overrides/x1000_psu_v2"
        config_dir: 설정 디렉토리 (기본값: ./config/models)

    Returns:
        병합된 최종 설정 딕셔너리

    Raises:
        FileNotFoundError: 설정 파일이 없을 때
        ValueError: 순환 참조 등 잘못된 설정일 때
    """
    logger = logging.getLogger(__name__)

    # config_dir이 주어지면 전역 CONFIG_BASE_DIR 덮어쓰기
    global CONFIG_BASE_DIR
    if config_dir:
        CONFIG_BASE_DIR = config_dir

    logger.info("Loading config for model: {}".format(model_name")

    # 1. 기본 설정 파일 로드
    config = load_config_file(model_name)

    # 2. base_model이 있으면 오버라이드 처리 (파생 모델)
    if 'model' in config and 'base_model' in config['model']:
        config = resolve_override(config)

    # 3. inherit_from이 있으면 상속 처리 (시리즈 상속)
    config = resolve_inheritance(config)

    # 4. 최종 검증
    validate_config(config)

    model_name = config.get('model', {}".format(}).get('name', 'Unknown')
    logger.info("Config loaded successfully for model: {}".format(model_name")

    return config


def validate_config(config: Dict[str, Any]):
    """
    설정 파일 검증

    Args:
        config: 검증할 설정 딕셔너리

    Raises:
        ValueError: 필수 필드가 없거나 잘못된 값일 때
    """
    logger = logging.getLogger(__name__)

    # 필수 섹션 확인
    required_sections = ['model']
    for section in required_sections:
        if section not in config:
            raise ValueError(f"Missing required section: {}".format(section")

    # model 섹션 필수 필드 확인
    model = config['model']
    required_model_fields = ['name', 'vendor']
    for field in required_model_fields:
        if field not in model:
            raise ValueError(f"Missing required field in model: {}".format(field")

    logger.debug("Config validation passed for model: {}".format(model['name']")


def get_config_value(config: Dict[str, Any], key_path: str, default: Any = None) -> Any:
    """
    설정에서 중첩된 키 경로로 값 조회

    Args:
        config: 설정 딕셔너리
        key_path: 점(.)으로 구분된 키 경로 (예: "netdev.enable")
        default: 키가 없을 때 반환할 기본값

    Returns:
        조회된 값 또는 default
    """
    keys = key_path.split('.')
    value = config

    for key in keys:
        if isinstance(value, dict) and key in value:
            value = value[key]
        else:
            return default

    return value


if __name__ == '__main__':
    # 간단한 테스트
    import sys
    from utils import setup_logger

    logger = setup_logger(__name__, level=logging.DEBUG)

    print("=== Config Loader Test ===")

    # 설정 파일 경로 확인
    print("\nConfig base directory: {}".format(CONFIG_BASE_DIR")

    if len(sys.argv) > 1:
        model_name = sys.argv[1]
        print("\nLoading config for: {}".format(model_name")

        try:
            config = load_config(model_name)
            print("\nModel: {}".format(config['model']['name']")
            print("Vendor: {}".format(config['model']['vendor']")

            # 주요 설정 출력
            if 'netdev' in config:
                print("Netdev enabled: {}".format(config['netdev'].get('enable', False)")
            if 'hwmon' in config:
                print("Hwmon enabled: {}".format(config['hwmon'].get('enable', False)")
            if 'bypass' in config:
                print("Bypass enabled: {}".format(config['bypass'].get('enable', False)")

            print("\n=== Full Config ===")
            import json
            print(json.dumps(config, indent=2))

        except Exception as e:
            print("Error: {}".format(e")
            import traceback
            traceback.print_exc()
    else:
        print("\nUsage: python config_loader.py <model_name>")
        print("Example: python config_loader.py vendor_a/x1000")

    print("\n=== Test Complete ===")
