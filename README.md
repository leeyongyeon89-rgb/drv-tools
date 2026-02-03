# Network Appliance Hardware Initialization Framework

Linux 기반 네트워크 장비의 하드웨어 초기화 및 모니터링 프레임워크입니다.

## 📋 요구사항

- **Python 3.6** (표준 라이브러리만 사용, 외부 의존성 없음)
- Linux kernel (sysfs 지원)
- Root 권한 (하드웨어 제어용)

## 📁 프로젝트 구조

```
driver-scripts/
├── config/
│   └── models/                     # 모델별 설정
│       ├── vendor_a/
│       │   ├── series_x.json      # 시리즈 공통 설정
│       │   └── x1000.json         # 기본 모델
│       └── overrides/
│           └── x1000_psu_v2.json  # 파생 모델
│
├── features/                       # 기능별 모듈
│   ├── netdev.py                  # 네트워크 디바이스 초기화
│   ├── hwmon.py                   # 하드웨어 모니터링
│   ├── bypass.py                  # LAN bypass 제어
│   ├── irq.py                     # IRQ affinity
│   └── rps.py                     # RPS 설정
│
├── examples/                       # 설정 예제
│   ├── config_model_base.json
│   ├── config_model_override.json
│   ├── export_status.json
│   ├── hw-init.service            # systemd 서비스
│   ├── hw-status-export.service
│   └── model.conf
│
├── mock/                           # 테스트용
│   └── generate_mock.py           # Mock sysfs 생성
│
├── utils.py                        # 공통 유틸리티
├── config_loader.py                # 설정 로더
├── hw_init.py                      # 메인 스크립트 ⭐
├── hwmon_daemon.py                 # 모니터링 데몬 ⭐
│
├── CLAUDE.md                       # 설계 문서
├── PROGRESS.md                     # 구현 진행 상황
└── README.md                       # 이 파일
```

## 🚀 빠른 시작

### 1. 하드웨어 초기화

```bash
# 자동 모델 감지 (/proc/product_name 사용)
sudo python3 hw_init.py init

# 명시적 모델 지정
sudo python3 hw_init.py init --model vendor_a/x1000

# Dry-run 모드 (실제 변경 없이 시뮬레이션)
sudo python3 hw_init.py init --model vendor_a/x1000 --dry-run
```

### 2. 상태 조회

```bash
# 현재 하드웨어 상태 확인
sudo python3 hw_init.py status --model vendor_a/x1000

# JSON 파일로 export
sudo python3 hw_init.py export --model vendor_a/x1000
```

### 3. 모니터링 데몬 실행

```bash
# Foreground 실행
sudo python3 hwmon_daemon.py --model vendor_a/x1000 --foreground

# Background 데몬으로 실행
sudo python3 hwmon_daemon.py --model vendor_a/x1000

# 출력 경로 및 간격 지정
sudo python3 hwmon_daemon.py \
    --model vendor_a/x1000 \
    --output /var/run/hw-status.json \
    --interval 5 \
    --log-file logs/hwmon.log
```

## 🧪 테스트 방법

### Mock 데이터 생성

실제 하드웨어 없이 테스트하기 위한 mock sysfs 생성:

```bash
# Mock sysfs 생성
python3 mock/generate_mock.py \
    --model vendor_a/x1000 \
    --output ./mock/x1000_mock

# Mock 데이터로 테스트
python3 hw_init.py init \
    --model vendor_a/x1000 \
    --mock-sysfs ./mock/x1000_mock \
    --dry-run
```

### 설정 파일 검증

```bash
# 설정 파일 로딩 테스트
python3 config_loader.py vendor_a/x1000

# 파생 모델 테스트
python3 config_loader.py overrides/x1000_psu_v2
```

### 개별 모듈 테스트

```bash
# Utils 테스트
python3 utils.py

# IRQ affinity 테스트
python3 features/irq.py eth111

# RPS 테스트
python3 features/rps.py eth111

# Network device 테스트
python3 features/netdev.py eth0

# Bypass 테스트
python3 features/bypass.py

# Hwmon 테스트
python3 features/hwmon.py
```

## ⚙️ 설정 파일 작성

### 1. 시리즈 공통 설정

`config/models/vendor_a/series_x.json`:

```json
{
  "model": {
    "name": "Series X (Base)",
    "vendor": "VendorA",
    "series": "X"
  },
  "hardware": {
    "cpu": {
      "cores": 8,
      "numa_nodes": 1
    }
  },
  "netdev": {
    "enable": true,
    "on_board": [...]
  }
}
```

### 2. 개별 모델 설정

`config/models/vendor_a/x1000.json`:

