# 로컬 데디케이티드 서버 실행

이 구성은 **지역별 독립 Unreal 전용 서버3개 + 별도 게임 클라이언트**다. 리슨 호스트가 없다. 현재 UE5.8 런처 설치에서는 `UnrealEditor.exe -server -nullrhi`로 uncooked 개발 서버를 실행한다. 배포용 `ProjectFGServer.exe`가 빌드된 상태는 아니다.

프로젝트 루트 PowerShell에서:

```powershell
.\Scripts\Start-Dedicated.ps1 -Clients 1
.\Scripts\Status-Dedicated.ps1
# 종료할 때
.\Scripts\Stop-Dedicated.ps1
```

서버 준비 후 별도 게임 창이 열린다. 2개 창을 원하면 `-Clients 2`, 서버만 켜려면 `-Clients 0`이다. 기존 에디터의 Play 버튼은 별도 PIE 서버를 만들 수 있으므로 이 실행 도구가 여는 게임 창에서 확인한다. 기존 에디터는 종료하거나 설정을 바꾸지 않는다.

| 역할 | 기본 주소 |
|---|---|
| 평원·초원 전용 서버 | 127.0.0.1:17771 |
| 설원·기지 전용 서버 | 127.0.0.1:17772 |
| 폐허·정글 전용 서버 | 127.0.0.1:17773 |
| 지역 이동·파티 메모리 서비스 | loopback17891 |

게임에서 M → 지역 지도 → 스폰을 선택하면 같은 지역은 서버 순간이동, 다른 지역은 해당 서버로 개별 접속한다. 체력·탄창·선택 무기·세션/파티는 기존 인계 경로를 사용한다. 별도 클라이언트를 직접 실행하려면 설치 엔진의 `UnrealEditor.exe <프로젝트.uproject> 127.0.0.1:17771 -game -windowed`로 접속할 수 있다. 클라이언트에는 지역 서비스 key가 필요 없다.

`Saved/DedicatedServer/Active.json`에 실행 상태와 이번 run 경로가 기록된다. run별 Environment.json/각 서버 readiness/EnvironmentClosed.json으로 상태를 확인한다. readiness는 서버 준비를 나타내고 `-Clients` 프로세스의 접속 완료까지 보장하는 표시는 아니다. 사용 중인 포트는 빼앗지 않고 시작 실패로 표시한다. Stop은 해당 manager가 만든 프로세스만 종료한다. 이 메모리 서비스는 종료하면 폐기되며 영구 저장·운영 계정 인증을 제공하지 않는다. 기본 구성은 같은 PC loopback 테스트용이다.

## 소스 엔진 Server 빌드

`Source/ProjectFGServer.Target.cs`가 추가돼 있다. UE5.8 source build의 경로가 준비되면:

```powershell
.\Scripts\Build-DedicatedServer.ps1 -EngineRoot 'D:\UE58Source'
```

위 명령은 **서버 target 컴파일**이다. Win64 Server 지원을 포함한 custom installed build도 사용할 수 있다. 현재 런처 설치 엔진은 실제 빌드에서 지원하지 않는다고 거절했다. cook/package/운영 배포는 별도이며 현재 수행하지 않았다. 기존 민감 엔진 설정을 패키지로 복사하지 않는다. 다른 source engine으로 프로젝트의 EngineAssociation을 자동 변경하지 않는다.

## 개발 검사

`dedicated_server.py start --clients 2 --verify-hooks --render-clients`는 명시적으로 개발용 파일 명령/상태 probe를 켠다. `verify_dedicated_server.py <새 보고서명.json>`으로 실제 별도 프로세스의 native 입력·복제·지역 이동을 검사한다. 일반 Start-Dedicated.ps1 실행에는 파일 명령 hook이 켜지지 않고 서버의 초기 readiness ticker도 종료된다. probe는 배포 게임 기능이 아니다.

작업 결과·제약·실패·검증: [개발 기록](WorkLogs/2026-12-05_독립_데디서버_전환.md).
