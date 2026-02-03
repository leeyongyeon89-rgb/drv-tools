# Network Appliance Hardware Initialization Framework

## 개요

Linux 기반 네트워크 장비의 하드웨어 초기화 및 모니터링을 위한 Python 프레임워크입니다.
다양한 ODM/OEM 제조사(Lanner, Nexcom, Advantech 등)와 여러 모델, 그리고 파생 모델들을 지원하며,
확장 가능하고 유지보수가 용이한 구조를 제공합니다.

## 기술 요구사항 및 제약사항

### Python 버전
- **Python 3.6** 기준으로 개발
- 하위/상위 버전 호환성 고려 불필요

### 라이브러리 정책
- **표준 라이브러리만 사용** (외부 라이브러리 지양)
- 다양한 ODM/OEM 환경에 적용해야 하므로 **의존성 최소화**
- pip install 없이 바로 실행 가능해야 함

### 사용 가능한 표준 라이브러리
- `os`, `sys` - 시스템 인터페이스
- `subprocess` - 외부 명령어 실행 (lspci, ethtool, ip, modprobe 등)
- `json` - 설정 파일 및 export 데이터
- `logging` - 로그 관리
- `glob` - 파일 패턴 매칭
- `re` - 정규표현식
- `time`, `datetime` - 시간 처리
- `argparse` - 명령행 인자 파싱
- `pathlib` - 경로 처리 (Python 3.4+)
- `collections` - 데이터 구조
- `typing` - 타입 힌트 (Python 3.5+)

## 주요 기능

### 1. Network Device Management (netdev)
- PCIe topology 기반 네트워크 인터페이스 이름 재지정
- autoprobe 제어를 통한 수동 드라이버 바인딩
- 물리적 포트 위치와 논리적 인터페이스 이름 매핑
- 명명 규칙: `ethXYZ` (X=층, Y=슬롯, Z=포트)
- 포트 link 상태 (up/down), speed, duplex, 통계 정보 제공

### 2. Hardware Monitoring (hwmon)
- PSU (Power Supply Unit): 온도, 전압, 전류, 전력 모니터링
- FAN: 속도(RPM), 상태 모니터링
- Thermal: CPU, System, NIC 온도 모니터링
- 센서 데이터 수집 및 임계값 관리

### 3. LAN Bypass
- 하드웨어 bypass 기능 제어
- ODM 업체별 다른 구현 지원 (Lanner, Nexcom, Advantech)
- Fail-open/Fail-close 모드 관리
- Heartbeat 및 상태 모니터링

### 4. IRQ Affinity
- NIC 인터럽트의 CPU 코어 할당
- NUMA awareness 지원
- 성능 최적화를 위한 인터럽트 분산
- 자동 및 수동 affinity 설정

### 5. RPS (Receive Packet Steering)
- 소프트웨어 기반 패킷 분산
- IPsec VPN 트래픽 부하 분산
- RxQ별 CPU 마스크 설정

### 6. GUI/Backend 연동
- JSON 파일 기반 상태 정보 export
- 실시간 하드웨어 정보 제공
- 모든 컴포넌트 상태 통합 조회

### 7. 개발/테스트 지원
- **Dry-run 모드**: 실제 하드웨어 변경 없이 시뮬레이션
- **Mock sysfs**: 더미 데이터로 테스트
- **Cross-model 테스트**: 다른 장비에서 특정 모델 설정 검증

## 아키텍처 설계 원칙

### 1. 설정 기반 아키텍처
- 코드가 아닌 **JSON 설정 파일**로 모델별 차이 정의
- if-elif 분기 제거
- 신규 모델 추가 시 설정 파일만 작성

### 2. 상속 및 조합
- **상속**: 시리즈 공통 기능 (SeriesX → X1000, X2000)
- **조합**: Feature Manager를 조합하여 모델 구성
- **오버라이드**: 파생 모델은 기본 모델 상속 후 일부만 변경

