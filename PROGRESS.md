# 구현 진행 상황

## 1단계: 기본 구조
- [x] `utils.py` - 공통 유틸리티 함수
  - [x] sysfs_read() / sysfs_write() (dry-run, mock 지원)
  - [x] read_json() / write_json()
  - [x] run_command() (subprocess 기반, dry-run 지원)
    - [x] lspci, ethtool, ip link, modprobe, lsmod 등 시스템 명령어 실행
    - [x] stdout, stderr, return code 처리
    - [x] dry-run 모드에서는 명령어만 로깅
    - [x] 타임아웃 처리
  - [x] parse_bdf()
  - [x] get_cpu_list()
  - [x] setup_logger()
  - [x] ExecutionContext 클래스
  - [x] format_cpu_mask() / parse_cpu_mask() (추가)

- [x] `config_loader.py` - JSON 설정 로딩
  - [x] load_config(model_name)
  - [x] 상속(inherit_from) 처리
  - [x] 오버라이드(base_model) 처리
  - [x] 설정 병합 로직
  - [x] deep_merge() - 재귀적 딕셔너리 병합
  - [x] validate_config() - 설정 검증

## 2단계: 기능별 스크립트 (간단한 것부터)

- [x] `features/irq.py` - IRQ affinity (간단)
  - [x] get_interface_irqs() - IRQ 번호 조회
  - [x] set_irq_affinity() / get_irq_affinity()
  - [x] get_numa_node_cpus() - NUMA awareness 지원
  - [x] distribute_irqs_round_robin() - IRQ 분산
  - [x] configure_interface_irq_affinity() - 자동/수동 모드
  - [x] init_irq_affinity() - 초기화
  - [x] get_irq_status() - 상태 조회

- [x] `features/rps.py` - RPS (간단)
  - [x] get_interface_rx_queues() - RX 큐 조회
  - [x] set_rps_cpus() / get_rps_cpus()
  - [x] configure_interface_rps() - CPU 마스크 설정
  - [x] init_rps() - 초기화 (인터페이스별 override 지원)
  - [x] get_rps_status() - 상태 조회

- [x] `features/netdev.py` - 네트워크 디바이스
  - [x] set_autoprobe() - autoprobe 제어
  - [x] bind_driver() / unbind_driver() - 드라이버 바인딩
  - [x] scan_pcie_devices_under_bridge() - PCIe topology 스캔
  - [x] rename_interface() - 인터페이스 rename
  - [x] initialize_pcie_card() - PCIe 카드 초기화
  - [x] init_netdev() - 초기화
  - [x] get_netdev_status() - Link 상태, speed, duplex, 통계 정보

- [x] `features/bypass.py` - Bypass 제어
  - [x] BypassPlugin 기본 클래스
  - [x] LannerBypass - Lanner 구현
  - [x] NexcomBypass - Nexcom 구현
  - [x] AdvantechBypass - Advantech 구현
  - [x] create_bypass_plugin() - 플러그인 팩토리
  - [x] init_bypass() - 초기화
  - [x] get_bypass_status() - 상태 조회

- [x] `features/hwmon.py` - 하드웨어 모니터링
  - [x] find_hwmon_devices_by_name() - 센서 탐색
  - [x] read_sensor_value() - 센서 값 읽기
  - [x] get_psu_status() - PSU 모니터링 (temp, voltage, current, power)
  - [x] get_fan_status() - FAN 모니터링 (rpm)
  - [x] get_thermal_status() - 온도 모니터링 (CPU, System, NIC)
  - [x] init_hwmon() - 초기화
  - [x] get_hwmon_status() - 전체 상태 조회 (임계값 체크 포함)

## 3단계: 통합

- [x] `hw_init.py` - 메인 스크립트
  - [x] argparse를 통한 명령행 인자 처리
  - [x] read_product_model() - /proc/product_name에서 모델 읽기
  - [x] 모델 설정 로딩
  - [x] init_hardware() - 순차적 초기화
    - [x] netdev 초기화
    - [x] bypass 초기화
    - [x] IRQ affinity 설정
    - [x] RPS 설정
    - [x] hwmon 초기화
  - [x] export_status() - 상태 export
  - [x] 명령어: init, export, status
  - [x] Dry-run 모드
  - [x] Mock 모드

- [x] `hwmon_daemon.py` - 모니터링 데몬
  - [x] collect_status() - 전체 상태 수집
  - [x] run_daemon() - 메인 루프
  - [x] 주기적 데이터 수집 (설정 가능, 기본 5초)
  - [x] JSON export (설정 가능, 기본 /var/run/hw-status.json)
  - [x] 로그 기록 (파일 및 콘솔)
  - [x] daemonize() - 데몬화 (fork 2회)
  - [x] signal_handler() - SIGTERM, SIGINT 처리
  - [x] --foreground 옵션

## 4단계: 테스트 지원

- [x] Mock 데이터 생성 스크립트
  - [x] `mock/generate_mock.py` (370줄)
  - [x] sysfs 디렉토리 구조 생성 (PCIe, network, hwmon, CPU)
  - [x] 더미 데이터 생성
  - [x] 설정 파일 기반 자동 생성

- [x] Dry-run 모드 테스트
  - [x] 모든 쓰기 작업 시뮬레이션 (이미 구현됨)
  - [x] 로그 출력으로 확인
  - [x] ExecutionContext를 통한 제어

## 5단계: 실제 적용

- [x] 모델별 JSON 설정 작성 (예제)
  - [x] `config/models/vendor_a/series_x.json` - 시리즈 공통 설정
  - [x] `config/models/vendor_a/x1000.json` - 기본 모델
  - [x] `config/models/overrides/x1000_psu_v2.json` - 파생 모델
  - [ ] 추가 모델 설정 (실제 환경에서 작성 필요)

- [ ] 실제 하드웨어 테스트 (Python 3.6 환경 필요)
  - [ ] 각 모델별 동작 검증
  - [ ] 통합 테스트
  - [ ] 성능 검증
  - [ ] 안정성 테스트
