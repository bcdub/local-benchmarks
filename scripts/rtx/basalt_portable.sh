#!/bin/bash
set -euo pipefail
root=$HOME/glimmer-tests
cd "$root"
# Wait only for a pre-existing exclusive campaign; do not start another Strata run.
exec 9>campaign.lock
flock -w 21600 9
src=$root/portable-bench-c93455d
model=${2:-glimmer}
case $model in
 glimmer) prefix=basalt; revision=cc9927ff66a17699b784c3840ca2537e61a841d3; extra=();;
 qwen) prefix=basalt-qwen; revision=e986e975935d96b01f491dd9f9bf4ca9dce112d5; extra=(--ple-io ram);;
 *) exit 2;;
esac
out=$root/portable-basalt-c93455d
widths=1,2,4,8,16
caps=(20 1)
if [[ ${1:-} == high-concurrency ]]; then
 out=$HOME/$prefix-concurrency-sweep-c93455d
 widths=8,12,16,20,24,32,40,48,64
 caps=(20 32 48)
elif [[ ${1:-} == phase-rates ]]; then
 if [[ $model == glimmer ]]; then while systemctl is-active --quiet basalt-concurrency-sweep; do sleep 15; done; fi
 out=$HOME/$prefix-phase-rates-c93455d
 read -r peak_cap peak_width < <(python3 "$root/basalt-phase.py" select "$HOME/$prefix-concurrency-sweep-c93455d")
 caps=("$peak_cap")
fi
base=$root/part13
mkdir -p "$out"
[[ $(hostname -s) == rtx5090 || $(hostname -s) == rtx5000 ]]
b=$(<"$base/basalt-bin.path")
project=$(dirname "$(dirname "$b")")
if [[ $model == qwen ]]; then pack=$base/models/basalt-qwen/Qwen4-35B-A3B-NVFP4.basalt; else pack=$base/models/basalt-glimmer/Muse-Glimmer-1.5-30B-NVFP4.basalt; fi
[[ -s $pack && -x $b ]]
D=(sudo -kn docker)
image='vllm/vllm-openai@sha256:e760a86e1dff59a3d62292d82cc288d695aa5841789623a5ceee746b68649385'
name=portable-bench-basalt
port=8021
endpoint=http://127.0.0.1:$port/v1
context=65536
restore=0
owned=0
cleanup_engine(){ if ((owned)); then "${D[@]}" rm -f "$name" >/dev/null 2>&1 || :; owned=0; fi; }
finish(){ rc=$?; cleanup_engine; if ((restore)); then "${D[@]}" start glimmer-throughput >/dev/null || rc=2; fi; printf '{"exit":%s}\n' "$rc" > "$out/status.json"; }
trap finish EXIT
trap 'exit 143' INT TERM
[[ -z $(ss -H -ltn "sport = :$port") ]]
! "${D[@]}" inspect "$name" >/dev/null 2>&1
cd "$src"
py=$(command -v python3.12)
"$py" --version | tee "$out/python.txt"
"$py" bench list
if [[ $(hostname -s) == rtx5090 ]] && [[ $("${D[@]}" inspect -f '{{.State.Running}}' glimmer-throughput) == true ]]; then
 restore=1
 "${D[@]}" stop -t 30 glimmer-throughput
fi
for count in "${caps[@]}"; do
 dir=$out/slots-$count
 mkdir -p "$dir"
 args=(serve --model "$pack" --alias "$model" --gpu 0 --host 0.0.0.0 --port 8080 --max-running "$count" --max-context "$context" --kv int8 "${extra[@]}")
 "$py" -c 'import json,sys; print(json.dumps(sys.argv[1:]))' "$b" "${args[@]}" > "$dir/runtime.json"
 "${D[@]}" run -d --pull never --name "$name" --gpus device=0 --shm-size=4g --ulimit memlock=-1:-1 --user "$(id -u):$(id -g)" -e "HOME=$base/basalt-home" -v "$base:$base" -w "$project" -p "127.0.0.1:$port:8080" --entrypoint "$b" "$image" "${args[@]}"
 owned=1
 ok=0
 for ((i=0;i<240;i++)); do
  if curl -fsS --max-time 4 "${endpoint%/v1}/health" 2>/dev/null | "$py" -c 'import json,sys; sys.exit(not (json.load(sys.stdin).get("loaded") is True))' 2>/dev/null && curl -fsS --max-time 4 "$endpoint/models" > "$dir/models.json" 2>/dev/null && grep -q "$model" "$dir/models.json"; then ok=1; break; fi
  if ! "${D[@]}" inspect -f '{{.State.Running}}' "$name" | grep -qx true; then break; fi
  sleep 5
 done
 if [[ $ok != 1 ]]; then
  "${D[@]}" logs --tail 35 "$name" > "$dir/startup.log" 2>&1 || :
  printf '{"outcome":"startup failed"}\n' > "$dir/status.json"
  cleanup_engine
  if [[ ${1:-} == high-concurrency ]]; then continue; else exit 3; fi
 fi
 if ! timeout 180 "$py" "$root/part13-probe.py" "${endpoint%/v1}" "$dir" "$context" --smoke > "$dir/smoke.log" 2>&1; then
  "${D[@]}" logs --tail 50 "$name" > "$dir/startup.log" 2>&1 || :
  printf '{"outcome":"smoke failed"}\n' > "$dir/status.json"
  cleanup_engine
  if [[ ${1:-} == high-concurrency ]]; then continue; else exit 4; fi
 fi
 if [[ ${1:-} == phase-rates ]]; then
  PYTHONPATH="$src" "$py" "$root/basalt-phase.py" measure "$endpoint" "$count" "$peak_width" "$out/phase-rates.json" "$model"
  cleanup_engine
  break
 fi
 common=(--endpoint "$endpoint" --model "$model" --revision "$revision" --context "$context" --widths "$widths" --timeout 240)
 run_rc=0; verify_rc=0
 "$py" bench run "${common[@]}" --suite concurrency --out "$dir/concurrency" || run_rc=$?
 "$py" bench verify --out "$dir/concurrency" || verify_rc=$?
 printf '{"run_exit":%s,"verify_exit":%s}\n' "$run_rc" "$verify_rc" > "$dir/status.json"
 if [[ ${1:-} != high-concurrency ]] && ((run_rc || verify_rc)); then exit 5; fi
 if [[ $count == 20 && ${1:-} != high-concurrency ]]; then
  "$py" bench run "${common[@]}" --suite battery --out "$dir/battery"
  "$py" bench verify --out "$dir/battery"
 fi
 cleanup_engine
done