### 3. Feature Manager 독립성
- 각 기능은 독립적인 Manager 클래스
- 단독으로 사용 가능 (다른 클래스에서 상속 가능)
- 초기화, 상태 조회, 검증 인터페이스 통일

### 4. Context-Aware 실행
- **ExecutionContext**: 실행 모드 제어
- Dry-run: 실제 쓰기 없이 로깅만
- Mock: 가짜 sysfs 데이터 사용
- 모든 sysfs 접근은 Context를 통해 제어

### 5. 플러그인 아키텍처
- Bypass 같이 업체별로 다른 구현은 플러그인으로 분리
- 새 업체 추가 시 플러그인만 작성

## 디렉토리 구조

```
driver-scripts/
├── config/
│   └── models/                 # 모델별 설정 (JSON)
│       ├── x1000.json
│       ├── x1000_psu_v2.json  # 파생 모델
│       ├── x2000.json
│       ├── y500.json
│       └── ...
│
├── features/                   # 기능별 스크립트 (파일 하나씩)
│   ├── netdev.py              # 네트워크 디바이스 초기화
│   ├── hwmon.py               # 하드웨어 모니터링 (데몬)
│   ├── bypass.py              # LAN bypass 제어
│   ├── irq.py                 # IRQ affinity 설정
│   └── rps.py                 # RPS 설정
│
├── examples/                   # 설정 파일 및 systemd 예제
│   ├── config_model_base.json        # 기본 모델 설정 예제
│   ├── config_model_override.json    # 파생 모델 설정 예제
│   ├── export_status.json            # GUI용 export 예제
│   ├── hw-init.service               # systemd 초기화 서비스
│   ├── hw-status-export.service      # systemd export 서비스
│   └── model.conf                    # 모델 설정 파일
│
├── PROGRESS.md                 # 구현 진행 상황 체크리스트
├── utils.py                    # 공통 유틸리티 (sysfs, JSON, 로깅 등)
├── config_loader.py            # 설정 파일 로딩
├── hw_init.py                  # 메인 진입점 (부팅시 실행)
├── hwmon_daemon.py             # hwmon 데몬
│
├── mock/                       # 테스트용 더미 데이터
│   ├── generate_mock.py       # Mock 생성 스크립트
│   └── x1000/                 # 모델별 mock sysfs
│       ├── sys/
│       └── ...
│
└── logs/                       # 로그 파일
    └── hwmon.log
```

## 설정 파일 형식 (JSON)

설정 파일은 JSON 형식으로 작성하며, 모델별로 하드웨어 구성과 기능을 정의합니다.

### 기본 모델 설정
- 경로: `config/models/vendor_a/x1000.json`
- 내용: 모델의 하드웨어 정보, netdev, hwmon, bypass, IRQ, RPS 등 모든 설정
- 예제: `examples/config_model_base.json` 참조

### 파생 모델 설정 (Override)
- 경로: `config/models/overrides/x1000_psu_v2.json`
- 내용: 기본 모델을 상속하고 변경된 부분만 정의 (예: 다른 PSU 모델)
- `base_model` 필드로 상속할 모델 지정
- 예제: `examples/config_model_override.json` 참조

### 주요 설정 섹션
- **model**: 모델명, 제조사, 시리즈, 상속 관계
- **hardware**: CPU, PCIe 토폴로지 정보
- **netdev**: 네트워크 인터페이스 명명 규칙, PCIe 카드 설정
- **hwmon**: PSU, FAN, 온도 센서 설정 및 임계값
- **bypass**: LAN bypass 기능 설정 (업체별 구현)
- **irq**: IRQ affinity 전략 및 CPU 코어 할당
- **rps**: RPS CPU 마스크 설정
- **export**: GUI용 JSON export 설정

## Export JSON 형식 (GUI/Backend용)