```json
{
  "model": {
    "name": "X1000",
    "inherit_from": "vendor_a/series_x"
  },
  "hardware": {
    "pcie": {
      "bridges": [...]
    }
  },
  "netdev": {
    "pcie_cards": [...]
  }
}
```

### 3. 파생 모델 (Override)

`config/models/overrides/x1000_psu_v2.json`:

```json
{
  "model": {
    "name": "X1000-PSU-V2",
    "base_model": "vendor_a/x1000",
    "override_reason": "Different PSU model"
  },
  "hwmon": {
    "sensors": {
      "psu": {
        "name_match": "acbel-"
      }
    }
  }
}
```

상세한 설정 형식은 `examples/` 디렉토리 참조.

## 🔧 systemd 통합

### 설치

```bash
# 서비스 파일 복사
sudo cp examples/hw-init.service /etc/systemd/system/
sudo cp examples/hw-status-export.service /etc/systemd/system/

# 모델 설정
sudo mkdir -p /etc/hw-init
sudo cp examples/model.conf /etc/hw-init/
sudo vi /etc/hw-init/model.conf  # PRODUCT_MODEL 수정

# 서비스 활성화
sudo systemctl daemon-reload
sudo systemctl enable hw-init.service
sudo systemctl enable hw-status-export.service

# 서비스 시작
sudo systemctl start hw-init.service
sudo systemctl start hw-status-export.service
```

### 상태 확인

```bash
# 서비스 상태
sudo systemctl status hw-init.service
sudo systemctl status hw-status-export.service

# 로그 확인
sudo journalctl -u hw-init.service -f
sudo journalctl -u hw-status-export.service -f

# Export된 상태 확인
cat /var/run/hw-status.json | jq .
```

## 📊 주요 기능

### 1. Network Device Management
- PCIe topology 기반 인터페이스 rename
- autoprobe 제어를 통한 수동 드라이버 바인딩
- ethXYZ 명명 규칙 (X=층, Y=슬롯, Z=포트)

### 2. Hardware Monitoring
- PSU: 온도, 전압, 전류, 전력
- FAN: RPM, 상태
- Thermal: CPU, System, NIC 온도
- 임계값 기반 상태 판단

### 3. LAN Bypass
- 3개 제조사 지원 (Lanner, Nexcom, Advantech)
- Fail-open/Fail-close 모드
- Heartbeat 제어

### 4. IRQ Affinity
- NUMA awareness
- Round-robin 분산
- 수동/자동 모드

### 5. RPS (Receive Packet Steering)
- RxQ별 CPU 마스크 설정
- 인터페이스별 override

## 🎯 설계 철학

1. **설정 기반**: 코드가 아닌 JSON으로 모델 관리
2. **상속/조합**: 시리즈 공통 + 모델 특화 + 파생 모델
3. **의존성 최소화**: Python 3.6 표준 라이브러리만 사용
4. **테스트 친화적**: Dry-run, Mock 지원
5. **플러그인 구조**: 업체별 구현 분리

## 📝 로깅

```bash
# 로그 디렉토리 생성
mkdir -p logs

# 로그 레벨 설정
python3 hw_init.py init --log-level DEBUG --log-file logs/hw_init.log
python3 hwmon_daemon.py --log-level INFO --log-file logs/hwmon.log
```

## 🐛 문제 해결

### Permission Denied

```bash
# Root 권한 필요
sudo python3 hw_init.py init
```

### Module Not Found

```bash
# 현재 디렉토리에서 실행
cd /path/to/driver-scripts
python3 hw_init.py init
```

### Config File Not Found

```bash
# 설정 디렉토리 확인
ls config/models/vendor_a/

# 명시적 경로 지정
python3 hw_init.py init --config-dir /path/to/config/models
```

## 📚 추가 문서

- **CLAUDE.md**: 상세 설계 문서
- **PROGRESS.md**: 구현 진행 상황
- **examples/**: 설정 예제

## 🤝 기여

새로운 모델 추가 시:
1. `config/models/<vendor>/<model>.json` 작성
2. 필요시 시리즈 공통 설정 작성
3. Mock 데이터로 테스트
4. 실제 하드웨어에서 검증

## 📄 라이선스

(회사 정책에 따라 작성)

## ✨ 특징 요약

- ✅ Python 3.6 표준 라이브러리만 사용
- ✅ 외부 의존성 없음 (pip install 불필요)
- ✅ 설정 기반 아키텍처
- ✅ Dry-run 모드
- ✅ Mock 테스트 지원
- ✅ systemd 통합
- ✅ 플러그인 구조
- ✅ 상세한 로깅
- ✅ JSON export
