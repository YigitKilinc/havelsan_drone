#!/bin/bash
# yalnız kendi başlattığı süreç gruplarını kapatır
cd "$(dirname "$0")/../../.." || exit 1; L="${LOG_DIZINI:-$(mktemp -d)}"; B="$PWD/llm/test_ajani/simulasyon"; echo "loglar: $L"
export PATH=$HOME/.local/bin:$(echo $PATH|tr ':' '\n'|grep -v qr_venv|paste -sd:) LD_LIBRARY_PATH=$HOME/.local/lib:$PWD/Micro-XRCE-DDS-Agent/build LLAMA_ARG_CACHE_RAM=0 HEADLESS=1; unset VIRTUAL_ENV PYTHONPATH
G=(); ac(){ setsid bash -c "$2" >$L/$1.log 2>&1 </dev/null & G+=($!); }
trap 'for g in "${G[@]}"; do kill -INT -- -$g 2>/dev/null; done; sleep 4; for g in "${G[@]}"; do kill -KILL -- -$g 2>/dev/null; done' EXIT
ac px4 'set +u; source /opt/ros/lyrical/setup.bash; tail -f /dev/null | ./simulasyon/gazebo_ankara.sh'
ac agent 'FASTRTPS_DEFAULT_PROFILES_FILE=$PWD/scripts/fastdds_localhost_udp.xml MicroXRCEAgent udp4 -p 8888'
ac llm './llm/baslat_llm_server.sh'
R='source scripts/ortam.sh; ros_kaynakla'
for i in $(seq 60); do curl -fs 127.0.0.1:8080/health >/dev/null && break; sleep 1; done
ac executor "$R; ros2 run mission_executor executor"
export B; ac parser "$R; python3 llm/05_parser_node.py"
sleep 5
bash -c "$R; timeout 260 python3 $B/gorev.py" >$L/gorev.log 2>&1; echo "gorev cikis $?" >> $L/gorev.log