하드웨어 상태 정보를 JSON 형식으로 export하여 GUI/Backend에 제공합니다.

- **출력 경로**: `/var/run/hw-status.json` (설정으로 변경 가능)
- **업데이트 주기**: 5초 (설정으로 변경 가능)
- **제공 정보**:
  - 모델명, 제조사, 타임스탬프
  - netdev: 인터페이스별 link 상태, speed, duplex, 통계 정보
  - hwmon: PSU (온도, 전압, 전류, 전력), FAN (RPM), Thermal (CPU, System, NIC 온도)
  - bypass: 활성화 여부, 모드, heartbeat, 상태
  - irq: IRQ 번호 및 CPU affinity 매핑
  - rps: RxQ별 CPU 마스크

상세한 JSON 스키마는 `examples/export_status.json` 참조

## 파일 구조 및 역할

### hw_init.py (메인 - 부팅시 실행)
```python
# 부팅 시 한 번 실행
# 1. 모델 설정 로딩
# 2. netdev 초기화
# 3. bypass 초기화
# 4. IRQ affinity 설정
# 5. RPS 설정
# 6. hwmon 데몬 시작
```

### features/netdev.py
```python
# PCIe topology 스캔, 드라이버 probe, 인터페이스 rename
# 함수:
# - init_netdev(config)
# - get_netdev_status()
```

### features/hwmon.py
```python
# PSU, FAN, 온도 모니터링
# 함수:
# - init_hwmon(config)
# - get_psu_status()
# - get_fan_status()
# - get_thermal_status()
```

### features/bypass.py
```python
# LAN bypass 제어 (Lanner, Nexcom, Advantech)
# 함수:
# - init_bypass(config)
# - get_bypass_status()
# - 각 업체별 함수
```

### features/irq.py
```python
# IRQ affinity 설정
# 함수:
# - set_irq_affinity(config)
# - get_irq_status()
```

### features/rps.py
```python
# RPS 설정
# 함수:
# - set_rps(config)
# - get_rps_status()
```

### hwmon_daemon.py (데몬)
```python
# 주기적으로 hwmon 정보 수집 및 JSON export
# - 5초마다 상태 수집
# - /var/run/hw-status.json 업데이트
# - 로그 파일 기록
```

### utils.py (공통 유틸)
```python
# 재사용 함수들
# - read_json(), write_json()
# - sysfs_read(), sysfs_write() (dry-run, mock 지원)
# - run_command() (subprocess 기반, dry-run 지원)
#   예: lspci, ethtool, ip link, modprobe, lsmod 등
# - parse_bdf()
# - get_cpu_list()
# - setup_logger()
```

### config_loader.py
```python
# JSON 설정 로딩 및 병합
# - load_config(model_name)
# - 상속(base_model) 처리
```

## 사용법

### 부팅시 자동 실행
```bash
# systemd에서 자동 실행
# /proc/product_name에서 모델명 읽기
python hw_init.py

# 또는 명시적으로 모델 지정
python hw_init.py --model X1000
```

### Dry-run 모드 (테스트)
```bash
# 실제로 변경하지 않고 시뮬레이션
python hw_init.py --model X1000 --dry-run
```

### Mock 모드 (다른 장비에서 테스트)
```bash
# 1. Mock 데이터 생성
python mock/generate_mock.py --model X1000 --output mock/x1000

# 2. Mock 데이터로 테스트
python hw_init.py --model X1000 --mock-sysfs mock/x1000
```

### hwmon 데몬
```bash
# 백그라운드 실행
python hwmon_daemon.py --model X1000 &

# 또는 systemd로 관리
systemctl start hwmon-daemon
```

### 개별 기능 테스트
```python
# Python에서 직접 호출
from features.netdev import init_netdev, get_netdev_status
from config_loader import load_config

config = load_config('X1000')
init_netdev(config['netdev'])
status = get_netdev_status()
```

## 동작 흐름

