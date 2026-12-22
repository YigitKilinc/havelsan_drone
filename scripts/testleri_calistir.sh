#!/usr/bin/env bash
# ros gerektirmeyen birim testleri
set -euo pipefail
kok="$(cd "$(dirname "$0")/.." && pwd)"
# ROS'lu testler (parser/yürütücü düğümü, uçtan uca entegrasyon) için ortamı yükle; yoksa o testler atlanır
set +u
# shellcheck disable=SC1091
source "$kok/scripts/ortam.sh" 2>/dev/null && ros_kaynakla 2>/dev/null || true
set -u
export PYTHONDONTWRITEBYTECODE=1
basarisiz=()
calistir() {  # calistir <ad> <komut...>: hata betiği kesmez, sonda listelenir (pytest 5 = test yok -> başarı)
  local ad="$1"; shift
  echo "=== $ad ==="
  local kod=0
  "$@" || kod=$?
  if [ "$kod" -ne 0 ] && [ "$kod" -ne 5 ]; then basarisiz+=("$ad (çıkış $kod)"); fi
}
for paket in mission_executor command_parser voice_input latency_monitor; do
  calistir "$paket" bash -c "cd '$kok/ros2_ws/src/$paket' && python3 -m pytest -q $*"
done
calistir "mobile_bridge (telsiz koprusu)" bash -c "cd '$kok/ros2_ws/src/mobile_bridge' && PYTHONPATH=. python3 -m pytest -q $*"
calistir "llm (calisan parser zinciri + ROS uctan uca)" bash -c "cd '$kok' && python3 -m pytest -q llm/test $*"
calistir "web_telsiz (chrome varsa uctan uca)" bash -c "cd '$kok' && python3 -m pytest -q web_telsiz/test $*"
# ROS kaynaklanmışsa launch_testing pytest eklentisi finetune testlerini sessizce atlatıyor
calistir "finetune" bash -c "cd '$kok' && PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -m pytest -q finetune/test $*"
calistir "map_tools" bash -c "cd '$kok/ros2_ws/src/map_tools' && python3 -m pytest -q $*"
calistir "sahte simulasyon (ROS'suz)" bash -c "set -o pipefail; python3 '$kok/araclar/sahte_sim/sim.py' | tail -1"
calistir "sahte simulasyon (harita)" bash -c "set -o pipefail; python3 '$kok/araclar/sahte_sim/sim_harita.py' | tail -1"
echo
if [ "${#basarisiz[@]}" -eq 0 ]; then
  echo "✅ tüm testler geçti"
else
  echo "❌ başarısız: ${basarisiz[*]}"
  exit 1
fi