### 초기화 흐름

```
1. Config 로딩
   ├─ JSON 파일 읽기
   ├─ 상속 관계 해석 (inherit_from, base_model)
   └─ 설정 병합

2. Model 인스턴스 생성
   ├─ BaseModel 상속 클래스 (X1000Model)
   └─ Feature Manager 초기화 (Composition)

3. 초기화 실행
   ├─ netdev.initialize()
   │   ├─ autoprobe 비활성화
   │   ├─ PCIe topology 스캔
   │   ├─ 드라이버 바인딩
   │   ├─ 인터페이스 rename
   │   └─ autoprobe 재활성화
   ├─ hwmon.initialize()
   │   └─ 센서 탐색
   ├─ bypass.initialize()
   │   └─ Bypass 활성화
   ├─ irq.configure()
   │   └─ IRQ affinity 설정
   ├─ rps.configure()
   │   └─ RPS 설정
   └─ post_init_hook()
       └─ 모델별 추가 초기화

4. Status Export (선택적)
   ├─ get_status() 호출
   ├─ JSON 포매팅
   └─ 파일 쓰기
```

### Mock 모드 동작

```
1. Mock sysfs 생성
   ├─ /tmp/mock-x1000/bus/pci/devices/
   ├─ /tmp/mock-x1000/class/net/
   └─ /tmp/mock-x1000/class/hwmon/

2. Context 설정
   ├─ mock_mode = True
   └─ mock_sysfs_root = /tmp/mock-x1000

3. SysfsHelper 동작
   ├─ 모든 /sys 경로를 /tmp/mock-x1000으로 리다이렉트
   ├─ 읽기: Mock 파일에서 읽기
   └─ 쓰기: Mock 파일에 쓰기 (실제 하드웨어 영향 없음)
```

## 장점

### 1. 확장성
- 새 모델: JSON 설정만 추가
- 새 시리즈: 시리즈 기본 설정 + 개별 모델
- 파생 모델: base_model 상속 + 필요한 부분만 override
- 새 ODM 업체: Bypass 플러그인 추가

### 2. 유지보수성
- if-elif 분기 완전 제거
- 설정 파일만 수정
- 코드 변경 불필요

### 3. 재사용성
- Feature Manager 독립적 사용
- 다른 프로젝트에서도 사용 가능
- 공통 유틸리티 재사용

### 4. 테스트 용이성
- Dry-run: 안전한 시뮬레이션
- Mock: 하드웨어 없이 테스트
- Cross-model: 다른 장비에서 검증
- 각 컴포넌트 독립 테스트

### 5. 개발 효율성
- 실제 하드웨어 없이 개발
- 빠른 테스트 사이클
- GUI 연동 쉬움 (JSON)

## 구현 순서

구현 진행 상황 및 상세 체크리스트는 `PROGRESS.md` 파일 참조

## systemd 통합

부팅 시 자동 실행을 위한 systemd 서비스 파일을 제공합니다.

- **hw-init.service**: 부팅 시 하드웨어 초기화 (oneshot)
- **hw-status-export.service**: 지속적인 상태 모니터링 및 export (daemon)
- **model.conf**: 모델명 설정 파일

설치 위치:
- `/etc/systemd/system/hw-init.service`
- `/etc/systemd/system/hw-status-export.service`
- `/etc/hw-init/model.conf`

예제 파일은 `examples/` 디렉토리 참조

## 결론

이 프레임워크는 복잡한 네트워크 장비 하드웨어 초기화 로직을 체계적으로 관리할 수 있는 확장 가능한 아키텍처를 제공합니다.

**핵심 특징:**
- 설정 기반: JSON 파일로 모델 관리
- 확장 가능: 상속/조합/플러그인
- 테스트 지원: Dry-run, Mock, Cross-model
- GUI 연동: JSON export
- 유지보수 용이: if-elif 제거, 명확한 구조
